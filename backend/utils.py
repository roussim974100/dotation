import base64
import json
import struct
import re
import unicodedata
import uuid
from datetime import datetime, timezone


class AppError(Exception):
    def __init__(self, code, message="", status=400):
        super().__init__(code)
        self.code = code
        self.message = message
        self.status = status


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def generate_id(prefix):
    return f"{prefix}_{uuid.uuid4().hex}"


def bool_to_int(value):
    return 1 if value else 0


def mask_text(value):
    if not value:
        return value
    if len(value) <= 2:
        return value[0] + "*"
    return value[0] + ("*" * max(1, len(value) - 2)) + value[-1]


def mask_payload(payload):
    if not payload:
        return payload
    data = json.loads(json.dumps(payload))
    beneficiaire = data.get("beneficiaire", {})
    beneficiaire["nom"] = mask_text(beneficiaire.get("nom"))
    beneficiaire["prenom"] = mask_text(beneficiaire.get("prenom"))

    if data.get("immateriel", {}).get("email", {}).get("adresse"):
        data["immateriel"]["email"]["adresse"] = mask_text(data["immateriel"]["email"]["adresse"])
    if data.get("materiel", {}).get("badge", {}).get("numero"):
        data["materiel"]["badge"]["numero"] = mask_text(data["materiel"]["badge"]["numero"])
    if data.get("materiel", {}).get("telephone", {}).get("numeroSerie"):
        data["materiel"]["telephone"]["numeroSerie"] = mask_text(data["materiel"]["telephone"]["numeroSerie"])
    if data.get("materiel", {}).get("vehicule", {}).get("immatriculation"):
        data["materiel"]["vehicule"]["immatriculation"] = mask_text(data["materiel"]["vehicule"]["immatriculation"])
    data.setdefault("validation", {})["signatureDataUrl"] = ""
    if isinstance(data.get("restitution"), dict) and data["restitution"].get("signatureDataUrl"):
        data["restitution"]["signatureDataUrl"] = ""
    for event in data.get("ajustements") or []:
        if isinstance(event, dict) and isinstance(event.get("signature"), dict):
            event["signature"].pop("signatureDataUrl", None)
    return data


def single_instance_lock(name, wait_seconds=0):
    """Verrou de fichier entre processus (plusieurs workers gunicorn). Renvoie un objet a GARDER (le verrou tient tant qu'il vit),
    ou None si un autre processus le detient et que `wait_seconds` est ecoule."""
    import os
    import time
    from config import DATA_DIR
    handle = open(os.path.join(DATA_DIR, f".{name}.lock"), "a+")
    deadline = time.time() + wait_seconds
    while True:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return handle
        except OSError:
            if time.time() >= deadline:
                handle.close()
                return None
            time.sleep(0.25)


def safe_json(text, default=None):
    """json.loads qui ne leve jamais : une donnee illisible ne doit pas empecher l'application de demarrer ni une page de s'afficher."""
    import json as _json
    try:
        return _json.loads(text) if text not in (None, "") else default
    except (TypeError, ValueError):
        return default


