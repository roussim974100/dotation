"""Bouton « Gérer une dotation » : trois choix, doublon signalé à l'arrivée, actions selon l'état du dossier et les droits,
départ, clavier, panne réseau, mode sombre, petit écran. Instance isolée, base vierge.
    python tests/browser/check_dotation_modal.py [port] [dossier_de_captures]
"""
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from browser_harness import Instance  # noqa: E402
from selenium.webdriver.common.action_chains import ActionChains  # noqa: E402
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.common.keys import Keys  # noqa: E402

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 5055
SHOTS = sys.argv[2] if len(sys.argv) > 2 else ""
PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
results = []


def check(name, condition, detail=""):
    results.append(bool(condition))
    print(("OK   " if condition else "FAIL ") + name + (f"  [{detail}]" if detail and not condition else ""), flush=True)


def js(script, *args):
    return driver.execute_script(script, *args)


def wait_for(fn, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if fn():
                return True
        except Exception:
            pass
        time.sleep(0.15)
    return False


def create(nom, prenom, status="draft", service="DRH", person_id="", extra=None):
    signed = status not in ("draft", "awaiting_signature")
    body = {"dossier": {"type": "arrivee"}, "beneficiaire": {"nom": nom, "prenom": prenom, "qualite": "agent", "service": service},
            "resources": {"additional": [{"id": 1, "code": "badge", "label": "Badge", "category": "materiel", "requiresReturn": True,
                                          "selected": True, "fields": {}, "details": "Détail", "assignedAt": "2026-09-01T09:00:00"}]},
            "validation": {"signatureDataUrl": PNG if signed else "", "rgpdAccepted": signed},
            "workflow": {"status": status}, "meta": {"personId": person_id} if person_id else {}, **(extra or {})}
    reply = js("return fetch('/api/forms',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json',"
               "'X-CSRF-Token':'jeton-navigateur'},body:JSON.stringify(arguments[0])}).then(r=>r.json())", body)
    return reply["summary"]


def visible(selector):
    return js("const e=document.querySelector(arguments[0]);return Boolean(e&&e.offsetParent!==null)", selector)


def text(selector):
    return js("return document.querySelector(arguments[0])?.textContent.trim()||''", selector)


def go(path="/index.html"):
    driver.get(inst.url("/login"))  # quitte la page : une simple ancre ne rechargerait pas
    driver.get(inst.url(path))


def home():
    go()
    wait_for(lambda: visible("#newFormBtn"))


def open_choice(key):
    js("document.getElementById('newFormBtn').click()")
    wait_for(lambda: visible(f"[data-dotation-choice='{key}']"))
    js(f"document.querySelector(\"[data-dotation-choice='{key}']\").click()")


def actions():
    """{texte du dossier: [libellés des boutons]}"""
    return js("return [...document.querySelectorAll('#dotationResults .dotation-dossier')].map(d=>[d.querySelector('.dotation-dossier__text').innerText.replace(/\\s+/g,' '),[...d.querySelectorAll('button')].map(b=>b.textContent.trim())])")


def search(query):
    wait_for(lambda: "Chargement" not in text("#dotationStatus"))
    js("const i=document.getElementById('dotationSearch');i.value=arguments[0];i.dispatchEvent(new Event('input'))", query)
    return actions()


def arrive(nom, prenom):
    js("document.getElementById('dotation_nom').value=arguments[0];document.getElementById('dotation_prenom').value=arguments[1];"
       "document.getElementById('dotationArrivalSubmit').click()", nom, prenom)


def shot(name):
    if SHOTS:
        driver.save_screenshot(os.path.join(SHOTS, name + ".png"))


def set_admin_permissions(permissions, scope="full"):
    """Le compte de test change de droits ; les droits sont relus à chaque requête."""
    users = sqlite3.connect(os.path.join(inst.dir, "users.db"))
    users.execute("UPDATE groups SET permissions_json = ?, data_scope = ? WHERE key = 'admin'", (json.dumps(permissions), scope))
    users.commit()
    users.close()


with Instance(port=PORT) as inst:
    driver = inst.driver(width=1280, height=900)
    home()
    draft = create("ÉLOÏSE", "Brouillon", extra={"resources": {"additional": []}})
    create("ASIGNER", "Iris")
    create("ENCOURS", "Noé", "partial_return", extra={"restitution": {"returnedAt": "2026-09-10", "items": {"badge": {"state": "non_restitue"}}}})
    pending = create("AJUSTE", "Zoé", "active")
    js("return fetch('/api/forms/'+arguments[0]+'/ajustement',{method:'PATCH',credentials:'same-origin',headers:{'Content-Type':'application/json',"
       "'X-CSRF-Token':'jeton-navigateur'},body:JSON.stringify({service:'Voirie',signature:{mode:'distance'}})}).then(r=>r.status)", pending["id"])
    active = create("MARTIN", "Jeanne", "active")
    create("MARTIN", "Jeanne", "returned", person_id=active["personId"], extra={"restitution": {"returnedAt": "2026-09-10", "items": {"badge": {"condition": "conforme", "returned": True}}}})
    returned = create("PARTI", "Paul", "returned", extra={"restitution": {"returnedAt": "2026-09-10", "items": {"badge": {"condition": "conforme", "returned": True}}}})
    create("DURAND", "Luc", "active", service="DRH")
    create("DURAND", "Luc", "active", service="Voirie")
    print("statuts :", draft["status"], active["status"], returned["status"])

    home()
    check("le bouton s'appelle « Gérer une dotation »", text("#newFormBtn .header-action-btn__text") == "Gérer une dotation")
    js("document.getElementById('newFormBtn').focus();document.getElementById('newFormBtn').click()")
    check("trois choix proposés", wait_for(lambda: js("return document.querySelectorAll('[data-dotation-choice]').length") == 3))
    shot("1_choix")
    check("le premier choix a le focus", js("return document.activeElement.dataset.dotationChoice") == "arrivee")
    for _ in range(6):
        ActionChains(driver).send_keys(Keys.TAB).perform()
    check("la tabulation reste dans la fenêtre", js("return document.getElementById('dotationModal').contains(document.activeElement)"))
    ActionChains(driver).send_keys(Keys.ESCAPE).perform()
    check("Échap ferme et rend le focus au bouton", not visible("#dotationModal") and js("return document.activeElement.id") == "newFormBtn")

    # ---- modifier
    open_choice("modification")
    found = search("eloise")
    check("recherche sans accents, dossier incomplet : Reprendre", len(found) == 1 and found[0][1] == ["Reprendre"], str(found))
    found = search("asigner")
    check("attribution à signer : Ouvrir", len(found) == 1 and found[0][1] == ["Ouvrir"], str(found))
    found = search("encours")
    check("restitution en cours : la poursuivre d'abord", len(found) == 1 and found[0][1] == ["Poursuivre la restitution", "Nouvelle attribution"], str(found))
    found = search("ajuste")
    check("ajustement en attente : Signer l'ajustement", len(found) == 1 and found[0][1] == ["Signer l'ajustement", "Ouvrir"], str(found))
    found = search("jeanne martin")
    check("prénom puis nom : les deux dossiers, l'actif en premier", len(found) == 2 and found[0][1] == ["Gérer les ressources", "Ouvrir"], str(found))
    check("pas de nouvelle attribution si un dossier est actif", all("Nouvelle attribution" not in a for _, a in found), str(found))
    shot("2_modifier")
    found = search("parti")
    check("dossier restitué : Ouvrir et Nouvelle attribution", len(found) == 1 and found[0][1] == ["Ouvrir", "Nouvelle attribution"], str(found))
    found = search("durand")
    check("homonymes de deux services : deux dossiers distincts avec leur service", len(found) == 2 and {"DRH" in t for t, _ in found} == {True, False}, str(found))
    search("zzzz")
    check("aucun résultat : texte prudent", text("#dotationStatus") == "Aucun dossier trouvé parmi ceux que vous pouvez consulter.", text("#dotationStatus"))
    search("jeanne martin")
    js("document.querySelector('#dotationResults [data-action=openAdjustment]').click()")
    check("Gérer les ressources : l'ajustement s'ouvre, la fenêtre se ferme", wait_for(lambda: visible("#adjustmentModal #adjustmentSubmit")) and not visible("#dotationModal"))

    # ---- arriver
    home()
    open_choice("arrivee")
    arrive("", "")
    check("nom et prénom obligatoires", "obligatoires" in text("#dotationStatus"))
    arrive("Martin", "jeanne")
    check("doublon signalé avec ses dossiers", wait_for(lambda: len(actions()) == 2) and visible("#dotationCreateAnyway"), str(actions()))
    shot("3_doublon")
    js("document.getElementById('dotationCreateAnyway').click()")
    check("« Créer quand même » ouvre le formulaire prérempli", wait_for(lambda: js("return location.pathname") == "/form.html" and js("return document.getElementById('nom').value") == "Martin"))
    check("le nom ne passe pas dans l'adresse et le relais est effacé", js("return location.search+location.hash+(sessionStorage.getItem('dotationPrefill')||'')") == "")
    home()
    open_choice("arrivee")
    arrive("NOUVEAU", "Alix")
    check("personne inconnue : formulaire prérempli directement", wait_for(lambda: js("return document.getElementById('prenom')?.value") == "Alix"))
    home()
    open_choice("arrivee")
    js("window.requestJson=()=>Promise.reject(new Error('panne'))")
    arrive("MARTIN", "Jeanne")
    check("panne : pas de faux « inconnu », création sans recherche possible", wait_for(lambda: "indisponible" in text("#dotationStatus")) and visible("#dotationSkip"))
    js("document.querySelector('[data-dotation-back]').click()")
    js("document.querySelector(\"[data-dotation-choice='modification']\").click()")
    check("panne en modification : Réessayer", wait_for(lambda: visible("#dotationRetry")))

    # ---- partir
    home()
    open_choice("depart")
    check("départ : fenêtre de restitution avec son titre", wait_for(lambda: visible("#newRestitutionSearch")) and text("#newRestitutionModalTitle") == "Une personne nous quitte")
    check("départ : les dossiers actifs sont proposés", wait_for(lambda: "MARTIN" in text("#newRestitutionResults").upper()), text("#newRestitutionResults"))
    shot("4_depart")
    js("document.getElementById('newRestitutionBack').click()")
    check("Retour revient aux choix", wait_for(lambda: visible("[data-dotation-choice]")) and not visible("#newRestitutionModal"))
    go("/restitutions-pending.html")
    wait_for(lambda: visible("#newRestitutionBtn"))
    js("document.getElementById('newRestitutionBtn').click()")
    check("« Nouvelle restitution » inchangée sur sa page", wait_for(lambda: visible("#newRestitutionSearch")) and text("#newRestitutionModalTitle") == "Nouvelle restitution" and not visible("#newRestitutionBack"))

    # ---- lien direct, petit écran, mode sombre
    go("/index.html#dotation=modification")
    check("lien direct : ouvre le choix et nettoie l'adresse", wait_for(lambda: visible("#dotationSearch")) and js("return location.hash") == "")
    js("document.getElementById('darkModeToggle').click()")
    search("martin")
    contrast = js("""const rgb=c=>c.match(/[\\d.]+/g).slice(0,3).map(Number), lum=c=>{const [r,g,b]=rgb(c).map(v=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4});return .2126*r+.7152*g+.0722*b};
        const back=getComputedStyle(document.querySelector('.dotation-dialog')).backgroundColor, front=getComputedStyle(document.querySelector('.dotation-dossier strong')).color;
        const [a,b]=[lum(back),lum(front)].sort((x,y)=>y-x);return [(a+.05)/(b+.05), lum(back)]""")
    check("mode sombre : fond sombre et texte lisible", contrast[0] >= 4.5 and contrast[1] < 0.2, str(contrast))
    shot("5_sombre")
    driver.set_window_size(400, 800)
    check("petit écran : aucun débordement", js("const d=document.querySelector('.dotation-dialog');return d.scrollWidth<=d.clientWidth+1"))
    check("petit écran : le bouton garde un nom accessible", js("return document.getElementById('newFormBtn').getAttribute('aria-label')") == "Gérer une dotation")
    shot("6_mobile")
    driver.set_window_size(1280, 900)

    # ---- droits
    set_admin_permissions(["forms.read_list", "forms.read_detail", "forms.create", "forms.edit", "forms.view_all"])
    home()
    open_choice("modification")
    found = search("jeanne martin")
    check("sans droit d'ajuster : seulement Ouvrir", found and found[0][1] == ["Ouvrir"], str(found))
    js("document.querySelector('[data-dotation-back]').click()")
    check("sans droit de restitution : pas de choix « départ »", js("return [...document.querySelectorAll('[data-dotation-choice]')].map(b=>b.dataset.dotationChoice).join()") == "arrivee,modification")
    set_admin_permissions(["forms.read_list", "forms.read_detail", "forms.create", "forms.view_all"])
    home()
    js("document.getElementById('newFormBtn').click()")
    check("un seul choix autorisé : on y va directement, sans Retour", wait_for(lambda: visible("#dotation_nom")) and not visible("[data-dotation-back]"))
    set_admin_permissions(["forms.read_list", "forms.read_detail", "forms.view_all"])
    go()
    time.sleep(1.5)
    check("consultation seule : bouton absent", not visible("#newFormBtn"))
    errors = [e for e in inst.console_errors(driver) if "favicon" not in e]
    check("aucune erreur JavaScript", not errors, str(errors)[:300])

print(f"\n{sum(results)}/{len(results)} vérifications réussies")
sys.exit(0 if all(results) else 1)
