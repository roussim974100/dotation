import json
from datetime import datetime
from flask import session

from utils import (
    utc_now, bool_to_int, normalize_dossier_type,
    build_title, format_export_datetime, get_signature_datetime,
    format_beneficiary_label, format_status_label, format_restitution_state_label,
    dossier_type_label, mask_text, mask_payload, AppError, DOSSIER_TYPE_LABELS,
)
from database import get_db
from auth import current_user
from models.audit import insert_audit_event, insert_app_log
from models.workflow import (
    collect_resource_entries, collect_resource_validation_errors,
    compute_effective_workflow_status, summarize_assignment_progress, summarize_restitution_progress,
    summarize_resource_item_details, is_restitution_eligible_material_details,
    describe_assignment_condition, extract_items, normalize_resource_field_schema,
    accesses_only_restitution, restitution_access_rows,
)
from models.dossier import sync_person_and_dossier
from models.followup import merge_closed_accesses, open_mobility_checks, record_closed_accesses
from models.service_tasks import forget_regiven
from models.inventory import align_fields, align_with_embedded_schema, schema_key_set, resolve_identifier_key
from models.units import find_holder_unit
from models.settings import get_app_settings, DEFAULT_APP_SETTINGS, get_dpo_email
from utils import generate_id

# Clés de champs dont les valeurs saisies sont mémorisées pour autocomplete
_SUGGEST_FIELD_KEYS = {"marque", "modele", "nomPoste", "nomTelephone", "nomTablette"}
_SUGGEST_LIST_KEYS = {"zones"}


def _upsert_field_suggestions(connection, payload):
    """Mémorise en DB les valeurs saisies pour les champs avec suggest."""
    now = utc_now()
    service = (payload.get("beneficiaire") or {}).get("service") or ""
    to_upsert = []

    # Champs texte des ressources additionnelles
    for resource in (payload.get("resources") or {}).get("additional") or []:
        fields = resource.get("fields") or {}
        # Cles proposees en suggestion : liste historique + champs que la ressource marque « suggest » (ressources personnalisees).
        suggest_keys = set(_SUGGEST_FIELD_KEYS) | {f.get("key") for f in (resource.get("fieldSchema") or []) if isinstance(f, dict) and f.get("suggest") and f.get("key")}
        for key in suggest_keys:
            val = str(fields.get(key) or "").strip()
            if val:
                to_upsert.append(("", key, val, ""))
        for key in _SUGGEST_LIST_KEYS:
            items = fields.get(key)
            if isinstance(items, list):
                for item in items:
                    val = str(item or "").strip()
                    if val:
                        to_upsert.append(("", key, val, ""))

    # Chemins UNC — scoped par service du dossier
    for entry in (payload.get("unc_acces") or []):
        chemin = str(entry.get("chemin") or "").strip()
        if chemin:
            to_upsert.append(("", "unc_chemin", chemin, service))

    for _, field_key, value, svc in to_upsert:
        existing = connection.execute(
            "SELECT id FROM field_suggestions WHERE field_key = ? AND value = ? AND service = ?",
            (field_key, value, svc),
        ).fetchone()
        if not existing:
            connection.execute(
                "INSERT INTO field_suggestions (id, field_key, value, service, created_at) VALUES (?, ?, ?, ?, ?)",
                (generate_id("sugg"), field_key, value, svc, now),
            )


def migrate_field_suggestions_from_history(connection):
    """Peuple field_suggestions depuis les dossiers existants (migration one-shot)."""
    count = connection.execute("SELECT COUNT(*) FROM field_suggestions").fetchone()[0]
    if count > 0:
        return  # Déjà peuplé
    rows = connection.execute(
        "SELECT payload_json FROM dotation_forms WHERE payload_json IS NOT NULL"
    ).fetchall()
    for row in rows:
        try:
            payload = json.loads(row["payload_json"] or "{}")
        except (TypeError, ValueError):
            continue
        if isinstance(payload, dict):
            _upsert_field_suggestions(connection, payload)