def csv_safe(value):
    """Neutralise l'injection de formules dans un export CSV : une cellule qui commence par = + - @ (ou tabulation / retour)
    serait executee par Excel ; on la precede d'une apostrophe."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", chr(9), chr(13)) else text


def slugify_field_key(value):
    """Cle technique d'un champ a partir d'un libelle. Meme resultat que slugifyFieldKey (frontend/js/admin.js) :
    accents retires, minuscules, toute suite de caracteres non alphanumeriques devient UN seul « _ »."""
    normalized = unicodedata.normalize("NFD", str(value or "").strip().lower())
    without_marks = "".join(character for character in normalized if unicodedata.category(character) != "Mn")
    return re.sub(r"[^a-z0-9]+", "_", without_marks).strip("_")


def normalize_pdf_text(value):
    text = "" if value is None else str(value)
    for encoding in ("cp1252", "latin-1"):
        if any(marker in text for marker in ("Ã", "â", "ï¿½")):
            try:
                repaired = text.encode(encoding).decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
            if repaired.count("Ã") + repaired.count("â") + repaired.count("ï¿½") < text.count("Ã") + text.count("â") + text.count("ï¿½"):
                text = repaired
    text = text.replace("\r\n", " ").replace("\n", " ").replace("\r", " ").replace("\t", " ")
    text = " ".join(text.split())
    return text.encode("cp1252", "replace").decode("latin-1")


def _get_png_size(png_bytes):
    if not png_bytes or len(png_bytes) < 24 or png_bytes[:8] != b"\x89PNG\r\n\x1a\n":
        return 0, 0
    return struct.unpack(">II", png_bytes[16:24])


def slugify_filename(value, fallback="dossier_attribution"):
    raw = normalize_pdf_text(value).strip().lower()
    cleaned = []
    for character in raw:
        if character.isalnum():
            cleaned.append(character)
        elif character in {" ", "-", "_"}:
            cleaned.append("_")
    slug = "".join(cleaned).strip("_")
    return slug or fallback


def extract_signature_image(signature_data_url):
    if not signature_data_url or not signature_data_url.startswith("data:image/png;base64,"):
        return None
    try:
        return base64.b64decode(signature_data_url.split(",", 1)[1])
    except (ValueError, IndexError):
        return None


DOSSIER_TYPE_LABELS = {
    "arrivee": "Nouvelle arrivée",
    "changement_service": "Changement de service",
    "mise_a_jour": "Mise à jour",
    "sortie": "Sortie",
}


def build_title(payload):
    beneficiaire = payload.get("beneficiaire", {})
    dossier = payload.get("dossier", {})
    nom = (beneficiaire.get("nom") or "SANS NOM").upper()
    prenom = beneficiaire.get("prenom") or ""
    dossier_type = normalize_dossier_type(dossier.get("type"))
    type_label = DOSSIER_TYPE_LABELS.get(dossier_type, "Dossier")
    from models.vocab import has_mandate
    if has_mandate(beneficiaire.get("qualite")):
        prefix = beneficiaire.get("mandat") or type_label
    else:
        prefix = beneficiaire.get("service") or type_label
    return f"{prefix.upper()} - {nom} {prenom}".strip()


def normalize_dossier_type(value):
    mapping = {
        "nouvel_agent": "arrivee",
        "nouvel_elu": "arrivee",
        "elu_en_place": "mise_a_jour",
        "changement_service": "changement_service",
        "sortie": "sortie",
        "arrivee": "arrivee",
        "mise_a_jour": "mise_a_jour",
    }
    return mapping.get(value, "arrivee")


def dossier_type_label(value):
    return DOSSIER_TYPE_LABELS.get(normalize_dossier_type(value), "Nouvelle arrivée")


DEFAULT_TIMEZONE = "Europe/Paris"
_TZ_CACHE_SECONDS = 30
_tz_cache = {"at": 0.0, "name": None, "tz": None}


def reset_timezone_cache():
    """Appelee quand le reglage de fuseau change : l'effet est immediat dans ce processus."""
    _tz_cache.update({"at": 0.0, "name": None, "tz": None})


def get_org_timezone():
    """Fuseau horaire de l'ORGANISATION (reglage `timezone`, Administration > Personnalisation ; Europe/Paris par defaut).
    Il decide de l'heure affichee dans les PDF et exports, quel que soit le fuseau du serveur (souvent UTC sous Linux). Repli sur
    Europe/Paris puis sur UTC si le nom est inconnu ou si la base des fuseaux (tzdata) manque : jamais d'exception pour un PDF."""
    import time as _time
    now = _time.monotonic()
    if _tz_cache["tz"] is not None and now - _tz_cache["at"] < _TZ_CACHE_SECONDS:
        return _tz_cache["tz"]
    name = DEFAULT_TIMEZONE
    try:
        from models.settings import get_app_settings
        name = (get_app_settings().get("timezone") or DEFAULT_TIMEZONE).strip() or DEFAULT_TIMEZONE
    except Exception:  # noqa: BLE001 - base indisponible au demarrage, etc.
        pass
    from datetime import timezone as _timezone
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo(name)
    except Exception:  # noqa: BLE001 - nom inconnu ou tzdata absent
        try:
            from zoneinfo import ZoneInfo
            tz = ZoneInfo(DEFAULT_TIMEZONE)
        except Exception:  # noqa: BLE001
            tz = _timezone.utc
    _tz_cache.update({"at": now, "name": name, "tz": tz})
    return tz


