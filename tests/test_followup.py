"""Suivi d'un changement de service (contrôle de chaque ressource conservée) et d'un départ (models/followup.py)."""
import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from database import get_db
from migrations import MIGRATIONS
from models import notifications as notif
from models.followup import mobility_task, purge_orphans
from test_form_access_scope import H, PNG, client_for, compte, sans_limiteur_de_creation, stored, uid  # noqa: F401 (fixtures)

READ = ["forms.read_list", "forms.read_detail"]
FOLLOW = READ + ["forms.followup", "forms.view_all"]


@pytest.fixture(autouse=True)
def sans_cache():
    notif.clear_cache()
    yield
    notif.clear_cache()


@pytest.fixture
def catalogue():
    """Un accès (sans restitution) géré par un service dont `admin` est titulaire."""
    code, service = f"vpn_{uid()}", f"svc_{uid()}"
    with get_db() as c:
        c.execute("INSERT INTO service_catalog (id, label, is_active, is_builtin, created_at, updated_at) VALUES (?,?,1,0,'x','x')", (service, service))
        c.execute("INSERT INTO service_referents (service_id, username, created_at) VALUES (?, 'admin', 'x')", (service,))
        c.execute("INSERT INTO resource_catalog (id, code, label, category, issuer_service, requires_return, created_at, updated_at) "
                  "VALUES (?,?,'VPN','immateriel',?,0,'x','x')", (code, code, service))
    yield code
    with get_db() as c:
        c.execute("DELETE FROM resource_catalog WHERE code = ?", (code,))
        c.execute("DELETE FROM service_referents WHERE service_id = ?", (service,))
        c.execute("DELETE FROM service_catalog WHERE id = ?", (service,))


def resource(code, label, category="materiel"):
    return {"id": code, "code": code, "label": label, "category": category, "requiresReturn": category == "materiel", "selected": True,
            "fields": {}, "details": "Détail", "assignedAt": "2026-09-01T09:00:00"}


def dossier(extra=(), service="DRH"):
    """Dossier actif avec un badge, plus les ressources demandées."""
    response = client_for("admin").post("/api/forms", headers=H, json={
        "dossier": {"type": "arrivee"}, "beneficiaire": {"nom": f"MOBILE{uid()}", "prenom": "Camille", "qualite": "agent", "service": service},
        "resources": {"additional": [resource(f"badge_{uid()}", "Badge"), *extra]},
        "validation": {"signatureDataUrl": PNG, "rgpdAccepted": True}, "workflow": {"status": "active"}, "meta": {}})
    assert response.status_code == 201, response.get_data(as_text=True)
    return response.get_json()["summary"]["id"]


def adjust(form_id, **changes):
    return client_for("admin").patch(f"/api/forms/{form_id}/ajustement", headers=H,
                                     json={**changes, "signature": {"mode": "presentiel", "signatureDataUrl": PNG}})


def move(form_id, service="Voirie", **changes):
    response = adjust(form_id, service=service, **changes)
    assert response.status_code == 200, response.get_data(as_text=True)
    return follow(form_id)["mobility"][0]


def follow(form_id, client=None):
    return (client or client_for("admin")).get(f"/api/forms/{form_id}/follow-up").get_json()


def answer(form_id, check, keys, client=None, **body):
    return (client or client_for("admin")).post(f"/api/forms/{form_id}/follow-up", headers=H, json={"checkId": check["id"], "itemKeys": keys, **body})


def line(result, key):
    return next(item for item in result["mobility"][0]["items"] if item["item_key"] == key)


# ---- mobilité ------------------------------------------------------------------------------------------------------------

def test_un_changement_de_service_ouvre_un_controle_de_ce_qui_est_conserve():
    gone, new = f"pc_{uid()}", f"tel_{uid()}"
    form_id = dossier([resource(gone, "PC")])
    check = move(form_id, retraits=[{"key": gone, "state": "conforme"}], ajouts=[resource(new, "Téléphone")])
    assert (check["from"], check["to"], check["active"]) == ("DRH", "Voirie", True)
    assert [item["label"] for item in check["items"]] == ["Badge"], "ni ce qui vient d'être retiré, ni ce qui vient d'être ajouté"
    assert check["settled"] == 0 and check["items"][0]["state"] == "to_check"


