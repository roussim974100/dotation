import hashlib
import io
import json
import uuid
import zipfile
from datetime import datetime, timezone
from xml.sax.saxutils import escape as xml_escape

from flask import Blueprint, jsonify, make_response, request, session

from utils import (
    utc_now, format_export_datetime, format_status_label,
    format_beneficiary_label, format_restitution_state_label,
    dossier_type_label, slugify_filename, AppError,
)
from database import get_db, normalize_reference_row
from auth import login_required, permission_required, has_permission, get_request_client_ip, rate_limit, current_user
from environment import raw_version
from models.access import accessible_form_ids, can_access_form, service_scope
from models.followup import answer_mobility, departure_progress, form_mobility
from models.notifications import clear_cache
from models.adjustment import apply_adjustment, complete_adjustment_signature, public_event
def _masked_viewer():
    """Profil a donnees masquees : il ne peut pas reenregistrer un dossier, il y ecrirait les valeurs masquees (« ***… »)."""
    return (current_user() or {}).get("data_scope") == "masked"


def can_export_unmasked():
    """Export/PDF : droit forms.export ET portee de donnees complete. Les exports ne sont pas masques,
    donc un groupe a portee "masked" (RGPD) ne doit pas pouvoir les generer."""
    user = current_user() or {}
    return has_permission("forms.export") and user.get("data_scope") != "masked"


from models.audit import insert_audit_event, insert_app_log, insert_deleted_item
from models.workflow import (
    summarize_resource_item_details, collect_resource_entries,
    derive_restitution_workflow_status, collect_resource_validation_errors,
)
from models.forms import _has_restitution_data, persist_form, row_to_summary, get_form
from models.settings import get_app_settings, DEFAULT_APP_SETTINGS
from pdf.attribution import build_pdf_bytes
from pdf.restitution import build_restitution_pdf_bytes
import urllib.parse


def csv_cell(value):
    """Cellule CSV (separateur « ; ») : formule neutralisee, et guillemets si elle contient ; " ou un retour a la ligne."""
    from utils import csv_safe
    text = csv_safe(value)
    if any(ch in text for ch in (";", '"', chr(10), chr(13))):
        return '"' + text.replace('"', '""') + '"'
    return text

bp = Blueprint("forms", __name__)

# Identifiant unique de CE processus serveur (genere une fois, au chargement du module) : entre dans l'ETag de
# GET /api/forms pour que tout redemarrage invalide le cache de liste, meme sans bump de version. S'appuyer sur
# la seule version (raw_version()) ne suffit pas en iteration rapide : plusieurs correctifs du code de calcul
# peuvent se succeder sous le MEME numero de version avant qu'on pense a l'incrementer, et un navigateur garde
# alors servie une reponse perimee en 304 (constat du 22/11, apres les correctifs Progression/Pilotage 3.74.3).
_PROCESS_BOOT_ID = uuid.uuid4().hex


def download_response(file_bytes, filename, content_type):
    response = make_response(file_bytes)
    response.headers["Content-Type"] = content_type
    encoded_filename = urllib.parse.quote(filename, safe="")
    response.headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{encoded_filename}"
    return response


def spreadsheet_cell(value, style_id="cell"):
    text = "" if value is None else str(value)
    return (
        f'<Cell ss:StyleID="{style_id}">'
        f'<Data ss:Type="String">{xml_escape(text)}</Data>'
        f"</Cell>"
    )


