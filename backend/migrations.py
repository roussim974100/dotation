"""Migrations numerotees de la base principale.

Chaque migration est appliquee UNE fois, dans l'ordre, et enregistree dans `schema_migrations` (et `PRAGMA user_version`).
Avant d'appliquer des migrations en attente sur une base qui contient deja des dossiers, une copie de securite coherente
(API de sauvegarde SQLite, fiable en mode WAL) est faite dans <DATA_DIR>/db_backups. Les migrations sont idempotentes.
Les anciennes migrations « migrate_* » d'app.py restent en place (elles sont deja idempotentes) ; les nouvelles evolutions
de schema passent ici."""
import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone

from config import DATA_DIR, DB_PATH


def field_id_for(resource_code, key):
    """Identifiant deterministe d'un champ existant (le meme partout, meme apres restauration d'une sauvegarde)."""
    return "fld_" + hashlib.sha1(f"{resource_code}:{key}".encode("utf-8")).hexdigest()[:12]


def _m_baseline(connection):
    """Etat de depart : rien a faire, pose le point de reference du numero de version."""


def _m_field_ids(connection):
    """Chaque champ de chaque ressource recoit un identifiant interne immuable (`id`), independant de sa cle et de son libelle."""
    for row in connection.execute("SELECT id, code, field_schema_json FROM resource_catalog").fetchall():
        try:
            schema = json.loads(row["field_schema_json"] or "[]")
        except (TypeError, ValueError):
            continue
        if not isinstance(schema, list):
            continue
        changed = False
        for field in schema:
            if isinstance(field, dict) and field.get("key") and not field.get("id"):
                field["id"] = field_id_for(row["code"], field["key"])
                changed = True
        if changed:
            connection.execute("UPDATE resource_catalog SET field_schema_json = ? WHERE id = ?", (json.dumps(schema, ensure_ascii=False), row["id"]))


def _m_field_roles(connection):
    """Pose explicitement le role (identifiant / quantite / variante) que le code deduisait jusqu'ici des NOMS de cle : le comportement
    existant est ffige, puis ne depend plus des noms (renommer un champ ne change plus le calcul des stocks)."""
    from models.inventory import resolve_identifier_key
    from models.resource_rules import effective_tracking_mode
    from models.stock import QUANTITY_KEYS, VARIANT_KEYS
    columns = {r[1] for r in connection.execute("PRAGMA table_info(resource_catalog)").fetchall()}
    if not {"category", "tracking_mode", "field_schema_json"} <= columns:
        return  # base tres ancienne / incomplete : rien a figer
    for row in connection.execute("SELECT id, category, tracking_mode, field_schema_json FROM resource_catalog").fetchall():
        try:
            schema = json.loads(row["field_schema_json"] or "[]")
        except (TypeError, ValueError):
            continue
        if not isinstance(schema, list):
            continue
        mode = effective_tracking_mode(row["tracking_mode"], row["category"], schema)
        changed = False

        def assign(key, role):
            nonlocal changed
            if not key or any(isinstance(f, dict) and f.get("role") == role for f in schema):
                return
            for field in schema:
                if isinstance(field, dict) and field.get("key") == key and not field.get("role"):
                    field["role"] = role
                    field[role] = True
                    changed = True

        if mode == "unit":
            assign(resolve_identifier_key(schema), "identifier")
        elif mode == "quantity":
            keys = [f.get("key") for f in schema if isinstance(f, dict)]
            assign(next((k for k in keys if k in QUANTITY_KEYS), None), "quantity")
            assign(next((k for k in keys if k in VARIANT_KEYS), None), "variant")
        if changed:
            connection.execute("UPDATE resource_catalog SET field_schema_json = ? WHERE id = ?", (json.dumps(schema, ensure_ascii=False), row["id"]))