def test_sans_changement_de_service_aucun_controle():
    form_id = dossier([resource(f"pc_{uid()}", "PC")])
    assert follow(form_id) == {"canAnswer": True, "mobility": [], "departure": None}


def test_inchange_garde_qui_quand_et_le_commentaire():
    form_id = dossier()
    check = move(form_id)
    key = check["items"][0]["item_key"]
    response = answer(form_id, check, [key], decision="unchanged", note="  même badge  ")
    item = line(response.get_json(), key)
    assert (item["state"], item["decided_by"], item["note"]) == ("settled", "admin", "même badge") and item["decided_at"]
    with get_db() as c:
        assert c.execute("SELECT 1 FROM app_logs WHERE action_type = 'mobility_check_answered' AND target_id = ?", (form_id,)).fetchone()


def test_a_modifier_reste_ouvert_jusqu_a_fait_et_changer_d_avis_le_rouvre():
    form_id = dossier()
    check = move(form_id)
    key = check["items"][0]["item_key"]
    assert answer(form_id, check, [key], done=True).status_code == 409
    assert line(answer(form_id, check, [key], decision="modify").get_json(), key)["state"] == "to_do"
    done = line(answer(form_id, check, [key], done=True).get_json(), key)
    assert done["state"] == "settled" and done["done_by"] == "admin"
    assert line(answer(form_id, check, [key], decision="modify").get_json(), key)["state"] == "to_do"


def test_a_retirer_se_regle_seulement_par_le_retrait_reel():
    form_id = dossier()
    check = move(form_id)
    key = check["items"][0]["item_key"]
    answer(form_id, check, [key], decision="remove")
    assert answer(form_id, check, [key], done=True).get_json()["error"] == "nothing_to_do"
    assert line(follow(form_id), key)["state"] == "to_do"
    assert adjust(form_id, retraits=[{"key": key, "state": "conforme"}]).status_code == 200
    assert line(follow(form_id), key)["state"] == "settled"


def test_remplacer_par_une_ressource_du_meme_type():
    form_id = dossier()
    check = move(form_id)
    key = check["items"][0]["item_key"]
    answer(form_id, check, [key], decision="replace")
    refused = answer(form_id, check, [key], done=True)
    assert refused.status_code == 409 and refused.get_json()["error"] == "still_held"
    assert adjust(form_id, retraits=[{"key": key, "state": "conforme"}]).status_code == 200
    again = adjust(form_id, ajouts=[resource(key, "Badge")])
    assert again.status_code == 200, again.get_data(as_text=True)
    assert line(answer(form_id, check, [key], done=True).get_json(), key)["state"] == "settled"


def test_reponse_groupee_tout_ou_rien():
    form_id = dossier([resource(f"pc_{uid()}", "PC")])
    check = move(form_id)
    keys = [item["item_key"] for item in check["items"]]
    assert len(keys) == 2
    assert answer(form_id, check, keys + ["inconnue"], decision="unchanged").status_code == 400
    assert follow(form_id)["mobility"][0]["settled"] == 0
    assert answer(form_id, check, keys, decision="unchanged").get_json()["mobility"][0]["settled"] == 2
    assert answer(form_id, check, keys, decision="autre").status_code == 400
    assert answer(form_id, check, [], decision="unchanged").status_code == 400


def test_un_second_changement_remplace_le_controle_precedent():
    form_id = dossier()
    first = move(form_id)
    move(form_id, "Culture")
    checks = follow(form_id)["mobility"]
    assert [(c["to"], c["active"]) for c in checks] == [("Culture", True), ("Voirie", False)]
    assert answer(form_id, first, [first["items"][0]["item_key"]], decision="unchanged").get_json()["error"] == "check_closed"


