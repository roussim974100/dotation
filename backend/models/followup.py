"""Suivi d'une personne qui change de service ou qui part : savoir ce qui a été vérifié, par qui et quand.

MOBILITÉ — un changement de service fait par un ajustement ouvre un contrôle : une ligne par ressource conservée (matériel, accès,
compte). Chaque ligne attend une réponse, « inchangé » compris (c'est la trace que la vérification a eu lieu) :
- unchanged : réglé ;                       - modify  : réglé quand on clique « Fait » ;
- remove    : réglé quand la ressource est réellement retirée du dossier (jamais sur simple déclaration) ;
- replace   : réglé par « Fait », une fois l'ancienne ressource retirée.
Le contrôle ne bloque rien. Répondre demande le droit `forms.followup`. Un nouveau changement de service, ou un départ, remplace le
contrôle précédent (il reste lisible). Seuls les changements faits depuis cette version en ouvrent un (marque `controle` de l'événement).

DÉPART — rien n'est stocké : l'avancement est calculé depuis la restitution. Le traitement d'un accès était suivi à deux endroits
(champ « action réalisée » de la restitution, et « Fait » de la tâche « à fermer ») : ils sont tenus d'accord ici."""
import json

from flask import has_request_context, session

from models.audit import insert_app_log
from models.workflow import RESOLVED_RESTITUTION_STATES, extract_items
from utils import utc_now

PERMISSION = "forms.followup"
KIND_MOBILITY = "mobility_check"
DECISIONS = ("unchanged", "modify", "remove", "replace")
MAX_NOTE = 500
MAX_TASKS = 200
FROM_RESTITUTION = "restitution"  # service_task_done.note : « Fait » déduit du champ de la restitution


def _has(user, permission):
    permissions = (user or {}).get("permissions") or []
    return "*" in permissions or permission in permissions


def _held_keys(connection, form_id):
    return {row[0] for row in connection.execute(
        "SELECT item_key FROM dotation_items WHERE form_id = ? AND assigned = 1 AND returned = 0", (str(form_id),))}


# ---- Mobilité ------------------------------------------------------------------------------------------------------------

def open_mobility_checks(connection, form_id, payload, items):
    """Appelé par persist_form, dans sa transaction : crée le contrôle de chaque changement de service qui n'en a pas encore."""
    for event in payload.get("ajustements") or []:
        if not isinstance(event, dict) or not event.get("controle") or not event.get("service"):
            continue
        if connection.execute("SELECT 1 FROM mobility_checks WHERE id = ?", (event["id"],)).fetchone():
            continue
        connection.execute(
            "INSERT INTO mobility_checks (id, form_id, from_service, to_service, created_at, created_by) VALUES (?,?,?,?,?,?)",
            (event["id"], str(form_id), event["service"].get("from") or "", event["service"].get("to") or "", event.get("at") or utc_now(), event.get("by")))
        added = {entry.get("key") for entry in event.get("ajouts") or []}  # choisies pour le nouveau service : rien à vérifier
        connection.executemany(
            "INSERT OR IGNORE INTO mobility_check_items (check_id, item_key, label) VALUES (?,?,?)",
            [(event["id"], item["item_key"], item["label"]) for item in items
             if item["assigned"] and not item["returned"] and item["item_key"] not in added])


def _withdrawn_since(payload, check_id):
    """Ressources retirées par un ajustement postérieur au contrôle. « Plus détenue » ne suffit pas : un PC remplacé par un autre PC
    garde la même clé, donc reste « détenu »."""
    events = [event for event in payload.get("ajustements") or [] if isinstance(event, dict)]
    position = next((index for index, event in enumerate(events) if event.get("id") == check_id), len(events))
    return {entry.get("key") for event in events[position + 1:] for entry in event.get("retraits") or []}


