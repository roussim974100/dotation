"""RGAA 10.7, 12.6, 12.7, 12.8 — focus visible, atteinte des zones, lien d'évitement, ordre de tabulation.

Reçoit une séquence déjà capturée (liste de {selector, id, focus_visible}) et l'information de présence d'un
lien d'évitement, pour rester testable sans navigateur réel.
"""
from __future__ import annotations

from moteur.rapport import Finding


def evaluer(sequence_tab: list[dict], skip_link_present: bool, page: str) -> list[Finding]:
    findings = []

    findings.append(Finding(
        critere="12.7", theme="navigation", page=page, selecteur="skip-link",
        type_controle="automatise",
        statut="conforme" if skip_link_present else "non_conforme",
        criticite=None if skip_link_present else "majeur",
        constat="Lien d'évitement détecté." if skip_link_present else "Aucun lien d'évitement détecté.",
        correction_proposee="" if skip_link_present else "Ajouter un lien d'évitement vers le contenu principal.",
    ))

    if not sequence_tab:
        findings.append(Finding(
            critere="10.7", theme="presentation", page=page, selecteur="(tabulation)",
            type_controle="automatise", statut="non_teste", criticite=None,
            constat="Aucun élément focusable atteint par tabulation (page vide ou interaction indisponible).",
            correction_proposee="",
        ))
        return findings

    sans_focus_visible = [s for s in sequence_tab if not s["focus_visible"]]
    for s in sans_focus_visible:
        # Statut "a_verifier_manuellement" et non "non_conforme" : seules les techniques outline/box-shadow
        # sont détectées automatiquement ici. Un élément peut avoir un indicateur de focus valide par une
        # autre technique (changement de fond, de bordure...) non vue par ce contrôle — l'incertitude est
        # réelle, donc le verdict reste à un humain plutôt qu'affiché comme une non-conformité certaine.
        findings.append(Finding(
            critere="10.7", theme="presentation", page=page, selecteur=s["selector"],
            type_controle="humain", statut="a_verifier_manuellement", criticite=None,
            constat="Aucun indicateur de focus visible par outline/box-shadow détecté sur cet élément "
                    "(limite du contrôle : une autre technique visuelle, non détectée ici, est possible).",
            correction_proposee="Vérifier visuellement l'absence de tout indicateur de focus ; si confirmée, "
                                 "en ajouter un (ne jamais mettre outline: none sans alternative).",
        ))
    if not sans_focus_visible:
        findings.append(Finding(
            critere="10.7", theme="presentation", page=page, selecteur="(ensemble de la page)",
            type_controle="automatise", statut="conforme", criticite=None,
            constat=f"Focus visible détecté sur les {len(sequence_tab)} élément(s) atteints par tabulation.",
            correction_proposee="",
        ))

    findings.append(Finding(
        critere="12.8", theme="navigation", page=page, selecteur="(ordre de tabulation)",
        type_controle="humain", statut="a_verifier_manuellement", criticite=None,
        constat=f"Ordre de tabulation capturé sur {len(sequence_tab)} élément(s) — cohérence avec l'ordre "
                "visuel non jugeable automatiquement.",
        correction_proposee="",
    ))
    findings.append(Finding(
        critere="12.6", theme="navigation", page=page, selecteur="(zones de regroupement)",
        type_controle="humain", statut="a_verifier_manuellement", criticite=None,
        constat="Atteinte/évitement des zones de regroupement (navigation, recherche...) à vérifier manuellement.",
        correction_proposee="",
    ))
    return findings
