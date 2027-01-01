"""Le contrôle de santé quotidien tourne dans un fil de fond, sans requête : il doit pouvoir écrire au journal (panne du 01/01/2027)."""
from app import app
from database import get_db
from models import health
from models.audit import insert_app_log


def last_log(action_type):
    with get_db() as c:
        return c.execute("SELECT actor, action_label FROM app_logs WHERE action_type = ? ORDER BY created_at DESC, rowid DESC LIMIT 1", (action_type,)).fetchone()


def test_un_probleme_trouve_par_le_controle_de_sante_est_consigne_hors_requete(monkeypatch):
    monkeypatch.setattr(health, "database_health", lambda connection: {"status": "attention", "problems": ["problème de test."]})
    health.run_health_check_and_log()
    row = last_log("database_health")
    assert row["actor"] == "system" and "problème de test." in row["action_label"]


def test_dans_une_requete_l_auteur_reste_l_utilisateur_connecte():
    with app.test_request_context():
        from flask import session
        session["user"] = "auteur_test"
        with get_db() as c:
            insert_app_log(c, "system", "essai_auteur", "Essai")
    assert last_log("essai_auteur")["actor"] == "auteur_test"
