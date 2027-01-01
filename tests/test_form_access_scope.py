"""Confidentialité et droits sur les dossiers : portée masquée (lecture ET écriture), cloisonnement par service sur toutes
les routes d'un dossier, « créer » ne permet pas de modifier. Base temporaire (tests/conftest.py)."""
import json
import time

import bcrypt
import pytest

from app import app
from auth import create_user, delete_user
from database import get_db, get_users_db
from models import notifications as notif

H = {"X-CSRF-Token": "jeton"}
PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
ALL = ["forms.read_list", "forms.read_detail", "forms.create", "forms.edit", "forms.restitution", "forms.adjust",
       "forms.export", "forms.delete"]


def uid():
    return str(time.time_ns())


@pytest.fixture(autouse=True)
def sans_limiteur_de_creation(monkeypatch):
    monkeypatch.setattr("auth._is_api_rate_limited", lambda *args, **kwargs: False)


def client_for(user):
    client = app.test_client()
    with client.session_transaction() as s:
        s["user"] = user
        s["csrf_token"] = "jeton"
    return client


@pytest.fixture
def compte():
    """Fabrique de comptes avec un groupe sur mesure ; tout est supprimé à la fin."""
    created = []

    def make(permissions, scope="full", service=""):
        name = f"acces_{uid()}"
        assert create_user(name, bcrypt.hashpw(b"Mot-2-Passe-Acces1!", bcrypt.gensalt(4)).decode(), [])
        with get_users_db() as users:
            users.execute("INSERT INTO groups (key, label, description, permissions_json, data_scope, created_at, updated_at) "
                          "VALUES (?,?,'',?,?,'x','x')", (name, name, json.dumps(permissions), scope))
            users.execute("INSERT INTO user_groups (username, group_key) VALUES (?,?)", (name, name))
            users.execute("UPDATE users SET service = ? WHERE username = ?", (service, name))
        created.append(name)
        return name, client_for(name)

    yield make
    for name in created:
        with get_users_db() as users:
            users.execute("DELETE FROM user_groups WHERE group_key = ?", (name,))
            users.execute("DELETE FROM groups WHERE key = ?", (name,))
        delete_user(name)


def body(nom, service="DRH", code="badge", active=True, meta=None):
    return {"dossier": {"type": "arrivee"},
            "beneficiaire": {"nom": nom, "prenom": "Camille", "qualite": "agent", "service": service},
            "resources": {"additional": [{"id": 1, "code": code, "label": "Badge", "category": "materiel", "requiresReturn": True,
                                          "selected": True, "fields": {}, "details": "Détail"}]},
            "validation": {"signatureDataUrl": PNG if active else "", "rgpdAccepted": active},
            "workflow": {"status": "active" if active else "draft"}, "meta": meta or {}}


def create(client, *args, **kwargs):
    response = client.post("/api/forms", json=body(*args, **kwargs), headers=H)
    assert response.status_code == 201, response.get_data(as_text=True)[:300]
    return response.get_json()["summary"]


def stored(form_id):
    with get_db() as connection:
        return json.loads(connection.execute("SELECT payload_json FROM dotation_forms WHERE id = ?", (form_id,)).fetchone()[0])


# ---- portée masquée ------------------------------------------------------------------------------------------------------

def test_un_profil_masque_ne_recoit_ni_nom_reel_ni_signature(compte):
    nom = f"SECRET{uid()}"
    summary = create(client_for("admin"), nom)
    _, masked = compte(ALL + ["forms.view_all"], "masked")
    for response in (masked.get("/api/forms"), masked.get(f"/api/forms/{summary['id']}")):
        text = response.get_data(as_text=True)
        assert response.status_code == 200 and summary["id"] in text
        assert nom not in text and PNG not in text
    # une portée complète continue de recevoir les vraies valeurs
    assert nom in client_for("admin").get("/api/forms").get_data(as_text=True)


def test_la_recherche_d_un_profil_masque_ne_confirme_pas_un_nom(compte):
    nom = f"CHERCHE{uid()}"
    create(client_for("admin"), nom)
    _, masked = compte(ALL + ["forms.view_all"], "masked")
    assert masked.get(f"/api/forms?search={nom}").get_json() == []
    assert len(client_for("admin").get(f"/api/forms?search={nom}").get_json()) == 1


def test_un_profil_masque_ne_peut_pas_ecraser_une_personne(compte):
    nom = f"PERSONNE{uid()}"
    summary = create(client_for("admin"), nom)
    _, masked = compte(ALL + ["forms.view_all"], "masked")
    response = masked.post("/api/forms", json=body("P***E", meta={"personId": summary["personId"]}), headers=H)
    assert (response.status_code, response.get_json()) == (403, {"error": "masked_scope_read_only"})
    with get_db() as connection:
        assert connection.execute("SELECT nom FROM persons WHERE id = ?", (summary["personId"],)).fetchone()[0] == nom
    create(masked, f"NOUVEAU{uid()}")  # une personne nouvelle reste possible


@pytest.mark.parametrize("method,suffix", [("patch", "restitution"), ("post", "restitution-phase1-validate"), ("post", "restitution-phase1-unlock")])
def test_un_profil_masque_ne_peut_pas_reecrire_un_dossier_par_la_restitution(compte, method, suffix):
    nom = f"RESTIT{uid()}"
    summary = create(client_for("admin"), nom)
    _, masked = compte(ALL + ["forms.view_all"], "masked")
    response = getattr(masked, method)(f"/api/forms/{summary['id']}/{suffix}", json={"returnedAt": "2026-12-01"}, headers=H)
    assert response.status_code == 403
    data = stored(summary["id"])
    assert data["beneficiaire"]["nom"] == nom and data["validation"]["signatureDataUrl"] == PNG