def test_le_controle_ne_bloque_rien():
    form_id = dossier()
    move(form_id)
    assert adjust(form_id, ajouts=[resource(f"pc_{uid()}", "PC")]).status_code == 200
    assert client_for("admin").patch(f"/api/forms/{form_id}/restitution", headers=H, json={
        "returnedAt": "2027-01-01", "signatureStatus": "deferred"}).status_code == 200
    assert follow(form_id)["mobility"][0]["active"] is False, "un départ remplace le contrôle"


# ---- droits --------------------------------------------------------------------------------------------------------------

def test_repondre_demande_le_droit_dedie(compte):  # noqa: F811
    form_id = dossier()
    check = move(form_id)
    key = check["items"][0]["item_key"]
    _, reader = compte(READ + ["forms.view_all", "forms.edit", "forms.adjust"])
    assert follow(form_id, reader)["canAnswer"] is False
    assert answer(form_id, check, [key], reader, decision="unchanged").status_code == 403
    _, holder = compte(FOLLOW)
    assert answer(form_id, check, [key], holder, decision="unchanged").status_code == 200


def test_cloisonnement_par_service(compte):  # noqa: F811
    form_id = dossier()
    check = move(form_id)
    _, old = compte(READ + ["forms.followup"], service="DRH")
    _, new = compte(READ + ["forms.followup"], service="Voirie")
    assert old.get(f"/api/forms/{form_id}/follow-up").status_code == 404
    assert answer(form_id, check, [check["items"][0]["item_key"]], old, decision="unchanged").status_code == 404

    def sees(client):
        tasks = [t for t in client.get("/api/notifications").get_json()["tasks"] if t["kind"] == "mobility_check"]
        return bool(tasks) and form_id in [item["form_id"] for item in tasks[0]["items"]]
    assert sees(new) and not sees(old)


def test_un_profil_masque_ne_lit_ni_nom_ni_commentaire(compte):  # noqa: F811
    form_id = dossier()
    nom = stored(form_id)["beneficiaire"]["nom"]
    check = move(form_id)
    answer(form_id, check, [check["items"][0]["item_key"]], decision="modify", note=f"voir {nom}")
    _, masked = compte(FOLLOW, "masked")
    for url in (f"/api/forms/{form_id}/follow-up", "/api/notifications"):
        response = masked.get(url)
        assert response.status_code == 200 and nom not in response.get_data(as_text=True)


def test_droit_modifiable_et_donne_aux_bons_groupes():
    from auth import list_all_groups
    groups = {g["key"]: g["permissions"] for g in list_all_groups()}
    assert "forms.followup" in groups["admin"] and "forms.followup" in groups["administration"]
    assert "forms.followup" not in groups["user"]
    admin = client_for("admin")
    assert admin.put("/api/admin/groups/user", json={"forms.followup": True}, headers=H).status_code == 200
    assert admin.put("/api/admin/groups/user", json={"forms.followup": False}, headers=H).status_code == 200


# ---- tâche ---------------------------------------------------------------------------------------------------------------

def test_tache_en_retard_puis_visible_des_administrateurs():
    form_id = dossier()
    check = move(form_id)
    holder = {"username": "x", "permissions": FOLLOW, "data_scope": "full"}
    manager = {"username": "y", "permissions": ["users.manage", "forms.view_all"], "data_scope": "full"}

    def item(user, days):
        with get_db() as c:
            task = mobility_task(c, user, datetime.now(timezone.utc) + timedelta(days=days))
        return next((i for i in (task or {}).get("items", []) if i["form_id"] == form_id), None)
    assert item(holder, 0)["late"] is False and item(holder, 4)["late"] is True
    assert item(manager, 4) is None and item(manager, 8)["escalated"] is True
    answer(form_id, check, [check["items"][0]["item_key"]], decision="unchanged")
    assert item(holder, 8) is None


# ---- départ --------------------------------------------------------------------------------------------------------------

def restitution(form_id, **fields):
    response = client_for("admin").patch(f"/api/forms/{form_id}/restitution", headers=H, json={
        "returnedAt": "2027-01-01", "signatureStatus": "deferred", **fields})
    assert response.status_code == 200, response.get_data(as_text=True)


def access_line(form_id):
    return next(item for item in follow(form_id)["departure"]["items"] if item["type"] == "access")