def _apply_retraits_to_source(connection, form_id, source_form_id, retraits_items):
    """Quand dossier mise_a_jour passe active, marquer items du source comme returned."""
    if not source_form_id or not retraits_items:
        return

    now = utc_now()
    condition_map = {"Bon": "conforme", "Dégâts": "degrade", "Autre": "autre"}

    # Mettre à jour dotation_items du source
    for item_key, item_data in retraits_items.items():
        if not item_data.get("selected"):
            continue
        etat = item_data.get("etat", "Bon")
        notes = item_data.get("notes", "")
        return_condition = condition_map.get(etat, "conforme")
        connection.execute(
            """
            UPDATE dotation_items
            SET returned = 1, returned_at = ?, return_condition = ?, notes = ?
            WHERE form_id = ? AND item_key = ?
            """,
            (now, return_condition, notes, source_form_id, item_key),
        )

    # Charger et mettre à jour le payload du source
    source_row = connection.execute(
        "SELECT payload_json, dossier_id FROM dotation_forms WHERE id = ?",
        (source_form_id,),
    ).fetchone()
    if source_row:
        source_payload = json.loads(source_row["payload_json"] or "{}")
        restitution = source_payload.setdefault("restitution", {})
        items = restitution.setdefault("items", {})
        for item_key, item_data in retraits_items.items():
            if not item_data.get("selected"):
                continue
            etat = item_data.get("etat", "Bon")
            notes = item_data.get("notes", "")
            return_condition = condition_map.get(etat, "conforme")
            items[item_key] = {
                "state": return_condition,
                "notes": notes,
                "returnedAt": now,
            }
        connection.execute(
            "UPDATE dotation_forms SET payload_json = ? WHERE id = ?",
            (json.dumps(source_payload, ensure_ascii=False), source_form_id),
        )
        source_dossier_id = source_row["dossier_id"]
        if source_dossier_id:
            insert_audit_event(
                connection,
                source_dossier_id,
                "form_retrait",
                f"Ressources retirees via dossier de mise a jour #{form_id}",
                {"source_form_id": form_id, "items": list(retraits_items.keys())},
            )
        # Le dossier source vient d'etre modifie directement (hors persist_form) : sans ceci, le parc et le stock
        # continuent d'afficher les objets retires comme toujours detenus (bug 3.60.1). Meme garde que persist_form :
        # ne doit jamais empecher l'enregistrement du dossier de mise a jour.
        try:
            from models.units import sync_units_for_form
            sync_units_for_form(connection, source_form_id)
        except Exception:  # noqa: BLE001
            import logging
            logging.getLogger(__name__).warning("Synchronisation du parc impossible pour le dossier source %s", source_form_id, exc_info=True)
        try:
            from models.stock import sync_stock_for_form
            sync_stock_for_form(connection, source_form_id)
        except Exception:  # noqa: BLE001
            import logging
            logging.getLogger(__name__).warning("Synchronisation du stock impossible pour le dossier source %s", source_form_id, exc_info=True)


def build_form_export_lines(payload):
    beneficiaire = payload.get("beneficiaire", {})
    workflow = payload.get("workflow", {})
    dossier = payload.get("dossier", {})
    validation = payload.get("validation", {})
    restitution = payload.get("restitution", {})
    signature_datetime = get_signature_datetime(payload)
    lines = [
        "DOSSIER D'ATTRIBUTION DE RESSOURCES",
        "",
        f"Etat : {format_status_label(workflow.get('status') or 'draft')}",
        f"Type de dossier : {dossier_type_label(dossier.get('type'))}",
        f"Date de prise de fonction : {format_export_datetime(payload.get('meta', {}).get('startAt'))}",
        f"Date et heure de remise : {format_export_datetime(payload.get('meta', {}).get('assignedAt'))}",
        "",
        "Beneficiaire",
        f"Nom : {beneficiaire.get('nom') or '-'}",
        f"Prenom : {beneficiaire.get('prenom') or '-'}",
        f"Qualite : {format_beneficiary_label(beneficiaire.get('qualite'))}",
        f"Service : {beneficiaire.get('service') or '-'}",
        f"Fonction : {beneficiaire.get('fonction') or '-'}",
        f"Mandat : {beneficiaire.get('mandat') or '-'}",
        f"Service de destination : {dossier.get('serviceDestination') or '-'}",
        "",
        "Ressources attribuees",
    ]

    resources = collect_resource_entries(payload)
    if resources:
        current_service = None
        for entry in resources:
            if entry["service"] != current_service:
                current_service = entry["service"]
                lines.append(f"{current_service}")
            lines.append(f"- {entry['label']} : {entry['details']}")
    else:
        lines.append("- Aucune ressource renseignee")

    unc_entries = payload.get("unc_acces") or []
    if unc_entries:
        _ACCES = {"lecture": "Lecture", "lecture_ecriture": "Lecture / Ecriture", "refuse": "Acces refuse"}
        _STATUT = {"demande": "Demande", "en_cours": "En cours", "provisionne": "Provisionne"}
        lines.append("")
        lines.append("Acces reseau (UNC)")
        for e in unc_entries:
            acces = _ACCES.get(e.get("acces") or "", e.get("acces") or "-")
            statut = _STATUT.get(e.get("statut") or "", e.get("statut") or "-")
            commentaire = f" ({e['commentaire']})" if e.get("commentaire") else ""
            lines.append(f"- {e.get('chemin') or '-'} : {acces} / {statut}{commentaire}")

    lines.extend(
        [
            "",
            "Restitution",
            f"Etat de restitution : {format_status_label(workflow.get('status') or 'draft')}",
            f"Date de restitution : {format_export_datetime(restitution.get('returnedAt'))}",
            f"Motif : {restitution.get('reason') or '-'}",
            f"Observations : {restitution.get('notes') or '-'}",
            "",
            "Validation",
            f"Information RGPD portee a connaissance : {'Oui' if validation.get('rgpdAccepted') else 'Non'}",
            f"Signature presente : {'Oui' if validation.get('signatureDataUrl') else 'Non'}",
            f"Date de signature : {signature_datetime}",
        ]
    )
    return lines