def build_excel_workbook(rows, item_rows):
    headers = [
        "ID dossier", "Titre", "Etat", "Type de dossier", "Qualite",
        "Nom", "Prenom", "Service", "Fonction", "Mandat",
        "Service de destination", "Date de prise de fonction",
        "Date de remise", "Date de restitution", "RGPD", "Signature",
        "Ressources attribuees", "Motif restitution", "Observations",
        "Cree le", "Mis a jour le",
    ]

    workbook_rows = [
        "<Row>" + "".join(spreadsheet_cell(value, "header") for value in headers) + "</Row>"
    ]

    for row in rows:
        payload = json.loads(row["payload_json"] or "{}")
        beneficiaire = payload.get("beneficiaire", {})
        dossier = payload.get("dossier", {})
        validation = payload.get("validation", {})
        resources = collect_resource_entries(payload)
        workbook_rows.append(
            "<Row>" + "".join(
                [
                    spreadsheet_cell(row["id"]),
                    spreadsheet_cell(row["title"]),
                    spreadsheet_cell(format_status_label(row["status"])),
                    spreadsheet_cell(dossier_type_label(row["dossier_type"])),
                    spreadsheet_cell(format_beneficiary_label(row["beneficiary_type"])),
                    spreadsheet_cell(beneficiaire.get("nom") or row["nom"]),
                    spreadsheet_cell(beneficiaire.get("prenom") or row["prenom"]),
                    spreadsheet_cell(beneficiaire.get("service") or row["service"]),
                    spreadsheet_cell(beneficiaire.get("fonction") or row["fonction"]),
                    spreadsheet_cell(beneficiaire.get("mandat") or row["mandat"]),
                    spreadsheet_cell(dossier.get("serviceDestination") or "-"),
                    spreadsheet_cell(format_export_datetime(payload.get("meta", {}).get("startAt"))),
                    spreadsheet_cell(format_export_datetime(row["assigned_at"])),
                    spreadsheet_cell(format_export_datetime(row["returned_at"])),
                    spreadsheet_cell("Oui" if row["rgpd_accepted"] else "Non"),
                    spreadsheet_cell("Oui" if validation.get("signatureDataUrl") else "Non"),
                    spreadsheet_cell("\n".join(f"{item['service']} - {item['label']} : {item['details']}" for item in resources) or "-"),
                    spreadsheet_cell(row["return_reason"] or "-"),
                    spreadsheet_cell(row["return_notes"] or "-"),
                    spreadsheet_cell(format_export_datetime(row["created_at"])),
                    spreadsheet_cell(format_export_datetime(row["updated_at"])),
                ]
            ) + "</Row>"
        )

    item_headers = [
        "ID dossier", "Titre dossier", "Service emetteur", "Ressource",
        "Categorie", "Details", "Etat restitution", "Date restitution", "Observation",
    ]
    resource_rows_xml = [
        "<Row>" + "".join(spreadsheet_cell(value, "header") for value in item_headers) + "</Row>"
    ]

    for row in item_rows:
        details = json.loads(row["details_json"] or "{}")
        detail_text = summarize_resource_item_details(details)
        resource_rows_xml.append(
            "<Row>" + "".join(
                [
                    spreadsheet_cell(row["form_id"]),
                    spreadsheet_cell(row["title"]),
                    spreadsheet_cell(details.get("issuerService") or details.get("issuer_service") or "-"),
                    spreadsheet_cell(row["label"]),
                    spreadsheet_cell(row["category"]),
                    spreadsheet_cell(detail_text or "-"),
                    spreadsheet_cell(format_restitution_state_label(row["return_condition"])),
                    spreadsheet_cell(format_export_datetime(row["returned_at"])),
                    spreadsheet_cell(row["notes"] or "-"),
                ]
            ) + "</Row>"
        )

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"
 xmlns:o="urn:schemas-microsoft-com:office:office"
 xmlns:x="urn:schemas-microsoft-com:office:excel"
 xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">
  <Styles>
    <Style ss:ID="Default" ss:Name="Normal">
      <Alignment ss:Vertical="Top" ss:WrapText="1"/>
      <Font ss:FontName="Calibri" ss:Size="11" ss:Color="#1F2933"/>
      <Interior ss:Color="#FFFFFF" ss:Pattern="Solid"/>
      <Borders>
        <Border ss:Position="Bottom" ss:LineStyle="Continuous" ss:Weight="1" ss:Color="#D4DDE6"/>
        <Border ss:Position="Left" ss:LineStyle="Continuous" ss:Weight="1" ss:Color="#D4DDE6"/>
        <Border ss:Position="Right" ss:LineStyle="Continuous" ss:Weight="1" ss:Color="#D4DDE6"/>
        <Border ss:Position="Top" ss:LineStyle="Continuous" ss:Weight="1" ss:Color="#D4DDE6"/>
      </Borders>
    </Style>
    <Style ss:ID="header">
      <Alignment ss:Vertical="Center" ss:WrapText="1"/>
      <Font ss:FontName="Calibri" ss:Size="11" ss:Bold="1" ss:Color="#FFFFFF"/>
      <Interior ss:Color="#0F5B8D" ss:Pattern="Solid"/>
      <Borders>
        <Border ss:Position="Bottom" ss:LineStyle="Continuous" ss:Weight="1" ss:Color="#0A4267"/>
        <Border ss:Position="Left" ss:LineStyle="Continuous" ss:Weight="1" ss:Color="#0A4267"/>
        <Border ss:Position="Right" ss:LineStyle="Continuous" ss:Weight="1" ss:Color="#0A4267"/>
        <Border ss:Position="Top" ss:LineStyle="Continuous" ss:Weight="1" ss:Color="#0A4267"/>
      </Borders>
    </Style>
    <Style ss:ID="cell">
      <Alignment ss:Vertical="Top" ss:WrapText="1"/>
      <Font ss:FontName="Calibri" ss:Size="11" ss:Color="#1F2933"/>
    </Style>
  </Styles>
  <Worksheet ss:Name="Dossiers">
    <Table>
      {''.join(workbook_rows)}
    </Table>
  </Worksheet>
  <Worksheet ss:Name="Ressources">
    <Table>
      {''.join(resource_rows_xml)}
    </Table>
  </Worksheet>