def _line_state(line):
    """État d'une ligne : to_check | to_do | settled."""
    decision = line["decision"]
    if decision == "replace":
        return "settled" if line["done_at"] else "to_do"
    if decision == "unchanged" or line["done_at"] or not line["held"]:
        return "settled"  # vérifiée, faite, ou rendue depuis
    return "to_do" if decision in ("modify", "remove") else "to_check"


def _checks(connection, where="", params=()):
    """Contrôles, du plus récent au plus ancien ; seul le dernier d'un dossier encore actif est `active`."""
    latest, held_by_form, result = set(), {}, []
    for check in connection.execute(
            f"""SELECT c.*, f.status, f.nom, f.prenom, f.service, f.created_at AS form_created_at, f.payload_json
                FROM mobility_checks c JOIN dotation_forms f ON f.id = c.form_id {where}
                ORDER BY c.created_at DESC, c.rowid DESC""", params).fetchall():
        form_id = check["form_id"]
        active = form_id not in latest and check["status"] == "active"
        latest.add(form_id)
        held = held_by_form.setdefault(form_id, _held_keys(connection, form_id))
        withdrawn = _withdrawn_since(json.loads(check["payload_json"] or "{}"), check["id"])
        lines = []
        for row in connection.execute("SELECT * FROM mobility_check_items WHERE check_id = ? ORDER BY label COLLATE NOCASE", (check["id"],)):
            line = dict(row)
            line["held"] = line["item_key"] in held and line["item_key"] not in withdrawn  # l'exemplaire contrôlé est toujours là
            line["state"] = _line_state(line)
            lines.append(line)
        result.append({"check": check, "active": active, "lines": lines})
    return result


def form_mobility(connection, form_id):
    return [{
        "id": entry["check"]["id"], "from": entry["check"]["from_service"], "to": entry["check"]["to_service"],
        "at": entry["check"]["created_at"], "by": entry["check"]["created_by"], "active": entry["active"],
        "total": len(entry["lines"]), "settled": sum(line["state"] == "settled" for line in entry["lines"]),
        "items": [{key: line[key] for key in ("item_key", "label", "state", "held", "decision", "note", "decided_by", "decided_at", "done_by", "done_at")}
                  for line in entry["lines"]],
    } for entry in _checks(connection, "WHERE c.form_id = ?", (str(form_id),))]


def answer_mobility(connection, user, form_id, check_id, item_keys, decision=None, note="", done=False):
    """Enregistre la réponse d'une ou plusieurs lignes, ou « Fait ». Tout ou rien. Retourne None ou (code d'erreur, statut HTTP)."""
    entry = next((e for e in _checks(connection, "WHERE c.form_id = ?", (str(form_id),)) if e["check"]["id"] == check_id), None)
    if not entry:
        return "not_found", 404
    if not entry["active"]:
        return "check_closed", 409
    lines = {line["item_key"]: line for line in entry["lines"]}
    if not isinstance(item_keys, list) or not item_keys or any(key not in lines for key in item_keys):
        return "item_unknown", 400
    if not done and decision not in DECISIONS:
        return "decision_unknown", 400
    now, actor = utc_now(), (user or {}).get("username")
    for key in item_keys:
        if done:
            if lines[key]["decision"] not in ("modify", "replace"):
                return "nothing_to_do", 409
            if lines[key]["decision"] == "replace" and lines[key]["held"]:
                return "still_held", 409
    for key in item_keys:
        if done:
            connection.execute("UPDATE mobility_check_items SET done_at = ?, done_by = ? WHERE check_id = ? AND item_key = ?", (now, actor, check_id, key))
        else:
            connection.execute(
                "UPDATE mobility_check_items SET decision = ?, note = ?, decided_at = ?, decided_by = ?, done_at = NULL, done_by = NULL "
                "WHERE check_id = ? AND item_key = ?", (decision, str(note or "").strip()[:MAX_NOTE], now, actor, check_id, key))
    insert_app_log(connection, "dossier", "mobility_check_answered", "Contrôle après changement de service : réponse enregistrée", "form", str(form_id),
                   {"controle": check_id, "ressources": item_keys, "reponse": "fait" if done else decision}, actor=actor)
    return None


