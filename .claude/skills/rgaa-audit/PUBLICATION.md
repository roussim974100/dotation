# Proposition — rendre ce skill indépendant d'À Quai, publication ultérieure

Document de travail, rien n'est engagé. Objectif : lister ce qu'il faudrait faire pour extraire ce skill dans
son propre dépôt Git open source, réutilisable par n'importe quel projet, et ce qu'il faudrait décider avant.

## Ce qui est déjà générique (aucun changement nécessaire)

`referentiel/`, `moteur/`, `regles/`, `scripts/run_audit.py`, `tests/`, `adaptateurs/base.py`,
`adaptateurs/exemple.py` : rien n'y mentionne À Quai. C'était l'objectif dès la conception (voir
`SKILL.md` § « Réutiliser ce skill dans un autre projet »).

## Le seul fichier spécifique à À Quai

`adaptateurs/aquai.py` — branché sur `tests/browser/browser_harness.py`, un fichier d'À Quai. Il ne peut pas
partir dans le dépôt public tel quel (il importe un module qui n'existerait pas ailleurs).

## Ce qu'il faudrait faire

1. **Créer le nouveau dépôt** (nom à vérifier côté disponibilité GitHub — `rgaa-audit` est probablement déjà
   pris ; prévoir une alternative, ex. `rgaa-audit-skill` ou un préfixe personnel).
2. **Choisir une licence** — décision qui t'appartient. Le code du skill est original (le référentiel RGAA
   n'est pas reproduit verbatim : seuls les numéros de critère, intitulés paraphrasés et liens vers le
   référentiel officiel sont repris — à revérifier avant publication). Options courantes pour un outil : MIT
   (la plus permissive, la plus simple) ou Apache-2.0 (ajoute une clause brevets). Pas de contrainte du côté
   RGAA/Etalab puisqu'on ne redistribue pas leur texte.
3. **Déplacer tout sauf `adaptateurs/aquai.py`** vers le nouveau dépôt, à sa racine (en conservant la
   structure `SKILL.md` + dossiers, pour qu'il reste installable comme skill Claude Code par un simple clonage
   ou copie dans `.claude/skills/`).
4. **Décider comment À Quai continue à l'utiliser** après l'extraction — deux options :
   - **Sous-module Git** : À Quai référence le nouveau dépôt comme sous-module à l'emplacement actuel, et
     garde `adaptateurs/aquai.py` comme fichier local À QUAI (pas dans le sous-module). Nécessite une petite
     extension du script (`scripts/run_audit.py`) pour charger un adaptateur depuis un chemin externe au
     paquet, pas seulement depuis son propre dossier `adaptateurs/`.
   - **Copie manuelle** : plus simple à mettre en place, mais le cœur du skill se désynchronise du dépôt public
     à chaque mise à jour non reportée à la main. À éviter si le skill évolue encore souvent.
5. **Généraliser le README** : la section sur le piège « driver() invalide les cookies » cite le harnais À
   Quai comme exemple concret — à garder comme illustration, mais formuler la règle générale en premier.
6. **Mettre en place une CI minimale** sur le nouveau dépôt : les 27 tests unitaires ne nécessitent ni
   navigateur ni réseau, donc une CI GitHub Actions basique (juste `pytest`) suffit, sans secret à gérer.
7. **Tagger les versions déjà franchies** (`v0.1.0`, `v0.2.0`) à l'extraction, pour garder l'historique du
   `CHANGELOG.md` lisible dans le nouveau dépôt.
8. **Décider si une annonce sur l'écosystème `skills.sh`** (où le find-skills exploré plus tôt dans ce projet
   puise ses résultats) a un sens — complètement optionnel, à part.

## Ce que je n'ai pas tranché à ta place

Le nom du futur dépôt, la licence, et le choix sous-module vs copie manuelle sont les trois décisions qui te
reviennent avant toute extraction.