def normalize_workflow_before_save(payload):
    workflow = payload.setdefault("workflow", {})
    current_status = workflow.get("status") or "draft"
    restitution = payload.get("restitution", {})

    if current_status in {"returned", "partial_return", "cancelled"} or (
        current_status == "awaiting_signature"
        and (
            restitution.get("items")
            or restitution.get("returnedAt")
            or restitution.get("signatureStatus") == "deferred"
        )
    ):
        return payload

    resource_errors = collect_resource_validation_errors(payload)
    payload.setdefault("meta", {})["resourceValidationErrors"] = resource_errors
    workflow["status"] = compute_effective_workflow_status(payload)
    if workflow["status"] == "active":
        payload["meta"]["lockedAt"] = payload["meta"].get("lockedAt") or utc_now()
        return payload

    payload["meta"]["lockedAt"] = ""
    return payload


def _sanitize_unc_acces(payload):
    entries = payload.get("unc_acces") or []
    valid_acces = {"lecture", "lecture_ecriture", "refuse"}
    valid_statut = {"demande", "en_cours", "provisionne"}
    sanitized = []
    for e in entries:
        chemin = (e.get("chemin") or "").strip()
        if not chemin:
            continue
        sanitized.append({
            "chemin": chemin,
            "acces": e.get("acces") if e.get("acces") in valid_acces else "lecture",
            "statut": e.get("statut") if e.get("statut") in valid_statut else "demande",
            "commentaire": (e.get("commentaire") or "").strip()[:500],
        })
    payload["unc_acces"] = sanitized
    return payload


def _previous_identifier_value(existing_payload, item_key, identifier_key):
    """Valeur deja enregistree de ce champ identifiant pour cette ressource, avant la sauvegarde en cours
    (None si la ressource est nouvelle ou n'etait pas selectionnee)."""
    if not existing_payload:
        return None
    for resource in existing_payload.get("resources", {}).get("additional", []) or []:
        if not isinstance(resource, dict) or (resource.get("code") or resource.get("id")) != item_key:
            continue
        if not resource.get("selected"):
            return None
        fields = resource.get("fields") or {}
        return str(fields.get(identifier_key) or fields.get(identifier_key.lower()) or "").strip()
    return None


def _find_duplicate_resource_label(connection, payload, items, exclude_form_id, existing_payload=None):
    """Libelle de la premiere ressource actuellement detenue par CE dossier dont l'identifiant saisi a la main
    (n° de serie, immatriculation...) est deja detenu par un AUTRE dossier actif, sinon None. Memes regles que
    l'avertissement non bloquant du formulaire (routes/inventory.py: current_holder), mais bloquant a l'enregistrement.
    Si la valeur n'a pas change depuis le dernier enregistrement de CE dossier, le conflit n'est pas de son fait
    (l'unite a ete reattribuee ailleurs depuis) : on ne bloque alors que la modification qui creerait/changerait
    la valeur en conflit, pas une sauvegarde qui n'y touche pas (constat du 23/11 sur un brouillon ancien jamais
    corrige depuis la reattribution de son materiel a un autre dossier)."""
    held_keys = {item["item_key"] for item in items if item["assigned"] and not item["returned"]}
    for resource in payload.get("resources", {}).get("additional", []) or []:
        if not isinstance(resource, dict):
            continue
        item_key = resource.get("code") or resource.get("id")
        if item_key not in held_keys:
            continue
        schema = normalize_resource_field_schema(resource.get("fieldSchema") or resource.get("field_schema") or [])
        identifier_key = resolve_identifier_key(schema)
        if not identifier_key:
            continue
        fields = resource.get("fields") or {}
        value = str(fields.get(identifier_key) or fields.get(identifier_key.lower()) or "").strip()
        if not value:
            continue
        if value == _previous_identifier_value(existing_payload, item_key, identifier_key):
            continue
        if find_holder_unit(connection, str(resource.get("code") or ""), value, exclude_form_id):
            return resource.get("label") or str(item_key)
    return None


