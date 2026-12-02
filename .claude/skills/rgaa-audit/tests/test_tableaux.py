from regles import tableaux


def _table(**overrides):
    base = {"selector": "table:nth-of-type(1)", "has_caption": False, "aria_label": None,
            "th_count": 0, "th_with_scope_or_id": 0, "header_rows": 0, "scope_values": [],
            "row_count": 2, "cell_count": 4}
    base.update(overrides)
    return base


def test_tableau_sans_th_ni_structure_est_traite_comme_mise_en_forme():
    # Une seule ligne : ne ressemble pas à une grille de données, verdict automatique accepté.
    findings = tableaux.evaluer([_table(row_count=1, cell_count=1)], "page-test")
    assert any(f.critere == "5.7" and f.statut == "conforme" for f in findings)


def test_tableau_de_mise_en_forme_rend_58_59_56_non_applicables():
    findings = tableaux.evaluer([_table(row_count=1, cell_count=1)], "page-test")
    for critere in ("5.6", "5.8", "5.9"):
        f = next(f for f in findings if f.critere == critere)
        assert f.statut == "non_applicable"


def test_tableau_sans_th_mais_en_grille_nest_pas_conclu_automatiquement():
    # 3 lignes x 2 colonnes sans <th> : pourrait être un tableau de données mal balisé. Aucune conclusion
    # automatique (ni "conforme" ni "non_applicable") ne doit être affirmée.
    findings = tableaux.evaluer([_table(row_count=3, cell_count=6)], "page-test")
    criteres_couverts = {f.critere for f in findings}
    assert criteres_couverts == {"5.6", "5.7", "5.8", "5.9"}
    assert all(f.statut == "a_verifier_manuellement" for f in findings)


def test_tableau_de_donnees_sans_scope_est_signale():
    tables = [_table(has_caption=True, th_count=3, th_with_scope_or_id=0, header_rows=1)]
    findings = tableaux.evaluer(tables, "page-test")
    entete = next(f for f in findings if f.critere == "5.9")
    assert entete.statut == "non_conforme"
    assert entete.criticite == "majeur"


def test_tableau_simple_rend_56_non_applicable():
    tables = [_table(has_caption=True, th_count=3, th_with_scope_or_id=3, header_rows=1, scope_values=["col"])]
    findings = tableaux.evaluer(tables, "page-test")
    resume = next(f for f in findings if f.critere == "5.6")
    assert resume.statut == "non_applicable"


def test_tableau_a_double_entree_rend_56_a_verifier():
    tables = [_table(has_caption=True, th_count=5, th_with_scope_or_id=5, header_rows=2,
                      scope_values=["col", "row"])]
    findings = tableaux.evaluer(tables, "page-test")
    resume = next(f for f in findings if f.critere == "5.6")
    assert resume.statut == "a_verifier_manuellement"
