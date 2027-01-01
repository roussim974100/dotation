#!/usr/bin/env python3
"""CLI de l'audit RGAA. Lit, ne corrige jamais. Fonctionne entièrement en local.

Usage :
    python run_audit.py --adapter aquai --pages index.html form.html restitution.html --out ../../../docs/audit/rgaa
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from selenium.common.exceptions import UnexpectedAlertPresentException

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR))

from moteur import dom_query, comparaison  # noqa: E402
from moteur.rapport import Finding, ecrire_rapport  # noqa: E402
from regles import contrastes, clavier, formulaires, tableaux, messages_erreur, aria  # noqa: E402

ADAPTATEURS = {
    "aquai": ("adaptateurs.aquai", "AdaptateurAQuai"),
    "exemple": ("adaptateurs.exemple", "AdaptateurExemple"),
}


def _charger_adaptateur(nom: str):
    module_nom, classe_nom = ADAPTATEURS[nom]
    import importlib

    module = importlib.import_module(module_nom)
    return getattr(module, classe_nom)()


def auditer_page(driver, page: str) -> list:
    findings = []
    findings += contrastes.evaluer(dom_query.extract_text_styles(driver), page)
    findings += contrastes.evaluer_texte_image(dom_query.extract_images(driver), page)
    findings += formulaires.evaluer(dom_query.extract_form_fields(driver), page)
    findings += tableaux.evaluer(dom_query.extract_tables(driver), page)
    findings += messages_erreur.evaluer(dom_query.extract_error_messages(driver), page,
                                         a_des_champs=dom_query.has_form_fields(driver))
    findings += aria.evaluer(dom_query.extract_structure(driver), page)
    structure = dom_query.extract_structure(driver)
    sequence = dom_query.tab_sequence(driver)
    findings += clavier.evaluer(sequence, structure.get("skip_link", False), page)
    return findings


def main():
    parser = argparse.ArgumentParser(description="Audit RGAA local (lecture seule).")
    parser.add_argument("--adapter", required=True, choices=sorted(ADAPTATEURS))
    parser.add_argument("--pages", nargs="+", required=True)
    parser.add_argument("--out", default=None, help="Dossier de sortie des rapports (par défaut : docs/audit/rgaa du projet)")
    args = parser.parse_args()

    dossier_sortie = Path(args.out) if args.out else (SKILL_DIR.parents[2] / "docs" / "audit" / "rgaa")

    toutes_findings = []
    adaptateur = _charger_adaptateur(args.adapter)
    with adaptateur:
        for page in args.pages:
            driver = adaptateur.driver()
            driver.get(adaptateur.url(page))
            try:
                toutes_findings += auditer_page(driver, page)
            except UnexpectedAlertPresentException:
                try:
                    driver.switch_to.alert.accept()
                except Exception:
                    pass
                toutes_findings.append(Finding(
                    critere="N/A", theme="general", page=page, selecteur="(page)",
                    type_controle="automatise", statut="non_teste", criticite=None,
                    constat="Cette page exige un état applicatif (ex. un dossier existant identifié par un "
                            "paramètre d'URL) non disponible sur une instance vierge sans donnée personnelle. "
                            "Un contrôle alerte (window.alert) a bloqué l'inspection.",
                    correction_proposee="Étendre l'audit avec un dossier de test synthétique (données "
                                         "fictives) pour atteindre l'état rendu complet de cette page.",
                ))

    ancien = comparaison.dernier_rapport_json(dossier_sortie)
    texte_comparaison = None
    if ancien:
        from dataclasses import asdict

        texte_comparaison = comparaison.comparer(ancien, [asdict(f) for f in toutes_findings])

    chemin_md, chemin_json = ecrire_rapport(toutes_findings, dossier_sortie, texte_comparaison)
    print(f"Rapport : {chemin_md}")
    print(f"Données : {chemin_json}")


if __name__ == "__main__":
    main()
