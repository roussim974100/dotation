from regles import messages_erreur


def test_page_sans_champ_rend_11_10_non_applicable():
    findings = messages_erreur.evaluer([], "page-test", a_des_champs=False)
    assert findings[0].statut == "non_applicable"


def test_page_avec_champs_sans_erreur_visible_est_non_teste():
    findings = messages_erreur.evaluer([], "page-test", a_des_champs=True)
    assert findings[0].statut == "non_teste"


def test_message_associe_est_conforme():
    messages = [{"selector": "div#err", "role": "alert", "aria_live": None,
                 "text_sample": "Champ requis", "described_field_id": "champ1"}]
    findings = messages_erreur.evaluer(messages, "page-test")
    assert findings[0].statut == "conforme"
