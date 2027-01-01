"""RGAA 11.10 — messages d'erreur accessibles. L'état d'erreur n'étant pas forcément visible sur une page
non soumise, l'absence de message détecté est rapportée comme `non_teste`, pas comme `conforme`."""
from __future__ import annotations

from moteur.rapport import Finding


def evaluer(messages: list[dict], page: str, a_des_champs: bool = True) -> list[Finding]:
    if not messages:
        if not a_des_champs:
            return [Finding(
                critere="11.10", theme="formulaires", page=page, selecteur="(page)",
                type_controle="automatise", statut="non_applicable", criticite=None,
                constat="Aucun champ de formulaire sur cette page : critère non applicable.",
                correction_proposee="",
            )]
        return [Finding(
            critere="11.10", theme="formulaires", page=page, selecteur="(formulaire)",
            type_controle="automatise", statut="non_teste", criticite=None,
            constat="Aucun message d'erreur visible sur cette page dans son état actuel "
                    "(formulaire non soumis / pas d'erreur déclenchée).",
            correction_proposee="Rejouer ce contrôle après avoir déclenché une erreur de validation.",
        )]

    findings = []
    for message in messages:
        a_role_ou_live = bool(message.get("role") == "alert" or message.get("aria_live"))
        associe = bool(message.get("described_field_id"))
        findings.append(Finding(
            critere="11.10", theme="formulaires", page=page, selecteur=message["selector"],
            type_controle="automatise",
            statut="conforme" if (a_role_ou_live and associe) else "non_conforme",
            criticite=None if (a_role_ou_live and associe) else "majeur",
            constat=f"role/aria-live={a_role_ou_live}, associé via aria-describedby={associe} "
                    f"(« {message.get('text_sample', '')} »).",
            correction_proposee="" if (a_role_ou_live and associe)
            else "Ajouter role=\"alert\" ou aria-live, et relier le message au champ via aria-describedby.",
        ))
    return findings
