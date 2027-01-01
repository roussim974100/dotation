"""RGAA 11.1, 11.6, 11.13 — nom accessible des champs, groupes avec légende, indication des champs requis."""
from __future__ import annotations

from moteur.rapport import Finding


def evaluer(champs: list[dict], page: str) -> list[Finding]:
    findings = []
    for champ in champs:
        selecteur = champ["selector"]
        a_un_nom = bool(
            champ.get("has_label_for")
            or champ.get("wrapping_label")
            or champ.get("aria_label")
            or champ.get("aria_labelledby")
        )
        findings.append(Finding(
            critere="11.1", theme="formulaires", page=page, selecteur=selecteur,
            type_controle="automatise",
            statut="conforme" if a_un_nom else "non_conforme",
            criticite=None if a_un_nom else "bloquant",
            constat="Nom accessible présent." if a_un_nom
            else "Aucun label associé, ni aria-label, ni aria-labelledby pour ce champ.",
            correction_proposee="" if a_un_nom else "Associer un <label for> au champ, ou un aria-label/aria-labelledby.",
        ))

        if champ.get("in_fieldset"):
            legende_ok = bool(champ.get("fieldset_has_legend"))
            findings.append(Finding(
                critere="11.6", theme="formulaires", page=page, selecteur=selecteur,
                type_controle="automatise",
                statut="conforme" if legende_ok else "non_conforme",
                criticite=None if legende_ok else "majeur",
                constat="Groupement fieldset avec legend." if legende_ok else "fieldset sans legend.",
                correction_proposee="" if legende_ok else "Ajouter une <legend> décrivant le regroupement.",
            ))

        if champ.get("required"):
            # L'attribut required/aria-required rend le caractère obligatoire DÉTECTABLE par un lecteur
            # d'écran, mais le critère 11.13 demande aussi une indication perceptible dans l'étiquette
            # elle-même (texte, symbole) : l'attribut seul ne suffit pas à conclure à la conformité.
            findings.append(Finding(
                critere="11.13", theme="formulaires", page=page, selecteur=selecteur,
                type_controle="humain", statut="a_verifier_manuellement", criticite=None,
                constat="Champ marqué requis par attribut (required/aria-required) : vérifier que "
                        "l'étiquette porte aussi une indication visible de ce caractère obligatoire.",
                correction_proposee="",
            ))

        findings.append(Finding(
            critere="11.2", theme="formulaires", page=page, selecteur=selecteur,
            type_controle="humain", statut="a_verifier_manuellement", criticite=None,
            constat="Pertinence de l'intitulé de l'étiquette non évaluable automatiquement.",
            correction_proposee="",
        ))
    return findings
