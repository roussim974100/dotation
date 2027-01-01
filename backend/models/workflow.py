import json
import re
from datetime import datetime

from utils import (
    slugify_field_key, generate_id,
    format_export_datetime, format_assignment_condition_label,
)
from models.settings import DEFAULT_APP_SETTINGS


# ---------------------------------------------------------------------------
# Normalisation du schema de champs dynamiques
# ---------------------------------------------------------------------------

FIELD_ROLES = ("identifier", "quantity", "variant")


def _field_role(field):
    role = str(field.get("role") or "").strip().lower()
    if role in FIELD_ROLES:
        return role
    for legacy in FIELD_ROLES:  # anciens schemas : drapeaux identifier / quantity / variant
        if field.get(legacy):
            return legacy
    return ""


def _apply_roles(normalized):
    """Un seul champ par role (le premier) ; les drapeaux historiques sont derives du role pour rester lisibles par le reste du code."""
    seen = set()
    for field in normalized:
        role = field.get("role") or ""
        if role and role in seen:
            role = ""
        if role:
            seen.add(role)
        field["role"] = role
        for legacy in FIELD_ROLES:
            field[legacy] = role == legacy
    return normalized


MAX_FIELDS_PER_RESOURCE = 60
MAX_FIELD_LABEL = 120
MAX_FIELD_OPTIONS = 200


def normalize_resource_field_schema(raw_schema):
    allowed_types = {"text", "textarea", "select", "date", "number", "checkbox", "list", "email_with_domain"}
    normalized = []
    if not isinstance(raw_schema, list):
        raw_schema = []  # schema mal forme : vide plutot qu'une erreur 500
    for index, field in enumerate(raw_schema[:MAX_FIELDS_PER_RESOURCE]):
        if not isinstance(field, dict):
            continue
        label = str(field.get("label") or "").strip()
        raw_key = str(field.get("key") or "").strip()
        # Une cle technique deja valide est gardee TELLE QUELLE (casse comprise) : la re-slugifier la ferait deriver
        # (numeroSerie -> numeroserie) et rendrait invisibles les valeurs deja saisies dans les dossiers.
        # Un libelle sans lettre latine (cyrillique, arabe, CJK, emoji) ne donne pas de cle : « champ_N » (jamais de champ supprime en silence).
        key = raw_key if re.fullmatch(r"[A-Za-z0-9_]+", raw_key) else (slugify_field_key(raw_key) or slugify_field_key(label) or f"champ_{index + 1}")
        if not label or not key:
            continue
        label = label[:MAX_FIELD_LABEL]
        field_type = str(field.get("type") or "text").strip().lower() or "text"
        if field_type not in allowed_types:
            field_type = "text"
        options = field.get("options") or []
        if not isinstance(options, list):
            options = []
        raw_id = str(field.get("id") or "").strip()
        normalized.append({
            # Identifiant interne IMMUABLE du champ (independant de la cle et du libelle) ; attribue par le catalogue.
            "id": raw_id if re.fullmatch(r"[A-Za-z0-9_\-]{1,40}", raw_id) else "",
            "key": key,
            "label": label,
            "type": field_type,
            "placeholder": str(field.get("placeholder") or "").strip(),
            "required": bool(field.get("required", False)),
            "options": list(dict.fromkeys(str(option).strip() for option in options if str(option or "").strip()))[:MAX_FIELD_OPTIONS],
            "suggest": bool(field.get("suggest", False)),
            # Champ qui identifie l'objet (n° de serie...) : permet de re-selectionner un materiel restitue.
            "identifier": bool(field.get("identifier", False)),
            # Role du champ pour le suivi : identifier | quantity | variant (un seul champ par role). Explicite : plus de dependance a des noms de cle.
            "role": _field_role(field),
            # Masque : le champ reste dans le schema (donc toujours resoluble en label pour
            # les dossiers existants et les exports) mais disparait du formulaire de saisie.
            # Alternative a la suppression reelle pour ne pas perdre les valeurs deja saisies.
            "hidden": bool(field.get("hidden", False)),
            # Anciens noms de ce champ (renommage) : permettent de retrouver les valeurs des dossiers deja saisis.
            "aliases": [a for a in dict.fromkeys(slugify_field_key(x) for x in (field.get("aliases") or []) if isinstance(x, str)) if a and a != key],
        })
    return _apply_roles(normalized)


# ---------------------------------------------------------------------------
# Ressources dynamiques
# ---------------------------------------------------------------------------