def _m_person_id_column(connection):
    """Colonne `person_id` (identifiant de personne stable) sur dotation_forms, pour retrouver directement les dossiers
    d'une meme personne sans passer par onboarding_dossiers. `sync_person_and_dossier` (models/dossier.py) calcule deja
    ce person_id a chaque enregistrement et l'ecrit dans payload_json (meta.personId) depuis longtemps : cette migration
    ne fait qu'exposer cette valeur DEJA CONNUE dans une colonne interrogeable, elle ne devine ni ne fusionne rien."""
    columns = {r[1] for r in connection.execute("PRAGMA table_info(dotation_forms)").fetchall()}
    if "person_id" not in columns:
        connection.execute("ALTER TABLE dotation_forms ADD COLUMN person_id TEXT")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_dotation_forms_person ON dotation_forms (person_id)")
    if "payload_json" not in columns:
        return  # schema minimal/incomplet (tests, base tres ancienne) : rien a retrouver
    for row in connection.execute("SELECT id, payload_json FROM dotation_forms WHERE person_id IS NULL").fetchall():
        try:
            payload = json.loads(row["payload_json"] or "{}")
        except (TypeError, ValueError):
            continue
        person_id = payload.get("meta", {}).get("personId") if isinstance(payload, dict) else None
        if person_id:
            connection.execute("UPDATE dotation_forms SET person_id = ? WHERE id = ?", (person_id, row["id"]))


INDEXES = (
    ("idx_dotation_items_form_key", "dotation_items", "form_id, item_key"),
    ("idx_dotation_forms_status_updated", "dotation_forms", "status, updated_at"),
    ("idx_dotation_forms_dossier", "dotation_forms", "dossier_id"),
    ("idx_dotation_forms_source", "dotation_forms", "source_form_id"),
    ("idx_stock_movements_resource", "resource_stock_movements", "resource_code, variant"),
    ("idx_stock_movements_form", "resource_stock_movements", "form_id"),
    ("idx_units_resource", "resource_units", "resource_code"),
    ("idx_units_holder_form", "resource_units", "holder_form_id"),
    ("idx_app_logs_created", "app_logs", "created_at"),
)


def _m_indexes(connection):
    """Index manquants sur les colonnes de jointure et de tri (sans eux, les listes, la sante et les restitutions ralentissent au
    carre avec le nombre de dossiers). Additif et idempotent ; un index dont la table ou la colonne n'existe pas est ignore."""
    for name, table, columns in INDEXES:
        try:
            connection.execute(f"CREATE INDEX IF NOT EXISTS {name} ON {table} ({columns})")
        except sqlite3.OperationalError:
            continue


def _m_mask_login_failed_identifiers(connection):
    """Un echec de connexion journalisait l'identifiant tape tel quel : un mot de passe saisi par erreur dans ce champ restait
    lisible dans le journal d'administration. Masque, dans les entrees deja enregistrees, tout identifiant qui ne correspond
    a aucun compte existant. Idempotente ; sans aucune entree concernee, ne touche pas a la base des comptes."""
    try:
        rows = connection.execute("SELECT id, target_id, target_label, details_json FROM app_logs WHERE action_type = 'login_failed'").fetchall()
    except sqlite3.OperationalError:  # base tres ancienne, sans journaux : rien a masquer
        return
    if not rows:
        return
    from config import DB_USERS_PATH
    if not os.path.exists(DB_USERS_PATH):
        raise RuntimeError("base des comptes introuvable : masquage des identifiants reporte")
    users_connection = sqlite3.connect(f"file:{DB_USERS_PATH}?mode=ro", uri=True)
    try:
        known = {row[0] for row in users_connection.execute("SELECT username FROM users").fetchall()}
    finally:
        users_connection.close()
    unknown_label = "(identifiant inconnu)"
    for row in rows:
        try:
            details = json.loads(row["details_json"] or "{}")
        except (TypeError, ValueError):
            details = {}
        typed = details.get("identifiant_tente", row["target_id"])
        if typed in known or typed in ("(vide)", unknown_label, None):
            continue
        details["identifiant_tente"] = unknown_label
        label = unknown_label if row["target_label"] == row["target_id"] and row["target_label"] else row["target_label"]
        connection.execute(
            "UPDATE app_logs SET target_id = ?, target_label = ?, details_json = ? WHERE id = ?",
            (unknown_label, label, json.dumps(details, ensure_ascii=False), row["id"]),
        )