def access_done(form_id, code):
    return ((stored(form_id).get("restitution") or {}).get("immaterielActions") or {}).get(code, {}).get("actionDone")


def test_depart_le_fait_du_service_remplit_la_restitution_et_inversement(catalogue):
    form_id = dossier([resource(catalogue, "VPN", "immateriel")])
    unsigned = {"signatureStatus": "impossible", "signatureReason": "absent"}
    restitution(form_id, **unsigned)
    departure = follow(form_id)["departure"]
    assert {i["type"] for i in departure["items"]} == {"material", "access", "signature"} and departure["settled"] == 1
    admin = client_for("admin")
    task = {"kind": "service_deprovision", "form_id": form_id, "item_key": catalogue}
    saved_at = stored(form_id)["meta"]["savedAt"]
    assert admin.post("/api/service-tasks/done", json=task, headers=H).status_code == 200
    assert access_done(form_id, catalogue) == "desactive" and access_line(form_id)["by"] == "admin"
    assert stored(form_id)["meta"]["savedAt"] == saved_at, "une restitution ouverte à l'écran peut toujours s'enregistrer"
    restitution(form_id, immaterielActions={}, **unsigned)  # page ouverte avant le « Fait » : elle n'efface pas le travail du service
    assert access_done(form_id, catalogue) == "desactive"
    assert admin.post("/api/service-tasks/reopen", json=task, headers=H).status_code == 200
    assert not access_done(form_id, catalogue) and access_line(form_id)["settled"] is False


def test_depart_l_acces_ferme_dans_la_restitution_termine_la_tache(catalogue):
    form_id = dossier([resource(catalogue, "VPN", "immateriel")])
    restitution(form_id, immaterielActions={catalogue: {"actionToDo": "supprimer", "actionDone": "supprime", "notes": ""}})
    tasks = client_for("admin").get(f"/api/forms/{form_id}/service-tasks").get_json()["items"]
    assert [t["state"] for t in tasks if t["kind"] == "service_deprovision"] == ["done"]
    assert access_done(form_id, catalogue) == "supprime"
    restitution(form_id, immaterielActions={})  # erreur corrigée dans la restitution
    assert access_line(form_id)["settled"] is False


def service_states(form_id, kind):
    tasks = client_for("admin").get(f"/api/forms/{form_id}/service-tasks").get_json()["items"]
    return [(t["state"], t.get("age_days")) for t in tasks if t["kind"] == kind]


def test_depart_les_acces_sont_a_fermer_sans_attendre_la_signature(catalogue):
    form_id = dossier([resource(catalogue, "VPN", "immateriel")])
    restitution(form_id)  # signature a distance, pas encore recueillie
    assert client_for("admin").get(f"/api/forms/{form_id}").get_json()["summary"]["status"] == "awaiting_signature"
    assert [state for state, _ in service_states(form_id, "service_deprovision")] == ["open"]
    assert service_states(form_id, "service_provision") == [], "rien à fournir à une personne qui part"
    task = {"kind": "service_deprovision", "form_id": form_id, "item_key": catalogue}
    assert client_for("admin").post("/api/service-tasks/done", json=task, headers=H).status_code == 200
    assert access_done(form_id, catalogue) == "desactive"


def test_une_arrivee_en_attente_de_signature_n_a_rien_a_fermer(catalogue):
    form_id = dossier([resource(catalogue, "VPN", "immateriel")])
    with get_db() as c:
        c.execute("UPDATE dotation_forms SET status = 'awaiting_signature' WHERE id = ?", (form_id,))
    assert service_states(form_id, "service_deprovision") == []
    assert [state for state, _ in service_states(form_id, "service_provision")] == ["open"]