def summarize_dynamic_resource(resource):
    # Une ressource dynamique peut être décrite par plusieurs champs saisis
    # ou par un simple détail libre; on prépare ici un résumé stable.
    fields = resource.get("fields") or {}
    if isinstance(fields, dict) and fields:
        field_schema = normalize_resource_field_schema(resource.get("fieldSchema") or resource.get("field_schema") or [])
        if field_schema:
            # Schéma connu : on restitue "Libellé : valeur" dans l'ordre du schéma pour que
            # chaque valeur soit identifiable dans les PDF/Excel (au lieu d'un join anonyme).
            # Comparaison insensible à la casse : normalize_resource_field_schema met la clé
            # en minuscules (slugify_field_key), alors que certaines ressources historiques
            # (ex. téléphone : numeroSerie) ont leurs valeurs enregistrées en camelCase -
            # même repli que is_dynamic_resource_complete.
            fields_lower = {str(key).lower(): value for key, value in fields.items()}
            parts = []
            matched_keys_lower = set()
            for field in field_schema:
                key_lower = field["key"].lower()
                matched_keys_lower.add(key_lower)
                raw_value = fields.get(field["key"])
                if raw_value is None:
                    raw_value = fields_lower.get(key_lower)
                value = str(raw_value or "").strip()
                if value:
                    parts.append(f"{field['label']} : {value}")
            # Valeurs présentes mais hors schéma courant (champ renommé/supprimé depuis) :
            # on les restitue quand même brutes plutôt que de les faire disparaître.
            for key, value in fields.items():
                if str(key).lower() in matched_keys_lower:
                    continue
                value = str(value or "").strip()
                if value:
                    parts.append(value)
            if parts:
                return " - ".join(parts)
        else:
            values = [str(value).strip() for value in fields.values() if str(value or "").strip()]
            if values:
                return " - ".join(values)
    return str(resource.get("details") or "").strip()


# Cles techniques de suivi a exclure du resume brut d'un item statique (non "fields").
_ITEM_DETAIL_EXCLUDED_KEYS = {
    "selected", "conditionAttribution", "conditionNotes", "assignedAt",
    "id", "code", "label", "description", "category", "issuerService", "issuer_service",
    "triggerKey", "trigger_key", "requiresReturn", "requires_return",
    "hasAssignmentDate", "has_assignment_date", "hasAssignmentCondition", "has_assignment_condition",
    "hasAssignmentNotes", "has_assignment_notes", "displayOrder", "display_order",
    "fieldSchema", "field_schema", "fields", "details",
}


def summarize_resource_item_details(details):
    # Resume les details bruts d'un item de dotation_items.details_json pour les exports
    # (Excel, signature de restitution) : passe par summarize_dynamic_resource si la
    # ressource a une structure "fields" (ressource dynamique admin), sinon reprend a plat
    # les valeurs d'un item statique (ordinateur, telephone...) en excluant les cles de suivi.
    if not isinstance(details, dict):
        return ""
    if details.get("fields") or details.get("fieldSchema") or details.get("field_schema"):
        # Ressource du catalogue (meme sans valeur saisie, ex. regularisation) : jamais de vidage brut.
        return summarize_dynamic_resource(details)
    return " - ".join(
        str(value).strip()
        for key, value in details.items()
        if key not in _ITEM_DETAIL_EXCLUDED_KEYS
        and isinstance(value, (str, int, float))
        and not isinstance(value, bool)
        and str(value).strip()
    )


def uses_dynamic_resource_assignment_date(resource):
    if not isinstance(resource, dict):
        return True
    if "hasAssignmentDate" in resource or "has_assignment_date" in resource:
        return bool(resource.get("hasAssignmentDate", resource.get("has_assignment_date")))
    return True


def uses_dynamic_resource_assignment_condition(resource):
    if not isinstance(resource, dict):
        return False
    if "hasAssignmentCondition" in resource or "has_assignment_condition" in resource:
        return bool(resource.get("hasAssignmentCondition", resource.get("has_assignment_condition")))
    return False


def uses_dynamic_resource_assignment_notes(resource):
    if not isinstance(resource, dict):
        return False
    if "hasAssignmentNotes" in resource or "has_assignment_notes" in resource:
        return bool(resource.get("hasAssignmentNotes", resource.get("has_assignment_notes")))
    return False


