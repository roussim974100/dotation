# Changelog — rgaa-audit

Versionnement du skill lui-même (indépendant de la version de l'application auditée).

## 0.1.0 — 2026-12-02

Première version :
- référentiel RGAA 4.1.2 (sous-ensemble couvert : contrastes, clavier/focus, formulaires, tableaux, messages
  d'erreur, structure/ARIA) ;
- règles d'évaluation pures (testables sans navigateur) + extraction DOM via Selenium ;
- rapport Markdown + JSON avec statuts `non_conforme` / `conforme` / `a_verifier_manuellement` / `non_teste` /
  `non_applicable`, criticité `bloquant` / `majeur` / `mineur` ;
- comparaison entre deux rapports successifs (progrès / régressions) ;
- adaptateur À Quai (`adaptateurs/aquai.py`, instance isolée vierge via `tests/browser/browser_harness.py`) et
  adaptateur d'exemple générique ;
- périmètre initial : `index.html`, `form.html`, `restitution.html`.

## 0.2.0 — 2026-12-02

Suite à la relecture du premier audit :

- **Contraste (3.2)** : résolution de l'arrière-plan effectif en remontant les ancêtres (au lieu de se limiter
  à l'élément porteur du texte, presque toujours transparent) — fait tomber le bruit `non_teste` de 174 à 2
  résultats sur le périmètre audité. Les fonds avec `background-image` sont désormais détectés et renvoyés en
  `a_verifier_manuellement` plutôt que deviné.
- **Texte en image (3.3)** : nouveau contrôle (`non_applicable` si aucune image non décorative, sinon
  `a_verifier_manuellement` — ce critère ne peut pas être tranché par inspection du DOM seul).
- **Correction d'un faux positif sur les messages d'erreur (11.10)** : seules les zones `role="alert"`/
  `aria-live` **situées dans un `<form>`** sont désormais évaluées — une bannière générale de page (ex.
  notification d'administration) n'est plus confondue avec un message d'erreur de champ.
- **11.13 (champ obligatoire)** : un `required`/`aria-required` ne suffit plus à conclure automatiquement à la
  conformité (l'attribut rend le caractère obligatoire détectable par un lecteur d'écran, mais le critère exige
  aussi une indication visible dans l'étiquette) — reclassé en `a_verifier_manuellement`.
- **10.7 (focus visible)** : criticité ramenée de `bloquant` à `majeur`, le contrôle ne détectant que les
  techniques outline/box-shadow et pouvant donc produire un faux positif sur un indicateur de focus construit
  autrement (changement de fond, de bordure...).
- **Zone `<main>`** : rattachée au critère 12.6 (zones de regroupement atteignables) au lieu de 9.1 (titres),
  qui ne concernait pas ce point.
- **Tableaux (5.6/5.8/5.9)** : statut `non_applicable` explicite pour les tableaux de mise en forme (au lieu
  d'omettre silencieusement le contrôle) ; 5.6 (résumé) n'est exigé que pour les tableaux jugés complexes
  (plusieurs lignes d'en-têtes, ou en-têtes à la fois en ligne et en colonne) — `non_applicable` sinon.
- **Données fictives pour `restitution.html`** : l'adaptateur À Quai crée désormais, par appel API réel (pas
  d'écriture SQL directe), un dossier entièrement fictif (bénéficiaire « Test Audit-RGAA », ressource
  « Matériel fictif (audit RGAA) ») en phase de restitution, pour que la page se rende complètement. Correction
  en cours de route : la création devait avoir lieu AVANT la création du driver de chaque page, car chaque appel
  à `Instance.driver()` régénère le hash du mot de passe admin et invalide le cookie de session des drivers déjà
  créés — sinon la page redirigeait silencieusement vers `/login`.
- 10 nouveaux tests unitaires (26 au total), sur fixtures synthétiques.

Corrections apportées avant validation du jalon 0.2.0 (même version, relecture finale) :

- **Sélecteurs stables pour la comparaison** (`moteur/dom_query.py`, `cheminCss`) : remplacement du sélecteur
  `tag` ou `tag#id` (très souvent dupliqué — tous les `<span>` anonymes d'une page portaient le même
  sélecteur) par un chemin positionnel déterministe (`tag:nth-of-type(n)` à chaque niveau depuis `<body>`,
  avec raccourci sur l'`id` quand il existe). Deux exécutions successives sur la même page passent de 14 à
  **395 résultats identifiés comme identiques sur 600** (comparaison `(critère, page, sélecteur)`).
- **Tableaux sans `<th>` mais en grille (5.6/5.7/5.8/5.9)** : un tableau sans `<th>` n'est plus automatiquement
  qualifié de « mise en forme » (`conforme` sur 5.7) dès qu'il a plusieurs lignes ET plusieurs colonnes — ce
  pourrait être un tableau de données mal balisé. Dans ce cas ambigu, les quatre critères passent en
  `a_verifier_manuellement` plutôt que `conforme`/`non_applicable`. Le cas non ambigu (une seule ligne ou une
  seule colonne) garde le verdict automatique.
- **Focus clavier incertain (10.7)** : un élément sans indicateur de focus détecté (outline/box-shadow) n'est
  plus affiché en `non_conforme` (verdict certain) mais en `a_verifier_manuellement` (type de contrôle
  `humain`) — le contrôle ne sachant reconnaître qu'une partie des techniques valides, l'incertitude doit
  rester visible plutôt que déguisée en non-conformité.

### Limites connues (non corrigées dans cette version)

- La comparaison entre audits identifie un résultat par `(critère, page, sélecteur)` ; même avec le chemin
  positionnel stable, un élément peut se déplacer légèrement dans le DOM d'une exécution à l'autre (contenu
  dynamique, ordre de rendu asynchrone) et ne plus matcher exactement.
- La détection du focus visible (10.7) ne reconnaît que les techniques outline/box-shadow.
