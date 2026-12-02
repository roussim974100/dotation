---
name: rgaa-audit
description: "Audite des pages web par rapport au référentiel RGAA 4.1.2 (contrastes, navigation clavier, formulaires, tableaux, messages d'erreur, ARIA), en combinant inspection du DOM rendu et tests dynamiques Selenium. Produit un rapport local (Markdown + JSON) distinguant contrôles automatisés et contrôles à vérifier manuellement. Ne corrige jamais le code audité."
version: 0.2.0
---

# rgaa-audit

Skill générique d'audit d'accessibilité RGAA 4.1.2, réutilisable d'un projet à l'autre. Il ne connaît aucune
application en particulier : un **adaptateur** (`adaptateurs/`) dit comment joindre l'application à auditer
(URL déjà démarrée, ou instance isolée à lancer). Pour À Quai, l'adaptateur `adaptateurs/aquai.py` réutilise
`tests/browser/browser_harness.py` déjà présent dans ce dépôt.

## Garde-fous (non négociables)

- **Jamais de correction automatique** : ce skill lit et rapporte, il ne modifie jamais le code de l'application
  auditée.
- **Fonctionnement entièrement local** : aucun appel réseau sortant hors `127.0.0.1`/`localhost`. Pas de CDN, pas de
  service de vérification en ligne, pas de téléchargement de référentiel à l'exécution (le référentiel RGAA est un
  fichier local du skill, `referentiel/rgaa-4.1.2.json`).
- **Aucune nouvelle dépendance sans autorisation explicite** : le skill n'utilise que Selenium, déjà présent dans ce
  projet pour les tests navigateur. Toute évolution qui demanderait une bibliothèque supplémentaire (ex. un moteur de
  règles type axe-core vendoré localement) doit être proposée et validée avant d'être ajoutée.
- **Aucune donnée personnelle réelle** : l'audit s'exécute sur une instance isolée et vierge (jamais une copie de la
  base de production). Les tests unitaires du skill n'utilisent que des fixtures synthétiques.
- **Un contrôle automatisé réussi n'est jamais une preuve de conformité RGAA complète.** Chaque rapport rappelle en
  en-tête la proportion de critères couverts automatiquement et liste explicitement ce qui reste à vérifier à la
  main. Le statut `conforme` n'est jamais utilisé seul comme verdict final — voir « Statuts » ci-dessous.

## Déclencheurs

- `/rgaa-audit` ou demande explicite d'audit d'accessibilité RGAA sur une ou plusieurs pages.
- Jamais déclenché automatiquement en tâche de fond.

## Statuts possibles pour un contrôle

| Statut | Signification |
|---|---|
| `non_conforme` | Le contrôle automatisé a détecté une violation du critère |
| `conforme` | Le contrôle automatisé n'a rien détecté *pour ce qu'il sait vérifier* — ne clôt pas le critère |
| `a_verifier_manuellement` | Le critère n'est pas automatisable (jugement humain requis) |
| `non_teste` | Le contrôle n'a pas pu s'exécuter sur cette page (ex. élément absent, état non atteint) |
| `non_applicable` | Le critère ne concerne pas cette page (ex. pas de tableau sur la page) |

## Criticité (convention interne, pas une notion officielle du RGAA)

- `bloquant` : empêche l'usage de la fonctionnalité pour une personne en situation de handicap (ex. champ de
  formulaire sans nom accessible, piège au clavier).
- `majeur` : gêne sérieusement l'usage sans l'empêcher totalement (ex. contraste insuffisant sur un texte secondaire).
- `mineur` : écart au référentiel à faible impact d'usage (ex. attribut `scope` absent sur un tableau simple à 2
  colonnes déjà compréhensible par la structure).

## Utilisation

```bash
python .claude/skills/rgaa-audit/scripts/run_audit.py --adapter aquai --pages index.html form.html restitution.html
```

Écrit un rapport dans `docs/audit/rgaa/<horodatage>.md` et `.json`, et affiche un comparatif avec le rapport
précédent le plus récent du même dossier (progrès / régressions par critère).

## Portée couverte (v1)

Thématiques RGAA : contrastes (3.2/3.3), clavier et focus (10.7, 12.*), formulaires (11.*), tableaux (5.*), messages
d'erreur (11.10), structure/ARIA (8.*, 9.*). Voir `referentiel/rgaa-4.1.2.json` pour le détail des critères couverts
et leur source officielle. Extension progressive prévue à l'ensemble des pages de l'application, au-delà de
`index.html`, `form.html`, `restitution.html` pris comme premier périmètre.

## Limites connues

- Le contraste (3.2) résout l'arrière-plan effectif en remontant les ancêtres, mais s'arrête à une couleur
  unie : un fond en `background-image` est signalé `a_verifier_manuellement`, jamais deviné.
- Le focus visible (10.7) ne reconnaît que les techniques outline/box-shadow ; un indicateur construit
  autrement (changement de fond, de bordure...) peut produire un faux `non_conforme` — d'où une criticité
  `majeur` plutôt que `bloquant`, et une vérification humaine recommandée avant correction.
- La comparaison entre deux audits (`moteur/comparaison.py`) suit un résultat par `(critère, page, sélecteur)`,
  le sélecteur étant un chemin positionnel stable (`moteur/dom_query.py`, `cheminCss`) : fiable tant que la
  page garde la même structure entre deux exécutions, moins si du contenu dynamique déplace les éléments.

## Réutiliser ce skill dans un autre projet

Copier le dossier `rgaa-audit/` tel quel, puis écrire un nouvel adaptateur dans `adaptateurs/` sur le modèle de
`adaptateurs/exemple.py` (voir `README.md`). Aucun autre fichier du skill ne doit être modifié pour un nouveau
projet.