def is_dynamic_resource_complete(resource):
    if not isinstance(resource, dict) or not resource.get("selected"):
        return False
    field_schema = normalize_resource_field_schema(resource.get("fieldSchema") or resource.get("field_schema") or [])
    field_values = resource.get("fields") or {}
    field_values_lower = {k.lower(): v for k, v in field_values.items()}
    if field_schema:
        for field in field_schema:
            if field.get("hidden"):
                # Champ masque : plus de saisie possible depuis le formulaire, on ne peut
                # donc plus exiger de valeur meme si le champ est marque obligatoire.
                continue
            value = str(field_values.get(field["key"]) or field_values_lower.get(field["key"].lower()) or "").strip()
            if field.get("required") and not value:
                return False
    elif not summarize_dynamic_resource(resource):
        return False
    if uses_dynamic_resource_assignment_date(resource) and not str(resource.get("assignedAt") or "").strip():
        return False
    return True


def is_dynamic_resource_payload(resource):
    if not isinstance(resource, dict):
        return False
    marker_keys = {
        "fieldSchema",
        "field_schema",
        "fields",
        "issuerService",
        "issuer_service",
        "triggerKey",
        "trigger_key",
        "displayOrder",
        "display_order",
        "requiresReturn",
        "requires_return",
    }
    return any(key in resource for key in marker_keys)


def count_resource_field_usage(connection, resource_code, field_key):
    # Compte les dossiers ayant une valeur non vide sur field_key pour la ressource
    # resource_code. Utilise pour avertir avant suppression reelle d'un champ dans
    # l'admin (cf. masquage). Scanne payload_json (ressources dynamiques additionnelles
    # d'un dossier) et dotation_items.details_json (vue a plat pour la restitution) : les
    # deux portent la meme donnee en double, on deduplique par dossier.
    # Le LIKE ne sert que de pre-filtre grossier ; le comptage reel se fait apres parsing
    # JSON et comparaison exacte (insensible a la casse) de la cle, pas sur le texte brut.
    if not resource_code or not field_key:
        return 0
    key_lower = field_key.lower()
    affected_form_ids = set()

    like_pattern = f'%"{resource_code}"%'
    rows = connection.execute(
        "SELECT id, payload_json FROM dotation_forms WHERE payload_json LIKE ?",
        (like_pattern,),
    ).fetchall()
    for row in rows:
        try:
            payload = json.loads(row["payload_json"] or "{}")
        except (TypeError, ValueError):
            continue
        resources_obj = payload.get("resources") or {}
        additional = resources_obj.get("additional") or [] if isinstance(resources_obj, dict) else []
        for resource in additional:
            if not isinstance(resource, dict):
                continue
            if (resource.get("code") or resource.get("id")) != resource_code:
                continue
            fields = resource.get("fields") or {}
            if not isinstance(fields, dict):
                continue
            value = next((v for k, v in fields.items() if str(k).lower() == key_lower), None)
            if str(value or "").strip():
                affected_form_ids.add(row["id"])
                break

    item_rows = connection.execute(
        "SELECT form_id, details_json FROM dotation_items WHERE item_key = ?",
        (resource_code,),
    ).fetchall()
    for row in item_rows:
        try:
            details = json.loads(row["details_json"] or "{}")
        except (TypeError, ValueError):
            continue
        fields = details.get("fields") or {}
        if not isinstance(fields, dict):
            continue
        value = next((v for k, v in fields.items() if str(k).lower() == key_lower), None)
        if str(value or "").strip():
            affected_form_ids.add(row["form_id"])

    return len(affected_form_ids)


# ---------------------------------------------------------------------------
# Progression et validation des attributions
# ---------------------------------------------------------------------------

def extract_items(payload):
    # Transforme le payload métier en lignes d'équipements persistables.
    materiel = payload.get("materiel", {})
    immateriel = payload.get("immateriel", {})
    restitution = payload.get("restitution", {})
    item_states_raw = restitution.get("items", {})
    # Gérer le cas où items serait une liste au lieu d'un dict
    item_states = item_states_raw if isinstance(item_states_raw, dict) else {}

    items = [
        ("ordinateur", "materiel", "Ordinateur", materiel.get("ordinateur", {})),
        ("ecran", "materiel", "Écran", materiel.get("ecran", {})),
        ("telephone", "materiel", "Téléphone", materiel.get("telephone", {})),
        ("tablette", "materiel", "Tablette", materiel.get("tablette", {})),
        ("vehicule", "materiel", "Véhicule", materiel.get("vehicule", {})),
        ("badge", "materiel", "Badge d'accès", materiel.get("badge", {})),
        ("cles", "materiel", "Clé(s)", materiel.get("cles", {})),
        ("veste", "materiel", "Veste", materiel.get("veste", {})),
        ("chaussuresSecurite", "materiel", "Chaussures de sécurité", materiel.get("chaussuresSecurite", {})),
        ("autre", "materiel", "Autre matériel", materiel.get("autre", {})),
        ("vpn", "immateriel", "VPN", immateriel.get("vpn", {})),
        ("email", "immateriel", "Email", immateriel.get("email", {})),
        ("zoneAlarme", "immateriel", "Zone alarme", immateriel.get("zoneAlarme", {})),
    ]

    resources_obj = payload.get("resources", {})
    additional = resources_obj.get("additional", []) if isinstance(resources_obj, dict) else []
    for resource in additional:
        items.append((
            resource.get("code") or resource.get("id") or generate_id("resource"),
            resource.get("category") or "materiel",
            resource.get("label") or "Ressource complémentaire",
            resource,
        ))

    extracted = []
    for item_key, category, label, details in items:
        if not isinstance(details, dict):
            continue

        is_selected = details.get("selected", False)
        state = item_states.get(item_key, {})
        return_state = state.get("state") or state.get("condition") or "pending"
        extracted.append(
            {
                "item_key": item_key,
                "category": category,
                "label": label,
                "assigned": bool(is_selected),
                "returned": return_state in {"returned", "returned_damaged", "transferred", "conforme", "degrade"},
                "returned_at": state.get("returnedAt"),
                "return_condition": return_state,
                "notes": state.get("notes"),
                "details_json": json.dumps(details, ensure_ascii=False),
            }
        )

    return extracted