</Workbook>"""


@bp.route("/api/forms/field-suggestions", methods=["GET"])
@login_required
@permission_required("forms.read_list")
def field_suggestions():
    """Retourne les valeurs mémorisées pour un champ donné (table field_suggestions)."""
    field_key = (request.args.get("field") or "").strip()
    if not field_key or len(field_key) > 64:
        return jsonify([])
    rows = get_db().execute(
        "SELECT value FROM field_suggestions WHERE field_key = ? ORDER BY value COLLATE NOCASE",
        (field_key,),
    ).fetchall()
    return jsonify([row["value"] for row in rows])


@bp.route("/api/forms/unc-paths", methods=["GET"])
@login_required
@permission_required("forms.read_list")
def list_unc_paths():
    """Retourne les chemins UNC mémorisés selon les droits :
    - admin ou unc.view_all → tous les chemins
    - utilisateur avec service → chemins de son service uniquement
    - sinon → liste vide (pas d'accès aux suggestions UNC)
    """
    user = current_user()
    can_view_all = has_permission("unc.view_all")
    user_service = (user or {}).get("service") or ""

    if can_view_all:
        rows = get_db().execute(
            "SELECT DISTINCT value FROM field_suggestions WHERE field_key = 'unc_chemin' ORDER BY value COLLATE NOCASE"
        ).fetchall()
    elif user_service:
        rows = get_db().execute(
            "SELECT DISTINCT value FROM field_suggestions WHERE field_key = 'unc_chemin' AND service = ? ORDER BY value COLLATE NOCASE",
            (user_service,),
        ).fetchall()
    else:
        rows = []
    return jsonify([row["value"] for row in rows])


@bp.route("/api/forms", methods=["GET"])
@login_required
@permission_required("forms.read_list")
def list_forms():
    status = request.args.get("status")
    search = request.args.get("search")

    where_clause = ""
    conditions = []
    params = []

    # Restriction de confidentialité : si l'utilisateur a un service assigné
    # et n'a pas la permission admin/direction, il ne voit que les dossiers
    # de son service (pour respecter la confidentialité entre services)
    user = current_user()
    can_view_all = has_permission("forms.view_all")
    user_service = service_scope()
    masked = _masked_viewer()

    if user_service:
        conditions.append("service = ?")
        params.append(user_service)

    if status:
        conditions.append("status = ?")
        params.append(status)

    if search:
        # Portee masquee : chercher sur le nom reel confirmerait l'existence de la personne.
        columns = ("service", "mandat") if masked else ("nom", "prenom", "title")
        conditions.append("(" + " OR ".join(f"{column} LIKE ?" for column in columns) + ")")
        params.extend([f"%{search}%"] * len(columns))

    if conditions:
        where_clause = " WHERE " + " AND ".join(conditions)

    with get_db() as connection:
        fingerprint = connection.execute(
            "SELECT COALESCE(MAX(updated_at),''), COUNT(*) FROM dotation_forms" + where_clause,
            params,
        ).fetchone()
        warning_days = int(get_app_settings(connection).get("timing_warning_days") or DEFAULT_APP_SETTINGS["timing_warning_days"])
        # « Fait » d'un acces a fermer : change la progression d'une restitution sans changer la date du dossier.
        closed = connection.execute("SELECT COUNT(*), COALESCE(MAX(done_at),'') FROM service_task_done").fetchone()
        # Le resume depend aussi de l'utilisateur (filtre service), du seuil de pilotage, de la date du jour
        # (statuts En retard / En danger) et de la version de l'application : sans eux, un 304 servirait des
        # donnees perimees - notamment juste apres une mise a jour qui change le CALCUL du resume (ex. 3.74.3,
        # Progression/Pilotage) sans toucher updated_at des dossiers deja en base.
        etag_source = f"{fingerprint[0]}:{fingerprint[1]}:{closed[0]}:{closed[1]}:{(user or {}).get('username', '')}:{can_view_all}:{masked}:{warning_days}:{datetime.now().date().isoformat()}:{raw_version()}:{_PROCESS_BOOT_ID}"
        etag = hashlib.md5(etag_source.encode()).hexdigest()

        # La compression gzip transforme l'ETag en validateur faible (W/...) : on compare la valeur nue.
        if (request.headers.get("If-None-Match") or "").removeprefix("W/").strip('"') == etag:
            return "", 304

        rows = connection.execute(
            "SELECT * FROM dotation_forms" + where_clause + " ORDER BY updated_at DESC",
            params,
        ).fetchall()

    resp = jsonify([row_to_summary(row, warning_days) for row in rows])
    resp.headers["ETag"] = etag
    return resp


@bp.route("/api/forms/export", methods=["GET"])
@login_required
def export_forms():
    if not can_export_unmasked():
        return jsonify({"error": "forbidden"}), 403

    status_filter = (request.args.get("status") or "").strip()
    service_filter = (request.args.get("service") or "").strip().lower()
    date_from = (request.args.get("date_from") or "").strip()
    date_to = (request.args.get("date_to") or "").strip()

    query = """
        SELECT id, title, status, beneficiary_type, nom, prenom, service, fonction,
               mandat, dossier_type, rgpd_accepted, assigned_at, returned_at, return_reason,
               return_notes, created_at, updated_at, payload_json
        FROM dotation_forms
        WHERE 1=1
    """
    params = []
    scope = service_scope()
    if scope:  # meme cloisonnement que la liste
        query += " AND service = ?"
        params.append(scope)
    if status_filter:
        query += " AND status = ?"
        params.append(status_filter)
    if service_filter:
        query += " AND LOWER(service) LIKE ?"
        params.append(f"%{service_filter}%")
    if date_from:
        query += " AND DATE(updated_at) >= DATE(?)"
        params.append(date_from)
    if date_to:
        query += " AND DATE(updated_at) <= DATE(?)"
        params.append(date_to)
    query += " ORDER BY updated_at DESC"

    with get_db() as connection:
        rows = connection.execute(query, params).fetchall()
        form_ids = [r["id"] for r in rows]
        if form_ids:
            placeholders = ",".join("?" * len(form_ids))
            item_rows = connection.execute(
                f"""
                SELECT di.*, df.title
                FROM dotation_items di
                JOIN dotation_forms df ON df.id = di.form_id
                WHERE di.form_id IN ({placeholders})
                ORDER BY df.updated_at DESC, di.id ASC
                """,
                form_ids,
            ).fetchall()
        else:
            item_rows = []

    workbook_xml = build_excel_workbook(rows, item_rows)
    response = make_response(workbook_xml)
    response.headers["Content-Type"] = "application/vnd.ms-excel; charset=utf-8"
    response.headers["Content-Disposition"] = 'attachment; filename="dossiers_attribution_export.xls"'
    return response


@bp.route("/api/forms/export-unc", methods=["GET"])
@login_required
def export_unc_access():
    if not can_export_unmasked():
        return jsonify({"error": "forbidden"}), 403

    _ACCES = {"lecture": "Lecture", "lecture_ecriture": "Lecture / Ecriture", "refuse": "Acces refuse"}
    _STATUT = {"demande": "Demande", "en_cours": "En cours", "provisionne": "Provisionne"}

    rows = get_db().execute(
        "SELECT nom, prenom, service, fonction, payload_json, updated_at FROM dotation_forms "
        "WHERE ? = '' OR service = ? ORDER BY nom, prenom", (service_scope(), service_scope())
    ).fetchall()

    lines = ["Nom", "Prenom", "Service", "Fonction", "Reference AD", "Chemin UNC", "Acces", "Statut", "Commentaire", "Mis a jour"]
    csv_rows = [";".join(lines)]

    for row in rows:
        try:
            payload = json.loads(row["payload_json"] or "{}")
        except (TypeError, ValueError):
            continue
        ref_ad = (payload.get("unc_ref_ad") or "").replace(";", ",")
        for e in payload.get("unc_acces") or []:
            chemin = (e.get("chemin") or "").strip()
            if not chemin:
                continue
            csv_rows.append(";".join(csv_cell(cell) for cell in [
                row["nom"] or "",
                row["prenom"] or "",
                row["service"] or "",
                row["fonction"] or "",
                ref_ad,
                chemin,
                _ACCES.get(e.get("acces") or "", e.get("acces") or ""),
                _STATUT.get(e.get("statut") or "", e.get("statut") or ""),
                (e.get("commentaire") or "").replace(";", ","),
                (row["updated_at"] or "")[:10],
            ]))

    content = "\n".join(csv_rows)
    response = make_response(content.encode("utf-8-sig"))
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = 'attachment; filename="acces_unc_export.csv"'
    return response


@bp.route("/api/forms/<form_id>/pdf", methods=["GET"])
@login_required
def export_form_pdf(form_id):
    if not can_export_unmasked():
        return jsonify({"error": "forbidden"}), 403
    form_data = get_form(form_id)
    if not form_data:
        return jsonify({"error": "not_found"}), 404

    title = form_data["summary"]["title"]
    pdf_bytes = build_pdf_bytes(title, form_data["data"])
    filename = f"attribution_{slugify_filename(title, 'dossier_attribution')}.pdf"
    return download_response(pdf_bytes, filename, "application/pdf")


@bp.route("/api/forms/<form_id>/restitution-pdf", methods=["GET"])
@login_required
def export_restitution_pdf(form_id):
    if not can_export_unmasked():
        return jsonify({"error": "forbidden"}), 403
    form_data = get_form(form_id)
    if not form_data:
        return jsonify({"error": "not_found"}), 404

    restitution = form_data["data"].get("restitution", {})
    if not (
        restitution.get("returnedAt")
        or restitution.get("notes")
        or restitution.get("reason")
        or restitution.get("signatureDataUrl")
        or restitution.get("signatureReason")
        or restitution.get("items")
    ):
        return jsonify({"error": "restitution_not_ready"}), 400

    title = f"Restitution - {form_data['summary']['title']}"
    pdf_bytes = build_restitution_pdf_bytes(title, form_data["data"])
    filename = f"{slugify_filename(title, 'restitution')}.pdf"
    return download_response(pdf_bytes, filename, "application/pdf")


@bp.route("/api/forms/export-pdf-batch", methods=["POST"])
@login_required
def export_forms_pdf_batch():
    if not can_export_unmasked():
        return jsonify({"error": "forbidden"}), 403

    payload = request.get_json(silent=True) or {}
    ids = payload.get("ids") or []
    if not isinstance(ids, list) or not ids:
        return jsonify({"error": "ids_required"}), 400

    archive = io.BytesIO()
    exported_count = 0
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zip_file:
        for form_id in accessible_form_ids(ids):
            form_data = get_form(str(form_id))
            if not form_data:
                continue
            title = form_data["summary"]["title"]
            pdf_bytes = build_pdf_bytes(title, form_data["data"])
            zip_file.writestr(f"attribution_{slugify_filename(title, 'dossier_attribution')}.pdf", pdf_bytes)
            exported_count += 1

    if exported_count == 0:
        return jsonify({"error": "not_found"}), 404

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return download_response(archive.getvalue(), f"dossiers_attribution_pdf_{timestamp}.zip", "application/zip")


@bp.route("/api/forms/export-restitution-pdf-batch", methods=["POST"])
@login_required
def export_restitution_forms_pdf_batch():
    if not can_export_unmasked():
        return jsonify({"error": "forbidden"}), 403

    payload = request.get_json(silent=True) or {}
    ids = payload.get("ids") or []
    if not isinstance(ids, list) or not ids:
        return jsonify({"error": "invalid_ids"}), 400

    archive = io.BytesIO()
    exported_count = 0
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zip_file:
        for form_id in accessible_form_ids(ids):
            form_data = get_form(str(form_id))
            if not form_data:
                continue
            restitution = form_data["data"].get("restitution", {})
            if not (
                restitution.get("returnedAt")
                or restitution.get("notes")
                or restitution.get("reason")
                or restitution.get("signatureDataUrl")
                or restitution.get("signatureReason")
                or restitution.get("items")
            ):
                continue
            title = f"Restitution - {form_data['summary']['title']}"
            pdf_bytes = build_restitution_pdf_bytes(title, form_data["data"])
            zip_file.writestr(f"{slugify_filename(title, 'restitution')}.pdf", pdf_bytes)
            exported_count += 1

    if exported_count == 0:
        return jsonify({"error": "not_found"}), 404

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return download_response(archive.getvalue(), f"restitutions_pdf_{timestamp}.zip", "application/zip")


@bp.route("/api/forms/<form_id>/retrait-items", methods=["GET"])
@login_required
@permission_required("forms.read_list")
def get_retrait_items(form_id):
    with get_db() as conn:
        items = conn.execute(
            """
            SELECT item_key, label, category, details_json
            FROM dotation_items
            WHERE form_id = ? AND assigned = 1 AND returned = 0
            ORDER BY item_key
            """,
            (form_id,),
        ).fetchall()

        result = []
        for item in items:
            result.append({
                "item_key": item["item_key"],
                "label": item["label"],
                "category": item["category"],
                "details": json.loads(item["details_json"] or "{}"),
            })
        return jsonify(result)


@bp.route("/api/forms/<form_id>/pdf/retraits", methods=["GET"])
@login_required
def get_retraits_pdf(form_id):
    if not can_export_unmasked():
        return jsonify({"error": "forbidden"}), 403
    form_data = get_form(form_id)
    if not form_data:
        return jsonify({"error": "not_found"}), 404
    dossier = form_data.get("data", {}).get("dossier", {})
    if dossier.get("type") != "mise_a_jour":
        return jsonify({"error": "not_a_mise_a_jour"}), 400
    try:
        from pdf.restitution import build_retraits_pdf_bytes
        pdf_bytes = build_retraits_pdf_bytes(form_data.get("data", {}))
        beneficiaire = form_data.get("data", {}).get("beneficiaire", {})
        filename = slugify_filename(f"retraits_{beneficiaire.get('nom')}_{beneficiaire.get('prenom')}")
        return download_response(pdf_bytes, f"{filename}.pdf", "application/pdf")
    except Exception:
        raise  # gestionnaire global : code d'erreur communicable, jamais le message brut (qui peut contenir une valeur)


@bp.route("/api/forms/<form_id>/pdf/ajustement/<event_id>", methods=["GET"])
@login_required
def get_adjustment_pdf(form_id, event_id):
    """PDF d'un ajustement : preuve de ce qui a ete ajoute, retire ou change et de la signature. Meme droit que les autres PDF."""
    if not can_export_unmasked():
        return jsonify({"error": "forbidden"}), 403
    form_data = get_form(form_id)
    if not form_data:
        return jsonify({"error": "not_found"}), 404
    from pdf.adjustment import build_adjustment_pdf_bytes
    try:
        pdf_bytes = build_adjustment_pdf_bytes(form_data.get("data", {}), event_id)
    except LookupError:
        return jsonify({"error": "not_found"}), 404
    beneficiaire = form_data.get("data", {}).get("beneficiaire", {})
    filename = slugify_filename(f"ajustement_{beneficiaire.get('nom')}_{beneficiaire.get('prenom')}")
    return download_response(pdf_bytes, f"{filename}.pdf", "application/pdf")


@bp.route("/api/forms/<form_id>", methods=["GET"])
@login_required
@permission_required("forms.read_detail")
def get_form_route(form_id):
    form_data = get_form(form_id)
    if not form_data:
        return jsonify({"error": "not_found"}), 404
    return jsonify(form_data)


@bp.route("/api/forms/quick-draft", methods=["POST"])
@login_required
@permission_required("forms.create")
@rate_limit(max_requests=30, window_seconds=60, scope="forms_create")
def quick_draft():
    """Crée un dossier brouillon minimal (nom + prénom requis)."""
    data = request.get_json(silent=True) or {}
    nom = (data.get("nom") or "").strip()
    prenom = (data.get("prenom") or "").strip()
    if not nom or not prenom:
        return jsonify({"error": "nom_prenom_required"}), 400
    service = (data.get("service") or "").strip() or None
    qualite = (data.get("qualite") or "agent").strip()
    payload = {
        "dossier": {"type": "arrivee"},
        "beneficiaire": {"nom": nom, "prenom": prenom, "service": service, "qualite": qualite},
        "resources": {"additional": []},
        "meta": {"status": "draft"},
    }
    try:
        form_data = persist_form(payload)
    except AppError as error:
        return jsonify({"error": error.code}), error.status
    return jsonify({"form_id": form_data["summary"]["id"], "title": form_data["summary"]["title"]}), 201


@bp.route("/api/forms/regularisation", methods=["POST"])
@login_required
@permission_required("forms.create")
@permission_required("forms.restitution")
@rate_limit(max_requests=30, window_seconds=60, scope="forms_create")
def create_regularisation_restitution():
    """Crée un dossier de restitution pour une personne qui n'a jamais eu d'attribution
    saisie (départ avant enregistrement). Le dossier naît directement en restitution
    en cours, avec les ressources à récupérer sélectionnées dans le catalogue."""
    data = request.get_json(silent=True) or {}
    nom = (data.get("nom") or "").strip()
    prenom = (data.get("prenom") or "").strip()
    if not nom or not prenom:
        return jsonify({"error": "nom_prenom_required"}), 400
    from models.vocab import configured_beneficiary_values, has_mandate
    # tout type de bénéficiaire configuré est accepté (avant : tout autre type que « élu » était ramené à « agent »)
    qualite = data.get("qualite") if data.get("qualite") in configured_beneficiary_values() else "agent"
    service = (data.get("service") or "").strip() or None
    raw_ids = data.get("resourceIds")
    resource_ids = [r for r in raw_ids if isinstance(r, str) and r] if isinstance(raw_ids, list) else []
    if not resource_ids:
        return jsonify({"error": "resources_required"}), 400

    with get_db() as connection:
        placeholders = ",".join("?" for _ in resource_ids)
        rows = connection.execute(
            f"SELECT * FROM resource_catalog WHERE is_active = 1 AND id IN ({placeholders})",
            resource_ids,
        ).fetchall()
    references = [normalize_reference_row(row) for row in rows]
    references = [r for r in references if r["category"] == "materiel" and r["requires_return"]]
    if not references:
        return jsonify({"error": "resources_required"}), 400

    note = "Régularisation : aucune attribution enregistrée avant le départ."
    payload = {
        "dossier": {"type": "sortie", "objet": note, "regularisation": True},
        "beneficiaire": {
            "nom": nom, "prenom": prenom, "service": service, "qualite": qualite,
            "mandat": (data.get("mandat") or "").strip() if has_mandate(qualite) else "",
        },
        "resources": {"additional": [
            {
                "id": r["id"], "code": r["code"], "label": r["label"],
                "description": r.get("description") or "", "category": r["category"],
                "issuerService": r.get("issuer_service"), "triggerKey": r.get("trigger_key") or "",
                "requiresReturn": True, "displayOrder": r["display_order"],
                "selected": True, "fieldSchema": r["field_schema"], "fields": {},
                "details": "Non renseigné (régularisation)",
            }
            for r in references
        ]},
        "restitution": {"notes": note, "pendingFinalization": True, "items": {}},
        "workflow": {"status": "partial_return"},
        "meta": {},
    }
    try:
        form_data = persist_form(payload)
    except AppError as error:
        return jsonify({"error": error.code}), error.status
    return jsonify({"form_id": form_data["summary"]["id"], "title": form_data["summary"]["title"]}), 201


@bp.route("/api/forms", methods=["POST"])
@login_required
@permission_required("forms.create")
@rate_limit(max_requests=30, window_seconds=60, scope="forms_create")
def create_form():
    payload = request.get_json(silent=True) or {}
    meta = payload.get("meta") or {}
    if meta.get("id"):
        # Creer n'est pas modifier : sans ce refus, `forms.create` suffisait a reecrire un dossier existant.
        with get_db() as connection:
            if connection.execute("SELECT 1 FROM dotation_forms WHERE id = ?", (str(meta["id"]),)).fetchone():
                return jsonify({"error": "form_exists"}), 409
    if _masked_viewer() and (meta.get("personId") or meta.get("dossierId")):
        # Rattacher le dossier a une personne connue reecrirait sa fiche avec le nom masque.
        return jsonify({"error": "masked_scope_read_only"}), 403
    try:
        form_data = persist_form(payload)
    except AppError as error:
        return jsonify({"error": error.code}), error.status
    return jsonify(form_data), 201


@bp.route("/api/forms/<form_id>", methods=["PUT"])
@login_required
@permission_required("forms.edit")
def update_form(form_id):
    viewer = current_user()
    if viewer and viewer.get("data_scope") == "masked":
        # Un profil dont les donnees sont masquees a la lecture ne peut pas enregistrer : il renverrait les valeurs masquees
        # (« ***… ») a la place des vraies.
        return jsonify({"error": "masked_scope_read_only"}), 403
    payload = request.get_json(silent=True) or {}
    payload.setdefault("meta", {})["id"] = form_id
    # Verrou optimiste : le client indique la version du dossier qu'il a chargee (meta.baseSavedAt). Si quelqu'un l'a
    # enregistre entre-temps, on refuse plutot que d'ecraser ses modifications (le dernier n'ecrase plus l'autre en silence).
    base_saved_at = payload["meta"].pop("baseSavedAt", "")
    if base_saved_at:
        with get_db() as connection:
            stored = connection.execute("SELECT updated_at FROM dotation_forms WHERE id = ?", (form_id,)).fetchone()
        # meme valeur que celle renvoyee au client par GET (meta.savedAt = updated_at)
        stored_saved_at = (stored["updated_at"] or "") if stored else ""
        if stored_saved_at and stored_saved_at != base_saved_at:
            return jsonify({"error": "form_conflict"}), 409
    try:
        form_data = persist_form(payload)
    except AppError as error:
        return jsonify({"error": error.code}), error.status
    return jsonify(form_data)


@bp.route("/api/forms/<form_id>/reopen", methods=["POST"])
@login_required
@permission_required("forms.edit")
def reopen_form(form_id):
    with get_db() as connection:
        row = connection.execute(
            "SELECT id, dossier_id, status, title, payload_json FROM dotation_forms WHERE id = ?",
            (form_id,),
        ).fetchone()
        if not row:
            return jsonify({"error": "not_found"}), 404

        if row["status"] not in {"draft", "partial_assignment", "awaiting_signature"}:
            return jsonify({"error": "not_reopenable"}), 400

        import json as _json
        payload = _json.loads(row["payload_json"] or "{}")
        payload.setdefault("meta", {})
        payload["meta"]["reopenCount"] = int(payload["meta"].get("reopenCount") or 0) + 1
        payload["meta"]["lastReopenedAt"] = datetime.now(timezone.utc).isoformat()
        payload["meta"]["lastReopenedBy"] = session.get("user") or "system"

        connection.execute(
            "UPDATE dotation_forms SET payload_json = ? WHERE id = ?",
            (_json.dumps(payload, ensure_ascii=False), form_id),
        )
        insert_audit_event(
            connection,
            row["dossier_id"],
            "form_reopened",
            "Dossier rouvert",
            {"form_id": form_id, "title": row["title"], "reopen_count": payload["meta"]["reopenCount"]},
        )
        insert_app_log(
            connection,
            "dossier",
            "form_reopened",
            "Dossier rouvert",
            "form",
            form_id,
            {"title": row["title"], "reopen_count": payload["meta"]["reopenCount"]},
            target_label=row["title"],
        )

    return jsonify({"meta": payload["meta"]})


@bp.route("/api/forms/<form_id>/restitution", methods=["PATCH"])
@login_required
@permission_required("forms.restitution")
def update_restitution(form_id):
    if _masked_viewer():
        return jsonify({"error": "masked_scope_read_only"}), 403
    existing = get_form(form_id)
    if not existing:
        return jsonify({"error": "not_found"}), 404

    patch = request.get_json(silent=True) or {}
    # Droit dedie et plus restrictif que forms.restitution : passer outre un objet "Non restitue" peut masquer
    # du materiel jamais revenu, pas juste enregistrer une restitution normale.
    if patch.get("closeAnyway") and not has_permission("forms.restitution_force"):
        return jsonify({"error": "forbidden"}), 403
    payload = existing["data"]
    payload.setdefault("workflow", {})
    payload.setdefault("restitution", {})

    # Garde Phase 1 : si la Phase 1 n'est pas validée, refuser la saisie de l'état du matériel
    phase1_validated_at = payload["restitution"].get("phase1ValidatedAt")
    if "items" in patch and patch["items"] and not phase1_validated_at:
        return jsonify({"error": "phase1_required", "message": "La Phase 1 (dates) doit être validée avant de saisir l'état du matériel."}), 400

    payload["restitution"]["missionEndAt"] = patch.get("missionEndAt", payload["restitution"].get("missionEndAt"))
    payload["restitution"]["returnedAt"] = patch.get("returnedAt", payload["restitution"].get("returnedAt"))
    payload["restitution"]["reason"] = patch.get("reason", payload["restitution"].get("reason"))
    payload["restitution"]["notes"] = patch.get("notes", payload["restitution"].get("notes"))
    payload["restitution"]["items"] = patch.get("items", payload["restitution"].get("items", {}))
    payload["restitution"]["immaterielActions"] = patch.get("immaterielActions", payload["restitution"].get("immaterielActions", {}))
    payload["restitution"]["signatureStatus"] = patch.get("signatureStatus", payload["restitution"].get("signatureStatus"))
    payload["restitution"]["signatureReason"] = patch.get("signatureReason", payload["restitution"].get("signatureReason"))
    payload["restitution"]["signatureDataUrl"] = patch.get("signatureDataUrl", payload["restitution"].get("signatureDataUrl"))
    payload["restitution"]["signedAt"] = patch.get("signedAt", payload["restitution"].get("signedAt"))
    payload["restitution"]["signataireDecision"] = patch.get("signataireDecision", payload["restitution"].get("signataireDecision"))
    payload["restitution"]["signataireComment"] = patch.get("signataireComment", payload["restitution"].get("signataireComment"))
    close_anyway = bool(patch.get("closeAnyway"))
    computed_status = derive_restitution_workflow_status(
        payload["restitution"].get("items", {}),
        payload["restitution"].get("signatureStatus") or "",
        payload["restitution"].get("signatureDataUrl") or "",
        force_closed=close_anyway,
    )
    payload["restitution"]["pendingFinalization"] = bool(patch.get("keepPending"))
    # Trace la decision de cloturer malgre un objet « Non restitue » (ex. materiel mutualise qui ne repasse jamais
    # individuellement par le stock) : l'objet garde son etat reel, seul le statut agrege du dossier passe outre,
    # et compute_effective_workflow_status doit continuer a en tenir compte aux enregistrements suivants.
    payload["restitution"]["closedDespiteMissingItems"] = close_anyway
    payload["workflow"]["status"] = "partial_return" if patch.get("keepPending") else computed_status

    form_data = persist_form(payload, allow_locked_update=True)
    with get_db() as connection:
        insert_app_log(
            connection,
            "restitution",
            "restitution_updated",
            "Restitution mise a jour",
            "form",
            form_id,
            {
                "status": payload.get("workflow", {}).get("status"),
                "returned_at": payload.get("restitution", {}).get("returnedAt"),
                "closed_despite_missing_items": close_anyway,
            },
            target_label=form_data.get("summary", {}).get("title"),
        )
    return jsonify(form_data)


def _adjustment_guard(form_id):
    """Controles communs aux routes d'ajustement. Renvoie (dossier, erreur) : erreur = reponse Flask ou None."""
    if not has_permission("forms.adjust"):
        return None, (jsonify({"error": "forbidden"}), 403)
    viewer = current_user()
    if viewer and viewer.get("data_scope") == "masked":
        return None, (jsonify({"error": "masked_scope_read_only"}), 403)
    existing = get_form(form_id)
    if not existing:
        return None, (jsonify({"error": "not_found"}), 404)
    return existing, None


def _summary_without_data(form_data):
    """Resume du dossier SANS `data` (le dossier complet, image de signature comprise, n'est jamais renvoye par ces routes)."""
    return {key: value for key, value in (form_data.get("summary") or {}).items() if key != "data"}


@bp.route("/api/forms/<form_id>/follow-up", methods=["GET"])
@login_required
@permission_required("forms.read_detail")
def get_follow_up(form_id):
    """Suivi d'un changement de service et d'un depart (models/followup.py). Aucune donnee sur la personne."""
    form_data = get_form(form_id, raw=True)  # seuls des libelles et des etats en sortent, jamais le dossier
    if not form_data:
        return jsonify({"error": "not_found"}), 404
    return jsonify(_follow_up(form_id, form_data))


@bp.route("/api/forms/<form_id>/follow-up", methods=["POST"])
@login_required
@permission_required("forms.followup")
def answer_follow_up(form_id):
    """Reponse a une ou plusieurs lignes du controle : {checkId, itemKeys, decision, note} ou {checkId, itemKeys, done: true}."""
    body = request.get_json(silent=True) or {}
    with get_db() as connection:
        error = answer_mobility(connection, current_user(), form_id, body.get("checkId"), body.get("itemKeys"),
                                body.get("decision"), body.get("note"), body.get("done") is True)
    if error:
        return jsonify({"error": error[0]}), error[1]
    clear_cache()
    form_data = get_form(form_id, raw=True)
    return jsonify(_follow_up(form_id, form_data))


def _follow_up(form_id, form_data):
    status = form_data["summary"]["status"]
    in_restitution = status in ("partial_return", "returned") or (status == "awaiting_signature" and _has_restitution_data(form_data["data"]))
    with get_db() as connection:
        mobility = form_mobility(connection, form_id)
        departure = departure_progress(connection, form_id, form_data["data"], in_restitution)
    if _masked_viewer():
        for check in mobility:
            for item in check["items"]:
                item["note"] = ""  # texte libre : peut nommer la personne
    return {"canAnswer": has_permission("forms.followup"), "mobility": mobility, "departure": departure}


def _log_adjustment(form_id, form_data, action_type, label, event):
    with get_db() as connection:
        insert_app_log(
            connection, "dossier", action_type, label, "form", form_id,
            {"ajustement": event.get("id"), "ajouts": len(event.get("ajouts") or []), "retraits": len(event.get("retraits") or []),
             "service": bool(event.get("service")), "etat": event.get("status")},
            target_label=form_data.get("summary", {}).get("title"),
        )


@bp.route("/api/forms/<form_id>/ajustement", methods=["PATCH"])
@login_required
def adjust_form(form_id):
    """Ajoute et/ou retire des ressources et/ou change le service d'un dossier actif, en UNE transaction (persist_form)."""
    existing, error = _adjustment_guard(form_id)
    if error:
        return error
    body = request.get_json(silent=True) or {}
    # Verrou optimiste, comme update_form : refuse si le dossier a ete enregistre depuis que le client l'a charge.
    base_saved_at = str(body.get("baseSavedAt") or "")
    if base_saved_at:
        with get_db() as connection:
            stored = connection.execute("SELECT updated_at FROM dotation_forms WHERE id = ?", (form_id,)).fetchone()
        stored_saved_at = (stored["updated_at"] or "") if stored else ""
        if stored_saved_at and stored_saved_at != base_saved_at:
            return jsonify({"error": "form_conflict"}), 409
    actor = (current_user() or {}).get("username") or "inconnu"
    try:
        payload, event = apply_adjustment(existing["data"], body, actor)
        form_data = persist_form(payload, allow_locked_update=True)
    except AppError as app_error:
        return jsonify({"error": app_error.code, "message": str(app_error)}), app_error.status
    _log_adjustment(form_id, form_data, "form_adjusted", "Dossier ajusté (ressources / service)", event)
    return jsonify({"ajustement": public_event(event), "summary": _summary_without_data(form_data)})


@bp.route("/api/forms/<form_id>/ajustement/<event_id>/signature", methods=["POST"])
@login_required
def sign_adjustment(form_id, event_id):
    """Recueille la signature d'un ajustement laisse « en attente » (mode a distance)."""
    existing, error = _adjustment_guard(form_id)
    if error:
        return error
    try:
        payload, event = complete_adjustment_signature(existing["data"], event_id, request.get_json(silent=True) or {})
        form_data = persist_form(payload, allow_locked_update=True)
    except AppError as app_error:
        return jsonify({"error": app_error.code, "message": str(app_error)}), app_error.status
    _log_adjustment(form_id, form_data, "form_adjustment_signed", "Signature d'un ajustement recueillie", event)
    return jsonify({"ajustement": public_event(event), "summary": _summary_without_data(form_data)})


@bp.route("/api/forms/<form_id>/restitution-phase1-validate", methods=["POST"])
@login_required
@permission_required("forms.restitution")
def validate_restitution_phase1(form_id):
    if _masked_viewer():
        return jsonify({"error": "masked_scope_read_only"}), 403
    existing = get_form(form_id)
    if not existing:
        return jsonify({"error": "not_found"}), 404

    payload = existing["data"]
    payload.setdefault("restitution", {})

    if not payload["restitution"].get("returnedAt"):
        return jsonify({"error": "missing_dates", "message": "La date de remise du matériel est obligatoire avant de valider la Phase 1."}), 400

    user = session.get("user") or "inconnu"
    payload["restitution"]["phase1ValidatedAt"] = utc_now()
    payload["restitution"]["phase1ValidatedBy"] = user

    form_data = persist_form(payload, allow_locked_update=True)
    with get_db() as connection:
        insert_app_log(
            connection, "restitution", "phase1_validated",
            "Phase 1 restitution validée (dates)",
            "form", form_id,
            {"validated_by": user, "returned_at": payload["restitution"].get("returnedAt"), "mission_end_at": payload["restitution"].get("missionEndAt")},
            target_label=form_data.get("summary", {}).get("title"),
        )
    return jsonify(form_data)


@bp.route("/api/forms/<form_id>/restitution-phase1-unlock", methods=["POST"])
@login_required
@permission_required("forms.restitution")
def unlock_restitution_phase1(form_id):
    if _masked_viewer():
        return jsonify({"error": "masked_scope_read_only"}), 403
    existing = get_form(form_id)
    if not existing:
        return jsonify({"error": "not_found"}), 404

    patch = request.get_json(silent=True) or {}
    payload = existing["data"]
    payload.setdefault("restitution", {})

    phase1_validated_at = payload["restitution"].get("phase1ValidatedAt")
    if not phase1_validated_at:
        return jsonify({"error": "not_validated", "message": "La Phase 1 n'est pas encore validée."}), 400

    settings = get_app_settings()
    unlock_days = int(settings.get("restitution_phase1_unlock_days") or DEFAULT_APP_SETTINGS["restitution_phase1_unlock_days"])
    validated_dt = datetime.fromisoformat(phase1_validated_at.replace("Z", "+00:00"))
    now_dt = datetime.now(timezone.utc)
    elapsed_days = (now_dt - validated_dt).total_seconds() / 86400

    motif = (patch.get("motif") or "").strip()
    if elapsed_days > unlock_days and not motif:
        return jsonify({"error": "motif_required", "message": f"La fenêtre de modification libre est dépassée ({unlock_days} j). Veuillez préciser le motif de correction."}), 400

    user = session.get("user") or "inconnu"
    previous_validated_at = payload["restitution"].pop("phase1ValidatedAt", None)
    previous_validated_by = payload["restitution"].pop("phase1ValidatedBy", None)

    form_data = persist_form(payload, allow_locked_update=True)
    with get_db() as connection:
        insert_app_log(
            connection, "restitution", "phase1_unlocked",
            "Phase 1 restitution déverrouillée pour correction",
            "form", form_id,
            {
                "unlocked_by": user,
                "previously_validated_by": previous_validated_by,
                "previously_validated_at": previous_validated_at,
                "elapsed_days": round(elapsed_days, 2),
                "motif": motif or None,
            },
            target_label=form_data.get("summary", {}).get("title"),
        )
    return jsonify(form_data)


@bp.route("/api/forms/<form_id>", methods=["DELETE"])
@login_required
@permission_required("forms.delete")
def delete_form(form_id):
    with get_db() as connection:
        row = connection.execute(
            "SELECT title, dossier_id, payload_json FROM dotation_forms WHERE id = ?",
            (form_id,),
        ).fetchone()
        trash_id = None
        if row:
            trash_id = insert_deleted_item(
                connection,
                "form",
                form_id,
                row["title"],
                json.loads(row["payload_json"] or "{}"),
            )
        try:
            from models.units import release_units_for_form
            release_units_for_form(connection, form_id)  # l'objet detenu est libere, l'historique reste
        except Exception:  # noqa: BLE001
            pass
        try:
            from models.stock import release_stock_for_form
            release_stock_for_form(connection, form_id)  # la remise est annulee, le stock revient
        except Exception:  # noqa: BLE001
            pass
        deleted = connection.execute(
            "DELETE FROM dotation_forms WHERE id = ?",
            (form_id,),
        ).rowcount
        if deleted:
            insert_app_log(
                connection,
                "dossier",
                "form_deleted",
                "Dossier d'attribution supprime",
                "form",
                form_id,
                {"title": row["title"] if row else "", "dossier_id": row["dossier_id"] if row else ""},
                target_label=row["title"] if row else None,
            )

    if not deleted:
        return jsonify({"error": "not_found"}), 404
    return jsonify({"deleted": True, "trash_id": trash_id})


@bp.route("/api/forms/trash/<trash_id>/restore", methods=["POST"])
@login_required
@permission_required("forms.delete")
def restore_deleted_form(trash_id):
    """Annulation immediate d'une suppression de dossier (toast « Annuler »), ouverte a qui peut supprimer
    un dossier (pas reservee aux administrateurs, contrairement a la corbeille d'Admin > Base de donnees)."""
    with get_db() as connection:
        row = connection.execute(
            "SELECT * FROM deleted_items WHERE id = ? AND item_type = 'form'",
            (trash_id,),
        ).fetchone()
        if not row:
            return jsonify({"error": "not_found"}), 404
        payload = json.loads(row["payload_json"] or "{}")
        scope = service_scope()
        if scope and ((payload.get("beneficiaire") or {}).get("service") or "") != scope and not can_access_form(connection, row["item_key"]):
            return jsonify({"error": "not_found"}), 404
        try:
            form_data = persist_form(payload, allow_locked_update=True)
        except AppError as error:
            return jsonify({"error": error.code}), error.status
        connection.execute("DELETE FROM deleted_items WHERE id = ?", (trash_id,))
        insert_app_log(
            connection,
            "dossier",
            "form_restored",
            "Suppression de dossier annulee",
            "form",
            row["item_key"],
            {"title": row["item_label"]},
            target_label=row["item_label"],
        )
    return jsonify({"summary": _summary_without_data(form_data)})
