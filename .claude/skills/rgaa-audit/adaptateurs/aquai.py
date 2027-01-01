"""Adaptateur À Quai : réutilise tests/browser/browser_harness.py déjà présent dans ce dépôt.

Démarre toujours une instance ISOLÉE et VIERGE (jamais de copie de la base locale, qui contient des données
personnelles réelles) : aucune donnée personnelle n'est utilisée par cet adaptateur. Quand une page a besoin
d'un dossier existant pour se rendre complètement (ex. restitution.html), cet adaptateur en crée un, par appel
API direct (fetch depuis le navigateur, même mécanisme que les scripts tests/browser/check_*.py), avec des
données ENTIÈREMENT FICTIVES (bénéficiaire « Test » « Audit-RGAA », ressource « test_rgaa_materiel »).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RACINE_PROJET = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(RACINE_PROJET / "tests" / "browser"))

CSRF = "jeton-navigateur"
PNG_FICTIVE = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="


def _appel_api(driver, methode: str, chemin: str, corps=None):
    script = (
        "const [m,p,b]=arguments;return fetch(p,{method:m,credentials:'same-origin',headers:{'Content-Type':"
        f"'application/json','X-CSRF-Token':'{CSRF}'}},body:b?JSON.stringify(b):undefined}}).then(async r=>{{"
        "let j=null;try{j=await r.json()}catch(e){}; return JSON.stringify({status:r.status,json:j})})"
    )
    return json.loads(driver.execute_script(script, methode, chemin, corps))


class AdaptateurAQuai:
    def __init__(self, port: int = 5056):
        self.port = port
        self._instance = None
        self._id_dossier_restitution = None

    def __enter__(self):
        from browser_harness import Instance
        self._instance = Instance(copy_db=None, port=self.port).__enter__()
        # Préparé une seule fois ICI, avant toute page de l'audit : chaque appel à Instance.driver()
        # régénère le hash du mot de passe admin (même mot de passe en clair, nouveau sel), ce qui invalide
        # le cookie de session de tout driver déjà créé. En le faisant maintenant, avec le seul driver de
        # cette préparation, on évite d'invalider le cookie du driver que run_audit créera pour chaque page.
        self._dossier_restitution_fictif()
        return self

    def __exit__(self, *exc):
        if self._instance is not None:
            self._instance.__exit__(*exc)

    def url(self, page: str) -> str:
        page = page.lstrip("/")
        if page == "restitution.html":
            return self._instance.url("/restitution.html") + "?id=" + self._id_dossier_restitution
        return self._instance.url("/" + page)

    def driver(self):
        return self._instance.driver()

    def _dossier_restitution_fictif(self) -> str:
        """Crée, une seule fois par exécution, un dossier ENTIÈREMENT FICTIF en phase de restitution
        (bénéficiaire « Test Audit-RGAA », aucune personne réelle), pour que restitution.html ait un état
        à auditer. Passe par l'API réelle de l'application (pas d'écriture SQL directe), afin que la page
        se rende exactement comme elle le ferait pour un dossier réel."""
        if self._id_dossier_restitution:
            return self._id_dossier_restitution

        driver = self.driver()
        driver.get(self._instance.url("/index.html"))

        ressource = _appel_api(driver, "POST", "/api/admin/resources", {
            "code": "test_rgaa_materiel", "label": "Matériel fictif (audit RGAA)", "description": "",
            "category": "materiel", "issuer_service": "Informatique", "requires_return": True,
            "has_assignment_date": False, "has_assignment_condition": False, "has_assignment_notes": False,
            "display_order": 999, "is_active": True, "tracking_mode": "unit",
            "field_schema": [{"key": "numero_de_serie", "label": "N° de série", "type": "text",
                               "required": True, "identifier": True}],
        })
        catalogue = next((r for r in (_appel_api(driver, "GET", "/api/admin/resources")["json"] or [])
                           if r.get("code") == "test_rgaa_materiel"), ressource.get("json") or {})
        schema = catalogue.get("field_schema") or catalogue.get("fieldSchema") or []

        creation = _appel_api(driver, "POST", "/api/forms", {
            "dossier": {"type": "arrivee"},
            "beneficiaire": {"nom": "Audit-RGAA", "prenom": "Test", "qualite": "agent", "service": "Service fictif"},
            "resources": {"additional": [{
                "id": catalogue.get("id"), "code": "test_rgaa_materiel", "label": "Matériel fictif (audit RGAA)",
                "category": "materiel", "requiresReturn": True, "hasAssignmentDate": False, "selected": True,
                "fieldSchema": schema, "fields": {"numero_de_serie": "SN-FICTIF-0001"}, "details": "",
            }]},
            "validation": {"signatureDataUrl": PNG_FICTIVE, "rgpdAccepted": True},
            "workflow": {"status": "active"}, "meta": {},
        })
        form_id = (creation.get("json") or {}).get("summary", {}).get("id")
        if not form_id:
            raise RuntimeError(f"création du dossier fictif échouée : {creation}")

        _appel_api(driver, "PATCH", f"/api/forms/{form_id}/restitution",
                   {"returnedAt": "2026-01-01T00:00:00+00:00"})
        _appel_api(driver, "POST", f"/api/forms/{form_id}/restitution-phase1-validate")

        self._id_dossier_restitution = form_id
        return form_id