def summarize_assignment_progress(payload, warning_days=None):
    if warning_days is None:
        warning_days = int(DEFAULT_APP_SETTINGS["timing_warning_days"])
    all_items = extract_items(payload)
    requested_items = [item for item in all_items if item.get("assigned")]
    total_requested = len(requested_items)
    completed = 0
    for item in requested_items:
        try:
            details = json.loads(item.get("details_json") or "{}")
        except (TypeError, json.JSONDecodeError):
            details = {}
        if isinstance(details, dict) and (
            is_dynamic_resource_complete(details)
            if is_dynamic_resource_payload(details)
            else bool(details.get("assignedAt"))
        ):
            completed += 1
    start_at = (
        payload.get("meta", {}).get("startAt")
        or payload.get("beneficiaire", {}).get("datePriseFonction")
        or ""
    )
    if total_requested == 0:
        return {
            "startAt": start_at,
            "completed": 0,
            "total": 0,
            "ratio": 0,
            "timingStatus": "neutral",
            "timingLabel": "À planifier",
        }

    if completed >= total_requested:
        return {
            "startAt": start_at,
            "completed": completed,
            "total": total_requested,
            "ratio": 1,
            "timingStatus": "ok",
            "timingLabel": "Prêt",
        }

    if not start_at:
        return {
            "startAt": "",
            "completed": completed,
            "total": total_requested,
            "ratio": round(completed / total_requested, 4),
            "timingStatus": "neutral",
            "timingLabel": "À planifier",
        }

    try:
        if len(start_at) == 10:
            start_date = datetime.strptime(start_at, "%Y-%m-%d").date()
        else:
            start_date = datetime.fromisoformat(start_at.replace("Z", "+00:00")).date()
        days_until_start = (start_date - datetime.now().date()).days
    except ValueError:
        days_until_start = None

    if days_until_start is None:
        timing_status = "neutral"
        timing_label = "À planifier"
    elif days_until_start < 0:
        timing_status = "late"
        timing_label = "En retard"
    elif days_until_start <= warning_days:
        timing_status = "warning"
        timing_label = "En danger"
    else:
        timing_status = "ok"
        timing_label = "Dans les temps"

    return {
        "startAt": start_at,
        "completed": completed,
        "total": total_requested,
        "ratio": round(completed / total_requested, 4),
        "timingStatus": timing_status,
        "timingLabel": timing_label,
    }


# Etats d'un objet en restitution qui ne bloquent PAS la cloture du dossier (seul "non_restitue" bloque, voir
# derive_restitution_workflow_status) : "mutualise" couvre un objet qui ne repasse jamais individuellement par
# le stock (ex. PC de teletravail mutualise, transfere directement a la personne suivante). Memes valeurs que
# `restitutionStateLabels` dans frontend/js/restitution.js - garder les deux synchronises.
RESOLVED_RESTITUTION_STATES = {"conforme", "degrade", "perdu", "autre", "mutualise"}


