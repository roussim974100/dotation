from regles import contrastes


def test_contraste_insuffisant_est_signale():
    noeuds = [{"selector": "p#a", "color": "rgb(200, 200, 200)", "background_color": "rgb(255, 255, 255)",
               "font_size_px": 16, "font_weight": "400", "text_sample": "texte clair sur blanc"}]
    findings = contrastes.evaluer(noeuds, "page-test")
    assert findings[0].statut == "non_conforme"
    assert findings[0].criticite == "majeur"


def test_contraste_suffisant_est_conforme():
    noeuds = [{"selector": "p#b", "color": "rgb(0, 0, 0)", "background_color": "rgb(255, 255, 255)",
               "font_size_px": 16, "font_weight": "400", "text_sample": "texte noir sur blanc"}]
    findings = contrastes.evaluer(noeuds, "page-test")
    assert findings[0].statut == "conforme"


def test_fond_resolu_depuis_un_ancetre_est_utilise():
    # moteur/dom_query.py résout désormais le fond effectif côté navigateur (remontée des ancêtres) ;
    # la règle reçoit donc toujours une couleur de fond opaque, jamais rgba(...,0).
    noeuds = [{"selector": "span#d", "color": "rgb(255, 255, 255)", "background_color": "rgb(0, 0, 0)",
               "font_size_px": 16, "font_weight": "400", "text_sample": "x", "background_is_image": False}]
    findings = contrastes.evaluer(noeuds, "page-test")
    assert findings[0].statut == "conforme"


def test_fond_image_est_a_verifier_manuellement():
    noeuds = [{"selector": "p#e", "color": "rgb(255, 255, 255)", "background_color": "rgb(0, 0, 0)",
               "font_size_px": 16, "font_weight": "400", "text_sample": "x", "background_is_image": True}]
    findings = contrastes.evaluer(noeuds, "page-test")
    assert findings[0].statut == "a_verifier_manuellement"


def test_grand_texte_gras_a_un_seuil_abaisse():
    assert contrastes._texte_large(18.66, "700") is True
    assert contrastes._texte_large(16, "400") is False


def test_texte_en_image_sans_image_est_non_applicable():
    findings = contrastes.evaluer_texte_image([], "page-test")
    assert findings[0].statut == "non_applicable"


def test_texte_en_image_avec_image_non_decorative_est_a_verifier():
    images = [{"selector": "img#logo", "alt": "Logo", "decorative": False}]
    findings = contrastes.evaluer_texte_image(images, "page-test")
    assert findings[0].statut == "a_verifier_manuellement"


def test_image_decorative_est_ignoree():
    images = [{"selector": "img#deco", "alt": "", "decorative": True}]
    findings = contrastes.evaluer_texte_image(images, "page-test")
    assert findings[0].statut == "non_applicable"
