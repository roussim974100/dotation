"""Extraction du DOM rendu vers des structures Python simples (JSON-safe), via Selenium.

Ce module est le seul point du skill qui parle directement à un `webdriver`. Les règles de
`regles/` ne reçoivent que les structures renvoyées ici : elles restent testables sans navigateur.
"""

_JS_CHEMIN_STABLE = """
function cheminCss(el) {
  // Sélecteur stable pour la comparaison entre audits : privilégie l'id ; sinon construit un chemin
  // positionnel (tag:nth-of-type à chaque niveau) depuis <body>, déterministe tant que la page ne change
  // pas de structure entre deux exécutions — plus fiable qu'un simple "tag" ou "tag#id" répété partout.
  if (el.id) return '#' + el.id;
  const parties = [];
  let courant = el;
  while (courant && courant.nodeType === 1 && courant !== document.body) {
    let index = 1;
    let frere = courant;
    while ((frere = frere.previousElementSibling)) {
      if (frere.tagName === courant.tagName) index++;
    }
    parties.unshift(courant.tagName.toLowerCase() + ':nth-of-type(' + index + ')');
    courant = courant.parentElement;
  }
  return 'body > ' + parties.join(' > ');
}
"""

_JS_TEXT_STYLES = _JS_CHEMIN_STABLE + """
function fondEffectif(el) {
  // Remonte les ancêtres jusqu'à trouver un fond opaque (RGAA : le fond "visuel" réel, pas juste celui de
  // l'élément porteur du texte, qui est très souvent transparent par construction CSS).
  let courant = el;
  let imageDeFond = false;
  while (courant) {
    const cs = getComputedStyle(courant);
    if (cs.backgroundImage && cs.backgroundImage !== 'none') imageDeFond = true;
    const m = cs.backgroundColor.match(/rgba?\\(([^)]+)\\)/);
    if (m) {
      const parties = m[1].split(',').map(s => parseFloat(s));
      const alpha = parties.length > 3 ? parties[3] : 1;
      if (alpha > 0) return { couleur: cs.backgroundColor, image_de_fond: imageDeFond };
    }
    courant = courant.parentElement;
  }
  return { couleur: 'rgb(255, 255, 255)', image_de_fond: imageDeFond };
}

return Array.from(document.querySelectorAll('body *')).filter(el => {
  if (!el.offsetParent && el.tagName !== 'BODY') return false;
  const text = (el.textContent || '').trim();
  if (!text) return false;
  return Array.from(el.childNodes).some(n => n.nodeType === 3 && n.textContent.trim());
}).slice(0, 400).map(el => {
  const cs = getComputedStyle(el);
  const fond = fondEffectif(el);
  return {
    selector: cheminCss(el),
    color: cs.color,
    background_color: fond.couleur,
    background_is_image: fond.image_de_fond,
    font_size_px: parseFloat(cs.fontSize),
    font_weight: cs.fontWeight,
    text_sample: (el.textContent || '').trim().slice(0, 40)
  };
});
"""

_JS_IMAGES = _JS_CHEMIN_STABLE + """
return Array.from(document.querySelectorAll('img, svg, [role="img"]')).filter(el => {
  return !!el.offsetParent;
}).map(el => ({
  selector: cheminCss(el),
  alt: el.getAttribute('alt'),
  aria_label: el.getAttribute('aria-label'),
  decorative: el.getAttribute('alt') === '' || el.getAttribute('aria-hidden') === 'true'
}));
"""

_JS_STRUCTURE = """
const headings = Array.from(document.querySelectorAll('h1,h2,h3,h4,h5,h6')).map(h => ({
  level: parseInt(h.tagName[1], 10),
  text: (h.textContent || '').trim().slice(0, 80)
}));
const landmarks = Array.from(document.querySelectorAll('header,nav,main,footer,[role]')).map(el => ({
  tag: el.tagName.toLowerCase(),
  role: el.getAttribute('role')
}));
return {
  title: document.title || '',
  lang: document.documentElement.getAttribute('lang') || '',
  headings: headings,
  landmarks: landmarks,
  skip_link: !!document.querySelector('a.skip-link, a[href="#main"], a[href^="#"][class*="skip"]')
};
"""

