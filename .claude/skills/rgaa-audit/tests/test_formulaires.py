from regles import formulaires


def test_champ_sans_nom_accessible_est_bloquant():
    champs = [{"selector": "input#x", "has_label_for": False, "wrapping_label": False,
               "aria_label": None, "aria_labelledby": None, "required": False, "in_fieldset": False}]
    findings = formulaires.evaluer(champs, "page-test")
    principal = next(f for f in findings if f.critere == "11.1")
    assert principal.statut == "non_conforme"
    assert principal.criticite == "bloquant"


def test_champ_avec_label_for_est_conforme():
    champs = [{"selector": "input#y", "has_label_for": True, "wrapping_label": False,
               "aria_label": None, "aria_labelledby": None, "required": False, "in_fieldset": False}]
    findings = formulaires.evaluer(champs, "page-test")
    principal = next(f for f in findings if f.critere == "11.1")
    assert principal.statut == "conforme"


def test_fieldset_sans_legend_est_signale():
    champs = [{"selector": "input#z", "has_label_for": True, "wrapping_label": False,
               "aria_label": None, "aria_labelledby": None, "required": False,
               "in_fieldset": True, "fieldset_has_legend": False}]
    findings = formulaires.evaluer(champs, "page-test")
    groupe = next(f for f in findings if f.critere == "11.6")
    assert groupe.statut == "non_conforme"
