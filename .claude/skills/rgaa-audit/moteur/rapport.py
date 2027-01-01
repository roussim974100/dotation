"""Modèle de constat (Finding) et génération du rapport Markdown + JSON."""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path

STATUTS_VALIDES = {"non_conforme", "conforme", "a_verifier_manuellement", "non_teste", "non_applicable"}
CRITICITES_VALIDES = {"bloquant", "majeur", "mineur", None}


@dataclass
class Finding:
    critere: str
    theme: str
    page: str
    selecteur: str
    type_controle: str  # "automatise" | "humain"
    statut: str
    criticite: str | None
    constat: str
    correction_proposee: str

    def __post_init__(self):
        if self.statut not in STATUTS_VALIDES:
            raise ValueError(f"statut invalide: {self.statut}")
        if self.criticite not in CRITICITES_VALIDES:
            raise ValueError(f"criticite invalide: {self.criticite}")


def _horodatage():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H-%M-%SZ")


def ecrire_rapport(findings: list[Finding], dossier_sortie: Path, comparaison_texte: str | None = None) -> tuple[Path, Path]:
    dossier_sortie.mkdir(parents=True, exist_ok=True)
    horodatage = _horodatage()
    chemin_json = dossier_sortie / f"{horodatage}.json"
    chemin_md = dossier_sortie / f"{horodatage}.md"

    donnees = {
        "horodatage": horodatage,
        "referentiel": "RGAA 4.1.2",
        "resultats": [asdict(f) for f in findings],
    }
    chemin_json.write_text(json.dumps(donnees, ensure_ascii=False, indent=2), encoding="utf-8")
    chemin_md.write_text(_rendu_markdown(findings, horodatage, comparaison_texte), encoding="utf-8")
    return chemin_md, chemin_json


def _rendu_markdown(findings: list[Finding], horodatage: str, comparaison_texte: str | None) -> str:
    total = len(findings)
    automatises = [f for f in findings if f.type_controle == "automatise"]
    humains = [f for f in findings if f.type_controle == "humain"]

    lignes = [
        f"# Audit RGAA 4.1.2 — {horodatage}",
        "",
        "**Avertissement** : ce rapport ne constitue pas une preuve de conformité RGAA complète. Il couvre "
        f"{len(automatises)} contrôle(s) automatisé(s) sur {total}. Les {len(humains)} autre(s) contrôle(s) "
        "nécessitent une vérification humaine et ne sont pas tranchés ici.",
        "",
    ]

    if comparaison_texte:
        lignes += ["## Comparaison avec l'audit précédent", "", comparaison_texte, ""]

    lignes += ["## Résultats détaillés", ""]
    lignes.append("| Critère | Thème | Page | Sélecteur | Contrôle | Statut | Criticité | Constat | Correction proposée |")
    lignes.append("|---|---|---|---|---|---|---|---|---|")
    for f in findings:
        lignes.append(
            f"| {f.critere} | {f.theme} | {f.page} | `{f.selecteur}` | {f.type_controle} | {f.statut} | "
            f"{f.criticite or '—'} | {f.constat} | {f.correction_proposee} |"
        )

    lignes.append("")
    lignes.append("## Synthèse par statut")
    lignes.append("")
    for statut in sorted(STATUTS_VALIDES):
        n = sum(1 for f in findings if f.statut == statut)
        if n:
            lignes.append(f"- `{statut}` : {n}")

    return "\n".join(lignes) + "\n"