def summarize_restitution_progress(payload, warning_days=None):
    """Avancement RÉEL de la restitution (combien d'objets ont un état réglé : rendu, perdu, mutualisé...),
    par opposition à `summarize_assignment_progress` qui mesure la complétude de la SAISIE à l'attribution
    (sans rapport avec la restitution). Utilisé pour les colonnes Progression/Pilotage une fois le dossier
    entré en phase de restitution (voir row_to_summary)."""
    if warning_days is None:
        warning_days = int(DEFAULT_APP_SETTINGS["timing_warning_days"])
    restitution = payload.get("restitution") or {}
    immateriel_actions = restitution.get("immaterielActions") or {}

    returnable_items = []
    for item in extract_items(payload):
        if not item.get("assigned"):
            continue
        if item.get("category") != "immateriel":
            try:
                details = json.loads(item.get("details_json") or "{}")
            except (TypeError, json.JSONDecodeError):
                details = {}
            # Absent (ancien format materiel/immateriel fixe) -> toujours un objet physique a restituer.
            if isinstance(details, dict) and details.get("requiresReturn") is False:
                continue
        returnable_items.append(item)

    total = len(returnable_items)
    due_at = restitution.get("missionEndAt") or restitution.get("returnedAt") or ""

    if total == 0:
        return {
            "startAt": due_at, "completed": 0, "total": 0, "ratio": 0,
            "timingStatus": "neutral", "timingLabel": "Aucun objet à restituer",
        }

    def _is_resolved(item):
        # Une ressource immaterielle (email, VPN, zone alarme...) n'est jamais "rendue" au sens physique : son
        # traitement (desactivation d'acces) est suivi a part dans restitution.immaterielActions (actionDone),
        # pas dans restitution.items (qui resterait indefiniment "pending" pour elle).
        if item.get("category") == "immateriel":
            return bool((immateriel_actions.get(item["item_key"]) or {}).get("actionDone"))
        return item["return_condition"] in RESOLVED_RESTITUTION_STATES

    completed = sum(1 for item in returnable_items if _is_resolved(item))
    ratio = round(completed / total, 4)

    if completed >= total:
        return {
            "startAt": due_at, "completed": completed, "total": total, "ratio": 1,
            "timingStatus": "ok", "timingLabel": "Restitution terminée",
        }

    # Dossier clos malgre un objet non restitue (ex. materiel mutualise, voir PATCH .../restitution avec
    # closeAnyway) : rien a relancer. La fraction reste honnete (3/4), mais "Pilotage" ne doit plus dire "en
    # retard"/"en cours" puisqu'il n'y a plus rien a traiter administrativement.
    if restitution.get("closedDespiteMissingItems"):
        return {
            "startAt": due_at, "completed": completed, "total": total, "ratio": ratio,
            "timingStatus": "ok", "timingLabel": "Clôturé malgré du matériel manquant",
        }

    days_late = None
    if due_at:
        try:
            due_date = datetime.strptime(due_at[:10], "%Y-%m-%d").date()
            days_late = (datetime.now().date() - due_date).days
        except ValueError:
            days_late = None

    if days_late is not None and days_late > warning_days:
        timing_status, timing_label = "late", "Restitution en retard"
    else:
        timing_status, timing_label = "warning", "Restitution en cours"

    return {
        "startAt": due_at, "completed": completed, "total": total, "ratio": ratio,
        "timingStatus": timing_status, "timingLabel": timing_label,
    }