def persist_form(payload, allow_locked_update=False):
    if not payload.get("beneficiaire", {}).get("nom") or not payload.get("beneficiaire", {}).get("prenom"):
        raise AppError("invalid_form_data", "Les champs nom et prénom sont obligatoires.")
    payload = _sanitize_unc_acces(payload)

    # CRITICAL FIX #3: Nettoyer les anciennes clés materiel/immateriel si le nouveau format resources a été utilisé
    # Amélioration : ne nettoyer que si resources.additional a du contenu réel (sélections ou détails)
    # Cela évite les fausses suppressions si resources.additional est vide mais materiel/immateriel ont du contenu
    additional = payload.get("resources", {}).get("additional", [])
    has_actual_resources = any(
        r.get("selected") or r.get("details") or r.get("fields")
        for r in additional
    )
    if "resources" in payload and "additional" in payload.get("resources", {}) and has_actual_resources:
        payload.pop("materiel", None)
        payload.pop("immateriel", None)

    payload = normalize_workflow_before_save(payload)
    form_id = payload.setdefault("meta", {}).get("id") or str(int(datetime.now().timestamp() * 1000))
    payload["meta"]["id"] = form_id
    payload["meta"]["savedAt"] = utc_now()

    title = build_title(payload)
    status = payload.get("workflow", {}).get("status") or "draft"
    beneficiaire = payload.get("beneficiaire", {})
    validation = payload.get("validation", {})
    restitution = payload.get("restitution", {})
    dossier = payload.get("dossier", {})
    assigned_at = payload.get("meta", {}).get("assignedAt") or payload["meta"]["savedAt"]
    payload["meta"]["startAt"] = payload.get("meta", {}).get("startAt") or ""

    row = {
        "id": form_id,
        "dossier_id": payload.get("meta", {}).get("dossierId"),
        "dossier_type": normalize_dossier_type(dossier.get("type")),
        "title": title,
        "status": status,
        "beneficiary_type": beneficiaire.get("qualite"),
        "nom": beneficiaire.get("nom", ""),
        "prenom": beneficiaire.get("prenom", ""),
        "service": beneficiaire.get("service"),
        "fonction": beneficiaire.get("fonction"),
        "mandat": beneficiaire.get("mandat"),
        "rgpd_accepted": bool_to_int(validation.get("rgpdAccepted")),
        "signature_data": validation.get("signatureDataUrl"),
        "assigned_at": assigned_at,
        "returned_at": restitution.get("returnedAt"),
        "return_reason": restitution.get("reason"),
        "return_notes": restitution.get("notes"),
        "source_form_id": dossier.get("sourceFormId"),
        "person_id": "",  # resolu plus bas, une fois sync_person_and_dossier passe (peut reprendre l'identite d'une personne deja connue)
        "payload_json": "",
        "created_at": payload.get("meta", {}).get("createdAt") or payload["meta"]["savedAt"],
        "updated_at": payload["meta"]["savedAt"],
    }

    items = extract_items(payload)

    with get_db() as connection:
        exists = connection.execute(
            "SELECT id, dossier_id, created_at, signature_data, payload_json FROM dotation_forms WHERE id = ?",
            (form_id,),
        ).fetchone()
        existing_payload = None
        if exists:
            existing_payload = json.loads(exists["payload_json"])
            if existing_payload.get("meta", {}).get("lockedAt") and not allow_locked_update:
                raise AppError("form_locked", "Cette fiche est signée et verrouillée. Elle ne peut plus être modifiée.")
            row["created_at"] = exists["created_at"]
        duplicate_label = _find_duplicate_resource_label(connection, payload, items, form_id, existing_payload)
        if duplicate_label:
            raise AppError("resource_already_held", f"« {duplicate_label} » est déjà attribué à un autre dossier actif.", 409)
        person_id, dossier_id = sync_person_and_dossier(connection, payload, exists)
        row["dossier_id"] = dossier_id
        row["person_id"] = person_id
        row["assigned_at"] = payload.get("meta", {}).get("assignedAt") or row["assigned_at"]
        in_restitution = status in ("partial_return", "returned") or (status == "awaiting_signature" and _has_restitution_data(payload))
        if in_restitution:
            merge_closed_accesses(connection, form_id, payload, items)
        row["payload_json"] = json.dumps(payload, ensure_ascii=False)

        if exists:
            connection.execute(
                """
                UPDATE dotation_forms
                SET title = :title,
                    dossier_id = :dossier_id,
                    dossier_type = :dossier_type,
                    status = :status,
                    beneficiary_type = :beneficiary_type,
                    nom = :nom,
                    prenom = :prenom,
                    service = :service,
                    fonction = :fonction,
                    mandat = :mandat,
                    rgpd_accepted = :rgpd_accepted,
                    signature_data = :signature_data,
                    assigned_at = :assigned_at,
                    returned_at = :returned_at,
                    return_reason = :return_reason,
                    return_notes = :return_notes,
                    source_form_id = :source_form_id,
                    person_id = :person_id,
                    payload_json = :payload_json,
                    updated_at = :updated_at
                WHERE id = :id
                """,
                row,
            )
        else:
            connection.execute(
                """
                INSERT INTO dotation_forms (
                    id, dossier_id, dossier_type, title, status, beneficiary_type, nom, prenom, service, fonction, mandat,
                    rgpd_accepted, signature_data, assigned_at, returned_at, return_reason,
                    return_notes, source_form_id, person_id, payload_json, created_at, updated_at
                ) VALUES (
                    :id, :dossier_id, :dossier_type, :title, :status, :beneficiary_type, :nom, :prenom, :service, :fonction, :mandat,
                    :rgpd_accepted, :signature_data, :assigned_at, :returned_at, :return_reason,
                    :return_notes, :source_form_id, :person_id, :payload_json, :created_at, :updated_at
                )
                """,
                row,
            )

        connection.execute("DELETE FROM dotation_items WHERE form_id = ?", (form_id,))
        connection.executemany(
            """
            INSERT INTO dotation_items (
                form_id, item_key, category, label, assigned, returned,
                returned_at, return_condition, notes, details_json
            ) VALUES (
                :form_id, :item_key, :category, :label, :assigned, :returned,
                :returned_at, :return_condition, :notes, :details_json
            )
            """,
            [
                {
                    "form_id": form_id,
                    **item,
                    "assigned": bool_to_int(item["assigned"]),
                    "returned": bool_to_int(item["returned"]),
                }
                for item in items
            ],
        )
        forget_regiven(connection, form_id, payload)
        open_mobility_checks(connection, form_id, payload, items)
        if in_restitution:
            record_closed_accesses(connection, form_id, payload)
        # Parc : alimente unites et journal (ne doit jamais empecher l'enregistrement du dossier).
        try:
            from models.units import sync_units_for_form
            sync_units_for_form(connection, form_id)
        except Exception:  # noqa: BLE001
            import logging
            logging.getLogger(__name__).warning("Synchronisation du parc impossible pour le dossier %s", form_id, exc_info=True)
        try:
            from models.stock import sync_stock_for_form
            sync_stock_for_form(connection, form_id)
        except Exception:  # noqa: BLE001
            import logging
            logging.getLogger(__name__).warning("Synchronisation du stock impossible pour le dossier %s", form_id, exc_info=True)

        insert_audit_event(
            connection,
            dossier_id,
            "form_updated" if exists else "form_created",
            "Dossier d'attribution mis a jour" if exists else "Dossier d'attribution cree",
            {"form_id": form_id, "status": status},
        )
        insert_app_log(
            connection,
            "dossier",
            "form_updated" if exists else "form_created",
            "Dossier d'attribution mis a jour" if exists else "Dossier d'attribution cree",
            "form",
            form_id,
            {"dossier_id": dossier_id, "status": status, "title": title},
            target_label=title,
        )
        _upsert_field_suggestions(connection, payload)

        # Apply retraits if this is a mise_a_jour form with retraits
        # Check based on dossier type and presence of retraits, not computed status
        if dossier.get("type") == "mise_a_jour":
            source_form_id = dossier.get("sourceFormId")
            retraits_items = (payload.get("retraits") or {}).get("items") or {}
            if source_form_id and retraits_items:
                _apply_retraits_to_source(connection, form_id, source_form_id, retraits_items)

    try:
        from models.notifications import clear_cache
        clear_cache()  # les taches de service (a fournir / a fermer) dependent des elements de ce dossier
    except Exception:  # noqa: BLE001 - une notification ne doit jamais empecher l'enregistrement d'un dossier
        pass
    return get_form(form_id)