def mobility_task(connection, user, now=None):
    """Tâche « contrôles à faire » : détenteurs du droit, et administrateurs quand un contrôle traîne (mêmes seuils que les services)."""
    from models.notifications import can_manage
    from models.service_tasks import ESCALATE_DAYS, LATE_DAYS, _can_open, _display, age_days
    holder, admin = _has(user, PERMISSION), can_manage(user)
    if not holder and not admin:
        return None
    scope = "" if _has(user, "forms.view_all") else (user.get("service") or "")  # même cloisonnement que la liste des dossiers
    items = []
    for entry in _checks(connection):
        check, left = entry["check"], [line for line in entry["lines"] if line["state"] != "settled"]
        age = age_days(check["created_at"], now)
        if not entry["active"] or not left or (scope and (check["service"] or "") != scope) or not (holder or age >= ESCALATE_DAYS):
            continue
        items.append({"form_id": check["form_id"], "who": _display(check["form_id"], check["nom"], check["prenom"], check["form_created_at"], user),
                      "from": check["from_service"], "to": check["to_service"], "settled": len(entry["lines"]) - len(left), "total": len(entry["lines"]),
                      "can_open": _can_open(user), "age_days": age, "late": age >= LATE_DAYS, "escalated": age >= ESCALATE_DAYS})
    if not items:
        return None
    late = sum(item["late"] for item in items)
    return {"kind": KIND_MOBILITY, "count": len(items), "late_count": late, "severity": "late" if late else "normal",
            "items": sorted(items, key=lambda item: -item["age_days"])[:MAX_TASKS], "link": "/tasks.html"}


def purge_orphans(connection):
    """Contrôles d'un dossier supprimé (un dossier restauré retrouve un contrôle vierge à son enregistrement)."""
    connection.execute("DELETE FROM mobility_checks WHERE form_id NOT IN (SELECT id FROM dotation_forms)")
    connection.execute("DELETE FROM mobility_check_items WHERE check_id NOT IN (SELECT id FROM mobility_checks)")


# ---- Départ --------------------------------------------------------------------------------------------------------------

def _access_actions(payload):
    restitution = payload.get("restitution")
    actions = restitution.get("immaterielActions") if isinstance(restitution, dict) else None
    return actions if isinstance(actions, dict) else {}


def _action_done(payload, key):
    action = _access_actions(payload).get(key)
    return bool(isinstance(action, dict) and action.get("actionDone"))


def _set_action_done(payload, key, value):
    restitution = payload.setdefault("restitution", {})
    if not isinstance(restitution.get("immaterielActions"), dict):
        restitution["immaterielActions"] = {}
    action = restitution["immaterielActions"].get(key)
    restitution["immaterielActions"][key] = {**(action if isinstance(action, dict) else {}), "actionDone": value}


def _access_rows(connection, form_id):
    return connection.execute("SELECT item_key, note FROM service_task_done WHERE kind = 'deprovision' AND form_id = ? AND done_by IS NOT NULL",
                              (str(form_id),)).fetchall()


def merge_closed_accesses(connection, form_id, payload, items):
    """Avant l'écriture du dossier : un « Fait » de service remplit le champ de la restitution ; un champ vidé dans la restitution
    retire le « Fait » qu'il avait lui-même créé (un « Fait » d'un service se rouvre depuis « Mes tâches »)."""
    accesses = {item["item_key"] for item in items if item["category"] == "immateriel" and item["assigned"]}
    for key, note in _access_rows(connection, form_id):
        if key not in accesses or _action_done(payload, key):
            continue
        if note == FROM_RESTITUTION:
            connection.execute("DELETE FROM service_task_done WHERE kind = 'deprovision' AND form_id = ? AND item_key = ?", (str(form_id), key))
        else:
            _set_action_done(payload, key, "desactive")


