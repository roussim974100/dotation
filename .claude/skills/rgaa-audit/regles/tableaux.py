"""RGAA 5.6, 5.7, 5.8, 5.9 — titre, en-têtes, résumé des tableaux."""
from __future__ import annotations

from moteur.rapport import Finding


def _tableau_complexe(table: dict) -> bool:
    """Heuristique : un tableau est considéré complexe (RGAA 5.6) s'il a plusieurs lignes d'en-têtes, ou des
    en-têtes à la fois en ligne et en colonne (scope="row" et scope="col" tous deux présents)."""
    if table["header_rows"] > 1:
        return True
    valeurs = set(table.get("scope_values", []))
    return {"row", "col"}.issubset(valeurs)


def _ressemble_a_une_grille_de_donnees(table: dict) -> bool:
    """Un tableau sans <th> mais avec plusieurs lignes ET plusieurs colonnes (cell_count > row_count)
    ressemble à une grille de données : l'absence de <th> peut alors être un défaut de balisage, pas la
    preuve que c'est un tableau de mise en forme. Ne pas conclure automatiquement dans ce cas."""
    return table["row_count"] > 1 and table["cell_count"] > table["row_count"]


def evaluer(tableaux: list[dict], page: str) -> list[Finding]:
    findings = []
    for table in tableaux:
        selecteur = table["selector"]
        est_table_de_donnees = table["th_count"] > 0

        if not est_table_de_donnees:
            if _ressemble_a_une_grille_de_donnees(table):
                # Ambigu : ne JAMAIS affirmer "conforme" (5.7) ni "non_applicable" (5.6/5.8/5.9) sur la
                # seule absence de <th> — ce pourrait être un tableau de données mal balisé.
                for critere in ("5.6", "5.7", "5.8", "5.9"):
                    findings.append(Finding(
                        critere=critere, theme="tableaux", page=page, selecteur=selecteur,
                        type_controle="humain", statut="a_verifier_manuellement", criticite=None,
                        constat=f"Aucun <th>, mais structure en grille ({table['row_count']} ligne(s), "
                                f"{table['cell_count']} cellule(s)) : vérifier si c'est un tableau de "
                                "données mal balisé plutôt qu'un tableau de mise en forme.",
                        correction_proposee="Si c'est un tableau de données, ajouter <th scope=...> aux "
                                             "en-têtes et une <caption>.",
                    ))
                continue

            findings.append(Finding(
                critere="5.7", theme="tableaux", page=page, selecteur=selecteur,
                type_controle="automatise", statut="conforme", criticite=None,
                constat="Aucun <th> et structure non tabulaire (une seule ligne ou une seule colonne) : "
                        "tableau de mise en forme, non concerné par les critères d'en-têtes de données.",
                correction_proposee="",
            ))
            for critere in ("5.6", "5.8", "5.9"):
                findings.append(Finding(
                    critere=critere, theme="tableaux", page=page, selecteur=selecteur,
                    type_controle="automatise", statut="non_applicable", criticite=None,
                    constat="Critère propre aux tableaux de données ; ce tableau n'en est pas un (aucun <th>).",
                    correction_proposee="",
                ))
            continue

        a_titre = table["has_caption"] or bool(table.get("aria_label"))
        findings.append(Finding(
            critere="5.8", theme="tableaux", page=page, selecteur=selecteur,
            type_controle="automatise",
            statut="conforme" if a_titre else "non_conforme",
            criticite=None if a_titre else "mineur",
            constat="Titre associé (caption ou aria-label)." if a_titre else "Aucun <caption> ni aria-label.",
            correction_proposee="" if a_titre else "Ajouter une <caption> décrivant le tableau.",
        ))

        en_tetes_ok = table["th_with_scope_or_id"] == table["th_count"]
        findings.append(Finding(
            critere="5.9", theme="tableaux", page=page, selecteur=selecteur,
            type_controle="automatise",
            statut="conforme" if en_tetes_ok else "non_conforme",
            criticite=None if en_tetes_ok else "majeur",
            constat=f"{table['th_with_scope_or_id']}/{table['th_count']} en-têtes avec scope ou id déclaré.",
            correction_proposee="" if en_tetes_ok else "Ajouter scope=\"col\"/\"row\" (ou headers/id) à chaque <th>.",
        ))

        if _tableau_complexe(table):
            findings.append(Finding(
                critere="5.6", theme="tableaux", page=page, selecteur=selecteur,
                type_controle="humain", statut="a_verifier_manuellement", criticite=None,
                constat=f"Tableau à en-têtes multiples ({table['header_rows']} ligne(s) d'en-têtes, "
                        f"scope={sorted(table.get('scope_values', []))}) : présence d'un résumé à vérifier.",
                correction_proposee="",
            ))
        else:
            findings.append(Finding(
                critere="5.6", theme="tableaux", page=page, selecteur=selecteur,
                type_controle="automatise", statut="non_applicable", criticite=None,
                constat="Tableau à en-tête simple (une seule ligne d'en-têtes) : non concerné par l'exigence "
                        "de résumé réservée aux tableaux complexes.",
                correction_proposee="",
            ))
    return findings