def _m_resync_retrait_sources(connection):
    """Rattrapage du bug corrige en 3.60.1 : un retrait fait via un dossier « mise a jour » modifiait le dossier SOURCE sans
    resynchroniser le parc ni le stock, si bien qu'un objet rendu restait affiche comme detenu. Rejoue la synchronisation
    (idempotente, dedupliquee) de chaque dossier source deja concerne. Un dossier en echec est ignore et journalise : il ne
    doit jamais empecher le demarrage ni les migrations suivantes."""
    try:
        sources = [row[0] for row in connection.execute(
            "SELECT DISTINCT source_form_id FROM dotation_forms WHERE dossier_type = 'mise_a_jour' AND source_form_id IS NOT NULL "
            "AND source_form_id != '' AND source_form_id IN (SELECT id FROM dotation_forms)").fetchall()]
    except sqlite3.OperationalError:  # base tres ancienne (colonnes absentes) : rien a rattraper
        return
    if not sources:
        return
    import logging
    from models.stock import sync_stock_for_form
    from models.units import sync_units_for_form, unit_identifier_keys
    # Pas de ensure_units_schema ici : il utilise executescript, qui VALIDE la transaction en cours et detruit le point de
    # sauvegarde (SAVEPOINT) du lanceur de migrations. Sans les tables du parc, il n'y a rien a rattraper.
    existing = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
    if not {"resource_units", "resource_unit_events"} <= existing:
        return
    try:
        keys = unit_identifier_keys(connection)
    except sqlite3.OperationalError:
        return
    for form_id in sources:
        try:
            sync_units_for_form(connection, form_id, keys)
            sync_stock_for_form(connection, form_id)
        except Exception as error:  # noqa: BLE001
            logging.getLogger(__name__).warning("Rattrapage des retraits : dossier %s ignore (%s)", form_id, error)


def _m_recompute_stuck_reservations(connection):
    """Rattrapage du bug corrige en 3.66.1 (models/units.py, derive_state) : un dossier de regularisation ("sortie",
    attribution retrodatee) produit un evenement "reserve" date APRES son "assigned" ; la reservation de ce dossier
    n'etait alors jamais levee, meme apres restitution, et l'objet restait affiche "reserve" pour toujours (constate
    en production : un ordinateur restitue n'etait plus jamais propose pour une reattribution). Rejoue le calcul de
    statut de chaque unite a partir de ses evenements deja enregistres (recompute_unit, idempotent) : ne modifie
    aucun evenement, seulement le statut derive. Une unite en echec est ignoree et journalisee."""
    existing = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
    if "resource_units" not in existing:
        return
    import logging
    from models.units import recompute_unit
    unit_ids = [row[0] for row in connection.execute("SELECT id FROM resource_units").fetchall()]
    for unit_id in unit_ids:
        try:
            recompute_unit(connection, unit_id)
        except Exception as error:  # noqa: BLE001
            logging.getLogger(__name__).warning("Rattrapage des reservations bloquees : unite %s ignoree (%s)", unit_id, error)