def resync_items_for_form(connection, form_id):
    """Recalcule la copie a plat (dotation_items) d'un dossier depuis son payload, qui fait foi : meme operation que
    l'enregistrement, sans rien modifier d'autre (ni dossier, ni parc)."""
    row = connection.execute("SELECT payload_json FROM dotation_forms WHERE id = ?", (form_id,)).fetchone()
    if not row:
        return 0
    items = extract_items(json.loads(row["payload_json"] or "{}"))
    connection.execute("DELETE FROM dotation_items WHERE form_id = ?", (form_id,))
    connection.executemany(
        """
        INSERT INTO dotation_items (form_id, item_key, category, label, assigned, returned, returned_at, return_condition, notes, details_json)
        VALUES (:form_id, :item_key, :category, :label, :assigned, :returned, :returned_at, :return_condition, :notes, :details_json)
        """,
        [{"form_id": form_id, **item, "assigned": bool_to_int(item["assigned"]), "returned": bool_to_int(item["returned"])} for item in items],
    )
    return len(items)


def align_payload_field_names(connection, payload):
    """Anciens dossiers : les valeurs des ressources sont stockees sous d'anciens noms de champs (nomPoste, numeroSerie, adresse)
    alors que le catalogue actuel attend nom_du_poste, numero_de_serie, adresse_email. Sans correspondance, le formulaire les
    affiche VIDES (et un enregistrement pourrait les perdre). On ajoute les valeurs sous les noms du catalogue, sans jamais rien
    retirer ni ecraser une valeur deja saisie."""
    additional = ((payload.get("resources") or {}).get("additional")) or []
    if not additional:
        return payload
    schemas = {}
    for row in connection.execute("SELECT code, field_schema_json FROM resource_catalog").fetchall():
        try:
            schema = json.loads(row["field_schema_json"] or "[]")
            schemas[row["code"]] = (schema_key_set(schema), schema)
        except (TypeError, ValueError):
            continue
    for entry in additional:
        fields = entry.get("fields") if isinstance(entry, dict) else None
        keys, schema = schemas.get(entry.get("code")) or (None, None) if isinstance(entry, dict) else (None, None)
        if not isinstance(fields, dict) or not keys:
            continue
        merged = dict(fields)
        # 1) exact : description des champs embarquee dans le dossier ; 2) sinon correspondance de noms (a defaut)
        aligned = align_fields(fields, keys, loose=True)
        aligned.update(align_with_embedded_schema(fields, entry.get("fieldSchema"), schema))
        for key, value in aligned.items():
            if not str(merged.get(key) or "").strip():
                merged[key] = value
        entry["fields"] = merged
    return payload