def format_export_datetime(value):
    """Date/heure pour les PDF et exports. Une valeur ENREGISTREE avec un fuseau (cas de `utc_now()`, en UTC) est convertie en heure
    du fuseau de l'organisation ; une valeur SANS fuseau (date saisie a la main, `2026-09-01T09:00:00`) est affichee telle quelle :
    on ne decale pas ce que la personne a tape."""
    if not value:
        return "-"
    text = str(value).strip()
    try:
        normalized = text.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(normalized)
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(get_org_timezone())
        return parsed.strftime("%d/%m/%Y %H:%M")
    except ValueError:
        pass
    for pattern in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            parsed = datetime.strptime(text, pattern)
            return parsed.strftime("%d/%m/%Y")
        except ValueError:
            continue
    return text


def timezone_label(moment):
    """« heure de Paris, UTC+2 » pour un instant exprime dans le fuseau de l'organisation (le decalage tient compte de l'heure d'ete)."""
    key = getattr(moment.tzinfo, "key", None) or "UTC"
    offset = moment.utcoffset()
    if key == "UTC" or offset is None:
        return "UTC"
    minutes = int(offset.total_seconds() // 60)
    sign = "-" if minutes < 0 else "+"
    hours, rest = divmod(abs(minutes), 60)
    utc = f"UTC{sign}{hours}" + (f":{rest:02d}" if rest else "")
    return f"heure de {key.split('/')[-1].replace('_', ' ')}, {utc}"


def format_export_instant(value):
    """Comme format_export_datetime, mais ajoute le FUSEAU pour un INSTANT (valeur enregistree avec fuseau : signature, ajustement) :
    « 08/10/2026 09:03 (heure de Paris, UTC+2) ». Qui lit le document, de loin ou plus tard, sait a quelle heure il se refere.
    Une valeur sans fuseau (date saisie a la main) reste affichee sans mention."""
    base = format_export_datetime(value)
    text = str(value or "").strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return base
    if parsed.tzinfo is None:
        return base
    return f"{base} ({timezone_label(parsed.astimezone(get_org_timezone()))})"


def get_signature_datetime(payload):
    validation = payload.get("validation", {})
    meta = payload.get("meta", {})
    if not validation.get("signatureDataUrl"):
        return "-"
    return format_export_instant(
        validation.get("signedAt")
        or meta.get("lockedAt")
        or meta.get("savedAt")
        or meta.get("assignedAt")
    )


def get_restitution_signature_datetime(payload):
    restitution = payload.get("restitution", {})
    if not restitution.get("signatureDataUrl"):
        return "-"
    return format_export_instant(
        restitution.get("signedAt")
        or restitution.get("returnedAt")
        or payload.get("meta", {}).get("savedAt")
    )


def format_beneficiary_label(value):
    from models.vocab import beneficiary_label  # libelles configures dans Personnalisation
    return beneficiary_label(value)


def format_status_label(status):
    from models.vocab import status_label
    return status_label(status)


def format_restitution_state_label(state):
    labels = {
        "pending": "En attente",
        "returned": "Restitué",
        "returned_damaged": "Restitué abîmé",
        "missing": "Non restitué",
        "transferred": "Transféré",
        "conforme": "Conforme",
        "degrade": "Dégradé",
        "non_restitue": "Non restitué",
        "perdu": "Perdu",
        "autre": "Autre",
    }
    return labels.get(state or "", state or "En attente")


def format_restitution_signature_status(value):
    labels = {
        "signed": "Signature recueillie sur place",
        "impossible": "Signature impossible",
        "deferred": "Signature à distance par lien",
    }
    return labels.get(value or "", value or "-")


def format_restitution_decision_label(signature_status, signataire_decision):
    if signataire_decision == "with_reservation":
        return "Signée avec réserve"
    if signature_status == "signed":
        return "Restitution confirmée"
    if signature_status == "deferred":
        return "En attente de signature"
    if signature_status == "impossible":
        return "Signature impossible"
    return "-"


def format_assignment_condition_label(value):
    labels = {
        "neuf": "Neuf",
        "bon_etat": "Bon état",
        "etat_usage": "État d'usage",
        "degrade": "Dégradé",
    }
    return labels.get(value or "", value or "-")
