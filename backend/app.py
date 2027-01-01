from flask import Flask, jsonify, request, session
from flask.sessions import SecureCookieSessionInterface
import gzip
import os
import secrets
from datetime import timedelta
from auth import enforce_session_validity, enforce_password_change, SESSION_MAX_HOURS
from proxy import AutoProxyFix

from config import get_app_secret_key, AUTH_CONFIG_PATH
from database import get_db, get_users_db, ensure_column, ensure_users_schema
from models.dossier import migrate_forms_to_dossiers
from utils import utc_now, single_instance_lock
import json
from pathlib import Path
from models.settings import seed_app_settings
from models.catalog import seed_reference_catalogs, seed_service_catalog, migrate_suggest_flags, migrate_builtin_resource_schemas, migrate_builtin_resource_flags, migrate_missing_builtin_resources, migrate_cartes_visite_quantite, migrate_builtin_issuer_service, migrate_builtin_display_order, migrate_telephone_imei_field
from models.forms import migrate_field_suggestions_from_history
import importlib
import pkgutil
import routes as _routes_pkg


class _AutoSecureSessionInterface(SecureCookieSessionInterface):
    """Cookie Secure = True si la requête arrive en HTTPS, False sinon.
    Fonctionne automatiquement en dev (HTTP) et en prod (HTTPS via proxy)."""
    def get_cookie_secure(self, app):
        try:
            return request.is_secure
        except RuntimeError:
            return False


app = Flask(__name__, static_folder=None)
app.secret_key = get_app_secret_key()
app.session_interface = _AutoSecureSessionInterface()
# Plafond de taille des requetes (uploads CSV, logo, restauration de base) ; reglable via l'environnement.
app.config["MAX_CONTENT_LENGTH"] = int(os.environ.get("APP_MAX_UPLOAD_MB", "100")) * 1024 * 1024
# X-Forwarded-* : confiance automatique selon l'appelant direct (voir proxy.py) ; fonctionne derriere
# un reverse proxy comme en acces direct, sans reglage. APP_TRUSTED_PROXIES=0 pour tout desactiver.
app.wsgi_app = AutoProxyFix(app.wsgi_app)
from observability import init_observability
init_observability(app)  # identifiant de requete, code d'erreur communicable, journal fichier sans donnee personnelle

for _importer, _modname, _ispkg in pkgutil.iter_modules(_routes_pkg.__path__):
    _mod = importlib.import_module(f"routes.{_modname}")
    if hasattr(_mod, "bp"):
        app.register_blueprint(_mod.bp)
app.config["SESSION_COOKIE_NAME"] = "publier_session"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=SESSION_MAX_HOURS)


@app.before_request
def reject_stale_session():
    """Refuse une session devenue invalide (mot de passe change, compte desactive ou supprime, expiration).
    Declare avant validate_csrf : une session videe ici ne passe plus la verification CSRF et recoit 401."""
    enforce_session_validity()


@app.before_request
def require_password_change():
    """Compte au mot de passe d'origine : rien d'autre que le changement du mot de passe (voir auth.enforce_password_change)."""
    return enforce_password_change()


@app.before_request
def enforce_form_service_scope():
    """Toute route connectee portant sur un dossier (/api/forms/<form_id>/...) applique le cloisonnement par service de
    la liste : un seul endroit, une nouvelle route est couverte d'office. Les liens publics de signature n'ont pas de form_id."""
    form_id = (request.view_args or {}).get("form_id")
    if not form_id or not session.get("user"):
        return None
    from models.access import can_access_form
    with get_db() as connection:
        if not can_access_form(connection, form_id):
            return jsonify({"error": "not_found"}), 404
    return None