def _has_restitution_data(payload):
    """Mime hasRestitutionData (frontend/js/storage.js) : un retrait fait par un ajustement (adjustmentId) n'engage
    pas la restitution du dossier a lui seul."""
    restitution = payload.get("restitution") or {}
    if restitution.get("returnedAt") or restitution.get("notes") or restitution.get("reason") \
            or restitution.get("signatureDataUrl") or restitution.get("signatureReason"):
        return True
    items = restitution.get("items") or {}
    return any(not (item or {}).get("adjustmentId") for item in items.values())


def row_to_summary(row, warning_days=None):
    payload = {}
    try:
        payload = json.loads(row["payload_json"] or "{}")
    except (TypeError, json.JSONDecodeError):
        payload = {}
    effective_status = compute_effective_workflow_status(payload)
    # Une fois entre en phase de restitution, "Progression"/"Pilotage" doivent refleter l'avancement REEL de la
    # restitution (objets rendus), pas la completude de la saisie a l'attribution (sans rapport, voir le constat
    # du 22/11 sur un dossier de regularisation a 0/4 alors que 3 objets sur 4 etaient bien rendus).
    in_restitution_phase = effective_status in ("returned", "partial_return") or (
        effective_status == "awaiting_signature" and _has_restitution_data(payload)
    )
    progress = (
        summarize_restitution_progress(payload, warning_days) if in_restitution_phase
        else summarize_assignment_progress(payload, warning_days)
    )
    summary = {
        "id": row["id"],
        "dossierId": row["dossier_id"],
        "personId": row["person_id"] if "person_id" in row.keys() else "",
        "dossierType": row["dossier_type"],
        "title": row["title"],
        "status": effective_status,
        "isLocked": effective_status == "active",
        "beneficiaryType": row["beneficiary_type"],
        "nom": row["nom"],
        "prenom": row["prenom"],
        "service": row["service"],
        "fonction": row["fonction"],
        "mandat": row["mandat"],
        "assignedAt": row["assigned_at"],
        "startAt": progress["startAt"],
        "returnedAt": row["returned_at"],
        "updatedAt": row["updated_at"],
        "uncAccesCount": len(payload.get("unc_acces") or []),
        "pendingFinalization": bool(payload.get("restitution", {}).get("pendingFinalization")),
        "completedResources": progress["completed"],
        "totalResources": progress["total"],
        "resourceProgressRatio": progress["ratio"],
        "timingStatus": progress["timingStatus"],
        "timingLabel": progress["timingLabel"],
        "data": payload,
    }
    user = current_user()
    if user and user.get("data_scope") == "masked":
        summary["data"] = mask_payload(payload)  # le dossier complet part aussi au navigateur : il doit etre masque
        summary["nom"] = mask_text(summary["nom"])
        summary["prenom"] = mask_text(summary["prenom"])
        type_label = DOSSIER_TYPE_LABELS.get(summary["dossierType"], "Dossier")
        from models.vocab import has_mandate
        if has_mandate(summary["beneficiaryType"]):
            prefix = summary["mandat"] or type_label
        else:
            prefix = summary["service"] or type_label
        summary["title"] = f"{str(prefix).upper()} - {summary['nom']} {summary['prenom']}".strip()
    return summary


