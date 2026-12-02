"""RGAA 3.2 / 3.3 — contraste texte/fond. Contrôle automatisable pour le texte (3.2) ; le texte en image (3.3)
reste hors de portée d'une inspection DOM et est signalé comme tel."""
from __future__ import annotations

import re

from moteur.rapport import Finding

_RGB_RE = re.compile(r"rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*(?:,\s*([\d.]+)\s*)?\)")


def _parse_couleur(valeur: str):
    m = _RGB_RE.match((valeur or "").strip())
    if not m:
        return None
    r, g, b = (float(m.group(i)) for i in (1, 2, 3))
    a = float(m.group(4)) if m.group(4) is not None else 1.0
    return r, g, b, a


def _luminance_relative(r, g, b):
    def canal(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r_l, g_l, b_l = canal(r), canal(g), canal(b)
    return 0.2126 * r_l + 0.7152 * g_l + 0.0722 * b_l


def ratio_contraste(couleur_texte, couleur_fond) -> float:
    l1 = _luminance_relative(*couleur_texte[:3])
    l2 = _luminance_relative(*couleur_fond[:3])
    plus_clair, plus_sombre = max(l1, l2), min(l1, l2)
    return (plus_clair + 0.05) / (plus_sombre + 0.05)


def _texte_large(font_size_px: float, font_weight: str) -> bool:
    try:
        gras = int(font_weight) >= 700
    except ValueError:
        gras = font_weight in ("bold", "bolder")
    return font_size_px >= 24 or (gras and font_size_px >= 18.66)


def evaluer(noeuds_texte: list[dict], page: str) -> list[Finding]:
    findings = []
    for noeud in noeuds_texte:
        couleur = _parse_couleur(noeud.get("color", ""))
        fond = _parse_couleur(noeud.get("background_color", ""))
        selecteur = noeud.get("selector", "?")

        if couleur is None or fond is None:
            findings.append(Finding(
                critere="3.2", theme="couleurs", page=page, selecteur=selecteur,
                type_controle="automatise", statut="non_teste", criticite=None,
                constat="Couleur de texte ou de fond non interprétable.",
                correction_proposee="",
            ))
            continue

        if noeud.get("background_is_image"):
            findings.append(Finding(
                critere="3.2", theme="couleurs", page=page, selecteur=selecteur,
                type_controle="humain", statut="a_verifier_manuellement", criticite=None,
                constat="Un ancêtre porte une image de fond (background-image) : le contraste réel dépend "
                        "de l'image et ne peut pas être calculé à partir des seules couleurs CSS "
                        f"(texte « {noeud.get('text_sample', '')} »).",
                correction_proposee="",
            ))
            continue

        ratio = ratio_contraste(couleur, fond)
        seuil = 3.0 if _texte_large(noeud.get("font_size_px", 16), noeud.get("font_weight", "400")) else 4.5
        conforme = ratio >= seuil
        findings.append(Finding(
            critere="3.2", theme="couleurs", page=page, selecteur=selecteur,
            type_controle="automatise",
            statut="conforme" if conforme else "non_conforme",
            criticite=None if conforme else ("mineur" if seuil == 3.0 else "majeur"),
            constat=f"Ratio de contraste {ratio:.2f}:1 pour un seuil requis de {seuil}:1 "
                    f"(texte « {noeud.get('text_sample', '')} »).",
            correction_proposee="" if conforme else "Augmenter le contraste entre le texte et son arrière-plan.",
        ))
    return findings


def evaluer_texte_image(images: list[dict], page: str) -> list[Finding]:
    """RGAA 3.3 — texte en image. Une inspection DOM ne sait pas lire le texte à l'intérieur d'un pixel :
    ce critère reste donc toujours un contrôle humain dès qu'une image non décorative est présente."""
    images_porteuses = [i for i in images if not i.get("decorative")]
    if not images_porteuses:
        return [Finding(
            critere="3.3", theme="couleurs", page=page, selecteur="(images)",
            type_controle="automatise", statut="non_applicable", criticite=None,
            constat="Aucune image non décorative détectée sur cette page.",
            correction_proposee="",
        )]
    return [Finding(
        critere="3.3", theme="couleurs", page=page, selecteur=image.get("selector", "?"),
        type_controle="humain", statut="a_verifier_manuellement", criticite=None,
        constat="Image non décorative présente : vérifier si elle porte du texte et, si oui, son contraste.",
        correction_proposee="",
    ) for image in images_porteuses]