_JS_FORM_FIELDS = _JS_CHEMIN_STABLE + """
return Array.from(document.querySelectorAll('input,select,textarea')).filter(el => el.type !== 'hidden').map(el => {
  const id = el.id || '';
  const hasLabelFor = id ? !!document.querySelector('label[for="' + CSS.escape(id) + '"]') : false;
  const wrappingLabel = !!el.closest('label');
  const fieldset = el.closest('fieldset');
  return {
    selector: cheminCss(el) + (el.name ? '[name=' + el.name + ']' : ''),
    tag: el.tagName.toLowerCase(),
    type: el.type || '',
    id: id,
    name: el.name || '',
    has_label_for: hasLabelFor,
    wrapping_label: wrappingLabel,
    aria_label: el.getAttribute('aria-label'),
    aria_labelledby: el.getAttribute('aria-labelledby'),
    required: el.required || el.getAttribute('aria-required') === 'true',
    in_fieldset: !!fieldset,
    fieldset_has_legend: fieldset ? !!fieldset.querySelector('legend') : null
  };
});
"""

_JS_TABLES = _JS_CHEMIN_STABLE + """
return Array.from(document.querySelectorAll('table')).map((t, i) => {
  const ths = t.querySelectorAll('th');
  let thWithScopeOrHeaders = 0;
  const scopes = new Set();
  const lignesAvecTh = new Set();
  ths.forEach(th => {
    if (th.getAttribute('scope') || th.id) thWithScopeOrHeaders++;
    if (th.getAttribute('scope')) scopes.add(th.getAttribute('scope'));
    const tr = th.closest('tr');
    if (tr) lignesAvecTh.add(tr);
  });
  return {
    selector: cheminCss(t),
    has_caption: !!t.querySelector('caption'),
    aria_label: t.getAttribute('aria-label'),
    th_count: ths.length,
    th_with_scope_or_id: thWithScopeOrHeaders,
    header_rows: lignesAvecTh.size,
    scope_values: Array.from(scopes),
    row_count: t.querySelectorAll('tr').length,
    cell_count: t.querySelectorAll('td').length
  };
});
"""

_JS_ERROR_MESSAGES = _JS_CHEMIN_STABLE + """
// RGAA 11.10 concerne la saisie dans un formulaire : restreint aux zones live situées DANS un <form>,
// pour ne pas confondre une bannière générale de page (ex. notification admin) avec un message d'erreur
// de champ — cause de faux positifs constatée au premier audit.
return Array.from(document.querySelectorAll('form [role="alert"], form [aria-live]')).map(el => ({
  selector: cheminCss(el),
  role: el.getAttribute('role'),
  aria_live: el.getAttribute('aria-live'),
  text_sample: (el.textContent || '').trim().slice(0, 80),
  described_field_id: (() => {
    if (!el.id) return null;
    const field = document.querySelector('[aria-describedby~="' + el.id + '"]');
    return field ? (field.id || field.name || field.tagName.toLowerCase()) : null;
  })()
}));
"""


def extract_text_styles(driver):
    return driver.execute_script(_JS_TEXT_STYLES) or []


def extract_structure(driver):
    return driver.execute_script(_JS_STRUCTURE) or {}


def extract_form_fields(driver):
    return driver.execute_script(_JS_FORM_FIELDS) or []


def extract_tables(driver):
    return driver.execute_script(_JS_TABLES) or []


def extract_images(driver):
    return driver.execute_script(_JS_IMAGES) or []


def has_form_fields(driver) -> bool:
    return bool(driver.execute_script(
        "return document.querySelectorAll('input,select,textarea').length > 0;"
    ))


def extract_error_messages(driver):
    return driver.execute_script(_JS_ERROR_MESSAGES) or []


def tab_sequence(driver, max_steps=60):
    """Appuie sur Tab jusqu'à max_steps et enregistre, à chaque étape, l'élément actif et la visibilité
    de son focus (outline ou box-shadow non nuls). Arrête plus tôt si l'élément actif se répète deux fois
    de suite (fin probable du document ou boucle)."""
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.common.action_chains import ActionChains

    body = driver.find_element(By.TAG_NAME, "body")
    body.click()
    sequence = []
    previous_ref = None
    for _ in range(max_steps):
        ActionChains(driver).send_keys(Keys.TAB).perform()
        info = driver.execute_script(
            _JS_CHEMIN_STABLE
            + """
            const el = document.activeElement;
            if (!el || el === document.body) return null;
            const cs = getComputedStyle(el);
            const focusVisible = (cs.outlineStyle !== 'none' && cs.outlineWidth !== '0px') || cs.boxShadow !== 'none';
            return {
              selector: cheminCss(el),
              id: el.id || null,
              focus_visible: focusVisible
            };
            """
        )
        if info is None:
            break
        ref = info["id"] or info["selector"]
        if ref == previous_ref:
            break
        sequence.append(info)
        previous_ref = ref
    return sequence
