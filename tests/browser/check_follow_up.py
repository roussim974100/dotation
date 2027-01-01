"""Suivi d'un changement de service et d'un départ sur la fiche, et tâche dans « Mes tâches ». Instance isolée, base vierge.
    python tests/browser/check_follow_up.py [port] [dossier_captures]
"""
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from browser_harness import Instance  # noqa: E402

results = []
CAPTURES = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(tempfile.gettempdir())
PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
SIGNED = {"mode": "presentiel", "signatureDataUrl": PNG}


def check(name, condition, detail=""):
    results.append(bool(condition))
    print(("OK   " if condition else "FAIL ") + name + (f"  [{detail}]" if detail and not condition else ""))


def wait_for(condition, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if condition():
                return True
        except Exception:
            pass
        time.sleep(0.2)
    return False


def api(driver, method, path, body=None):
    return driver.execute_async_script(
        """const [method, path, body, done] = arguments;
           fetch(path, {method, credentials: 'same-origin', headers: {'Content-Type': 'application/json', 'X-CSRF-Token': 'jeton-navigateur'},
                        body: body ? JSON.stringify(body) : undefined})
             .then(r => r.json().then(j => done({status: r.status, json: j})));""", method, path, body)


with (Instance(port=int(sys.argv[1])) if len(sys.argv) > 1 else Instance()) as inst:
    driver = inst.driver(width=1280, height=1000)
    panel = lambda: driver.find_element("id", "followUpPanel")  # noqa: E731
    line = lambda label: next(li for li in panel().find_elements("css selector", "[data-line]") if label in li.text)  # noqa: E731

    def click(element):
        driver.execute_script("arguments[0].scrollIntoView({block: 'center'})", element)
        element.click()

    def choose(label, decision):
        click(line(label).find_element("css selector", f"[data-decision={decision}]"))

    def open_form():
        driver.get(inst.url(f"/form.html?id={form_id}"))
        wait_for(lambda: panel().is_displayed())
        time.sleep(1.5)  # voile « Chargement de la fiche »

    driver.get(inst.url("/index.html"))
    wait_for(lambda: driver.find_elements("id", "userMenu"))
    labels = {"badge_s": "Badge suivi", "pc_s": "PC suivi", "tel_s": "Téléphone suivi", "cle_s": "Clé suivie"}
    created = api(driver, "POST", "/api/forms", {
        "dossier": {"type": "arrivee"}, "beneficiaire": {"nom": "MOBILE", "prenom": "Alex", "qualite": "agent", "service": "DRH"},
        "resources": {"additional": [{"id": code, "code": code, "label": label, "category": "materiel", "requiresReturn": True, "selected": True,
                                      "fields": {}, "details": "x", "assignedAt": "2026-10-01T09:00:00"} for code, label in labels.items()]},
        "validation": {"signatureDataUrl": PNG, "rgpdAccepted": True}, "workflow": {"status": "active"}, "meta": {}})
    form_id = created["json"]["summary"]["id"]
    driver.get(inst.url(f"/form.html?id={form_id}"))
    time.sleep(2.5)
    check("rien n'est affiché sans changement de service", not panel().is_displayed())
    moved = api(driver, "PATCH", f"/api/forms/{form_id}/ajustement", {"service": "Voirie", "signature": SIGNED})
    check("changement de service enregistré", moved["status"] == 200, str(moved)[:200])

    driver.get(inst.url("/tasks.html"))
    wait_for(lambda: "Ouvrir le contrôle" in driver.find_element("id", "tasksContainer").text)
    text = driver.find_element("id", "tasksContainer").text
    check("« Mes tâches » annonce le contrôle", "1 changement de service à contrôler" in text and "DRH → Voirie" in text and "0 sur 4" in text, text[:300])
    click(driver.find_element("link text", "Ouvrir le contrôle"))
    check("le lien ouvre la fiche sur le contrôle", wait_for(lambda: panel().is_displayed() and "0 sur 4" in panel().text))
    time.sleep(1.5)
    check("quatre ressources à vérifier", panel().text.count("À vérifier") == 4, panel().text[:300])
    driver.save_screenshot(str(CAPTURES / "suivi_mobilite.png"))

    line("Badge suivi").find_element("tag name", "input").send_keys("même <b>badge</b>")
    choose("Badge suivi", "unchanged")
    check("« Inchangé » est enregistré avec qui et le commentaire", wait_for(lambda: "✓ Inchangé" in line("Badge suivi").text and "par admin" in line("Badge suivi").text
          and "même <b>badge</b>" in line("Badge suivi").text), line("Badge suivi").text)
    check("le clavier reste dans l'encart", driver.execute_script("return document.getElementById('followUpPanel').contains(document.activeElement)"))
    choose("PC suivi", "modify")
    check("« À modifier » reste à faire", wait_for(lambda: "⏳ À modifier" in line("PC suivi").text and "1 sur 4" in panel().text))
    click(line("PC suivi").find_element("css selector", "[data-finish]"))
    check("« Fait » règle la ligne", wait_for(lambda: "✓ Modifié" in line("PC suivi").text and "2 sur 4" in panel().text))
    choose("Téléphone suivi", "replace")
    wait_for(lambda: "⏳ À remplacer" in line("Téléphone suivi").text)
    click(line("Téléphone suivi").find_element("css selector", "[data-finish]"))
    check("un remplacement non retiré est refusé avec une explication", wait_for(lambda: "retirez-la d'abord" in panel().text))
    click(line("Téléphone suivi").find_element("tag name", "summary"))
    choose("Téléphone suivi", "remove")
    check("la réponse peut être changée", wait_for(lambda: "⏳ À retirer" in line("Téléphone suivi").text))
    driver.save_screenshot(str(CAPTURES / "suivi_mobilite_en_cours.png"))
    api(driver, "PATCH", f"/api/forms/{form_id}/ajustement", {"retraits": [{"key": "tel_s", "state": "conforme"}], "signature": SIGNED})
    open_form()
    check("le retrait réel règle la ligne", "✓ Retiré" in line("Téléphone suivi").text and "3 sur 4" in panel().text, panel().text[:400])
    choose("Clé suivie", "unchanged")
    check("le contrôle est annoncé terminé", wait_for(lambda: "✓ Terminé" in panel().text))
    driver.get(inst.url("/tasks.html"))
    time.sleep(1.5)
    check("la tâche a disparu", "changement de service" not in driver.find_element("id", "tasksContainer").text)

    api(driver, "PATCH", f"/api/forms/{form_id}/ajustement", {"service": "Culture", "signature": SIGNED})
    open_form()
    check("nouveau contrôle, l'ancien reste consultable", "Voirie → Culture" in panel().text and "précédents (1)" in panel().text, panel().text[:300])
    click(panel().find_element("css selector", "[data-all-unchanged]"))
    check("« Tout le reste est inchangé »", wait_for(lambda: "✓ Terminé" in panel().text and "3 ressources notées" in panel().text))

    driver.set_window_size(400, 900)
    open_form()
    check("pas de débordement sur téléphone", driver.execute_script("const p=document.getElementById('followUpPanel'); return p.scrollWidth <= p.clientWidth + 1"))
    driver.set_window_size(1280, 1000)

    left = api(driver, "PATCH", f"/api/forms/{form_id}/restitution", {"returnedAt": "2027-01-01", "signatureStatus": "impossible", "signatureReason": "absent"})
    check("départ enregistré", left["status"] == 200, str(left)[:200])
    open_form()
    text = panel().text
    check("le départ liste matériel et signature, sans la ressource déjà retirée", "Départ" in text and "1 sur 4" in text and "⏳ À rendre" in text
          and "Signature de la restitution" in text and "Téléphone" not in text, text[:400])
    check("les contrôles passés ne sont plus modifiables", not panel().find_elements("css selector", "[data-decision]"))
    click(driver.find_element("id", "userMenuBtn"))
    click(driver.find_element("id", "darkModeToggle"))
    time.sleep(1)
    driver.save_screenshot(str(CAPTURES / "suivi_depart_sombre.png"))

    errors = [e for e in inst.console_errors(driver) if "favicon" not in e and "report-lock" not in e and "409" not in e]
    check("aucune erreur JavaScript", not errors, str(errors)[:300])

print(f"\n{sum(results)}/{len(results)} vérifications réussies")
sys.exit(0 if all(results) else 1)