def get_form(form_id, raw=False):
    """Dossier complet, masque selon la portee de l'utilisateur. `raw=True` : valeurs reelles, pour relire un dossier
    AVANT de le reenregistrer (sinon les valeurs masquees remplaceraient les vraies) ; jamais pour repondre au client."""
    with get_db() as connection:
        form_row = connection.execute(
            "SELECT * FROM dotation_forms WHERE id = ?",
            (form_id,),
        ).fetchone()
        if not form_row:
            return None

        items = connection.execute(
            "SELECT * FROM dotation_items WHERE form_id = ? ORDER BY id ASC",
            (form_id,),
        ).fetchall()

        # Récupérer les sélections multiples
        selections = connection.execute(
            "SELECT item_id FROM dotation_item_selections WHERE form_id = ? AND returned_at IS NULL",
            (form_id,)
        ).fetchall()
        selected_item_ids = {r["item_id"] for r in selections}
        warning_days = int(get_app_settings(connection).get("timing_warning_days") or DEFAULT_APP_SETTINGS["timing_warning_days"])

    payload = json.loads(form_row["payload_json"])

    # Maintenir les ressources depuis le payload
    resources_obj = payload.get("resources", {})
    additional = resources_obj.get("additional", []) if isinstance(resources_obj, dict) else []

    # Mettre à jour le payload avec les ressources
    if additional or payload.get("resources"):
        payload.setdefault("resources", {})["additional"] = additional

    payload.setdefault("meta", {})
    payload.setdefault("dossier", {})
    payload["meta"]["id"] = form_row["id"]
    payload["meta"]["dossierId"] = form_row["dossier_id"]
    payload["meta"]["createdAt"] = form_row["created_at"]
    payload["meta"]["savedAt"] = form_row["updated_at"]
    payload["meta"]["assignedAt"] = form_row["assigned_at"]
    payload["dossier"]["type"] = normalize_dossier_type(payload.get("dossier", {}).get("type") or form_row["dossier_type"] or "arrivee")
    payload.setdefault("workflow", {})["status"] = compute_effective_workflow_status(payload)

    # Ne pas vider lockedAt si le dossier a déjà été verrouillé (même si le statut recalculé change)
    # lockedAt est la source de vérité pour savoir si un dossier est verrouillé/finalisé
    # Le statut peut être recalculé dynamiquement, mais une fois verrouillé, reste verrouillé
    if not payload.get("meta", {}).get("lockedAt"):
        # Seulement mettre lockedAt vide si c'était déjà vide (dossier non finalisé)
        if payload["workflow"]["status"] != "active":
            payload["meta"]["lockedAt"] = ""
    align_payload_field_names(connection, payload)
    user = current_user()
    if not raw and user and user.get("data_scope") == "masked":
        payload = mask_payload(payload)

    return {
        "summary": row_to_summary(form_row, warning_days),
        "data": payload,
        "items": [
            {
                "id": item["id"],
                "itemKey": item["item_key"],
                "category": item["category"],
                "label": item["label"],
                "assigned": bool(item["assigned"]),
                "returned": bool(item["returned"]),
                "returnedAt": item["returned_at"],
                "returnCondition": item["return_condition"],
                "notes": item["notes"],
                "details": json.loads(item["details_json"]) if item["details_json"] else {},
                "isSelected": item["id"] in selected_item_ids,  # Multi-sélection support
            }
            for item in items
        ],
    }


def build_signature_public_payload(form_data, link_row):
    payload = form_data["data"]
    settings = get_app_settings()
    org_name = settings.get("org_name") or DEFAULT_APP_SETTINGS["org_name"]
    dpo_email = get_dpo_email(settings)
    beneficiaire = payload.get("beneficiaire", {})
    grouped_resources = {"materiel": [], "immateriel": []}
    for entry in collect_resource_entries(payload):
        grouped_resources.setdefault(entry["category"], []).append({
            "label": entry["label"],
            "details": entry["details"],
            "service": entry["service"],
            "assignmentConditionLabel": entry.get("assignmentConditionLabel") or "",
            "assignmentConditionNotes": entry.get("assignmentConditionNotes") or "",
            "assignmentSummary": entry.get("assignmentSummary") or "",
        })

    return {
        "link": {
            "status": link_row["status"],
            "expiresAt": link_row["expires_at"],
            "type": link_row["link_type"],
        },
        "form": {
            "id": form_data["summary"]["id"],
            "title": form_data["summary"]["title"],
            "dossierType": form_data["summary"]["dossierType"],
            "beneficiaire": {
                "nom": beneficiaire.get("nom") or "",
                "prenom": beneficiaire.get("prenom") or "",
                "qualite": beneficiaire.get("qualite") or "",
                "service": beneficiaire.get("service") or "",
                "fonction": beneficiaire.get("fonction") or "",
                "mandat": beneficiaire.get("mandat") or "",
            },
            "resources": grouped_resources,
            "rgpdText": [
                f"Les donnees a caractere personnel renseignees dans ce dossier font l'objet d'un traitement par {org_name} afin d'assurer la gestion des attributions de ressources professionnelles, le suivi des remises et, le cas echeant, des restitutions.",
                "Conformement au reglement general sur la protection des donnees et a la loi Informatique et Libertes, la personne concernee dispose notamment de droits d'acces, de rectification, d'effacement, de limitation et d'opposition, dans les conditions prevues par la reglementation applicable.",
                f"Pour toute question relative au traitement de ses donnees personnelles ou pour exercer ses droits, la personne concernee peut contacter le delegue a la protection des donnees a l'adresse suivante : {dpo_email}.",
            ],
        },
    }