def collect_resource_validation_errors(payload):
    errors = []
    materiel = payload.get("materiel", {})
    immateriel = payload.get("immateriel", {})
    resources_obj = payload.get("resources", {})
    resources = resources_obj.get("additional", []) if isinstance(resources_obj, dict) else []

    fixed_rules = [
        ("ordinateur", materiel.get("ordinateur", {}), [
            ("Marque ordinateur", "marque"),
            ("Modèle ordinateur", "modele"),
            ("Numéro de série ordinateur", "numeroSerie"),
        ]),
        ("ecran", materiel.get("ecran", {}), [
            ("Marque écran", "marque"),
            ("Modèle écran", "modele"),
            ("Numéro de série écran", "numeroSerie"),
        ]),
        ("telephone", materiel.get("telephone", {}), [
            ("Marque téléphone", "marque"),
            ("Modèle téléphone", "modele"),
            ("N° de série (SN)", "numeroSerie"),
        ]),
        ("tablette", materiel.get("tablette", {}), [
            ("Marque tablette", "marque"),
            ("Modèle tablette", "modele"),
            ("Numéro de série tablette", "numeroSerie"),
        ]),
        ("vehicule", materiel.get("vehicule", {}), [
            ("Marque véhicule", "marque"),
            ("Modèle véhicule", "modele"),
            ("Immatriculation", "immatriculation"),
        ]),
        ("badge", materiel.get("badge", {}), [
            ("Numéro de badge", "numero"),
        ]),
        ("autre", materiel.get("autre", {}), [
            ("Description autre matériel", "description"),
        ]),
        ("email", immateriel.get("email", {}), [
            ("Adresse email", "adresse"),
        ]),
    ]

    for _, resource, rules in fixed_rules:
        if not isinstance(resource, dict) or not resource.get("selected"):
            continue
        for label, key in rules:
            value = str(resource.get(key) or "").strip()
            if not value:
                errors.append(f"{label} manquant")
                continue

    if materiel.get("cles", {}).get("selected") and not [value for value in materiel.get("cles", {}).get("values", []) if str(value).strip()]:
        errors.append("Au moins une clé doit être renseignée")

    if immateriel.get("zoneAlarme", {}).get("selected") and not [value for value in immateriel.get("zoneAlarme", {}).get("zones", []) if str(value).strip()]:
        errors.append("Au moins une zone alarme doit être renseignée")

    for resource in resources:
        if not isinstance(resource, dict) or not resource.get("selected"):
            continue
        field_schema = normalize_resource_field_schema(resource.get("fieldSchema") or resource.get("field_schema") or [])
        field_values = resource.get("fields") or {}
        # Index insensible à la casse : slugify_field_key passe les clés en minuscules,
        # mais les valeurs stockées peuvent être en camelCase (ex: "numeroSerie").
        field_values_lower = {k.lower(): v for k, v in field_values.items()}
        if field_schema:
            for field in field_schema:
                if field.get("hidden"):
                    continue
                value = str(field_values.get(field["key"]) or field_values_lower.get(field["key"].lower()) or "").strip()
                if field.get("required") and not value:
                    errors.append(f"{resource.get('label') or 'Ressource'} : {field['label']} manquant")
                    continue
        elif not summarize_dynamic_resource(resource):
            errors.append(f"{resource.get('label') or 'Ressource complémentaire'} incomplète")
        if uses_dynamic_resource_assignment_date(resource) and not str(resource.get("assignedAt") or "").strip():
            errors.append(f"{resource.get('label') or 'Ressource'} : date d'attribution manquante")

    return errors


# ---------------------------------------------------------------------------
# Statut workflow effectif
# ---------------------------------------------------------------------------

def derive_restitution_workflow_status(item_states, signature_status="", signature_data="", force_closed=False):
    """`force_closed` : l'operateur a choisi de clore le dossier malgre un objet « Non restitue » (ex. materiel
    mutualise qui ne repasse jamais individuellement par le stock). L'etat de l'objet reste tel quel dans
    l'historique ; seul le statut AGREGE du dossier passe outre."""
    states = list((item_states or {}).values())
    base_status = "returned"
    if not force_closed and states and any((state or {}).get("state") == "non_restitue" for state in states):
        base_status = "partial_return"

    # Une restitution préparée pour signature à distance ne doit pas être
    # considérée comme terminée tant que la signature de restitution n'a pas
    # été effectivement recueillie.
    if base_status == "returned" and signature_status == "deferred" and not signature_data:
        return "awaiting_signature"

    return base_status


def compute_effective_workflow_status(payload):
    # Recalcule le statut métier à partir de l'état réel du dossier.
    # Cela permet aussi de corriger à l'affichage les anciennes fiches
    # enregistrées avec "active" alors que toutes les attributions
    # n'étaient pas encore datées.
    workflow = payload.get("workflow", {})
    current_status = workflow.get("status") or "draft"
    restitution = payload.get("restitution", {})

    if current_status == "cancelled":
        return current_status
    if current_status in {"returned", "partial_return"} or (
        current_status == "awaiting_signature"
        and (
            restitution.get("items")
            or restitution.get("returnedAt")
            or restitution.get("signatureStatus") == "deferred"
        )
    ):
        # Respect l'intention "en attente de finalisation" : si l'utilisateur a
        # explicitement enregistré en attente (pendingFinalization), on ne recalcule
        # pas vers "returned" tant que ce flag est présent.
        if current_status == "partial_return" and restitution.get("pendingFinalization"):
            return "partial_return"
        return derive_restitution_workflow_status(
            restitution.get("items", {}),
            restitution.get("signatureStatus") or "",
            restitution.get("signatureDataUrl") or "",
            force_closed=bool(restitution.get("closedDespiteMissingItems")),
        )

    validation = payload.get("validation", {})
    has_signature = bool(validation.get("signatureDataUrl"))
    rgpd_accepted = bool(validation.get("rgpdAccepted"))
    resource_errors = payload.get("meta", {}).get("resourceValidationErrors")
    if not isinstance(resource_errors, list):
        resource_errors = collect_resource_validation_errors(payload)

    progress = summarize_assignment_progress(payload)
    if not has_signature and not resource_errors and progress["total"] > 0 and progress["completed"] >= progress["total"]:
        return "awaiting_signature"
    if not has_signature or not rgpd_accepted:
        return "draft"
    if resource_errors or progress["completed"] < progress["total"]:
        return "partial_assignment"

    if current_status == "active":
        return "active"

    return "partial_assignment"


