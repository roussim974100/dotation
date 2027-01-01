"""Quatre défauts relevés par la relecture automatique de la 3.77.0 : restauration d'un dossier supprimé (périmètre, parc et
stock), fausses alertes du contrôle de santé, lien de signature d'un départ sans matériel. Base temporaire (conftest.py)."""
import json
import re

import pytest

from database import get_db
from models.health import unsynced_unit_assignments
from models.stock import release_stock_for_form, sync_stock_for_form
from test_form_access_scope import ALL, H, PNG, client_for, compte, create, sans_limiteur_de_creation, uid  # noqa: F401
from test_stock import add_form, add_item, add_manual_movement, db, on_hand  # noqa: F401


def resource(code="ordinateur", category="materiel", serial=""):
    fields = {"numeroSerie": serial} if serial else {}
    return {"id": code, "code": code, "label": code.capitalize(), "category": category, "requiresReturn": category == "materiel",
            "selected": True, "fieldSchema": [{"key": "numeroSerie", "label": "N° de série"}] if serial else [],
            "fields": fields, "details": "", "assignedAt": "2026-01-10"}


def create_with(client, *resources, active=True):
    response = client.post("/api/forms", headers=H, json={
        "dossier": {"type": "arrivee"}, "beneficiaire": {"nom": f"REPRISE{uid()}", "prenom": "Camille", "qualite": "agent", "service": "DRH"},
        "resources": {"additional": list(resources)}, "validation": {"signatureDataUrl": PNG if active else "", "rgpdAccepted": active},
        "workflow": {"status": "active" if active else "draft"}, "meta": {}})
    assert response.status_code == 201, response.get_data(as_text=True)[:300]
    return response.get_json()["summary"]["id"]


def unit(serial):
    with get_db() as connection:
        row = connection.execute("SELECT status, holder_form_id FROM resource_units WHERE identifier = ?", (serial,)).fetchone()
        return (row["status"], row["holder_form_id"])


def phase1(client, form_id):
    client.patch(f"/api/forms/{form_id}/restitution", headers=H, json={"returnedAt": "2027-01-01", "keepPending": True})
    assert client.post(f"/api/forms/{form_id}/restitution-phase1-validate", headers=H).status_code == 200


def delete(client, form_id):
    response = client.delete(f"/api/forms/{form_id}", headers=H)
    assert response.status_code == 200
    return response.get_json()["trash_id"]


# ---- restauration : parc et stock ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("route", ["/api/forms/trash/{}/restore", "/api/admin/trash/{}/restore"])
def test_restaurer_un_dossier_lui_rend_son_materiel_a_chaque_fois(route):
    admin, serial = client_for("admin"), f"SN{uid()}"
    form_id = create_with(admin, resource(serial=serial))
    assert unit(serial) == ("assigned", form_id)
    for _ in range(2):  # supprimer, annuler, supprimer de nouveau : chaque étape doit compter
        trash_id = delete(admin, form_id)
        assert unit(serial) == ("in_stock", None)
        assert admin.post(route.format(trash_id), headers=H).status_code == 200
        assert unit(serial) == ("assigned", form_id)
    # le matériel toujours détenu ne peut pas être donné à quelqu'un d'autre
    other = admin.post("/api/forms", headers=H, json={
        "dossier": {"type": "arrivee"}, "beneficiaire": {"nom": "AUTRE", "prenom": "X", "qualite": "agent", "service": "DRH"},
        "resources": {"additional": [resource(serial=serial)]}, "workflow": {"status": "active"}, "meta": {}})
    assert other.status_code == 409


def test_restaurer_un_brouillon_retablit_sa_reservation():
    admin, serial = client_for("admin"), f"SN{uid()}"
    form_id = create_with(admin, resource(serial=serial), active=False)
    for _ in range(2):
        assert unit(serial) == ("reserved", form_id)
        trash_id = delete(admin, form_id)
        assert unit(serial) == ("in_stock", None)
        assert admin.post(f"/api/forms/trash/{trash_id}/restore", headers=H).status_code == 200
    assert unit(serial) == ("reserved", form_id)


def test_restaurer_ne_reprend_pas_un_objet_rendu_entre_temps_par_un_autre():
    """Le matériel est passé par un autre dossier puis rendu : il est réellement en stock."""
    admin, serial = client_for("admin"), f"SN{uid()}"
    first = create_with(admin, resource(serial=serial))
    trash_id = delete(admin, first)
    second = create_with(admin, resource(serial=serial))
    with get_db() as connection:
        from models.units import _record, recompute_unit
        unit_id = connection.execute("SELECT id FROM resource_units WHERE identifier = ?", (serial,)).fetchone()[0]
        _record(connection, unit_id, "returned", "2099-01-01T00:00:00Z", f"returned:{second}", second)
        recompute_unit(connection, unit_id)
    assert admin.post(f"/api/forms/trash/{trash_id}/restore", headers=H).status_code == 200
    assert unit(serial) == ("in_stock", None)


def test_restaurer_un_dossier_ressort_la_quantite_du_stock(db):  # noqa: F811
    add_manual_movement(db, "veste", "receipt", 10, variant="M")
    add_form(db, "F1")
    add_item(db, "F1", quantity=4)
    sync_stock_for_form(db, "F1")
    for _ in range(2):
        assert on_hand(db) == 6
        release_stock_for_form(db, "F1")
        assert on_hand(db) == 10
        sync_stock_for_form(db, "F1")  # persist_form, à la restauration
        sync_stock_for_form(db, "F1")  # idempotent
    assert on_hand(db) == 6


