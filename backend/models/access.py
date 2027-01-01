"""Qui peut ouvrir un dossier : meme cloisonnement par service que la liste (GET /api/forms).

Un compte rattache a un service, sans `forms.view_all`, n'accede qu'aux dossiers de ce service. Deux exceptions, sans
lesquelles des usages normaux casseraient : le createur du dossier (il doit pouvoir terminer ce qu'il vient de saisir
pour un autre service) et le titulaire d'un service dont une ressource figure dans le dossier (il l'ouvre depuis
« Mes taches »). Un refus se presente comme un dossier inexistant : il ne revele rien."""
from auth import current_user, has_permission
from database import get_db


def service_scope():
    """Service auquel l'utilisateur est limite, ou "" s'il voit tous les dossiers."""
    service = (current_user() or {}).get("service") or ""
    return "" if has_permission("forms.view_all") else service


def _is_creator(connection, username, form_id):
    return bool(connection.execute(
        "SELECT 1 FROM app_logs WHERE action_type = 'form_created' AND target_id = ? AND actor = ? LIMIT 1",
        (form_id, username)).fetchone())


def _is_referent(connection, username, codes):
    from models.notifications import all_referents, find_service_by_label, active_services
    marks = ",".join("?" * len(codes))
    issuers = [row[0] for row in connection.execute(
        f"SELECT DISTINCT COALESCE(issuer_service, '') FROM resource_catalog WHERE code IN ({marks})", codes)]
    services, referents = active_services(connection), all_referents(connection)
    found = (find_service_by_label(services, issuer) for issuer in issuers)
    return any(service and username in referents.get(service["id"], []) for service in found)


def can_access_form(connection, form_id):
    """Vrai si l'utilisateur courant peut acceder a ce dossier. Un dossier absent est « accessible » : la route repond 404."""
    scope = service_scope()
    if not scope:
        return True
    form_id = str(form_id)
    row = connection.execute("SELECT service FROM dotation_forms WHERE id = ?", (form_id,)).fetchone()
    if not row or (row["service"] or "") == scope:
        return True
    codes = [item[0] for item in connection.execute("SELECT DISTINCT item_key FROM dotation_items WHERE form_id = ?", (form_id,))]
    username = (current_user() or {}).get("username") or ""
    return _is_creator(connection, username, form_id) or _is_referent(connection, username, codes)


def can_access_deleted_form(connection, form_id, payload):
    """Meme regle pour un dossier supprime, d'apres son contenu garde dans la corbeille. `can_access_form` ne convient pas :
    le dossier n'existant plus, il serait toujours « accessible »."""
    from models.workflow import extract_items
    scope = service_scope()
    if not scope or ((payload.get("beneficiaire") or {}).get("service") or "") == scope:
        return True
    username = (current_user() or {}).get("username") or ""
    return _is_creator(connection, username, str(form_id)) or _is_referent(
        connection, username, sorted({str(item["item_key"]) for item in extract_items(payload)}))


def accessible_form_ids(form_ids):
    with get_db() as connection:
        return [form_id for form_id in form_ids if can_access_form(connection, form_id)]