@app.before_request
def validate_csrf():
    """Valide le token CSRF sur toutes les mutations JSON des endpoints /api/
    pour lesquels l'utilisateur est authentifié."""
    if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
        return
    if not request.path.startswith("/api/"):
        return
    # Les endpoints publics de signature ne nécessitent pas d'auth ni de CSRF
    if request.path.startswith("/api/signature/") or request.path.startswith("/api/restitution-signature/"):
        return
    # Les endpoints d'authentification (vérification de session) ne nécessitent pas de CSRF
    if request.path.startswith("/api/auth/"):
        return
    # Si pas de session utilisateur, l'endpoint sera rejeté par @login_required — pas besoin de CSRF
    if not session.get("user"):
        return
    token = request.headers.get("X-CSRF-Token", "")
    expected = session.get("csrf_token", "")
    if not expected or not token or not secrets.compare_digest(token, expected):
        return jsonify({"error": "csrf_invalid"}), 403


COMPRESSIBLE_TYPES = ("text/html", "application/json", "application/javascript", "text/css", "text/javascript")
COMPRESS_MIN_BYTES = 1024
COMPRESS_MAX_BYTES = 1024 * 1024  # au-dela (exports, sauvegardes), on ne charge pas la reponse en memoire


@app.after_request
def compress_response(response):
    """Compression gzip (bibliotheque standard) des reponses texte : la liste des dossiers
    passe d'environ 340 Ko a une trentaine de Ko. Enregistre avant disable_frontend_cache, donc
    executee apres lui (Flask inverse l'ordre des after_request) et voit les en-tetes finaux."""
    if (
        response.status_code != 200
        or response.headers.get("Content-Encoding")
        or "gzip" not in (request.headers.get("Accept-Encoding") or "").lower()
        or not any(t in (response.headers.get("Content-Type") or "").lower() for t in COMPRESSIBLE_TYPES)
    ):
        return response
    # Reponse en flux (taille inconnue) ou volumineuse : servie telle quelle.
    if response.direct_passthrough and response.content_length is None:
        return response
    if (response.content_length or 0) > COMPRESS_MAX_BYTES:
        return response
    response.direct_passthrough = False
    data = response.get_data()
    if len(data) < COMPRESS_MIN_BYTES:
        return response
    compressed = gzip.compress(data, compresslevel=6)
    response.set_data(compressed)
    response.headers["Content-Encoding"] = "gzip"
    response.headers["Content-Length"] = str(len(compressed))
    response.headers.add("Vary", "Accept-Encoding")
    etag = response.headers.get("ETag")
    if etag and not etag.startswith("W/"):
        response.headers["ETag"] = f"W/{etag}"
    return response


