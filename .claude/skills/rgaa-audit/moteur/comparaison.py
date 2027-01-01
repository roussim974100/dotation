"""Comparaison entre deux rapports JSON successifs : progrès et régressions par (critère, page, sélecteur)."""
from __future__ import annotations

import json
from pathlib import Path


def dernier_rapport_json(dossier: Path, avant: str | None = None) -> Path | None:
    if not dossier.exists():
        return None
    rapports = sorted(dossier.glob("*.json"))
    if avant is not None:
        rapports = [r for r in rapports if r.name < avant]
    return rapports[-1] if rapports else None


def _cle(resultat: dict) -> tuple:
    return (resultat["critere"], resultat["page"], resultat["selecteur"])


def comparer(ancien_json: Path, nouveaux_resultats: list[dict]) -> str:
    ancien = json.loads(ancien_json.read_text(encoding="utf-8"))
    anciens_resultats = {_cle(r): r["statut"] for r in ancien["resultats"]}
    nouveaux = {_cle(r): r["statut"] for r in nouveaux_resultats}

    regressions, progres, inchanges = [], [], 0
    for cle, statut in nouveaux.items():
        ancien_statut = anciens_resultats.get(cle)
        if ancien_statut is None:
            continue
        if ancien_statut == statut:
            inchanges += 1
        elif ancien_statut == "non_conforme" and statut == "conforme":
            progres.append(cle)
        elif ancien_statut == "conforme" and statut == "non_conforme":
            regressions.append(cle)

    lignes = [f"Référence : `{ancien_json.name}`.", f"- {len(progres)} critère(s) passé(s) en conformité.",
              f"- {len(regressions)} régression(s) détectée(s).", f"- {inchanges} contrôle(s) inchangé(s)."]
    if regressions:
        lignes.append("")
        lignes.append("Régressions : " + ", ".join(f"{c} / {p} / `{s}`" for c, p, s in regressions))
    return "\n".join(lignes)