def derive_dossier_status(payload):
    workflow_status = compute_effective_workflow_status(payload)
    has_signature = bool(payload.get("validation", {}).get("signatureDataUrl"))
    has_items = any(
        item.get("selected")
        for section in [payload.get("materiel", {}), payload.get("immateriel", {})]
        for item in section.values()
        if isinstance(item, dict)
    )

    if workflow_status in {"returned", "partial_return"}:
        return "en_restitution"
    if workflow_status == "cancelled":
        return "clos"
    if workflow_status == "awaiting_signature":
        return "en_signature"
    if workflow_status == "active":
        return "actif"
    if workflow_status == "partial_assignment":
        return "partiellement_complete"
    if has_items or has_signature:
        return "en_preparation"
    return "a_preparer"


# ---------------------------------------------------------------------------
# Éligibilité à la restitution et entrées ressources
# ---------------------------------------------------------------------------

def is_restitution_eligible_material_details(details):
    if not isinstance(details, dict):
        return True
    category = details.get("category")
    if category and category != "materiel":
        return False
    if "requiresReturn" in details or "requires_return" in details:
        return bool(details.get("requiresReturn", details.get("requires_return")))
    return True


_ACCESS_DONE = {"supprime": "Supprimé", "desactive": "Désactivé", "reaffecte": "Réaffecté"}
_ACCESS_TO_DO = {"supprimer": "À supprimer", "desactiver": "À désactiver", "reaffecter": "À réaffecter"}


def accesses_only_restitution(payload):
    """Vrai pour un depart dont l'etape 2 est enregistree et qui n'a AUCUN materiel a rendre, seulement des acces a fermer."""
    restitution = payload.get("restitution") or {}
    if not (restitution.get("signatureStatus") or restitution.get("immaterielActions")):
        return False  # etape 2 jamais enregistree
    assigned = [item for item in extract_items(payload) if item["assigned"]]
    to_return = [item for item in assigned if item["category"] == "materiel"
                 and is_restitution_eligible_material_details(json.loads(item["details_json"]))]
    return not to_return and any(item["category"] == "immateriel" for item in assigned)


def restitution_access_rows(payload):
    """Acces presentes au signataire d'un depart sans materiel (jamais les notes internes)."""
    actions = (payload.get("restitution") or {}).get("immaterielActions") or {}
    rows = []
    for item in extract_items(payload):
        if item["assigned"] and item["category"] == "immateriel":
            action = actions.get(item["item_key"]) or {}
            label = _ACCESS_DONE.get(action.get("actionDone")) or _ACCESS_TO_DO.get(action.get("actionToDo")) or "À fermer"
            rows.append({"label": item["label"], "details": "Accès ou compte", "state": "", "stateLabel": label, "notes": "",
                         "assignmentSummary": ""})
    return rows


def describe_assignment_condition(item):
    if not isinstance(item, dict):
        return []
    parts = []
    is_immaterial = item.get("category") == "immateriel"
    show_assignment_date = True
    if is_dynamic_resource_payload(item):
        show_assignment_date = uses_dynamic_resource_assignment_date(item)
    if show_assignment_date and item.get("assignedAt"):
        parts.append(f"Date d'attribution : {format_export_datetime(item.get('assignedAt'))}")
    show_assignment_condition = not is_immaterial
    if is_dynamic_resource_payload(item):
        show_assignment_condition = uses_dynamic_resource_assignment_condition(item)
    if show_assignment_condition and item.get("conditionAttribution"):
        parts.append(f"État à la remise : {format_assignment_condition_label(item.get('conditionAttribution'))}")
    notes = str(item.get("conditionNotes") or "").strip()
    show_assignment_notes = not is_immaterial
    if is_dynamic_resource_payload(item):
        show_assignment_notes = uses_dynamic_resource_assignment_notes(item)
    if notes and show_assignment_notes:
        parts.append(f"Observation de remise : {notes}")
    return parts


