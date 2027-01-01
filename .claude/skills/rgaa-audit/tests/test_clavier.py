from regles import clavier


def test_absence_de_focus_visible_est_a_verifier_manuellement():
    sequence = [{"selector": "a#lien", "id": "lien", "focus_visible": False}]
    findings = clavier.evaluer(sequence, skip_link_present=True, page="page-test")
    focus = next(f for f in findings if f.critere == "10.7" and f.selecteur == "a#lien")
    assert focus.statut == "a_verifier_manuellement"
    assert focus.type_controle == "humain"
    assert focus.criticite is None


def test_absence_de_lien_evitement_est_signalee():
    findings = clavier.evaluer([], skip_link_present=False, page="page-test")
    evitement = next(f for f in findings if f.critere == "12.7")
    assert evitement.statut == "non_conforme"
