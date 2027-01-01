"""3.78.0 : bouton « Accueil » sur toutes les pages sauf l'accueil ; clic sur la version du pied de page -> fenêtre « Nouveautés » ; point « non lu » retiré après lecture ; clavier ; page de
connexion et page de signature publiques inchangées. Instance isolée, base vierge.
    python tests/browser/check_release_notes.py [dossier_captures]
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from browser_harness import Instance  # noqa: E402

from selenium.webdriver.common.action_chains import ActionChains  # noqa: E402
from selenium.webdriver.common.keys import Keys  # noqa: E402

shots = Path(sys.argv[1]) if len(sys.argv) > 1 else None
results = []


def check(name, condition, detail=""):
    results.append(bool(condition))
    print(("OK   " if condition else "FAIL ") + name + (f"  [{detail}]" if detail and not condition else ""))


def wait_for(fn, tries=40):
    for _ in range(tries):
        try:
            if fn():
                return True
        except Exception:
            pass
        time.sleep(0.25)
    return False


with Instance() as inst:
    driver = inst.driver(width=1366, height=900)
    js = driver.execute_script
    button = "button.app-footer__version"
    is_open = lambda: js("return Boolean(document.getElementById('releaseNotesModal'))")  # noqa: E731
    press = lambda *keys: ActionChains(driver).send_keys(*keys).perform()  # noqa: E731

    def snap(name):
        if shots:
            driver.save_screenshot(str(shots / f"{name}.png"))

    driver.get(inst.url("/index.html"))
    check("la version est un bouton", wait_for(lambda: js(f"return Boolean(document.querySelector('{button}'))")))
    time.sleep(1)  # branding.js réécrit la version après ses réglages
    check("son texte reste la version", js(f"return document.querySelector('{button}').textContent").startswith("Version 3."))
    check("point « non lu » à la première visite", js(f"const b=document.querySelector('{button}'); return b.classList.contains('has-unread') && getComputedStyle(b,'::after').content !== 'none' && b.title === 'Nouveautés non lues'"))
    js(f"document.querySelector('{button}').scrollIntoView({{block:'center', behavior:'instant'}})")
    time.sleep(0.5)
    snap("pied_de_page")
    js(f"const b=document.querySelector('{button}'); b.focus(); b.click(); b.click();")
    check("la fenêtre s'ouvre, une seule fois", wait_for(is_open) and js("return document.querySelectorAll('#releaseNotesModal').length") == 1)
    title = js("return document.querySelector('.release-note__title').textContent.replace(/\\s+/g,' ').trim()")
    check("la version installée est en tête, avec sa date", "version installée" in title and "1er janvier 2027" in title, title)
    check("les versions plus anciennes sont repliées", js("const d=document.querySelector('.release-notes__older'); return !d.open && d.querySelectorAll('.release-note').length >= 10"))
    check("le focus est dans la fenêtre", js("return document.getElementById('releaseNotesModal').contains(document.activeElement)"))
    for _ in range(5):
        press(Keys.TAB)
    check("Tab ne sort pas de la fenêtre", js("return document.getElementById('releaseNotesModal').contains(document.activeElement)"))
    snap("fenetre")
    js("document.querySelector('.release-notes__older').open = true; document.querySelector('.release-notes__content').scrollTop = 9999")
    check("« Fermer » reste visible quand on fait défiler", js("const r=document.querySelector('#releaseNotesModal button').getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight"))
    press(Keys.ESCAPE)
    check("Échap ferme et rend le focus à la version", not is_open() and js("return document.activeElement.classList.contains('app-footer__version')"))
    check("le point disparaît", not js(f"return document.querySelector('{button}').classList.contains('has-unread')"))

    driver.get(inst.url("/about.html"))
    check("« À propos » : bouton affiché, point toujours absent", wait_for(lambda: js("return !document.querySelector('[data-release-notes-open]').hidden"))
          and not js(f"return document.querySelector('{button}').classList.contains('has-unread')"))
    js("toggleDarkMode(); document.querySelector('[data-release-notes-open]').click()")
    check("il ouvre la même fenêtre", wait_for(is_open))
    time.sleep(0.5)
    light = js("const rgb=getComputedStyle(document.querySelector('#releaseNotesModal .release-notes')).backgroundColor.match(/[\\d.]+/g).map(Number); return rgb[0]+rgb[1]+rgb[2]")
    check("mode sombre : fond de la fenêtre sombre", light < 300, str(light))
    snap("sombre")
    js("document.querySelector('#releaseNotesModal .password-generator-modal__backdrop').click()")
    check("un clic à côté ferme", not is_open())

    # ── Bouton « Accueil » ──
    home = "return [...document.querySelectorAll('.app-header a')].filter(a => a.textContent.includes('Accueil') && a.offsetParent).length"
    missing = []
    pages = [p.name for p in Path("frontend").glob("*.html") if 'id="userMenu"' in p.read_text(encoding="utf-8") and p.name not in ("index.html", "restitution.html", "restitution-phase1.html", "restitution-blocage.html")]
    for page in pages:
        driver.get(inst.url(f"/{page}"))
        if not wait_for(lambda: js(home) == 1, 12):
            missing.append(page)
    check(f"un seul bouton « Accueil » sur chacune des {len(pages)} pages", not missing, str(missing))
    created = js("return fetch('/api/forms',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':'jeton-navigateur'},body:JSON.stringify(arguments[0])}).then(r=>r.json()).then(j=>j.summary.id)", {
        "dossier": {"type": "arrivee"}, "beneficiaire": {"nom": "ACCUEIL", "prenom": "Test", "qualite": "agent"}, "validation": {"signatureDataUrl": "data:image/png;base64,iVBORw0KGgo=", "rgpdAccepted": True},
        "resources": {"additional": [{"id": 1, "code": "ordinateur", "label": "Ordinateur", "category": "materiel", "requiresReturn": True, "selected": True, "fields": {"marque": "X"}, "assignedAt": "2026-09-01"}]},
        "workflow": {"status": "active"}, "meta": {}})
    driver.get(inst.url(f"/restitution-phase1.html?id={created}"))
    check("bouton « Accueil » sur la restitution", wait_for(lambda: js(home) == 1))
    snap("restitution")
    js("return fetch(arguments[0],{method:'PATCH',headers:{'Content-Type':'application/json','X-CSRF-Token':'jeton-navigateur'},body:JSON.stringify({returnedAt:'2027-01-01',keepPending:true})}).then(()=>fetch(arguments[0]+'-phase1-validate',{method:'POST',headers:{'X-CSRF-Token':'jeton-navigateur'}})).then(r=>r.status)", f"/api/forms/{created}/restitution")
    for page in ("restitution.html", "restitution-blocage.html"):
        driver.get(inst.url(f"/{page}?id={created}"))
        check(f"bouton « Accueil » sur {page}", wait_for(lambda: js(home) == 1 and page in driver.current_url), driver.current_url)
    driver.get(inst.url("/form.html"))
    wait_for(lambda: js(home) == 1)
    time.sleep(1)
    snap("fiche")
    js("document.querySelector('[data-home-button]').click()")
    check("il ramène à l'accueil", wait_for(lambda: driver.current_url.endswith("/index.html")), driver.current_url)
    time.sleep(1)
    check("pas de bouton inutile sur l'accueil", js(home) == 0)

    driver.get(inst.url("/about.html"))
    wait_for(lambda: js("return !document.querySelector('[data-release-notes-open]').hidden"))
    driver.set_window_size(390, 800)
    js("document.querySelector('[data-release-notes-open]').click()")
    check("petit écran : pas de débordement", wait_for(is_open) and js("const c=document.querySelector('.release-notes__content'); return c.scrollWidth <= c.clientWidth + 1"))
    snap("mobile")
    errors = [e for e in inst.console_errors(driver) if "favicon" not in e]
    check("aucune erreur JavaScript", not errors, str(errors)[:300])

    driver.delete_all_cookies()
    driver.get(inst.url("/login"))
    time.sleep(1.5)
    check("page de connexion : pas de bouton", not js(f"return Boolean(document.querySelector('{button}'))"))

print(f"\n{sum(results)}/{len(results)} vérifications réussies")
sys.exit(0 if all(results) else 1)