def record_closed_accesses(connection, form_id, payload):
    """Après l'écriture : un accès traité dans la restitution termine la tâche « à fermer » du service."""
    keys = [key for key in _access_actions(payload) if _action_done(payload, key)]
    actor = (session.get("user") if has_request_context() else None) or "système"
    for key in keys:
        connection.execute(
            "INSERT OR IGNORE INTO service_task_done (kind, form_id, item_key, done_at, done_by, note) "
            "SELECT 'deprovision', ?, ?, ?, ?, ? WHERE EXISTS (SELECT 1 FROM resource_catalog WHERE code = ? AND requires_return = 0)",
            (str(form_id), key, utc_now(), actor, FROM_RESTITUTION, key))


def mirror_service_done(connection, form_id, item_key, done):
    """« Fait » (ou « Rouvrir ») d'une tâche « à fermer » : reporté dans la restitution en cours. Seul ce champ est touché,
    et la date du dossier ne change pas : une restitution ouverte à l'écran peut toujours s'enregistrer."""
    row = connection.execute("SELECT status, payload_json FROM dotation_forms WHERE id = ?", (str(form_id),)).fetchone()
    payload = json.loads(row["payload_json"] or "{}") if row else {}
    # En attente de signature : seulement si c'est celle de la restitution (un dossier d'arrivée l'attend aussi).
    from models.forms import _has_restitution_data
    started = row and (row["status"] in ("partial_return", "returned")
                       or (row["status"] == "awaiting_signature" and _has_restitution_data(payload)))
    if not started:
        return
    is_access = any(item["item_key"] == str(item_key) and item["category"] == "immateriel" for item in extract_items(payload))
    if not is_access or _action_done(payload, item_key) == done:
        return
    _set_action_done(payload, item_key, "desactive" if done else "")
    connection.execute("UPDATE dotation_forms SET payload_json = ? WHERE id = ?",
                       (json.dumps(payload, ensure_ascii=False), str(form_id)))


def departure_progress(connection, form_id, payload, in_restitution):
    """Avancement d'un départ : matériel, accès et signature. None hors restitution."""
    if not in_restitution:
        return None
    restitution = payload.get("restitution") or {}
    states = restitution.get("items") if isinstance(restitution.get("items"), dict) else {}
    done = {row["item_key"]: row for row in connection.execute(
        "SELECT item_key, done_at, done_by FROM service_task_done WHERE kind = 'deprovision' AND form_id = ? AND done_by IS NOT NULL", (str(form_id),))}
    without_return = {row[0] for row in connection.execute("SELECT code FROM resource_catalog WHERE requires_return = 0")}
    lines = []
    for item in extract_items(payload):
        key = item["item_key"]
        state = states.get(key) if isinstance(states.get(key), dict) else {}
        if not item["assigned"] or state.get("adjustmentId"):
            continue  # déjà retirée par un ajustement, avant le départ
        if item["category"] == "immateriel" or key in without_return:
            mark = done.get(key)
            lines.append({"type": "access", "label": item["label"], "settled": bool(mark) or _action_done(payload, key),
                          "by": mark["done_by"] if mark else None, "at": mark["done_at"] if mark else None})
        else:
            settled = state.get("state") in RESOLVED_RESTITUTION_STATES
            lines.append({"type": "material", "label": item["label"], "settled": settled, "by": None,
                          "at": (state.get("returnedAt") or restitution.get("returnedAt")) if settled else None})
    signed = bool(restitution.get("signatureDataUrl")) or restitution.get("signatureStatus") == "impossible"
    lines.append({"type": "signature", "label": "Signature de la restitution", "settled": signed, "by": None, "at": restitution.get("signedAt") if signed else None})
    return {"total": len(lines), "settled": sum(line["settled"] for line in lines), "items": lines}