def build_restitution_signature_public_payload(form_data, link_row):
    payload = form_data["data"]
    beneficiaire = payload.get("beneficiaire", {})
    restitution = payload.get("restitution", {})
    material_index = {
        item["itemKey"]: item
        for item in (form_data.get("items") or [])
        if item.get("category") == "materiel" and is_restitution_eligible_material_details(item.get("details") or {})
    }
    restitution_items = []
    for item_key, state in (restitution.get("items") or {}).items():
        item = material_index.get(item_key, {})
        details = item.get("details") or {}
        detail_text = summarize_resource_item_details(details)
        restitution_items.append(
            {
                "label": item.get("label") or item_key,
                "details": detail_text or "Sans detail complementaire",
                "state": state.get("state") or state.get("condition") or "conforme",
                "stateLabel": format_restitution_state_label(state.get("state") or state.get("condition") or "conforme"),
                "notes": state.get("notes") or "",
                "assignmentSummary": " - ".join(describe_assignment_condition(details)),
            }
        )
    if not restitution_items and accesses_only_restitution(payload):
        restitution_items = restitution_access_rows(payload)

    return {
        "link": {
            "status": link_row["status"],
            "expiresAt": link_row["expires_at"],
            "type": link_row["link_type"],
        },
        "form": {
            "id": form_data["summary"]["id"],
            "title": form_data["summary"]["title"],
            "beneficiaire": {
                "nom": beneficiaire.get("nom") or "",
                "prenom": beneficiaire.get("prenom") or "",
                "qualite": beneficiaire.get("qualite") or "",
                "service": beneficiaire.get("service") or "",
                "fonction": beneficiaire.get("fonction") or "",
                "mandat": beneficiaire.get("mandat") or "",
            },
            "restitution": {
                "returnedAt": restitution.get("returnedAt") or "",
                "reason": restitution.get("reason") or "",
                "notes": restitution.get("notes") or "",
                "items": restitution_items,
                "signataireDecision": restitution.get("signataireDecision") or "confirmed",
                "signataireComment": restitution.get("signataireComment") or "",
            },
        },
    }


def build_adjustment_signature_public_payload(form_data, link_row):
    payload = form_data["data"]
    beneficiaire = payload.get("beneficiaire", {})
    event = next((e for e in payload.get("ajustements") or [] if e.get("status") == "pending_signature"), None)
    if not event:
        raise AppError("no_pending_adjustment", "Aucun ajustement en attente de signature sur ce dossier.", 404)

    retraits = [
        {
            "label": item.get("label") or item.get("key"),
            "state": item.get("state") or "conforme",
            "stateLabel": format_restitution_state_label(item.get("state") or "conforme"),
            "notes": item.get("notes") or "",
        }
        for item in (event.get("retraits") or [])
    ]
    ajouts = [{"label": item.get("label") or item.get("key")} for item in (event.get("ajouts") or [])]

    return {
        "link": {
            "status": link_row["status"],
            "expiresAt": link_row["expires_at"],
            "type": link_row["link_type"],
        },
        "form": {
            "id": form_data["summary"]["id"],
            "title": form_data["summary"]["title"],
            "beneficiaire": {
                "nom": beneficiaire.get("nom") or "",
                "prenom": beneficiaire.get("prenom") or "",
                "qualite": beneficiaire.get("qualite") or "",
                "service": beneficiaire.get("service") or "",
                "fonction": beneficiaire.get("fonction") or "",
                "mandat": beneficiaire.get("mandat") or "",
            },
            "adjustment": {
                "ajouts": ajouts,
                "retraits": retraits,
                "service": event.get("service"),
            },
        },
    }