@app.after_request
def disable_frontend_cache(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
    # CSP : self uniquement. Bootstrap, Chart.js, CookieConsent et le QR code sont embarqués (frontend/js/vendor, frontend/css/vendor) :
    # l'application ne contacte aucun serveur externe pour s'afficher (intranet sans Internet).
    # unsafe-inline nécessaire pour les styles Bootstrap injectés dynamiquement
    response.headers.setdefault(
        "Content-Security-Policy",
        (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: https:; "
            "font-src 'self'; "
            "connect-src 'self'; "
            "frame-ancestors 'self'"
        ),
    )

    content_type = (response.headers.get("Content-Type") or "").lower()
    if "text/html" in content_type:
        if "charset=" not in content_type:
            response.headers["Content-Type"] = "text/html; charset=utf-8"
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    elif "application/json" in content_type:
        if "charset=" not in content_type:
            response.headers["Content-Type"] = "application/json; charset=utf-8"
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    elif any(token in content_type for token in ("application/javascript", "text/css")):
        if "charset=" not in content_type:
            mime = "application/javascript" if "application/javascript" in content_type else "text/css"
            response.headers["Content-Type"] = f"{mime}; charset=utf-8"
        response.headers["Cache-Control"] = "public, no-cache, max-age=0, must-revalidate"
    elif response.status_code == 200 and request.path.startswith("/assets/"):
        response.headers["Cache-Control"] = "public, max-age=604800, immutable"
    return response

def init_users_db():
    ensure_users_schema()  # ajoute les colonnes recentes (email) a une base existante
    with get_users_db() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                password_hash TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                status TEXT NOT NULL DEFAULT 'active',
                service TEXT,
                db_manage INTEGER NOT NULL DEFAULT 0,
                email TEXT NOT NULL DEFAULT '',
                first_name TEXT NOT NULL DEFAULT '',
                last_name TEXT NOT NULL DEFAULT '',
                must_change_password INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS groups (
                key TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                description TEXT,
                permissions_json TEXT NOT NULL DEFAULT '[]',
                data_scope TEXT NOT NULL DEFAULT 'full',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS user_groups (
                username TEXT NOT NULL,
                group_key TEXT NOT NULL,
                PRIMARY KEY (username, group_key),
                FOREIGN KEY(username) REFERENCES users(username) ON DELETE CASCADE,
                FOREIGN KEY(group_key) REFERENCES groups(key) ON DELETE RESTRICT
            );
            """
        )
        migrate_users_from_json(connection)


# Source unique des groupes prérèglés (utilisée à la fois pour une première installation et pour
# rattraper une base déjà en service) : `seed_default_groups` et `migrate_missing_groups` en dupliquaient
# chacune une copie, si bien qu'un droit ajouté a l'une (ex. forms.adjust en 3.65.0) restait absent des
# bases existantes tant qu'on ne pensait pas a repercuter le changement dans les deux.
DEFAULT_GROUPS = [
    ("admin", "Administrateur", "Accès complet à la gestion des utilisateurs et configurations",
     ["users.manage", "forms.read_list", "forms.read_detail", "forms.create", "forms.edit", "forms.delete", "forms.view_all", "forms.export", "forms.restitution", "forms.restitution_force", "forms.adjust", "forms.followup", "db.manage", "unc.view_all", "parc.manage"], "full"),
    ("user", "Utilisateur", "Accès aux formulaires et restitutions",
     ["forms.read_list", "forms.read_detail", "forms.create", "forms.view_all"], "full"),
    ("administration", "Administration", "Complet total et gestion des utilisateurs",
     ["forms.read_list", "forms.read_detail", "forms.create", "forms.edit", "forms.restitution", "forms.adjust", "forms.followup", "forms.export", "forms.delete", "forms.view_all", "users.manage"], "full"),
    ("direction", "Direction", "Accès complet aux dossiers avec visibilité sur les chemins réseau UNC (idéal pour DG, DRH et encadrement supérieur)",
     ["forms.read_list", "forms.read_detail", "forms.create", "forms.edit", "forms.restitution", "forms.export", "forms.delete", "forms.view_all", "unc.view_all"], "full"),
    ("gestion", "Gestion", "Gestion avancée avec restitution et export",
     ["forms.read_list", "forms.read_detail", "forms.create", "forms.edit", "forms.restitution", "forms.export", "forms.delete", "forms.view_all"], "full"),
    ("lecture", "Lecture", "Consultation seule, sans possible de saisie",
     ["forms.read_list", "forms.read_detail", "forms.export", "forms.view_all"], "full"),
    ("redaction", "Rédaction", "Création et modification des fiches en cours",
     ["forms.read_list", "forms.read_detail", "forms.create", "forms.edit", "forms.restitution", "forms.export"], "full"),
]

# Droits ajoutés au référentiel après coup, à rattraper UNE SEULE FOIS sur les groupes prérèglés qui
# doivent les avoir (ex. forms.adjust à la sortie de l'ajustement de dossier en 3.65.0, jamais répercuté
# sur les bases déjà en service car `_upsert_default_groups` ne touche jamais aux permissions d'un groupe
# existant). Une fois appliqué, un identifiant n'est jamais rejoué : si un admin retire ensuite ce droit,
# il reste retiré. Pour un nouveau droit à propager aux groupes existants : ajouter une ligne ici avec un
# identifiant unique qui ne sera jamais réutilisé.
PERMISSION_BACKFILLS = [
    ("2026-09-28-forms-adjust", "forms.adjust", {"admin", "administration"}),
    # Cloturer une restitution malgre un objet "Non restitue" (3.74.1) : droit sensible (peut masquer du materiel
    # jamais revenu), reserve aux administrateurs par defaut - pas a "administration" ni aux autres groupes qui
    # avaient deja forms.restitution. A activer au besoin par groupe dans Admin > Comptes.
    ("2026-11-22-forms-restitution-force", "forms.restitution_force", {"admin"}),
    # Repondre aux controles ouverts par un changement de service (models/followup.py) : memes groupes que l'ajustement.
    ("2027-01-01-forms-followup", "forms.followup", {"admin", "administration"}),
]


def _upsert_default_groups(connection):
    """Crée les groupes prérèglés manquants. Ne touche jamais aux permissions d'un groupe déjà existant,
    potentiellement personnalisées par un admin (voir `PERMISSION_BACKFILLS` pour rattraper un droit précis)."""
    now = utc_now()
    for key, label, description, permissions, data_scope in DEFAULT_GROUPS:
        existing = connection.execute("SELECT permissions_json FROM groups WHERE key = ?", (key,)).fetchone()
        if existing:
            connection.execute(
                "UPDATE groups SET label = ?, description = ?, updated_at = ? WHERE key = ?",
                (label, description, now, key)
            )
        else:
            connection.execute(
                "INSERT INTO groups (key, label, description, permissions_json, data_scope, created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
                (key, label, description, json.dumps(permissions), data_scope, now, now)
            )
    connection.commit()
    apply_permission_backfills(connection)


def apply_permission_backfills(connection):
    """Applique une fois chaque entrée de `PERMISSION_BACKFILLS` non encore jouée, puis la marque comme
    appliquée pour ne plus jamais y retoucher (même si le droit est ensuite retiré manuellement)."""
    connection.execute(
        "CREATE TABLE IF NOT EXISTS permission_backfills (id TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    applied = {row["id"] for row in connection.execute("SELECT id FROM permission_backfills").fetchall()}
    now = utc_now()
    for backfill_id, permission, group_keys in PERMISSION_BACKFILLS:
        if backfill_id in applied:
            continue
        for key in group_keys:
            row = connection.execute("SELECT permissions_json FROM groups WHERE key = ?", (key,)).fetchone()
            if not row:
                continue
            perms = json.loads(row["permissions_json"] or "[]")
            if permission not in perms:
                perms.append(permission)
                connection.execute(
                    "UPDATE groups SET permissions_json = ?, updated_at = ? WHERE key = ?",
                    (json.dumps(perms), now, key)
                )
        connection.execute("INSERT INTO permission_backfills (id, applied_at) VALUES (?, ?)", (backfill_id, now))
    connection.commit()


def seed_default_groups(connection):
    """Crée les groupes par défaut et l'utilisateur admin par défaut (première installation)."""
    _upsert_default_groups(connection)
    seed_default_admin(connection)


def seed_default_admin(connection):
    """Crée l'utilisateur admin/admin par défaut s'il n'existe pas ; son mot de passe devra être changé à la première connexion."""
    import bcrypt
    user_count = connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if user_count > 0:
        return
    now = utc_now()
    # Hash du mot de passe "admin"
    password_hash = bcrypt.hashpw("admin".encode(), bcrypt.gensalt()).decode()
    connection.execute(
        "INSERT INTO users (username, password_hash, is_active, status, service, db_manage, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
        ("admin", password_hash, 1, "active", "", 0, now, now)
    )
    # Mot de passe d'origine : a changer des la premiere connexion (si la colonne existe ; sinon ensure_users_schema la creera et posera le drapeau)
    if any(row[1] == "must_change_password" for row in connection.execute("PRAGMA table_info(users)")):
        connection.execute("UPDATE users SET must_change_password = 1 WHERE username = 'admin'")
    connection.execute(
        "INSERT OR IGNORE INTO user_groups (username, group_key) VALUES (?,?)",
        ("admin", "admin")
    )
    connection.commit()


def migrate_missing_groups(connection):
    """Ajoute les groupes manquants et rattrape leurs droits par défaut, même si la base existe déjà."""
    _upsert_default_groups(connection)


def migrate_users_from_json(connection):
    count = connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if count > 0:
        migrate_missing_groups(connection)
        return
    json_path = Path(AUTH_CONFIG_PATH)
    if not json_path.exists():
        seed_default_groups(connection)
        return
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            config = json.load(f)
    except Exception:
        seed_default_groups(connection)
        return
    now = utc_now()
    for key, group in config.get("groups", {}).items():
        connection.execute(
            "INSERT OR IGNORE INTO groups (key, label, description, permissions_json, data_scope, created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
            (key, group.get("label",""), group.get("description",""), json.dumps(group.get("permissions",[])), group.get("data_scope","full"), now, now)
        )
    for user in config.get("users", []):
        connection.execute(
            "INSERT OR IGNORE INTO users (username, password_hash, is_active, status, service, db_manage, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (user["username"], user["password_hash"], int(user.get("is_active", True)), user.get("status","active"), user.get("service"), int(user.get("db_manage", False)), now, now)
        )
        for group_key in user.get("groups", []):
            connection.execute(
                "INSERT OR IGNORE INTO user_groups (username, group_key) VALUES (?,?)",
                (user["username"], group_key)
            )
    connection.commit()
    try:
        json_path.rename(json_path.parent / f"{json_path.name}.migrated")
    except Exception:
        pass


def init_db():
    # Le schema reste volontairement compact:
    # - dotation_forms = dossier principal + payload JSON
    # - dotation_items = vision par ressource pour la restitution et les exports
    with get_db() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS dotation_forms (
                id TEXT PRIMARY KEY,
                dossier_id TEXT,
                dossier_type TEXT,
                title TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'draft',
                beneficiary_type TEXT,
                nom TEXT NOT NULL,
                prenom TEXT NOT NULL,
                service TEXT,
                fonction TEXT,
                mandat TEXT,
                rgpd_accepted INTEGER NOT NULL DEFAULT 0,
                signature_data TEXT,
                assigned_at TEXT,
                returned_at TEXT,
                return_reason TEXT,
                return_notes TEXT,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS dotation_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                form_id TEXT NOT NULL,
                item_key TEXT NOT NULL,
                category TEXT NOT NULL,
                label TEXT NOT NULL,
                assigned INTEGER NOT NULL DEFAULT 0,
                returned INTEGER NOT NULL DEFAULT 0,
                returned_at TEXT,
                return_condition TEXT,
                notes TEXT,
                details_json TEXT,
                FOREIGN KEY(form_id) REFERENCES dotation_forms(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS persons (
                id TEXT PRIMARY KEY,
                nom TEXT NOT NULL,
                prenom TEXT NOT NULL,
                qualite TEXT NOT NULL,
                service TEXT,
                fonction TEXT,
                mandat TEXT,
                date_arrivee TEXT,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS onboarding_dossiers (
                id TEXT PRIMARY KEY,
                person_id TEXT NOT NULL,
                dossier_type TEXT NOT NULL DEFAULT 'arrivee',
                status TEXT NOT NULL DEFAULT 'a_preparer',
                assigned_at TEXT,
                notes TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(person_id) REFERENCES persons(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS audit_events (
                id TEXT PRIMARY KEY,
                dossier_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                event_label TEXT NOT NULL,
                actor TEXT,
                details_json TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(dossier_id) REFERENCES onboarding_dossiers(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS app_logs (
                id TEXT PRIMARY KEY,
                actor TEXT,
                scope TEXT NOT NULL,
                action_type TEXT NOT NULL,
                action_label TEXT NOT NULL,
                target_type TEXT,
                target_id TEXT,
                details_json TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS deleted_items (
                id TEXT PRIMARY KEY,
                item_type TEXT NOT NULL,
                item_key TEXT NOT NULL,
                item_label TEXT,
                payload_json TEXT NOT NULL,
                deleted_by TEXT,
                deleted_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS resource_catalog (
                id TEXT PRIMARY KEY,
                code TEXT NOT NULL UNIQUE,
                label TEXT NOT NULL,
                description TEXT,
                category TEXT NOT NULL,
                issuer_service TEXT,
                requires_return INTEGER NOT NULL DEFAULT 1,
                has_assignment_date INTEGER NOT NULL DEFAULT 1,
                has_assignment_condition INTEGER NOT NULL DEFAULT 0,
                has_assignment_notes INTEGER NOT NULL DEFAULT 1,
                display_order INTEGER NOT NULL DEFAULT 100,
                trigger_key TEXT,
                field_schema_json TEXT,
                is_active INTEGER NOT NULL DEFAULT 1,
                is_builtin INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS service_catalog (
                id TEXT PRIMARY KEY,
                label TEXT NOT NULL UNIQUE,
                is_active INTEGER NOT NULL DEFAULT 1,
                is_builtin INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS app_settings (
                setting_key TEXT PRIMARY KEY,
                setting_value TEXT,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS field_suggestions (
                id TEXT PRIMARY KEY,
                field_key TEXT NOT NULL,
                value TEXT NOT NULL,
                service TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                UNIQUE(field_key, value, service)
            );

            CREATE TABLE IF NOT EXISTS signature_links (
                id TEXT PRIMARY KEY,
                form_id TEXT NOT NULL,
                link_type TEXT NOT NULL DEFAULT 'assignment',
                token TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL DEFAULT 'active',
                created_by TEXT,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                used_at TEXT,
                revoked_at TEXT,
                revoked_by TEXT,
                last_opened_at TEXT,
                last_opened_ip TEXT,
                notes TEXT,
                FOREIGN KEY(form_id) REFERENCES dotation_forms(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_dotation_forms_updated_at
                ON dotation_forms(updated_at DESC);
            CREATE INDEX IF NOT EXISTS idx_dotation_forms_status
                ON dotation_forms(status);

            CREATE TABLE IF NOT EXISTS signature_views (
                id TEXT PRIMARY KEY,
                form_id TEXT NOT NULL,
                username TEXT,
                viewed_at TEXT NOT NULL,
                ip_address TEXT,
                user_agent TEXT,
                FOREIGN KEY(form_id) REFERENCES dotation_forms(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS dotation_item_selections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                form_id TEXT NOT NULL,
                item_id INTEGER NOT NULL,
                assigned_at TEXT,
                returned_at TEXT,
                returned_status TEXT,
                notes TEXT,
                FOREIGN KEY(form_id) REFERENCES dotation_forms(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_dotation_item_selections_form
                ON dotation_item_selections(form_id, returned_at);
            """
        )
        ensure_column(connection, "dotation_forms", "dossier_id", "dossier_id TEXT")
        ensure_column(connection, "dotation_forms", "dossier_type", "dossier_type TEXT")
        ensure_column(connection, "onboarding_dossiers", "dossier_type", "dossier_type TEXT NOT NULL DEFAULT 'arrivee'")
        ensure_column(connection, "resource_catalog", "description", "description TEXT")
        ensure_column(connection, "resource_catalog", "field_schema_json", "field_schema_json TEXT")
        ensure_column(connection, "resource_catalog", "has_assignment_date", "has_assignment_date INTEGER NOT NULL DEFAULT 1")
        ensure_column(connection, "resource_catalog", "has_assignment_condition", "has_assignment_condition INTEGER NOT NULL DEFAULT 0")
        ensure_column(connection, "resource_catalog", "has_assignment_notes", "has_assignment_notes INTEGER NOT NULL DEFAULT 1")
        ensure_column(connection, "resource_catalog", "display_order", "display_order INTEGER NOT NULL DEFAULT 100")
        # Mode de suivi (unit / none / access) choisi par l'assistant de creation ; vide = automatique.
        ensure_column(connection, "resource_catalog", "tracking_mode", "tracking_mode TEXT NOT NULL DEFAULT ''")
        connection.execute(
            """
            UPDATE resource_catalog
            SET has_assignment_date = COALESCE(has_assignment_date, 1),
                has_assignment_condition = CASE
                    WHEN category = 'immatériel' THEN 0
                    WHEN category = 'immateriel' THEN COALESCE(has_assignment_condition, 0)
                    ELSE COALESCE(has_assignment_condition, 1)
                END,
                has_assignment_notes = COALESCE(has_assignment_notes, 1),
                display_order = COALESCE(display_order, 100)
            """
        )
        ensure_column(connection, "signature_links", "link_type", "link_type TEXT NOT NULL DEFAULT 'assignment'")
        ensure_column(connection, "app_logs", "target_label", "target_label TEXT")
        ensure_column(connection, "dotation_forms", "source_form_id", "source_form_id TEXT")
        ensure_column(connection, "dotation_items", "resource_type", "resource_type TEXT")
        ensure_column(connection, "dotation_items", "serial_number", "serial_number TEXT")
        seed_reference_catalogs(connection)
        seed_service_catalog(connection)
        seed_app_settings(connection)
        # Corrections de donnees historiques, toutes idempotentes : l'echec de l'une (donnee atypique d'un client) est consigne mais
        # n'empeche JAMAIS l'application de demarrer ni les suivantes de s'appliquer.
        for _step in (migrate_forms_to_dossiers, migrate_suggest_flags, migrate_builtin_resource_schemas, migrate_builtin_resource_flags,
                      migrate_builtin_issuer_service, migrate_builtin_display_order, migrate_telephone_imei_field,
                      migrate_missing_builtin_resources, migrate_cartes_visite_quantite, migrate_field_suggestions_from_history):
            try:
                _step(connection)
            except Exception as _exc:  # noqa: BLE001
                import logging as _logging
                _logging.getLogger(__name__).error("Etape de demarrage %s en echec (ignoree) : %s", _step.__name__, _exc)
                print(f"[demarrage] {_step.__name__} ignoree : {_exc}")
        from migrations import run_pending_migrations
        run_pending_migrations(connection)  # migrations numerotees (identifiants de champs...), copie de securite avant
        try:
            from models.service_tasks import purge_orphans
            from models.followup import purge_orphans as purge_mobility_checks
            purge_mobility_checks(connection)
            purge_orphans(connection)  # « Fait » d'un dossier supprime (la table existe apres la migration 10)
        except Exception as _exc:  # noqa: BLE001 - jamais bloquant au demarrage
            print(f"[demarrage] purge des taches orphelines ignoree : {_exc}")
        # Parc : tables d'unites et de journal ; reprise unique de l'historique existant (idempotente).
        from models.units import backfill_units, ensure_units_schema
        ensure_units_schema(connection)
        if connection.execute("SELECT COUNT(*) FROM resource_units").fetchone()[0] == 0:
            backfill_units(connection)
        from models.units import resync_all_units_once
        resync_all_units_once(connection)  # objets saisis avec d'anciens noms de champs (une seule fois)
        # Stocks par quantite : table de mouvements ; alimentation depuis les dossiers signes (idempotente).
        from models.stock import ensure_stock_schema, stock_resource_config, sync_stock_for_form
        ensure_stock_schema(connection)
        _stock_config = stock_resource_config(connection)
        if _stock_config:
            for _row in connection.execute("SELECT id FROM dotation_forms").fetchall():
                try:
                    sync_stock_for_form(connection, _row["id"], _stock_config)
                except Exception as _exc:  # noqa: BLE001 - un dossier atypique ne doit jamais empecher le demarrage
                    print(f"[stock] dossier {_row['id']} ignore au demarrage : {_exc}")
        # (le controle de sante n'est plus lance ici : trop couteux sur une grosse base, il tourne en arriere-plan apres le demarrage)
        from models.settings import get_app_settings
        from models.units_extra import anonymize_old_holders
        anonymize_old_holders(connection, int(get_app_settings(connection).get("parc_retention_years") or 5))
        # Migration auto depuis users.json vers users.db (voir init_users_db)






_init_lock = single_instance_lock("init", wait_seconds=120)  # un seul worker initialise a la fois (les autres attendent puis rejouent, ce qui est rapide)
try:
    init_db()
    init_users_db()
finally:
    if _init_lock:
        _init_lock.close()
try:  # controle de sante quotidien (APP_HEALTH_INTERVAL_HOURS=0 pour le desactiver)
    from models.health import start_daily_health_check
    start_daily_health_check(float(os.environ.get("APP_HEALTH_INTERVAL_HOURS", "24") or 0))
except Exception as _exc:  # noqa: BLE001
    print(f"[sante] controle quotidien non demarre : {_exc}")


if __name__ == "__main__":
    init_db()
    init_users_db()
    debug_mode = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host="0.0.0.0", port=5000, debug=debug_mode)