def test_signer_un_lien_public_depuis_une_session_masquee_garde_les_vraies_valeurs(compte):
    nom = f"LIEN{uid()}"
    admin = client_for("admin")
    summary = create(admin, nom, active=False)
    link = admin.post(f"/api/forms/{summary['id']}/signature-link", json={}, headers=H)
    assert link.status_code == 201, link.get_json()
    token = link.get_json()["link"]["url"].rstrip("/").split("/")[-1].split("token=")[-1]
    _, masked = compte(ALL + ["forms.view_all"], "masked")
    response = masked.post(f"/api/signature/{token}/submit", json={"signatureDataUrl": PNG, "rgpdAccepted": True}, headers=H)
    assert response.status_code == 200, response.get_json()
    assert stored(summary["id"])["beneficiaire"]["nom"] == nom


# ---- créer n'est pas modifier ----------------------------------------------------------------------------------------------

def test_la_creation_ne_peut_pas_modifier_un_dossier_existant(compte):
    nom = f"EXISTANT{uid()}"
    summary = create(client_for("admin"), nom, active=False)
    _, creator = compte(["forms.read_list", "forms.read_detail", "forms.create", "forms.view_all"])
    response = creator.post("/api/forms", json=body("PIRATE", active=False, meta={"id": summary["id"]}), headers=H)
    assert (response.status_code, response.get_json()) == (409, {"error": "form_exists"})
    assert stored(summary["id"])["beneficiaire"]["nom"] == nom


# ---- cloisonnement par service -----------------------------------------------------------------------------------------------

ROUTES = [("get", ""), ("put", ""), ("delete", ""), ("post", "/reopen"), ("patch", "/restitution"), ("patch", "/ajustement"),
          ("get", "/pdf"), ("get", "/restitution-pdf"), ("get", "/retrait-items"), ("get", "/service-tasks"),
          ("get", "/signature-link"), ("post", "/signature-link"), ("post", "/restitution-phase1-validate"), ("get", "/signature/view")]


@pytest.mark.parametrize("method,suffix", ROUTES)
def test_un_dossier_d_un_autre_service_est_introuvable(compte, method, suffix):
    nom = f"AUTRE{uid()}"
    summary = create(client_for("admin"), nom, service="Voirie")
    _, limited = compte(ALL, service="DRH")
    kwargs = {} if method == "get" else {"json": {}, "headers": H}
    response = getattr(limited, method)(f"/api/forms/{summary['id']}{suffix}", **kwargs)
    assert (response.status_code, response.get_json()) == (404, {"error": "not_found"})
    assert stored(summary["id"])["beneficiaire"]["nom"] == nom


def test_les_acces_normaux_sont_conserves(compte):
    admin = client_for("admin")
    drh, voirie = create(admin, f"DRH{uid()}"), create(admin, f"VOIRIE{uid()}", service="Voirie")
    _, limited = compte(ALL, service="DRH")
    assert limited.get(f"/api/forms/{drh['id']}").status_code == 200
    assert compte(ALL + ["forms.view_all"], service="DRH")[1].get(f"/api/forms/{voirie['id']}").status_code == 200
    assert compte(ALL)[1].get(f"/api/forms/{voirie['id']}").status_code == 200  # compte sans service : comme la liste


def test_le_createur_garde_l_acces_a_un_dossier_saisi_pour_un_autre_service(compte):
    _, limited = compte(ALL, service="DRH")
    summary = create(limited, f"CREE{uid()}", service="Voirie", active=False)
    assert limited.get(f"/api/forms/{summary['id']}").status_code == 200
    updated = limited.put(f"/api/forms/{summary['id']}", json=body("SUITE", service="Voirie", active=False), headers=H)
    assert updated.status_code == 200


def test_le_titulaire_d_une_ressource_du_dossier_peut_l_ouvrir(compte):
    name, limited = compte(ALL, service="DRH")
    mark = uid()
    with get_db() as c:
        c.execute("INSERT INTO service_catalog (id, label, is_active, is_builtin, created_at, updated_at) VALUES (?,?,1,0,'x','x')", (f"svc{mark}", f"Info {mark}"))
        c.execute("INSERT INTO service_referents (service_id, username, created_at) VALUES (?,?,'x')", (f"svc{mark}", name))
        c.execute("INSERT INTO resource_catalog (id, code, label, category, issuer_service, created_at, updated_at) VALUES (?,?,?,'materiel',?,'x','x')",
                  (f"res{mark}", f"code{mark}", "Clé", f"Info {mark}"))
    notif.clear_cache()
    summary = create(client_for("admin"), f"TACHE{uid()}", service="Voirie", code=f"code{mark}")
    assert limited.get(f"/api/forms/{summary['id']}").status_code == 200


def test_les_exports_suivent_le_cloisonnement(compte):
    nom = f"EXPORT{uid()}"
    summary = create(client_for("admin"), nom, service="Voirie")
    _, limited = compte(ALL, service="DRH")
    assert nom not in limited.get("/api/forms/export").get_data(as_text=True)
    assert nom in client_for("admin").get("/api/forms/export").get_data(as_text=True)
    assert limited.post("/api/forms/export-pdf-batch", json={"ids": [summary["id"]]}, headers=H).status_code == 404
