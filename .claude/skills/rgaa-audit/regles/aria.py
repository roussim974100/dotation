"""RGAA 8.6, 9.1, 9.2 — titre de page, structuration par les titres, hiérarchie des titres."""
from __future__ import annotations

from moteur.rapport import Finding


def evaluer(structure: dict, page: str) -> list[Finding]:
    findings = []

    titre_ok = bool(structure.get("title", "").strip())
    findings.append(Finding(
        critere="8.6", theme="structuration", page=page, selecteur="title",
        type_controle="automatise",
        statut="conforme" if titre_ok else "non_conforme",
        criticite=None if titre_ok else "majeur",
        constat=f"Titre de page : « {structure.get('title', '')} ».",
        correction_proposee="" if titre_ok else "Ajouter un <title> pertinent.",
    ))

    headings = structure.get("headings", [])
    a_un_h1 = any(h["level"] == 1 for h in headings)
    findings.append(Finding(
        critere="9.1", theme="structuration", page=page, selecteur="h1",
        type_controle="automatise",
        statut="conforme" if a_un_h1 else "non_conforme",
        criticite=None if a_un_h1 else "majeur",
        constat="Présence d'un <h1>." if a_un_h1 else "Aucun <h1> trouvé sur la page.",
        correction_proposee="" if a_un_h1 else "Ajouter un titre de niveau 1 unique décrivant la page.",
    ))

    saut_detecte = None
    niveau_precedent = 0
    for h in headings:
        if niveau_precedent and h["level"] > niveau_precedent + 1:
            saut_detecte = (niveau_precedent, h["level"], h["text"])
            break
        niveau_precedent = h["level"]

    findings.append(Finding(
        critere="9.2", theme="structuration", page=page, selecteur="hN",
        type_controle="automatise",
        statut="non_conforme" if saut_detecte else "conforme",
        criticite="mineur" if saut_detecte else None,
        constat=(f"Saut de niveau détecté : h{saut_detecte[0]} suivi de h{saut_detecte[1]} "
                 f"(« {saut_detecte[2]} »).") if saut_detecte else "Hiérarchie des titres sans saut détecté.",
        correction_proposee="Ne pas sauter de niveau de titre (hN -> hN+1 au plus)." if saut_detecte else "",
    ))

    landmarks = {l["tag"] for l in structure.get("landmarks", [])} | {
        l["role"] for l in structure.get("landmarks", []) if l.get("role")
    }
    # Rattaché à 12.6 (zones de regroupement atteignables), pas à 9.1 (hiérarchie des titres) : la présence
    # d'un <main> est un indice de zone de contenu principal repérable, pas une question de titres.
    a_main = "main" in landmarks
    findings.append(Finding(
        critere="12.6", theme="navigation", page=page, selecteur="main",
        type_controle="automatise",
        statut="conforme" if a_main else "non_conforme",
        criticite=None if a_main else "majeur",
        constat="Zone <main> présente." if a_main else "Aucune zone <main> détectée.",
        correction_proposee="" if a_main else "Entourer le contenu principal d'un <main>.",
    ))

    return findings
