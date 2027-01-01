from regles import aria


def test_saut_de_niveau_de_titre_est_detecte():
    structure = {"title": "Page de test", "lang": "fr",
                 "headings": [{"level": 1, "text": "Titre"}, {"level": 3, "text": "Sous-titre"}],
                 "landmarks": [{"tag": "main", "role": None}], "skip_link": True}
    findings = aria.evaluer(structure, "page-test")
    hierarchie = next(f for f in findings if f.critere == "9.2")
    assert hierarchie.statut == "non_conforme"


def test_page_sans_h1_est_signalee():
    structure = {"title": "Page de test", "lang": "fr", "headings": [],
                 "landmarks": [], "skip_link": False}
    findings = aria.evaluer(structure, "page-test")
    assert any(f.selecteur == "h1" and f.statut == "non_conforme" for f in findings)
    main = next(f for f in findings if f.selecteur == "main")
    assert main.statut == "non_conforme"
    assert main.critere == "12.6"  # rattaché aux zones de regroupement, pas à 9.1 (titres)