def _m_service_referents(connection):
    """3.68 (notifications) : chaque service du catalogue porte une liste de comptes titulaires (`service_referents`) ;
    la table ne contient que des noms de comptes (users.db) : un compte supprime ou desactive est ignore a la lecture.
    Rattache aussi les ressources dont le « service emetteur » ne differe d'un service du catalogue que par la casse, les
    accents ou les espaces : le texte est ramene au libelle exact du catalogue (le lien ressource -> service est ce libelle).
    Les autres (« Informatique » alors que le service s'appelle « DSI »...) ne sont PAS devinees : elles deviennent une
    tache pour les administrateurs (models/notifications.py), qui choisissent."""
    connection.execute(
        "CREATE TABLE IF NOT EXISTS service_referents ("
        "service_id TEXT NOT NULL, username TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY (service_id, username))"
    )
    connection.execute("CREATE INDEX IF NOT EXISTS idx_service_referents_user ON service_referents (username)")
    existing = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
    if not {"resource_catalog", "service_catalog"} <= existing:
        return
    from models.notifications import normalize_label
    labels = {normalize_label(row[0]): row[0] for row in connection.execute("SELECT label FROM service_catalog WHERE is_active = 1")}
    for resource_id, issuer in connection.execute("SELECT id, issuer_service FROM resource_catalog").fetchall():
        exact = labels.get(normalize_label(issuer))
        if exact and exact != issuer:
            connection.execute("UPDATE resource_catalog SET issuer_service = ? WHERE id = ?", (exact, resource_id))


def _m_service_tasks(connection):
    """3.70 (notifications, lot 2) : « Fait » des taches de service (qui, quand) ; l'existant est considere comme traite
    (models/service_tasks.baseline_existing) pour ne pas transformer l'historique en taches."""
    connection.execute(
        "CREATE TABLE IF NOT EXISTS service_task_done ("
        "kind TEXT NOT NULL, form_id TEXT NOT NULL, item_key TEXT NOT NULL, done_at TEXT NOT NULL, done_by TEXT, note TEXT, "
        "PRIMARY KEY (kind, form_id, item_key))"
    )
    existing = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
    if {"dotation_items", "dotation_forms"} <= existing:
        from models.service_tasks import baseline_existing
        baseline_existing(connection)


def _m_mobility_checks(connection):
    """Controle ouvert par un changement de service : une ligne par ressource conservee, avec sa reponse (models/followup.py).
    Les changements de service anterieurs ne sont pas repris."""
    connection.execute(
        "CREATE TABLE IF NOT EXISTS mobility_checks ("
        "id TEXT PRIMARY KEY, form_id TEXT NOT NULL, from_service TEXT, to_service TEXT, created_at TEXT NOT NULL, created_by TEXT)")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_mobility_checks_form ON mobility_checks(form_id)")
    connection.execute(
        "CREATE TABLE IF NOT EXISTS mobility_check_items ("
        "check_id TEXT NOT NULL, item_key TEXT NOT NULL, label TEXT, decision TEXT, note TEXT, decided_at TEXT, decided_by TEXT, "
        "done_at TEXT, done_by TEXT, PRIMARY KEY (check_id, item_key))")


MIGRATIONS = [
    (1, "baseline", _m_baseline),
    (2, "identifiants_de_champs", _m_field_ids),
    (3, "roles_de_champs", _m_field_roles),
    (4, "index_de_performance", _m_indexes),
    (5, "identifiant_de_personne", _m_person_id_column),
    (6, "masquer_identifiants_de_connexion", _m_mask_login_failed_identifiers),
    (7, "rattrapage_retraits_dossiers_sources", _m_resync_retrait_sources),
    (8, "rattrapage_reservations_bloquees", _m_recompute_stuck_reservations),
    (9, "titulaires_de_service", _m_service_referents),
    (10, "taches_de_service", _m_service_tasks),
    (11, "controles_de_mobilite", _m_mobility_checks),
]


def _has_data(connection):
    try:
        return connection.execute("SELECT COUNT(*) FROM dotation_forms").fetchone()[0] > 0
    except sqlite3.Error:
        return False


class DatabaseTooNewError(RuntimeError):
    """La base a ete migree par une version PLUS RECENTE de l'application : demarrer risquerait de l'abimer."""