# ---- restauration : périmètre ----------------------------------------------------------------------------------------------

def test_un_compte_limite_ne_restaure_pas_le_dossier_d_un_autre_service(compte):  # noqa: F811
    admin, nom = client_for("admin"), f"HORSPERIMETRE{uid()}"
    form_id = create(admin, nom, service="DSI")["id"]
    trash_id = delete(admin, form_id)
    _, limited = compte(ALL, service="DRH")
    refused = limited.post(f"/api/forms/trash/{trash_id}/restore", headers=H)
    assert refused.status_code == 404 and nom not in refused.get_data(as_text=True)
    assert admin.get(f"/api/forms/{form_id}").status_code == 404  # toujours supprimé
    _, same = compte(ALL, service="DSI")
    assert same.post(f"/api/forms/trash/{trash_id}/restore", headers=H).status_code == 200


def test_le_createur_annule_sa_suppression_hors_de_son_service(compte):  # noqa: F811
    _, author = compte(ALL, service="DRH")
    trash_id = delete(author, create(author, f"CREATEUR{uid()}", service="DSI")["id"])
    assert author.post(f"/api/forms/trash/{trash_id}/restore", headers=H).status_code == 200


# ---- contrôle de santé -----------------------------------------------------------------------------------------------------

def unsynced():
    with get_db() as connection:
        return unsynced_unit_assignments(connection)


@pytest.mark.parametrize("state", ["conforme", "degrade", "non_restitue", "perdu"])
def test_un_objet_restitue_n_est_pas_une_anomalie(state):
    admin, serial, before = client_for("admin"), f"SN{uid()}", unsynced()
    form_id = create_with(admin, resource(serial=serial))
    assert unsynced() == before
    phase1(admin, form_id)
    done = admin.patch(f"/api/forms/{form_id}/restitution", headers=H, json={
        "returnedAt": "2027-01-01", "items": {"ordinateur": {"state": state}}, "signatureStatus": "signed", "signatureDataUrl": PNG})
    assert done.status_code == 200, done.get_data(as_text=True)[:300]
    assert unsynced() == before


def test_un_objet_declare_perdu_ou_en_reserve_n_est_pas_une_anomalie_mais_un_objet_absent_oui():
    admin, before = client_for("admin"), unsynced()
    lost, missing = f"SN{uid()}", f"SN{uid()}"
    create_with(admin, resource(serial=f"SN{uid()}"), active=False)  # brouillon : simple réservation, qui peut expirer
    create_with(admin, resource(serial=lost))
    create_with(admin, resource(serial=missing))
    with get_db() as connection:
        connection.execute("UPDATE resource_units SET status = 'lost', holder_form_id = NULL WHERE identifier = ?", (lost,))
        connection.execute("UPDATE resource_units SET status = 'in_stock', holder_form_id = NULL WHERE identifier = ?", (missing,))
    assert unsynced() == before + 1


# ---- lien de signature d'un départ sans matériel ---------------------------------------------------------------------------

def prepare(client, form_id, **patch):
    phase1(client, form_id)
    response = client.patch(f"/api/forms/{form_id}/restitution", headers=H, json={"returnedAt": "2027-01-01", **patch})
    assert response.status_code == 200, response.get_data(as_text=True)[:300]
    return client.post(f"/api/forms/{form_id}/restitution-signature-link", json={}, headers=H)


def test_depart_avec_seulement_des_acces_signature_a_distance():
    admin = client_for("admin")
    form_id = create_with(admin, resource("email", "immateriel"), resource("vpn", "immateriel"))
    early = prepare(admin, form_id)  # étape 2 pas encore enregistrée
    assert (early.status_code, early.get_json()["error"]) == (400, "restitution_items_missing")
    link = prepare(admin, form_id, items={}, signatureStatus="deferred", keepPending=True,
                   immaterielActions={"email": {"actionToDo": "supprimer", "actionDone": "", "notes": "note interne"}})
    assert link.status_code == 201, link.get_data(as_text=True)[:300]
    token = re.search(r"restitution-signature/([\w-]+)", json.dumps(link.get_json())).group(1)
    public = client_for("").get(f"/api/restitution-signature/{token}")
    shown = {item["label"]: item["stateLabel"] for item in public.get_json()["form"]["restitution"]["items"]}
    assert shown == {"Email": "À supprimer", "Vpn": "À fermer"}  # la personne ne signe pas un récapitulatif vide
    assert "note interne" not in public.get_data(as_text=True)
    signed = client_for("").post(f"/api/restitution-signature/{token}/submit", json={"signatureDataUrl": PNG, "signataireDecision": "confirmed"})
    assert signed.status_code == 200, signed.get_data(as_text=True)[:300]
    assert admin.get(f"/api/forms/{form_id}").get_json()["summary"]["status"] == "returned"


def test_le_materiel_non_renseigne_bloque_toujours_le_lien():
    admin = client_for("admin")
    form_id = create_with(admin, resource(), resource("email", "immateriel"))
    refused = prepare(admin, form_id, items={}, signatureStatus="deferred", keepPending=True,
                      immaterielActions={"email": {"actionToDo": "supprimer"}})
    assert (refused.status_code, refused.get_json()["error"]) == (400, "restitution_items_missing")