def collect_resource_entries(payload):
    _raw_mat = payload.get("materiel") or {}
    _raw_imm = payload.get("immateriel") or {}
    materiel = {k: v for k, v in _raw_mat.items() if isinstance(v, dict)}
    immateriel = {k: v for k, v in _raw_imm.items() if isinstance(v, dict)}
    resources_obj = payload.get("resources", {})
    additional = resources_obj.get("additional", []) if isinstance(resources_obj, dict) else []

    entries = []

    def add_entry(item_key, category, service, label, details, include_if_empty=False, assignment_source=None):
        clean_details = [str(detail).strip() for detail in details if str(detail or "").strip()]
        if not clean_details and not include_if_empty:
            return
        assignment_summary = " - ".join(describe_assignment_condition(assignment_source))
        entries.append(
            {
                "itemKey": item_key,
                "category": category or "materiel",
                "service": service or "Non défini",
                "label": label,
                "details": " - ".join(clean_details) if clean_details else "-",
                "assignedAt": assignment_source.get("assignedAt") if isinstance(assignment_source, dict) else "",
                "assignmentCondition": assignment_source.get("conditionAttribution") if isinstance(assignment_source, dict) else "",
                "assignmentConditionLabel": format_assignment_condition_label(assignment_source.get("conditionAttribution")) if isinstance(assignment_source, dict) and assignment_source.get("conditionAttribution") else "",
                "assignmentConditionNotes": assignment_source.get("conditionNotes") if isinstance(assignment_source, dict) else "",
                "assignmentSummary": assignment_summary,
            }
        )

    if materiel.get("ordinateur", {}).get("selected"):
        item = materiel["ordinateur"]
        add_entry("ordinateur", "materiel", "DSI", "Ordinateur", [item.get("nomPoste"), item.get("marque"), item.get("modele"), item.get("numeroSerie")], assignment_source=item)
    if materiel.get("ecran", {}).get("selected"):
        item = materiel["ecran"]
        add_entry("ecran", "materiel", "DSI", "Écran", [item.get("marque"), item.get("modele"), item.get("numeroSerie")], assignment_source=item)
    if materiel.get("telephone", {}).get("selected"):
        item = materiel["telephone"]
        add_entry("telephone", "materiel", "DSI", "Téléphone", [item.get("nomTelephone"), item.get("marque"), item.get("modele"), item.get("numeroSerie")], assignment_source=item)
    if materiel.get("tablette", {}).get("selected"):
        item = materiel["tablette"]
        add_entry("tablette", "materiel", "DSI", "Tablette", [item.get("nomTablette"), item.get("marque"), item.get("modele"), item.get("numeroSerie")], assignment_source=item)
    if immateriel.get("email", {}).get("selected"):
        add_entry("email", "immateriel", "DSI", "Messagerie", [immateriel["email"].get("adresse")], assignment_source=immateriel["email"])
    if immateriel.get("vpn", {}).get("selected"):
        add_entry("vpn", "immateriel", "DSI", "VPN", [], include_if_empty=True, assignment_source=immateriel["vpn"])
    if materiel.get("badge", {}).get("selected"):
        add_entry("badge", "materiel", "Bâtiment", "Badge d'accès", [materiel["badge"].get("numero")], assignment_source=materiel["badge"])
    if materiel.get("cles", {}).get("selected"):
        add_entry("cles", "materiel", "Bâtiment", "Clé(s)", materiel["cles"].get("values") or [], assignment_source=materiel["cles"])
    if materiel.get("veste", {}).get("selected"):
        add_entry("veste", "materiel", "Bâtiment", "Veste", [], include_if_empty=True, assignment_source=materiel["veste"])
    if materiel.get("chaussuresSecurite", {}).get("selected"):
        add_entry("chaussuresSecurite", "materiel", "Bâtiment", "Chaussures de sécurité", [], include_if_empty=True, assignment_source=materiel["chaussuresSecurite"])
    if immateriel.get("zoneAlarme", {}).get("selected"):
        add_entry("zoneAlarme", "immateriel", "Bâtiment", "Zone alarme", immateriel["zoneAlarme"].get("zones") or [], assignment_source=immateriel["zoneAlarme"])
    if materiel.get("vehicule", {}).get("selected"):
        item = materiel["vehicule"]
        add_entry("vehicule", "materiel", "Autres services", "Véhicule", [item.get("marque"), item.get("modele"), item.get("immatriculation")], assignment_source=item)
    if materiel.get("autre", {}).get("selected"):
        add_entry("autre", "materiel", "Autres services", "Autre ressource", [materiel["autre"].get("description")], assignment_source=materiel["autre"])

    for resource in additional:
        if not resource.get("selected"):
            continue
        add_entry(
            resource.get("code") or resource.get("id") or generate_id("resource"),
            resource.get("category") or "materiel",
            resource.get("issuerService") or resource.get("issuer_service") or "Autres services",
            resource.get("label") or "Ressource complémentaire",
            [summarize_dynamic_resource(resource)],
            assignment_source=resource,
        )

    return entries