def purge_old_safety_copies(directory, keep=5):
    """Ne garde que les `keep` copies de securite les plus recentes de chaque famille (evite le disque plein a terme)."""
    import glob
    for pattern in ("dotation_avant_migration_*.db", "dotation_avant_reparation_champs_*.db"):
        files = sorted(glob.glob(os.path.join(directory, pattern)), key=os.path.getmtime, reverse=True)
        for old in files[keep:]:
            try:
                os.unlink(old)
            except OSError:
                pass


def _safety_copy(connection, version):
    try:
        return _safety_copy_unchecked(connection, version)
    except (OSError, sqlite3.Error) as error:
        # Pas de copie possible (droits, disque plein) : on le dit tres clairement, mais la migration, additive et idempotente, continue.
        import logging
        logging.getLogger(__name__).error("Copie de securite avant migration IMPOSSIBLE (%s) : migration poursuivie sans copie", error)
        return None


def _safety_copy_unchecked(connection, version):
    file_path = next((row[2] for row in connection.execute("PRAGMA database_list").fetchall() if row[1] == "main"), "") or DB_PATH
    if not file_path or not os.path.exists(file_path):
        return None
    directory = os.path.join(os.path.dirname(file_path) or DATA_DIR, "db_backups")
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, f"dotation_avant_migration_{version}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.db")
    import shutil
    free = shutil.disk_usage(directory).free
    if free < 2 * os.path.getsize(file_path):
        raise OSError(f"espace disque insuffisant ({free // (1024 * 1024)} Mo libres)")
    source = sqlite3.connect(file_path)
    target = sqlite3.connect(path)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()
    purge_old_safety_copies(directory)
    return path


def run_pending_migrations(connection):
    """Applique les migrations en attente. Renvoie la liste des numeros appliques."""
    connection.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)")
    done = {row[0] for row in connection.execute("SELECT version FROM schema_migrations").fetchall()}
    newest_known = max(m[0] for m in MIGRATIONS)
    if done and max(done) > newest_known:
        raise DatabaseTooNewError(
            f"Cette base a ete migree par une version plus recente de l'application (schema {max(done)}, cette version connait {newest_known}). "
            "Mettez l'application a jour, ou restaurez une sauvegarde compatible : demarrer avec cette version risquerait d'abimer les donnees.")
    pending = [m for m in MIGRATIONS if m[0] not in done]
    if not pending:
        return []
    if _has_data(connection):
        connection.commit()
        _safety_copy(connection, pending[0][0])
    applied = []
    for version, name, function in pending:
        connection.execute("SAVEPOINT migration")
        try:
            function(connection)
            connection.execute("INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)", (version, name, datetime.now(timezone.utc).isoformat()))
            connection.execute("RELEASE SAVEPOINT migration")
        except Exception as error:  # noqa: BLE001 - une migration en echec ne doit jamais empecher l'application de demarrer
            connection.execute("ROLLBACK TO SAVEPOINT migration")
            connection.execute("RELEASE SAVEPOINT migration")
            import logging
            logging.getLogger(__name__).error("Migration %s (%s) en echec, annulee (elle sera retentee au prochain demarrage) : %s", version, name, error)
            print(f"[migration] {version} ({name}) annulee : {error}")
            break  # les suivantes dependent de l'ordre : on s'arrete la
        applied.append(version)
    if applied:
        connection.execute(f"PRAGMA user_version = {max(applied)}")
    return applied


def upgrade_after_restore():
    """Apres une restauration ou un import de base (souvent plus ancienne) : remet le schema a niveau (tables, colonnes,
    migrations numerotees) en rejouant l'initialisation idempotente de l'application. Sans cela, une base d'une version
    anterieure resterait en l'etat jusqu'au prochain redemarrage."""
    import sys
    for name in ("app", "__main__"):
        init = getattr(sys.modules.get(name), "init_db", None)
        if callable(init):
            init()
            return True
    return False