def test_un_acces_ferme_puis_redonne_est_de_nouveau_a_fournir_puis_a_fermer(catalogue):
    admin = client_for("admin")
    form_id = dossier([resource(catalogue, "VPN", "immateriel")])

    def done(kind):
        response = admin.post("/api/service-tasks/done", json={"kind": kind, "form_id": form_id, "item_key": catalogue}, headers=H)
        assert response.status_code == 200, kind
    done("service_provision")
    assert adjust(form_id, retraits=[{"key": catalogue, "state": "conforme"}]).status_code == 200
    done("service_deprovision")
    with get_db() as c:  # dossier ancien : l'acces redonne aujourd'hui ne doit pas naitre « en retard »
        c.execute("UPDATE dotation_forms SET created_at = '2026-01-01T00:00:00+00:00' WHERE id = ?", (form_id,))
    assert adjust(form_id, ajouts=[resource(catalogue, "VPN", "immateriel")]).status_code == 200
    assert service_states(form_id, "service_provision") == [("open", 0)]
    entries = [r for r in stored(form_id)["resources"]["additional"] if r["code"] == catalogue]
    assert len(entries) == 1 and catalogue not in stored(form_id)["restitution"]["items"]
    assert stored(form_id)["ajustements"][-1]["redonnees"][catalogue]["restitution"]["state"] == "conforme", "l'ancien retour reste tracé"
    done("service_provision")
    assert adjust(form_id, service="Voirie").status_code == 200
    assert [state for state, _ in service_states(form_id, "service_provision")] == ["done"], "un nouvel enregistrement garde le « Fait »"
    restitution(form_id)
    assert [state for state, _ in service_states(form_id, "service_deprovision")] == ["open"]
    assert access_line(form_id)["settled"] is False


@pytest.mark.parametrize("mode", ["unit", "quantity"])
def test_le_meme_materiel_redonne_est_de_nouveau_detenu_dans_le_parc_et_le_stock(mode):
    code, serial = f"mat_{uid()}", f"SN{uid()}"
    schema = [{"key": "numero_serie", "label": "N° de série", "identifier": True}] if mode == "unit" else [{"key": "quantite", "label": "Quantité", "quantity": True}]
    item = {**resource(code, "Matériel"), "fields": {"numero_serie": serial} if mode == "unit" else {"quantite": "2"}}
    with get_db() as c:
        c.execute("INSERT INTO resource_catalog (id, code, label, category, requires_return, tracking_mode, field_schema_json, created_at, updated_at) "
                  "VALUES (?,?,'Matériel','materiel',1,?,?,'x','x')", (code, code, mode, json.dumps(schema)))

    def level():
        with get_db() as c:
            if mode == "unit":
                return c.execute("SELECT status FROM resource_units WHERE resource_code = ?", (code,)).fetchone()[0]
            return c.execute("SELECT SUM(quantity) FROM resource_stock_movements WHERE resource_code = ?", (code,)).fetchone()[0]
    held, free = ("assigned", "in_stock") if mode == "unit" else (-2, 0)
    try:
        form_id = dossier([item])
        assert level() == held
        for _ in range(2):
            assert adjust(form_id, retraits=[{"key": code, "state": "conforme"}]).status_code == 200
            assert level() == free
            assert adjust(form_id, ajouts=[item]).status_code == 200
            assert level() == held
        assert adjust(form_id, service="Voirie").status_code == 200
        assert level() == held, "un nouvel enregistrement ne compte pas deux fois"
    finally:
        with get_db() as c:
            c.execute("DELETE FROM resource_catalog WHERE code = ?", (code,))


# ---- base ----------------------------------------------------------------------------------------------------------------

def test_migration_rejouable_et_purge_des_dossiers_supprimes():
    migrate = next(run for number, _, run in MIGRATIONS if number == 11)
    connection = sqlite3.connect(":memory:")
    migrate(connection)
    migrate(connection)
    form_id = dossier()
    check = move(form_id)
    with get_db() as c:
        c.execute("INSERT INTO mobility_checks (id, form_id, created_at) VALUES ('orphelin', 'disparu', 'x')")
        c.execute("INSERT INTO mobility_check_items (check_id, item_key) VALUES ('orphelin', 'x')")
        purge_orphans(c)
        assert not c.execute("SELECT 1 FROM mobility_check_items WHERE check_id = 'orphelin'").fetchone()
        assert c.execute("SELECT 1 FROM mobility_check_items WHERE check_id = ?", (check["id"],)).fetchone()
