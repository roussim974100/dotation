import json

from moteur.rapport import Finding, ecrire_rapport
from moteur import comparaison


def _finding(statut, critere="11.1"):
    return Finding(critere=critere, theme="formulaires", page="page-test", selecteur="input#x",
                   type_controle="automatise", statut=statut, criticite=None, constat="c", correction_proposee="")


def test_ecrire_rapport_cree_md_et_json(tmp_path):
    chemin_md, chemin_json = ecrire_rapport([_finding("conforme")], tmp_path)
    assert chemin_md.exists() and chemin_json.exists()
    assert "preuve de conformité RGAA complète" in chemin_md.read_text(encoding="utf-8")


def test_statut_invalide_leve_une_erreur():
    import pytest

    with pytest.raises(ValueError):
        Finding(critere="11.1", theme="formulaires", page="p", selecteur="s", type_controle="automatise",
                 statut="pas_un_statut", criticite=None, constat="c", correction_proposee="")


def test_comparaison_detecte_une_regression(tmp_path):
    ecrire_rapport([_finding("non_conforme")], tmp_path)
    ancien = comparaison.dernier_rapport_json(tmp_path)
    nouveaux = [json.loads(ancien.read_text(encoding="utf-8"))["resultats"][0]]
    nouveaux[0]["statut"] = "conforme"
    texte = comparaison.comparer(ancien, nouveaux)
    assert "1 critère(s) passé(s) en conformité" in texte
