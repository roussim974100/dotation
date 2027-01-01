# Historique des versions — À Quai

## [3.78.0] - 2027-01-01 — Fenêtre « Nouveautés », bouton « Accueil » partout

- Le numéro de version du pied de page devient cliquable pour une personne connectée (et un bouton dans « À propos ») : fenêtre
  « Nouveautés », versions depuis la 3.70, rédigées sans jargon et classées Nouveau / Amélioré / Corrigé. Un point signale une
  version pas encore consultée (`localStorage`, propre à chaque navigateur). Les pages publiques gardent un simple texte.
- Textes dans `backend/release_notes.json`, servis par `GET /api/release-notes` (connexion requise, aucun appel extérieur) ; ce
  fichier est distinct du CHANGELOG, qui reste technique. **À compléter à chaque version** : `tests/test_release_notes.py` échoue sinon.
- **Bouton « Accueil »** sur toutes les pages sauf l'accueil, même place et même aspect (`initHomeLink`, `ui.js`) : il manquait sur la
  fiche, les deux étapes de restitution et la page de blocage, où seul le logo y ramenait. Sur une fiche modifiée, le navigateur demande
  confirmation avant de quitter.
- Fichiers : `frontend/js/release-notes.js` (chargé au premier clic par `ui.js`), `style.css`, `routes/pages.py`. Aucune migration.
- Tests : `tests/test_release_notes.py`, `tests/browser/check_release_notes.py`.

## [3.77.1] - 2027-01-01 — Restauration d'un dossier, contrôle de santé, départ sans matériel

- Le contrôle de santé quotidien plantait au moment de consigner un problème dans le journal (écriture hors requête) : l'anomalie
  trouvée restait invisible. Elle est désormais consignée, avec « system » comme auteur. Test : `tests/test_health_log_background.py`.
- **Restauration d'un dossier supprimé, périmètre** : un compte limité à son service pouvait restaurer le dossier d'un autre service
  s'il connaissait son identifiant de corbeille. Le droit est vérifié sur le contenu gardé dans la corbeille (service, créateur, titulaire).
- **Restauration d'un dossier supprimé, parc et stock** : le matériel restait « en stock » alors que l'agent l'avait toujours. La libération
  est compensée dans les deux journaux (événement et mouvement `restored`, rien n'est effacé), aussi depuis la corbeille d'administration ;
  ce qui est arrivé à l'objet entre-temps l'emporte. Un dossier restauré peut être supprimé de nouveau.
- **Contrôle de santé** : les objets rendus, les brouillons et les objets perdus, réformés ou en réparation ne sont plus comptés comme
  « attribués mais absents du parc ».
- **Signature à distance d'un départ sans matériel** (seulement des accès à fermer) : le lien était toujours refusé. Il est accepté une fois
  l'étape 2 enregistrée, et le signataire voit la liste des accès et leur traitement (jamais les notes internes).
- Tests : `tests/test_restore_health_access_links.py`, `tests/browser/check_restitution_qr_attente.py`.

## [3.77.0] - 2027-01-01 — « Gérer une dotation », suivi des mobilités et des départs, cloisonnement des dossiers

**Un seul bouton sur l'accueil : « Gérer une dotation »** (remplace « Nouvelle attribution »), puis « Que voulez-vous faire ? » :
- **Une personne arrive** : nom et prénom ; un dossier existant à ce nom est signalé avant d'en créer un autre, sinon le
  formulaire s'ouvre prérempli (le nom passe par `sessionStorage`, jamais par l'adresse).
- **Modifier un dossier** : recherche sans accents ni ordre imposé, puis les actions adaptées à l'état de chaque dossier et aux
  droits (reprendre, gérer les ressources, signer l'ajustement, poursuivre la restitution, nouvelle attribution). Aucune
  « nouvelle attribution » n'est proposée si la personne a déjà un dossier ouvert.
- **Une personne nous quitte** : ouvre la fenêtre « Nouvelle restitution » existante.
- Nouveau fichier `frontend/js/dotation-modal.js` ; Ctrl+K, aide et guide alignés ; lien direct `index.html#dotation=…`.

**Suivi d'un changement de service** (`models/followup.py`, `js/follow-up.js`, migration 11)
- Un changement de service (par « Ajuster ») ouvre un contrôle en tête de la fiche : chaque ressource conservée attend une réponse,
  « Inchangé » compris. « À modifier » et « À remplacer » restent ouvertes jusqu'à « Fait », « À retirer » jusqu'au retrait réel.
  Auteur, date et commentaire facultatif sont gardés ; les contrôles précédents restent consultables. Rien n'est bloqué.
- Nouveau droit `forms.followup` (groupes `admin` et `administration` par défaut, modifiable dans Admin > Comptes).
- « Mes tâches » et la cloche : contrôles à faire, en retard après 3 jours, visibles des administrateurs après 7.
- Les changements de service antérieurs ne sont pas repris.

**Suivi d'un départ** : avancement en tête de la fiche (matériel, accès, signature). Le « Fait » d'un service et le champ « action
réalisée » de la restitution étaient deux suivis sans lien : remplir l'un remplit désormais l'autre.

**Accès laissés ouverts (défauts déjà présents)**
- Les services reçoivent la tâche « à fermer » dès que la restitution est enregistrée, même si sa signature est encore attendue ;
  « à fournir » n'apparaît plus pour une personne qui part.
- Une ressource rendue puis redonnée par « Ajuster » gardait l'état « rendu » : ni détenue, ni à fermer au départ, et impossible à
  retirer. Elle repart de zéro : de nouveau « à fournir », puis « à fermer » ; parc et stock la comptent comme détenue. L'ancienne
  attribution reste dans l'historique de l'ajustement.
- L'ancienneté d'une ressource ajoutée par ajustement part de l'ajout, plus de la création du dossier (faux retards).

**Confidentialité et droits (défauts déjà présents)**
- Un profil à données masquées recevait quand même le dossier complet (nom, signature) dans la réponse de la liste et du
  détail, et pouvait chercher sur les vrais noms : tout est désormais masqué, et la recherche porte sur le service et le mandat.
- Ce même profil pouvait remplacer de vraies valeurs par les valeurs masquées, en créant un dossier rattaché à une personne
  connue ou en enregistrant une restitution (signature effacée comprise) : refusé (`masked_scope_read_only`).
- Un compte limité à son service ne voyait pas les autres dossiers dans la liste, mais pouvait les ouvrir, les modifier ou les
  exporter : même cloisonnement partout (`models/access.py`). Le créateur d'un dossier et le titulaire d'un service dont une
  ressource y figure gardent l'accès.
- `POST /api/forms` avec l'identifiant d'un dossier existant le modifiait sans `forms.edit` : refusé (409 `form_exists`).

Tests : `tests/test_form_access_scope.py`, `tests/test_followup.py`, `tests/browser/check_dotation_modal.py`,
`tests/browser/check_follow_up.py`.

## [3.76.1] - 2026-11-23 — Correctif : matériel restitué bloquant l'enregistrement d'un autre dossier

Constat réel (signalé par le propriétaire) : impossible d'enregistrer un dossier, même sans rien modifier, à
cause du blocage « numéro de série déjà attribué à un autre dossier actif » (3.76.0). Cause : un dossier de
restitution clos (`returned`) n'avait jamais reçu de condition de retour explicite pour un de ses objets
(saisie incomplète à la finalisation) ; la synchronisation du parc laissait donc l'unité « attribuée » à ce
dossier pourtant terminé, indéfiniment.

- `backend/models/units.py` (`sync_units_for_form`) : un dossier clos (`returned`) dont un objet n'a aucune
  condition de retour enregistrée est désormais considéré rendu par défaut, au lieu de rester « attribué » à
  un dossier déjà terminé.
- `backend/models/forms.py` (`_find_duplicate_resource_label`) : filet de sécurité complémentaire — un
  enregistrement qui ne modifie pas la valeur en conflit (inchangée depuis le dernier enregistrement de CE
  dossier) n'est plus bloqué ; seule une saisie qui *crée* ou *change vers* un nouveau conflit l'est.
- Donnée réelle corrigée sur la copie de développement (sauvegarde avant écriture, comme les autres réparations
  admin) : l'unité concernée n'est plus faussement « attribuée » à son dossier de restitution terminé.
- Vérifié en navigateur (Chrome, instance isolée sur copie jetable) : la fiche concernée s'enregistre à
  nouveau sans erreur. Tests ajoutés : `tests/test_units.py`, `tests/test_resource_duplicate_block.py`.

## [3.76.0] - 2026-11-22 — Fusion manuelle des doublons de personnes

Suite du constat de l'audit de pérennité (47 fiches « personne » pour 34 dossiers sur la copie de production) :
une fusion automatique par identité avait été tentée en session autonome puis annulée, car elle entrait en
conflit avec le garde-fou qui refuse de deviner qu'une personne est la même sans `personId` explicite repris
(pour ne jamais fusionner deux homonymes différents). Ce correctif reste dans cet esprit.

- **Admin > Base de données > Doublons de personnes** : analyse en lecture seule qui ne regroupe que les fiches
  ayant exactement le même nom, prénom et service ; fusion manuelle, un couple à la fois, avec confirmation.
  Aucun dossier n'est supprimé ni modifié dans son contenu — seul leur rattachement (`person_id`) est repointé
  vers la fiche conservée, colonne et `payload_json` compris. Copie de sécurité de la base avant chaque fusion,
  comme pour le rattachement des champs orphelins.
- Testé via une instance isolée (copie jetable de la base réelle, jamais `backend/dotation.db` lui-même) :
  scan, fusion, intégrité des deux dossiers d'origine après fusion. Un bug trouvé pendant ce test (le message de
  succès écrasait la liste des doublons restants) a été corrigé et revérifié.

## [3.75.0] - 2026-11-22 — Remédiation P0→P2 de l'audit de pérennité (session autonome)

Suite à l'audit de pérennité du 22/11/2026 (`scripts/Audit_Perennite_A_Quai_2026-11-22.pdf`), traité en session
autonome pendant l'absence du propriétaire. Détail complet, décisions et items reportés : rapport de session
(`scripts/Rapport_Session_Autonome_2026-11-22.pdf`, non gitté).

### 🔒 P0 — Filets de sécurité
- **Permissions unifiées** : `backend/permissions.py` (module orphelin, sa propre copie périmée de `DEFAULT_GROUPS`, déconnectée du vrai système) supprimé ; ses 6 tests, qui ne vérifiaient que ce module mort, remplacés par des tests qui vérifient le vrai `app.py:DEFAULT_GROUPS` et la cohérence `TOGGLEABLE_PERMISSIONS` / `PERMISSION_INFO`.
- **Échec silencieux de synchronisation du parc détecté** : nouvel invariant `unsyncedUnitAssignments` (`models/health.py`) — un objet « attribué » dans un dossier sans unité de parc correspondante (`sync_units_for_form` avait échoué en silence) est désormais signalé au contrôle de santé.
- **Sauvegarde non restaurable refusée** : `run_send` (`backup_targets.py`) vérifie désormais chaque archive (`diagnose_archive` : intégrité, tables, comptes) avant de l'envoyer, plutôt que de ne suivre que le succès de l'envoi.

### 🟡 P1 — Validé, écrit et testé (rien exécuté sur de vraies données)
- **Déploiement concurrent validé en local** : 12 processus séparés, 360 écritures (`POST /api/forms`), 0 `database is locked` — documenté dans `docs/ARCHITECTURE_DONNEES.md` §9 (gunicorn indisponible sur Windows, processus concurrents utilisés à la place, même question posée à SQLite).
- **Conversion de l'ancien format matériel/immatériel** : nouveau module `models/legacy_conversion.py`, écrit et testé sur données synthétiques, volontairement **non branché** sur une route ni un script d'exécution — prêt pour une revue avant un lancement sur une copie de production.
- **Doublons de personnes : tenté puis annulé.** La correction (rechercher une personne existante par identité avant d'en créer une nouvelle) entre en conflit avec un garde-fou délibéré déjà en place (`tests/test_person_grouping.py` : « sans reprise explicite du personId, ne jamais deviner qu'il s'agit de la même personne », pour ne jamais fusionner deux homonymes différents). Code annulé ; décision à trancher par le propriétaire (voir rapport de session).

### 🧹 P2 — Consolidation structurelle
- **Permissions** : 15 des 17 contrôles manuels de `routes/forms.py` remplacés par `@permission_required(...)`, déjà la norme partout ailleurs.
- **Imports différés clarifiés** : celui de `models/settings.py` (aucun cycle réel) remonté en tête de fichier ; les 3 autres (chargement paresseux de `backup`/`update_check`, volontaire) commentés pour ne plus être confondus avec un contournement de cycle.
- **Champs orphelins → notifications** : nouvelle tâche `orphan_fields` (réservée à `users.manage`), pour que ce contrôle ne reste plus un bouton qu'on oublie de cliquer.
- **Non traités dans cette session** (trop volumineux/risqués pour une session sans supervision) : exposer les résumés de ressources dynamiques via l'API (3 implémentations divergentes aujourd'hui), découper `routes/admin.py` (1951 lignes) et `routes/forms.py`. Détail et plan dans le rapport de session.

Tests : +25 cas sur 6 nouveaux fichiers de test, suite complète verte à chaque étape (660 passed avant la version finale).

## [3.74.4] - 2026-11-22 — Ressources immatérielles dans Progression, cache robuste à tout redémarrage

### 🔧 Les ressources immatérielles (email, VPN, zone alarme) comptaient comme jamais rendues
- Constat en conditions réelles (Dominique GIRAUD, Alexia LEROUYER) : leur accès e-mail, sélectionné à l'attribution, n'a pas de case « Non restitué/Conforme » comme un objet physique — son traitement (désactivation d'accès) est suivi à part dans `restitution.immaterielActions`, jamais dans `restitution.items`. `summarize_restitution_progress` (3.74.3) les comptait donc comme indéfiniment en attente. Corrigé : une ressource immatérielle est désormais jugée réglée via `immaterielActions[clé].actionDone`, pas via l'état « matériel ». Même correction côté infobulle au survol du statut (`frontend/js/dashboard-preview.js`), qui dupliquait le même calcul sans le savoir.
- `frontend/js/storage.js` (`getDraftProgressMetrics`) : le repli « Prêt »/« À compléter » pensé pour l'attribution (date de prise de poste dépassée) ne doit plus s'appliquer une fois un dossier en phase de restitution — il masquait « Restitution en retard » derrière un libellé qui ne voulait rien dire pour une restitution.

### 🔒 Le cache de la liste des dossiers résiste maintenant à tout redémarrage du serveur
- Le correctif ETag de la 3.74.3 (version de l'appli dans l'empreinte) ne suffisait pas en itération rapide : plusieurs correctifs de calcul se sont succédé ce soir sous le même numéro de version avant qu'on pense à l'incrémenter, donc le cache restait valide malgré le redémarrage. Nouvel identifiant `_PROCESS_BOOT_ID` (`backend/routes/forms.py`), régénéré à chaque chargement du module : **tout** redémarrage invalide désormais le cache, qu'on bump la version ou non.
- Fichiers : `backend/models/workflow.py`, `backend/routes/forms.py`, `frontend/js/storage.js`, `frontend/js/dashboard-preview.js`. Aucune migration.
- Tests : `tests/test_restitution_progress.py` (+1 cas), `tests/test_forms_list_etag_version.py` (+1 cas).

## [3.74.3] - 2026-11-22 — Progression/Pilotage réalistes en restitution, état « Mutualisé »

### 📊 Les colonnes Progression et Pilotage mesurent enfin la restitution, pas l'attribution
- Constat (dossier de Camille SIMONETTI) : une fois un dossier en restitution, « Progression » et « Pilotage » continuaient d'afficher la **complétude de saisie à l'attribution** (champs remplis), sans rapport avec ce qui a été rendu. Un dossier de régularisation (champs jamais saisis par nature) affichait « 0/4 » alors que 3 objets sur 4 avaient bien été rendus, et « Pilotage » pouvait afficher « Prêt » ou « En retard » sans que ça veuille dire quoi que ce soit pour une restitution.
- Nouvelle fonction `summarize_restitution_progress` (`backend/models/workflow.py`), utilisée pour « Progression »/« Pilotage » dès qu'un dossier entre en phase de restitution (`partial_return`, `returned`, ou `awaiting_signature` avec des données de restitution) : « Progression » compte les objets réellement réglés (rendus, perdus, mutualisés...) sur les objets à restituer ; « Pilotage » affiche **Restitution terminée**, **Restitution en cours**, **Restitution en retard** (au-delà du seuil configuré en Admin > Personnalisation) ou **Clôturé malgré du matériel manquant** (dossier clos via `closeAnyway`, 3.74.1 — la fraction reste honnête, mais il n'y a plus rien à relancer). Hors restitution (attribution active), rien ne change.
- Nouvel état de restitution **« Mutualisé »** (`restitution.html`), pour un objet qui ne repasse jamais individuellement par le stock (ex. PC de télétravail transféré directement à la personne suivante) : comme « Perdu »/« Autre », ne bloque pas la clôture du dossier, mais le motif reste visible dans l'historique — à préférer à « Non restitué » + « Clôturer quand même » quand le cas est connu d'avance.
- Fichiers : `backend/models/workflow.py`, `backend/models/forms.py` (`row_to_summary`), `frontend/js/restitution.js`, `frontend/js/restitution-blocage.js`, `frontend/js/dashboard-preview.js` (aperçu au survol, déjà correct pour conforme/dégradé mais pas pour perdu/autre — corrigé au passage). Aucune migration.
- Tests : `tests/test_restitution_progress.py` (10 cas).

## [3.74.2] - 2026-11-22 — Droit dédié pour clôturer malgré un objet non restitué

### 🔒 `forms.restitution_force` : droit séparé, réservé à l'administrateur par défaut
- Le droit d'avoir permis en 3.74.1 (`closeAnyway`) reposait sur `forms.restitution`, déjà détenu par de nombreux groupes (administration, direction, gestion, rédaction) — trop large pour une action qui peut masquer du matériel jamais revenu.
- Nouveau droit dédié **`forms.restitution_force`**, éditable par groupe dans Admin > Comptes, **donné par défaut au seul groupe `admin`** (`PERMISSION_BACKFILLS`, jamais ajouté automatiquement à `administration` ni aux autres). `PATCH /api/forms/<id>/restitution` avec `closeAnyway` refuse (403) sans ce droit, même avec `forms.restitution`.
- Le bouton « Clôturer quand même » (`restitution.html`) et la page `restitution-blocage.html` vérifient ce droit avant de le proposer ; sans lui, un message explique qui contacter.
- Fichiers : `backend/app.py`, `backend/routes/admin.py`, `backend/routes/forms.py`, `frontend/js/admin.js`, `frontend/js/restitution.js`, `frontend/js/restitution-blocage.js`. Aucune migration (le rattrapage se fait via `PERMISSION_BACKFILLS`, comme `forms.adjust` en 3.65.0).
- Tests : `tests/test_restitution_close_anyway.py` (+1 cas : `forms.restitution` seul ne suffit plus).

## [3.74.1] - 2026-11-22 — Clôturer une restitution malgré un objet « Non restitué », page de diagnostic

### 🔓 « Non restitué » ne bloque plus le dossier si on confirme la clôture
- Un objet marqué « Non restitué » (ex. matériel mutualisé — PC de télétravail — qui ne repasse jamais individuellement par le stock) maintenait le dossier « en cours » indéfiniment, sans échappatoire.
- Sur `restitution.html`, « Enregistrer la restitution » propose maintenant une confirmation **« Clôturer quand même »** quand c'est la seule raison du blocage. L'objet garde son état réel (« Non restitué ») dans l'historique ; seul le statut agrégé du dossier passe à « Terminée ». Action journalisée (`closed_despite_missing_items`).
- Nouvelle page **« Pourquoi ce dossier est bloqué ? »** (`restitution-blocage.html`), accessible depuis le menu « ⋯ » d'un dossier « Restitution partielle » : explique en clair quel objet bloque, et propose le même bouton de clôture forcée sans repasser par tout le formulaire de restitution.
- Fichiers : `backend/models/workflow.py` (`derive_restitution_workflow_status`, `compute_effective_workflow_status`), `backend/routes/forms.py` (`update_restitution`), `backend/routes/pages.py`, `frontend/js/restitution.js`, `frontend/js/storage.js`, `frontend/restitution-blocage.html` + `frontend/js/restitution-blocage.js` (nouveaux). Aucune migration.
- Tests : `tests/test_restitution_close_anyway.py` (4 cas).

## [3.74.0] - 2026-11-22 — Annuler une suppression, blocage des doublons de numéro de série

### ↩️ Toast « Annuler » après la suppression d'un dossier
- Supprimer un dossier (seul ou en groupe) propose désormais un bouton **« Annuler »** directement dans le message de confirmation (8 secondes), sans passer par la corbeille d'administration.
- Nouvelle route `POST /api/forms/trash/<id>/restore`, ouverte à la permission `forms.delete` (pas réservée aux administrateurs, contrairement à `/api/admin/trash/<id>/restore`). `DELETE /api/forms/<id>` renvoie maintenant l'identifiant de corbeille (`trash_id`).
- Fichiers : `backend/models/audit.py` (`insert_deleted_item` renvoie l'id), `backend/routes/forms.py`, `frontend/js/ui.js` (`showToast` accepte une action), `frontend/js/storage.js`, `frontend/css/style.css`. Aucune migration.
- Tests : `tests/test_resource_duplicate_block.py`.

### 🔒 Un numéro de série déjà attribué ailleurs bloque désormais l'enregistrement
- La saisie manuelle d'un numéro de série (ou tout champ identifiant d'une ressource dynamique) déjà détenu par un **autre dossier actif** n'était qu'un avertissement affiché à la saisie, sans effet sur l'enregistrement. `persist_form` (chemin unique d'enregistrement d'un dossier) refuse maintenant la sauvegarde (409, `resource_already_held`) — à la création, à la modification et lors d'un ajustement.
- L'avertissement non bloquant existant (pendant la saisie) est conservé tel quel ; seul l'enregistrement final est désormais bloquant.
- Fichiers : `backend/models/forms.py` (`_find_duplicate_resource_label`), `frontend/js/app.js`, `frontend/js/adjustment.js` (message traduit). Aucune migration.
- Tests : `tests/test_resource_duplicate_block.py`.

### 📄 E-mail de la fiche de retraits (déjà fait, backlog mis à jour)
- Vérifié : le bouton « Envoyer par e-mail » de chaque PDF d'ajustement (`prepareAdjustmentPdfEmail`, livré en 3.72.0) répond déjà à ce besoin. Pas de changement de code ; `docs/BACKLOG_PRODUIT.md` mis à jour pour refléter l'état réel.

## [3.73.2] - 2026-10-15 — Pas de lien de signature d'une restitution sans état du matériel

### 🐛 Un lien de restitution vide n'est plus possible
- Il était possible de générer un lien (ou un QR code) de signature pour une restitution dont la **Phase 2** (état du matériel) n'était pas enregistrée : le signataire arrivait sur un récapitulatif **sans aucun matériel** (« Aucun materiel n'a ete renseigne ») et pouvait signer dans le vide.
- Le serveur refuse désormais de créer le lien (`restitution_items_missing`) et l'application affiche : « Enregistrez d'abord l'état du matériel restitué (étape 2 de la restitution) avant de générer le lien de signature. » (QR code, copie du lien et e-mail).
- Un lien déjà créé avant la correction reste valable : il affiche le matériel dès que la Phase 2 est enregistrée.
- Fichiers : `backend/models/signature.py`, `backend/routes/signature.py` (le message accompagne le code d'erreur), `frontend/js/storage.js` (`ensureRestitutionSignatureLink`, `?v=20261015a` sur les 7 pages). Aucune migration.
- Tests : `tests/test_restitution_link_needs_items.py` ; le scénario navigateur `check_restitution_qr_attente.py` crée maintenant un dossier avec une ressource (22 vérifications OK).

## [3.73.1] - 2026-10-15 — Page de signature d'une restitution : seulement les informations utiles

### 🐛 Plus de données techniques affichées au signataire
- Sur la page publique de signature d'une restitution (et dans les exports Excel), le détail d'une ressource du catalogue sans valeur saisie (cas fréquent en **régularisation**) affichait toutes les données internes : identifiant `resource_…`, catégorie, service émetteur, `True`/`False`, schéma de champs complet.
- Le détail ne reprend plus que ce qui a un sens pour la personne : les valeurs réellement saisies (« Marque : … », « Numéro de série : … »), sinon « Sans detail complementaire ». Les champs techniques et les structures (listes, objets, booléens) sont exclus.
- Fichier : `backend/models/workflow.py` (`summarize_resource_item_details`). Aucune migration.

## [3.73.0] - 2026-10-08 — QR code proposé juste après « Enregistrer en attente » d'une restitution

### 📱 Signature à distance d'une restitution : le QR code tout de suite
- Sur l'écran de restitution, quand le mode de signature choisi est **« Signature à distance par lien »**, la fenêtre de fin de **« Enregistrer en attente »** propose maintenant **« Afficher le QR code »** (ou **« Plus tard »**). La personne est souvent encore devant l'agent : elle scanne le code avec son téléphone et signe, sans que l'agent ait à retrouver la ligne dans la liste puis le menu « ⋯ ».
- **La redirection vers la liste n'a lieu qu'à la fermeture du QR code** (jusque-là, l'agent reste sur l'écran). Si le lien ne peut pas être créé, un message d'erreur s'affiche et l'agent **reste sur la page** pour réessayer.
- **Rien n'est proposé** quand la signature a été recueillie sur place ou déclarée impossible (un simple « OK » comme avant). Un clic hors de la fenêtre vaut « Plus tard » : jamais de QR code déclenché par erreur.
- Le lien et le QR sont ceux qui existaient déjà (même fenêtre, avertissement « localhost », date de validité, bouton « Copier le lien »). Aucun changement côté serveur, aucune migration.
- Fichiers : `frontend/js/restitution.js`, `frontend/js/storage.js` (`showSignatureQr` attend la fermeture de la fenêtre et renvoie `false` si elle n'a pas pu s'ouvrir), `frontend/js/signature-qr.js` (option `onClose`), `frontend/restitution.html` (charge le générateur de QR). Les numéros `?v=` de `storage.js`, `signature-qr.js` et `branding.js` sont alignés sur toutes les pages.
- Test : scénario navigateur `tests/browser/check_restitution_qr_attente.py` (22 vérifications : proposition seulement pour la signature à distance, QR affiché avec le lien de la restitution, redirection à la fermeture, « Plus tard », signature impossible, clic hors fenêtre, échec de création du lien).

## [3.72.1] - 2026-10-08 — Fuseau horaire plus clair ; blocage de l'adresse IP au lieu du compte

### 🔒 Connexion : on bloque l'adresse de celui qui insiste, plus le compte de sa cible
- **10 échecs de connexion depuis une même adresse la bloquent pendant 15 minutes** (même avec le bon mot de passe ensuite). Le message dit pourquoi et combien de temps. Réglable : `APP_LOGIN_IP_MAX_FAILURES` (10, `0` = désactivé) et `APP_LOGIN_IP_BLOCK_MINUTES` (15).
- **Un compte n'est plus jamais bloqué** : personne ne peut empêcher un collègue de se connecter en tapant de faux mots de passe à sa place (défaut du verrouillage par compte, qui était désactivé par défaut depuis la 3.72.0 et est **retiré** : plus de « Connexion bloquée » ni de « Débloquer la connexion » dans Admin > Comptes).
- **Seuls les échecs comptent** (mot de passe faux, identifiant inconnu, jeton CSRF invalide, compte inactif) : une connexion réussie ne compte pas, donc un poste partagé ou un kiosque n'est pas pénalisé — et ne remet pas non plus le compteur à zéro. Le blocage commence au 10e échec et **ne se prolonge pas** si l'on insiste ; à sa fin, le compteur repart de zéro.
- **L'adresse vient du serveur** (corrigée par ProxyFix selon les proxys de confiance), jamais d'un en-tête `X-Forwarded-For` falsifiable. Le blocage est journalisé (`login_ip_blocked`, l'adresse seulement : jamais l'identifiant ni le mot de passe).
- À savoir : plusieurs personnes derrière **une même adresse publique** (réseau partagé sans proxy qui transmet l'adresse réelle) partagent le seuil ; derrière Traefik / nginx configurés, chaque poste garde son adresse. Un attaquant réparti sur de nombreuses adresses n'est pas arrêté par cette seule limite.

### 🕒 Fuseau horaire : champ avec suggestions, heure d'été / d'hiver, fuseau écrit sur les signatures
- **Champ où l'on peut écrire** (Administration > Personnalisation > Fuseau horaire) avec une liste de suggestions : on tape un nom (`Europe/Paris`) ou un lieu en français (« Réunion », « belgique » — sans accents ni majuscules) qui devient son nom de fuseau, ou on choisit dans la liste. Les cas courants viennent d'abord (France et outre-mer, Belgique, Suisse, Luxembourg, Canada, Maghreb, Afrique francophone), avec leur décalage ; les autres fuseaux suivent (419 au total, tous acceptés par le serveur). Un fuseau valide absent de la liste se tape et s'enregistre ; un nom inconnu est signalé tout de suite (champ marqué invalide) et refusé à l'enregistrement avec la raison.
- **Heure d'été / heure d'hiver visibles** : sous le champ, quelle heure est en vigueur et **quand a lieu le prochain changement** (« Heure d'été en vigueur. Prochain changement d'heure : dimanche 25 octobre 2026, passage à l'heure d'hiver (UTC+1) »), ou « Ce fuseau n'a pas de changement d'heure ». Calculé dans les deux hémisphères et pour les demi-heures (Inde, UTC+5:30). La conversion des PDF suivait déjà ces changements (testée sur la nuit du 25 au 26 octobre).
- **Le fuseau est écrit à côté des heures de signature et d'ajustement** dans les PDF : « 08/10/2026 09:03 (heure de Paris, UTC+2) ». Quelqu'un qui lit le document de loin ou plus tard sait à quelle heure il se réfère. Une date saisie à la main (remise, prise de fonction) n'est ni convertie ni étiquetée. Rappel : l'heure d'une signature est posée par le serveur, en UTC — le fuseau ou l'horloge de l'agent qui signe n'y change rien.
- La fenêtre d'erreur de la page Personnalisation affiche la raison donnée par le serveur.
- Fichiers : `backend/auth.py` (blocage d'adresse), `backend/routes/pages.py`, `backend/routes/admin.py`, `backend/utils.py` (`format_export_instant`, `timezone_label`), `backend/pdf/adjustment.py`, `frontend/js/admin-branding.js`, `frontend/admin-personnalisation.html`, `frontend/js/admin.js`, `frontend/js/login.js`.

### 🍪 Cookies, et plus aucune dépendance à Internet
- **Bibliothèques hébergées dans l'application** : Bootstrap 5.3.2, Chart.js 4.4.2 et CookieConsent 3.1.0 (`frontend/js/vendor`, `frontend/css/vendor`, licences MIT jointes) ne viennent plus de `cdn.jsdelivr.net`. Sur un intranet sans accès à Internet, ou derrière un pare-feu qui bloque ce CDN, les pages s'affichaient sans mise en forme et le bouton « Cookies » du pied de page **ne faisait rien** (la bibliothèque ne se chargeait pas, sans message). La politique de sécurité (`Content-Security-Policy`) n'autorise désormais que `'self'` pour les scripts, styles et polices : l'application ne contacte aucun serveur externe pour s'afficher.
- Le lien vers `chart.min.css` (fichier inexistant, erreur 404 à chaque ouverture du tableau de bord) est supprimé. Les 29 pages qui chargent `branding.js` portent maintenant un `?v=` (elles n'en avaient pas : un navigateur pouvait garder l'ancienne version).
- **Le bouton « Cookies » dit quand il échoue** : au lieu d'un échec silencieux, un message invite à recharger la page, et le clic suivant réessaie. L'attente du démarrage de la bibliothèque est désormais complète (une erreur remonte au lieu d'être perdue).
- **La fenêtre « Préférences cookies » dit la vérité sur la session** : elle annonçait « publier_session — Durée : session navigateur », faux depuis la 3.67.3. Elle affiche les durées réelles, lues dans les réglages publics (`session.maxHours`, `session.idleMinutes`, donc `APP_SESSION_MAX_HOURS` / `APP_SESSION_IDLE_MINUTES`) : « 12 heures au maximum depuis la connexion, et fermeture après 1 heure sans activité ». Les deux autres cookies sont inchangés.
- Le cookie `publier_session` ne contient que l'identifiant de connexion, une empreinte (HMAC, jamais le mot de passe), les dates de connexion et d'activité et le jeton CSRF.
- **README** : les 7 variables d'environnement ajoutées depuis la 3.67 y figurent (durée de session, blocage d'adresse, retards et cache des tâches).

### 🧪 Tests
- `tests/test_login_ip_block.py` (15 : seuil, autre adresse non touchée, connexions réussies non comptées, blocage de 15 min non prolongé, adresse forgée ignorée, journal sans identifiant), `tests/test_timezone.py` (+4 : fuseau écrit à côté d'un instant), `tests/test_rate_store.py` (adapté au blocage d'adresse), `tests/test_no_external_assets.py` (33 : aucune page ne charge de ressource externe, bibliothèques servies, politique de sécurité sans CDN), scénarios navigateur `check_login_ip_block.py` (9), `check_fuseau.py` (26) et `check_cookies_hors_ligne.py` (9 : aucune requête externe, clic sur « Cookies »). Remplacent `test_login_account_lock.py` et `check_login_lock.py`.

## [3.72.0] - 2026-10-07 — Suite des notifications et sécurité des comptes

### 🔔 Notifications
- **Retrait d'une ressource par un ajustement → tâche « à fermer »** : quand un ajustement retire d'un dossier resté actif une ressource sans retour physique (compte, accès), le service émetteur reçoit la tâche, comme pour une restitution. L'ancienneté part du retrait. (Avant : seule la restitution la créait, donc un compte retiré par un ajustement n'était signalé à personne.)
- **« Tâches des services » dans la fiche du dossier** : sous l'historique des ajustements, ce qui reste à faire (service, ancienneté, « en retard » / « escaladée ») puis ce qui est fait (**par qui, quand**). Aucune donnée sur la personne dans ce bloc ; rien d'affiché pour un dossier sans tâche ni pour qui ne peut pas lire le dossier. API : `GET /api/forms/<id>/service-tasks` (même droit que l'ouverture du dossier).

### 🔒 Sécurité des comptes
- **Verrouillage temporaire par compte — DÉSACTIVÉ PAR DÉFAUT** (décision du propriétaire, 08/10/2026 : un verrouillage permet de bloquer volontairement un compte en échouant exprès ; à reprendre plus tard). Le code reste, en option : `APP_LOGIN_ACCOUNT_MAX_FAILURES=5` l'active (5 échecs de mot de passe en 15 minutes bloquent les tentatives sur ce compte, même avec le bon mot de passe et même depuis une autre adresse ; seuls les échecs comptent, une connexion réussie remet à zéro ; un identifiant inconnu se comporte comme un compte connu ; la clé du compteur est un hachage, jamais l'identifiant tapé). `APP_LOGIN_ACCOUNT_WINDOW_MINUTES` (15) règle la durée. Sans la variable (0), rien n'est compté ni conservé.
- **Débloquer** (utile seulement si le verrouillage est activé) : la liste Admin > Comptes affiche « Connexion bloquée » et propose « Débloquer la connexion » (journalisé).
- **Mot de passe fixé par un administrateur** : à la création d'un compte et à la réinitialisation du mot de passe d'un **autre** compte, la personne doit en choisir un nouveau à sa première connexion (même fenêtre non fermable que pour `admin/admin`) — l'administrateur connaît ce mot de passe. Sur son propre compte, un administrateur n'est pas obligé de le rechanger. Le texte de la fenêtre le dit.

### 📄 PDF et e-mail d'un ajustement
- **Chaque ajustement a maintenant sa fiche PDF** (`GET /api/forms/<id>/pdf/ajustement/<id_ajustement>`, `backend/pdf/adjustment.py`) : bénéficiaire, service (et son changement), ressources ajoutées, ressources retirées avec leur état, date, auteur, et la signature — image manuscrite (en présentiel ou recueillie à distance), « signé à la place par … » avec le motif, ou « en attente de signature : ce document n'a pas encore valeur de preuve ». Même charte que les autres PDF, mêmes droits (export ; jamais pour un profil à données masquées).
- **Dans l'historique des ajustements de la fiche** : « Télécharger le PDF » et « Envoyer par e-mail » (fichier `.eml` avec le PDF en pièce jointe, comme pour les restitutions), visibles seulement pour qui peut exporter. Ces boutons restent actifs sur une fiche signée (nouvel attribut `data-keep-enabled` de `applyLockState`, `app.js`).
- Limite connue, déjà présente dans tous les PDF : les heures sont affichées telles qu'enregistrées (UTC), sans conversion en heure locale.

### 🕒 Fuseau horaire de l'organisation
- **Les heures des PDF et des exports sont maintenant à l'heure locale** de l'organisation (avant : heure UTC brute, soit 1 à 2 h de moins en France ; l'en-tête des PDF prenait l'heure du serveur, donc UTC sous Linux). Réglage **Administration > Personnalisation > Fuseau horaire**, `Europe/Paris` par défaut : il suit l'endroit où se situe l'organisation, quel que soit le fuseau du serveur. Aperçu de l'heure locale à la saisie, bouton « Utiliser le fuseau de ce navigateur », liste des fuseaux connus ; un nom inconnu est refusé avec un message clair.
- **Seules les heures enregistrées avec un fuseau sont converties** (`utc_now()`, signatures, ajustements) : une date saisie à la main (`2026-09-01T09:00:00`, date de remise, date de prise de fonction) est affichée telle quelle, jamais décalée. Heure d'été et d'hiver gérées par les règles du fuseau (nuit du 25 au 26 octobre vérifiée).
- Effet immédiat dans le processus qui enregistre le réglage ; les autres processus (plusieurs workers) le voient sous 30 s. Un réglage illisible en base retombe sur Europe/Paris, jamais d'erreur dans un PDF.
- **Dépendance ajoutée : `tzdata`** (`backend/requirements.txt`) — nécessaire sous Windows ; déjà présente sous Linux. **Réinstaller les dépendances** (`pip install -r backend/requirements.txt`) après la mise à jour.
- La fenêtre d'erreur de la page Personnalisation affiche désormais la raison donnée par le serveur (ex. « Fuseau horaire inconnu ») au lieu d'un texte générique.
- Fichiers : `backend/utils.py` (`get_org_timezone`, `format_export_datetime`), `backend/models/settings.py`, `backend/routes/admin.py`, `backend/pdf/attribution.py`, `frontend/js/admin-branding.js`, `frontend/admin-personnalisation.html`.

### 🧪 Tests
- `tests/test_login_account_lock.py` (18 cas, le verrouillage y est activé explicitement), `tests/test_default_password_change.py` (+3), `tests/test_service_tasks.py` (+7 : ajustement, fiche), `tests/test_adjustment_pdf.py` (6 : contenu du PDF relu avec pypdf, droits, signature), `tests/test_timezone.py` (11 : été / hiver, heure sans fuseau, autre fuseau, validation, en-tête, PDF) ; scénarios navigateur `check_login_lock.py` (7), `check_fiche_taches.py` (9), `check_adjustment_pdf.py` (11), `check_fuseau.py` (11).
- Fichiers : `backend/pdf/adjustment.py`, `backend/auth.py`, `backend/rate_store.py` (`count`, `clear`), `backend/routes/forms.py`, `backend/routes/pages.py`, `backend/routes/admin.py`, `backend/models/service_tasks.py`, `backend/routes/notifications.py`, `frontend/js/form-service-tasks.js`, `frontend/js/admin.js`, `frontend/js/login.js`, `frontend/js/config.js`, `frontend/js/ui.js`, `frontend/form.html`.


## [3.71.0] - 2026-10-06 — Notifications, lot 4 : retards, escalade, page « Mes tâches »

### 🔔 Relances, escalade et une page pour tout voir
- **En retard après 3 jours** : une tâche de service plus ancienne est marquée « ⏰ En retard · N j » (en toutes lettres, pas seulement par la couleur), dans la liste, dans le panneau de la cloche (« N en retard ») et dans la page « Mes tâches ». L'ancienneté part de la création du dossier (à fournir) ou de la date de restitution (à fermer) ; une date future (départ planifié) n'est jamais en retard. Seuils réglables : `APP_TASK_LATE_DAYS` (3) et `APP_TASK_ESCALATE_DAYS` (7).
- **Escaladée après 7 jours** : la tâche apparaît **aussi chez les administrateurs** (« ⚠ Escaladée aux administrateurs »), qui peuvent la terminer. Avant, un administrateur ne voyait que les tâches d'un service sans titulaire.
- **Page « Mes tâches »** (`tasks.html`, lien « Tout voir » de la cloche et entrée du menu du compte) : toutes les tâches qui me concernent, filtrables par type et « seulement en retard », avec « Fait » sur chaque ligne.
- **Terminées ces 30 derniers jours** : qui a fait quoi, et **« Rouvrir »** pour un « Fait » enregistré par erreur (la tâche revient chez tous les titulaires ; réservé aux titulaires du service et aux administrateurs ; journalisé).
- **Pas de purge « à 90 jours » des « Fait »** (prévue au cadrage) : ces lignes sont la mémoire du « déjà fait » — les supprimer ferait réapparaître la tâche tant que le dossier existe. Seuls les « Fait » d'un dossier **supprimé** sont purgés (au démarrage, `purge_orphans`).
- Pas d'e-mail : le retard est un état visible, pas un message envoyé.
- Fichiers : `backend/models/service_tasks.py`, `backend/routes/notifications.py`, `backend/app.py` (purge au démarrage), `frontend/tasks.html`, `frontend/js/tasks.js`, `frontend/js/notifications.js` (tableaux réutilisables), `frontend/js/ui.js`, `frontend/css/style.css`.

### 🧪 Tests
- `tests/test_service_tasks.py` : 29 cas (retard, seuils, escalade, réouverture, historique, masquage, purge, page). Scénario navigateur `tests/browser/check_tasks_page.py` (17 vérifications). `check_menu.py` attend le nouveau lien ; `check_session_terminee_ailleurs.py` laisse la page finir de charger avant de révoquer (course de timing).


## [3.70.0] - 2026-10-06 — Notifications, lot 2 : tâches de service

### 🔔 Ce que doit faire chaque service, et un « Fait » partagé
- **« Ressources à fournir »** : dès qu'un dossier attribue une ressource (dossier en attente de signature ou actif, élément non rendu), **tous les titulaires du service de la ressource** reçoivent la tâche (créer le compte, l'accès, préparer le matériel). Elle disparaît si le dossier est annulé ou restitué, ou si l'élément est retiré.
- **« Ressources à fermer »** : quand un dossier passe en restitution, les ressources **sans retour physique** (comptes, accès : « doit être restituée » décoché) deviennent une tâche pour le service émetteur — le matériel à rendre reste suivi par la restitution elle-même.
- **« Fait »** (bouton sur chaque ligne de la fenêtre « Ressources à fournir / à fermer ») : enregistre qui et quand (`service_task_done`), et **la tâche disparaît pour tous les titulaires du service**. « À fournir » et « à fermer » sont deux décisions distinctes (le compte créé doit être fermé au départ). Le « Fait » est indépendant des lignes d'éléments : il survit à un nouvel enregistrement du dossier, et n'écrit rien dans le contenu (signé) du dossier.
- **Repli sur les administrateurs** si le service n'a aucun titulaire actif (comptes supprimés, désactivés ou liste vide) : la ligne le précise. Une ressource sans service du catalogue reste dans la tâche « choisir le service ».
- **Aucune donnée personnelle pour un profil masqué** : le nom de la personne n'est affiché qu'à un lecteur en portée complète ; un profil masqué voit « Dossier du jj/mm/aaaa ». Le lien « Ouvrir le dossier » n'apparaît que pour qui peut le lire. Rien dans le journal.
- **Migration 10** (sauvegarde automatique avant application) : crée `service_task_done` et **considère l'existant comme traité** (tous les éléments des dossiers non brouillons) : sans cela, les centaines d'attributions historiques deviendraient d'un coup des tâches. Seuls les nouveaux éléments et les brouillons validés plus tard en créent.
- Le calcul est mis en cache 30 s par compte (`APP_NOTIFICATIONS_CACHE_SECONDS`) ; le cache est vidé à chaque enregistrement de dossier et à chaque « Fait ».
- **Pas encore** : retrait d'une ressource par un ajustement (→ « à fermer »), relances J+3 / escalade J+7, historique « Fait par X le … » dans la fiche du dossier, page « Mes tâches ».
- Fichiers : `backend/models/service_tasks.py`, `backend/models/notifications.py`, `backend/routes/notifications.py`, `backend/models/forms.py` (vidage du cache), `backend/migrations.py`, `frontend/js/notifications.js`, `frontend/css/style.css`.

### 🧪 Tests
- `tests/test_service_tasks.py` (16 cas : titulaires, partage du « Fait », refus, survie à un nouvel enregistrement, à fermer, repli administrateurs, masquage, migration) ; scénario navigateur `tests/browser/check_service_tasks.py` (15 vérifications, session d'un compte ordinaire).


## [3.69.0] - 2026-10-06 — Notifications, lot 3 : tâches des administrateurs

### 🔔 Trois nouvelles notifications pour les administrateurs
- **Nouvelle version disponible** (droit `users.manage`) : « Nouvelle version disponible : x.y.z », avec la version installée et un lien vers l'écran de mise à jour. Lue dans le cache disque (`update_check.cached_status`) : **jamais d'appel réseau** pendant un contrôle de session ; une vérification périmée part en arrière-plan. Respecte `APP_UPDATE_CHECK=0`. Disparaît quand la version est installée.
- **Sauvegarde automatique en échec** (droit `db.manage` ou son indicateur individuel) : même état que le bandeau de l'administration de la base (`backup_schedule.health`, niveau « erreur » : dernière sauvegarde en échec, ou plus aucune exécution). Marquée « ⚠ Urgent » en toutes lettres (pas seulement par la couleur) et placée en premier. Calcul mis en cache 60 s dans le processus (le fichier d'historique peut être gros).
- **Demandes d'inscription à valider** (droit `users.manage`) : seulement leur nombre, **aucun identifiant** dans la notification ; lien vers Admin > Comptes. Diminue quand une demande est validée ou refusée.
- Toujours calculées à partir de l'état réel : aucune notification à « marquer comme lue », elle disparaît quand la situation est réglée. Ordre : sauvegarde, version, inscriptions, ressources sans service.
- Fichiers : `backend/models/notifications.py`, `backend/update_check.py`, `frontend/js/notifications.js`, `frontend/css/style.css`.

### 🧪 Tests
- `tests/test_notifications.py` : 11 cas de plus (droits, cache, absence de réseau, ordre, compteur de session) ; `tests/browser/check_notifications.py` : 26 vérifications (inscription et version, clic jusqu'à la page).


## [3.68.0] - 2026-10-06 — Notifications, lot 1

### 🔔 Une cloche, des services et leurs titulaires
- **Chaque ressource appartient à un service du catalogue**, et chaque service porte une **liste de comptes titulaires** (Admin > Services, fenêtre « Modifier le service »). Tous les titulaires reçoivent les notifications du service ; sans titulaire, ce seront les administrateurs. Le lien ressource → service est le libellé (« service émetteur » de la ressource, rebaptisé « Service référent » dans les formulaires) ; **renommer un service fait suivre ses ressources**, le supprimer les remet à choisir.
- **Le service est obligatoire** à la création d'une ressource (formulaire, assistant, API : `issuer_service_required` / `issuer_service_unknown`). À la modification, un ancien texte inchangé reste toléré pour ne pas bloquer l'édition des ressources d'avant.
- **Cloche dans l'en-tête** (toutes les pages avec le menu du compte) : compteur lu avec le contrôle de session déjà fait chaque minute (`notifications_count` dans `/api/session`, aucun sondage de plus), panneau déroulant accessible (clavier, Échap, libellé annonçant le nombre, région vocale polie). `frontend/js/notifications.js` n'est chargé qu'au premier clic.
- **Première tâche, pour les administrateurs (`users.manage`)** : « N ressources sans service référent ». La fenêtre de choix regroupe les ressources par ancien nom (une décision par groupe), **pré-remplit une suggestion** (nom identique, appellation courante comme Informatique → DSI, ou libellé qui contient l'ancien nom) que l'administrateur valide ou change ; rien n'est modifié avant sa validation, l'opération est tout ou rien et l'ancienne valeur est conservée au journal. La tâche est **calculée** à partir des données : elle disparaît toute seule quand la dernière ressource est rattachée.
- **Migration 9** (sauvegarde automatique avant application) : crée `service_referents` et ramène au libellé exact du catalogue les services qui n'en différaient que par la casse, les accents ou les espaces (dans la copie de production consultée, 13 ressources sur 24 sont déjà rattachées à un service du catalogue) ; les autres ne sont **jamais devinées**.
- Aucune donnée personnelle dans une notification (type, ressource, service). Pas de nouveau droit en V1 : chaque tâche est limitée par le droit qui permet de la traiter.
- **Pas encore** (lots suivants) : tâches des services (compte à créer à l'attribution, compte à fermer à la restitution, avec « Fait »), administrateurs (inscription en attente, nouvelle version, sauvegarde en échec), relances.
- Fichiers : `backend/models/notifications.py`, `backend/routes/notifications.py`, `backend/migrations.py`, `backend/routes/admin.py`, `backend/routes/pages.py`, `frontend/js/ui.js`, `frontend/js/notifications.js`, `frontend/js/admin.js`, `frontend/js/admin-resource-wizard.js`, `frontend/admin-services.html`, `frontend/css/style.css`.

### 🧪 Tests
- `tests/test_notifications.py` (21 cas) et `tests/browser/check_notifications.py` (22 vérifications : cloche, panneau, choix, titulaires). Les scénarios HTTP créent désormais leurs ressources avec un service existant du catalogue.


## [3.67.4] - 2026-10-06

### 🔒 Une session révoquée ailleurs est fermée tout de suite dans l'onglet déjà ouvert
- **Constat** (préprod, 3.67.3) : après un changement de mot de passe dans un autre navigateur, l'ancien navigateur était bien refusé par le serveur, mais l'ancienne page restait affichée jusqu'à un rechargement manuel.
- **Correctif** (`frontend/js/ui.js`, pages avec le menu du compte) : toute requête de l'application qui reçoit un 401 renvoie vers la connexion ; la session est aussi contrôlée au retour sur l'onglet et chaque minute. Ce contrôle (en-tête `X-Session-Check`, `backend/auth.py`) **ne prolonge pas** la session : un onglet laissé ouvert tombe bien en inactivité après 60 min.
- **Message** de la page de connexion : « Votre session n'est plus valide (inactivité, mot de passe modifié, compte désactivé ou déconnexion) » à la place de « La session n'a pas pu être conservée. Vérifiez les cookies » (trompeur dans ce cas ; `frontend/js/config.js`, `login.js`).
- Les pages publiques de signature ne sont pas concernées (pas de session).

### 🧪 Tests
- `tests/test_session_validity.py` : 2 cas de plus (le contrôle ne prolonge pas la session ; un onglet ouvert tombe en inactivité). Scénario navigateur `tests/browser/check_session_terminee_ailleurs.py` : mot de passe changé, compte désactivé, requête en 401, session valide non déconnectée (9 vérifications).

## [3.67.3] - 2026-10-06

### 🔒 Sécurité : une session ne survit plus au changement de mot de passe
- **Faille corrigée** (signalée par l'utilisateur) : une session ouverte avec `admin/admin` restait active, avec tous les droits, après que le mot de passe a été changé par quelqu'un d'autre. Le cookie ne portait que le nom d'utilisateur et rien n'était revérifié en base.
- **Empreinte de session** : le cookie contient désormais un HMAC du hash du mot de passe, comparé à chaque requête. Mot de passe changé (par l'utilisateur ou par un administrateur), compte désactivé, en attente ou supprimé → session refusée (401) et entrée `session_revoked` dans le journal de sécurité. Celui qui change son propre mot de passe reste connecté ; ses autres sessions sont fermées.
- **Cycle de vie** : la connexion vide l'ancienne session (pas de fixation) ; durée maximale 12 h et inactivité maximale 60 min, réglables par `APP_SESSION_MAX_HOURS` et `APP_SESSION_IDLE_MINUTES`.
- ⚠️ **À la mise à jour, tout le monde doit se reconnecter une fois** : les cookies émis avant ce correctif sont refusés (c'est voulu, cela ferme aussi les sessions éventuellement compromises).
- **Mot de passe d'origine à changer** : le compte `admin` protégé par `admin` est marqué `must_change_password` — à l'installation, et au démarrage pour les installations déjà en service (ou une base restaurée depuis une ancienne archive). Tant qu'il n'est pas changé, le serveur ne répond qu'au changement de mot de passe (API : 403 `password_change_required` ; pages : retour à l'accueil) et une fenêtre non fermable (ni Annuler, ni Échap, ni clic à côté) s'ouvre d'elle-même. Le nouveau mot de passe doit différer de l'ancien. Seul le compte `admin` est visé ; un mot de passe fixé par un administrateur dans Admin > Comptes lève aussi le drapeau. Colonne ajoutée à `users.db` (sans migration numérotée : `ensure_users_schema`).
- **Fenêtre de changement de mot de passe** : elle passait sous la bannière « Configuration initiale » (`z-index` 100 contre 1040) ; les messages d'erreur de complexité ne correspondaient pas aux codes du serveur (affichage d'un code technique au lieu d'une phrase).
- Fichiers : `backend/auth.py`, `backend/app.py`, `backend/database.py`, `backend/routes/pages.py`, `backend/routes/admin.py`, `frontend/js/ui.js`, `frontend/css/style.css`.

### 🧪 Tests
- `tests/test_default_password_change.py` (26 cas) et le scénario navigateur `tests/browser/check_password_obligatoire.py` (vraie connexion, fenêtre, déblocage). Le harnais navigateur fabrique désormais un cookie de session valide (empreinte du mot de passe) et change le mot de passe de `admin` dans l'instance isolée.
- `tests/test_session_validity.py` (11 tests). `tests/_stamped_client.py` complète les sessions posées à la main par les autres tests ; trois tests qui utilisaient un compte absent de la base ont été ajustés.

## [3.67.2] - 2026-09-29

### 🖥️ Deux parcours distincts sur un dossier actif
- **« Gérer les ressources »** apparaît désormais à côté de **« Restituer »** sur un dossier actif : ajustement partiel (ajout/retrait, la personne reste) et restitution complète (départ) sont deux boutons séparés au lieu d'un seul. « Signer l'ajustement » prend la place du premier quand un geste reste à signer à distance, dans toutes les vues.
- **« Nouvelle attribution pour cette personne »** ne s'affiche plus sur un dossier actif (cas qui recréait justement le doublon que « Gérer les ressources » vise à éviter) ; reste proposé sur un dossier restitué ou en restitution, là où il n'y a plus de dossier actif à ajuster.
- Fichier : `frontend/js/storage.js`.

### 🖥️ Reprise de matériel restitué dans l'ajustement
- **« Reprendre un matériel déjà restitué »** dans la fenêtre « Gérer les ressources » : en ajoutant une ressource suivie par identifiant (n° de série…), les unités disponibles en stock sont désormais proposées et remplissent automatiquement les champs — même mécanisme que la création de dossier, jusqu'ici absent de l'ajustement (constaté par l'utilisateur : un PC restitué n'était jamais suggéré, il fallait ressaisir son numéro de série à la main).
- Fichier : `frontend/js/adjustment.js` (`openAdjustmentReuseModal`, réimplémenté plutôt que partagé avec `app.js` car ce fichier est aussi chargé sur des pages sans lui).

### 🧪 Tests
- `tests/browser/check_person_grouping.py` : 20/20 vérifications (2 nouvelles : absence sur un dossier actif, présence sur un dossier restitué).
- `tests/browser/check_adjustment_reuse_stock.py` (nouveau) : 12/12 vérifications, scénario complet (restitution via ajustement → unité en stock → reprise automatique sur un autre dossier).

## [3.67.1] - 2026-09-28

### 🖥️ Une ligne par personne dans les 4 tableaux de bord
- Une personne pouvait apparaître plusieurs fois dès qu'elle avait plusieurs dossiers (ex : « Nouvelle attribution pour cette personne » après restitution complète). Les dossiers restent des documents distincts et immuables (PDF, export, audit inchangés) : seul l'affichage se regroupe désormais, avec la ligne la plus prioritaire en avant (signature en attente > restitution en cours > actif > le reste) et les autres dossiers dépliables sous la ligne.
- L'historique déplié détaille le type et les ressources de chaque dossier (au lieu du titre générique identique partout).
- La progression affichée (X/Y ressources) et le survol « Pilotage » sont désormais **agrégés** sur tous les dossiers encore ouverts de la personne, cohérents entre eux.
- Le panneau déplié et le menu « ⋯ » restent ouverts à travers l'actualisation automatique (toutes les 20s), qui reconstruit entièrement les lignes.
- « Nouvelle attribution pour cette personne » et **« Changement de service »** reprennent désormais l'identité, la date de prise de fonction **et** le `personId` du dossier précédent (auparavant réservé à « mise à jour ») : une personne reste correctement regroupée même après un changement de service.
- Fichiers : `backend/models/forms.py` (`personId` exposé), `frontend/js/storage.js`, `frontend/js/dashboard-preview.js`, `frontend/js/app.js`, `frontend/css/style.css`.

### 🐛 Cache-busting incomplet
- `admin.js` et `app.js` n'avaient aucun paramètre `?v=...` sur leurs pages, `adjustment.js` était resté sur une version périmée : un navigateur ouvert avant une mise à jour pouvait exécuter du code obsolète indéfiniment, y compris après un rechargement simple. Ajouté/mis à jour sur toutes les pages concernées.

### 🧪 Tests
- `tests/test_person_grouping.py` (`personId` exposé et repris correctement côté serveur).
- `tests/browser/check_person_grouping.py` (16 vérifications en navigateur réel : regroupement, progression agrégée sur la ligne et au survol, historique détaillé, panneau qui résiste à l'actualisation automatique, reprise d'identité pour une nouvelle attribution et un changement de service).

## [3.66.1] - 2026-09-28

### 🐛 Droit `forms.adjust` manquant sur les groupes déjà en service
- Le groupe **admin** (et **administration**) créé avant la 3.65.0 n'avait jamais reçu automatiquement le droit `forms.adjust` : le bouton « Ajuster » restait invisible malgré le rôle admin. `seed_default_groups` et `migrate_missing_groups` dupliquaient chacune la même liste de permissions, seule l'une des deux avait été mise à jour.
- Déduplication des deux fonctions + nouveau mécanisme `PERMISSION_BACKFILLS` (`backend/app.py`) : rattrape **une fois pour toutes** un droit précis sur des groupes précis au démarrage, sans jamais réajouter une permission retirée volontairement par un admin.

### 🖥️ Tableau des autorisations éditable (Admin > Groupes)
- Le tableau « Qui peut faire quoi ? » n'affichait les droits qu'en lecture seule (✔ / –), sauf l'accès UNC. Toutes les permissions sont désormais des cases à cocher, pour tous les groupes.
- Garde-fou : impossible de retirer `users.manage`/`db.manage` de son propre groupe si aucun autre de ses groupes ne le porte (on ne peut pas se verrouiller soi-même hors de l'administration). Chaque changement reste journalisé (audit existant).
- Fichiers : `backend/routes/admin.py`, `frontend/js/admin.js`. Tests : `tests/test_group_permissions_editable.py`.

### 🖥️ Retrait partiel par ajustement visible dans « Restitutions en cours »
- Un retrait fait via « Ajuster » (dossier actif, la personne ne quitte pas son poste) reste dans « Attributions finalisées » **et** apparaît maintenant aussi dans « Restitutions en cours » tant que sa signature à distance est en attente, avec un badge dédié (« Ajustement à signer ») et une ouverture qui pointe vers la fiche plutôt que vers la restitution.
- Fichier : `frontend/js/storage.js`.

### 📱 Lien de signature à distance + QR code pour un ajustement
- Troisième type de lien de signature (à côté de l'attribution et de la restitution) : QR code et e-mail `.eml` disponibles depuis une ligne « Ajustement à signer » (menu « ⋯ »), page publique dédiée pour consulter le geste puis signer.
- Fichiers : `backend/models/signature.py`, `backend/routes/signature.py`, `backend/models/forms.py`, `backend/routes/pages.py`, `frontend/adjustment-signature.html` (nouveau), `frontend/js/adjustment-signature.js` (nouveau), `frontend/js/storage.js`.
- **Correctif de sécurité au passage** : les 3 routes publiques de soumission de signature (attribution, restitution, ajustement) renvoyaient tout le dossier — image de signature comprise — dans leur réponse JSON. Corrigé pour les 3 (`_public_summary`, `backend/routes/signature.py`).
- Tests : `tests/test_adjustment_signature_link.py`.

### 🐛 Cadre de signature invisible en mode sombre
- `.signature-box` n'avait pas de bordure ; en mode sombre son fond se confondait avec celui de la fenêtre. Bordure ajoutée (`var(--border)`, déjà adapté au mode sombre).

### 🧪 Tests
- 8 tests ajoutés (permissions éditables, lien de signature d'ajustement) ; suite complète : 429 passent.

## [3.66.0] - 2026-09-26

### 📱 QR code du lien de signature
- **Quand la personne est là, elle scanne un QR code au lieu de recevoir le lien par e-mail.** Nouveau menu « Signature en face à face » dans le « ⋯ » d'un dossier à signer : « QR code de signature (attribution) » ou « (restitution) » (mêmes conditions que la demande de signature par e-mail), et bouton « QR code » dans la bannière « Lien de signature prêt ».
- La fenêtre affiche le QR code, le dossier concerné, la date de validité du lien, le lien lui-même et « Copier le lien ». Le lien existant est réutilisé, sinon il est créé (comme pour l'e-mail).
- **Avertissement si l'application est ouverte en `localhost`** : un téléphone ne pourrait pas ouvrir ce lien ; il faut ouvrir l'application avec l'adresse du serveur.
- **Aucun accès Internet nécessaire** : le QR code est généré dans le navigateur par une bibliothèque embarquée (`frontend/js/vendor/qrcode-generator.js`, MIT, voir `frontend/js/vendor/README.md`). Le code à afficher est dessiné avec un nombre entier de pixels par module (à une échelle fractionnaire il devenait illisible pour certains lecteurs : constaté à 7,8 px, lisible à 8 px) et reste sur fond blanc en mode sombre.
- Fichiers : `frontend/js/signature-qr.js` (nouveau), `storage.js` (actions et menu).

### 🧪 Tests
- `tests/browser/check_signature_qr.py` (22 vérifications) : menu, fenêtre, bannière, lien affiché = lien du serveur, expiration, avertissement localhost, **décodage réel du QR code par OpenCV** (attribution, restitution, mode sombre), aucune requête externe. OpenCV n'est qu'un outil de vérification (`pip install opencv-python-headless`), hors dépendances de l'application. `tests/test_signature_qr_assets.py` (bibliothèque embarquée, ordre de chargement).

## [3.65.0] - 2026-09-26

Dernière étape du chantier « ajuster les ressources d'un dossier déjà actif » : l'interface.

### 🖥️ Ajuster un dossier actif
- **Bouton « Ajuster les ressources / le service »** dans le menu « ⋯ » des dossiers actifs et **« Ajuster »** dans la barre du bas de la fiche d'un dossier signé, pour les profils ayant la permission `forms.adjust` (jamais en portée « masquée »).
- **Fenêtre d'ajustement** (`frontend/js/adjustment.js`, nouveau) : retirer des ressources détenues (état à la reprise + remarque), ajouter des ressources du catalogue (champs générés depuis leur description : texte, nombre, date, liste, choix, case à cocher), changer le service, et **signer le geste** (signature manuscrite à l'écran, « à distance », ou « impossible » avec motif et responsable signataire). Les refus du serveur sont affichés dans la fenêtre. Les modes de signature et les états de reprise sont décrits par des objets JavaScript et générés (pas de HTML recopié).
- **« Signer l'ajustement en attente »** (menu du dossier et barre de la fiche) : recueille la signature d'un ajustement enregistré « à distance ».
- **Historique des ajustements** (date, auteur, gestes, état de signature) dans la fenêtre et sur la fiche.
- Aide intégrée et `GUIDE_UTILISATEUR.md` mis à jour.

### 🧹 « Mise à jour de ressources » retiré du sélecteur de création
- Le type n'est plus proposé à la création d'un dossier (on ajuste le dossier existant). Les dossiers « mise à jour » déjà en base restent lisibles et ouvrables avec leur type, comme pour « Sortie ».

### 🐛 Correctif inclus
- Le pad de signature de la fenêtre d'ajustement effaçait son dessin au redimensionnement sans remettre à zéro son indicateur « dessiné » : une signature vide aurait pu passer. Corrigé avant livraison (détecté par le scénario navigateur).

### 🧪 Tests
- `tests/browser/check_adjustment_ui.py` (29 vérifications en navigateur réel, dont une signature dessinée à la souris : liste, fenêtre, refus, à distance puis recueillie, fiche, sélecteur, droit). `check_person_id.py` adapté (il réinjecte l'option retirée, comme pour un ancien dossier).

### 📌 Reste (backlog)
- Lien public de signature à distance pour un ajustement (la personne signe elle-même depuis son poste) ; attribuer `forms.adjust` aux groupes des installations existantes ; PDF de l'ajustement.

## [3.64.0] - 2026-09-26

Troisième étape du chantier « ajuster les ressources d'un dossier déjà actif » : rattrapage des données héritées du bug corrigé en 3.60.1.

### 🔧 Migration 7 — rattrapage des retraits « mise à jour »
- Avant 3.60.1, un retrait fait via un dossier « mise à jour » modifiait le dossier source **sans resynchroniser le parc ni le stock** : un objet rendu pouvait rester affiché comme détenu. La migration 7 (`rattrapage_retraits_dossiers_sources`) rejoue la synchronisation (idempotente, dédupliquée) de chaque dossier source concerné. Copie de sécurité automatique avant application, comme toute migration ; un dossier en échec est ignoré et journalisé sans bloquer le démarrage.
- **Vérifié sur une copie de la base de production (34 dossiers) : 2 dossiers sources concernés, aucun changement** (parc `assigned` 14 / `degraded` 1 / `in_stock` 3 / `reserved` 4 avant et après, aucun solde de stock modifié, 2ᵉ passage identique). Aucun effet visible à annoncer sur cette base ; une autre installation pourrait voir réapparaître des objets « disponibles » dans le parc.

- **Correction faite avant tout déploiement (26/09)** : la première version de la migration appelait `ensure_units_schema`, dont l'`executescript` valide la transaction en cours et détruit le point de sauvegarde du lanceur (`no such savepoint: migration` au démarrage sur une base contenant des dossiers « mise à jour »). Elle ne crée plus de table (sans tables du parc, il n'y a rien à rattraper). Le test d'origine appelait la fonction en direct et ne pouvait pas le voir : `tests/test_migration_7_runner.py` passe par le vrai lanceur (`run_pending_migrations`) ; elle est aussi couverte par les scénarios navigateur qui démarrent sur une copie de la base de production.

### 🩺 Invariant de santé
- Le **Contrôle général de la base** signale désormais « objet(s) du parc encore attribué(s) alors que le dossier les indique rendus (retrait non répercuté) » (`retraitsNonRepercutes`, `backend/models/health.py`).

### 🧪 Tests
- Scénario HTTP `test_migration_7_rattrape_un_retrait_jamais_repercute_au_parc` (état hérité recréé, invariant avant/après, idempotence) et `tests/browser/check_retrait_rattrapage.py` (7 vérifications : page Base de données, signalement puis disparition, parc).

## [3.63.0] - 2026-09-26

Deuxième étape du chantier « ajuster les ressources d'un dossier déjà actif » (backend et règles ; le bouton arrive en 3.65.0).

### 🔧 Route d'ajustement
- **`PATCH /api/forms/<id>/ajustement`** : ajoute des ressources, en retire et/ou change le service d'un dossier **actif**, sur son dossier existant, en **une seule transaction** (`persist_form` : parc et stock se resynchronisent seuls). Refuse (et n'enregistre rien) : dossier non actif (`not_adjustable`), ressource déjà détenue (`already_held`), retrait d'une ressource non détenue (`not_held`), ajustement vide, état de reprise inconnu, ressource ajoutée incomplète (`resource_incomplete`, pour ne pas déverrouiller le dossier). Verrou optimiste `baseSavedAt` comme `update_form` (409 `form_conflict`).
- **Permission dédiée `forms.adjust`** (« Ajuster un dossier actif »), proposée dans Administration > Comptes. Attribuée par défaut aux groupes Administrateur et Administration **des nouvelles installations** ; sur une installation existante, à cocher soi-même dans Administration > Comptes (les groupes ne sont pas modifiés automatiquement). Refusé aux profils à portée « masquée ».
- **Le dossier reste `active` et verrouillé** : un ajustement n'est pas une restitution. Son état propre est porté par chaque événement de `payload.ajustements` (`signed`, `pending_signature`, `signed_by_substitute`), fonction dédiée `derive_adjustment_status` (`backend/models/adjustment.py`) ; `derive_restitution_workflow_status` n'est pas réutilisée.
- **Une signature par geste** : `presentiel` (image de la signature, horodatée), `distance` (ajustement « en attente », signature recueillie ensuite par `POST /api/forms/<id>/ajustement/<id_evenement>/signature`), `impossible` (motif obligatoire et **signataire de substitution** : nom et qualité, tracés séparément du bénéficiaire). L'image de la signature n'est jamais renvoyée par ces routes et est masquée pour la portée « masquée ».
- Journal et audit : `form_adjusted` / `form_adjustment_signed`.

### 🖥️ Listes
- Un retrait fait par un ajustement (`adjustmentId`) n'est plus pris pour un début de restitution : un dossier qui garde des ressources reste dans « Attributions finalisées » au lieu de passer en « Restitutions en cours ».

### 📌 Limites connues (suite du chantier)
- **Lien de signature à distance pour un ajustement** : le mode `distance` enregistre l'ajustement « en attente » et la signature se recueille ensuite depuis l'application (route ci-dessus) ; l'envoi d'un lien public à signer par la personne elle-même (comme pour une attribution) reste à faire (`docs/BACKLOG_PRODUIT.md`).
- Aucune interface pour l'instant : arrive en 3.65.0. Les dossiers « mise à jour » existants ne sont pas touchés (3.64.0).

### 🧪 Tests
- `tests/test_adjustment.py` (17 tests : geste complet, refus, ressource incomplète, signature à distance puis recueillie, substitut, permission, verrou optimiste, fonctions pures) et `tests/browser/check_adjustment.py` (11 vérifications en navigateur réel : fiche, verrou, parc, listes, console).

## [3.62.1] - 2026-09-26

### 🔒 Sécurité — journal des échecs de connexion
- **Un mot de passe tapé par erreur dans le champ « identifiant » restait lisible en clair dans le journal d'administration** (constaté le 24/09 sur la copie de production). L'échec de connexion enregistrait tel quel ce qui avait été saisi. Désormais, `loggable_login_identifier` (`backend/routes/pages.py`) ne garde l'identifiant que s'il correspond à un compte existant ; sinon il est remplacé par « (identifiant inconnu) » (dans la cible et dans `identifiant_tente`). L'adresse IP et le reste de la trace forensique sont conservés.
- **Migration 6** (`masquer_identifiants_de_connexion`) : applique le même masquage aux entrées déjà enregistrées, avec la copie de sécurité habituelle avant migration. Idempotente. Si la base des comptes est illisible, elle s'annule (et sera retentée au démarrage) plutôt que de masquer à tort.
- À faire côté exploitation : faire changer le mot de passe concerné (il a pu être lu dans le journal avant cette correction) ; le journal fichier `logs/aquai.log` ne contient pas de valeur saisie.

### 🧪 Tests
- `tests/test_login_journal_masking.py` (7 tests : journalisation, compte existant, migration, idempotence, base des comptes absente) et `tests/browser/check_login_journal.py` (saisie réelle dans la page de connexion, écran Journaux et API).

## [3.62.0] - 2026-09-24

### ✉️ E-mails depuis les écrans de restitution
- **Phase 1** : à la validation (« Valider et transmettre aux services »), l'application propose de préparer un e-mail informant la personne de la restitution (« Préparer l'e-mail » / « Plus tard »).
- **Barre du bas des écrans de restitution** (Phase 1 dès que les dates sont enregistrées, Phase 2) : « Télécharger le PDF », « Informer par e-mail » (équivalent de « Informer de la création » d'une attribution) et « Envoyer le PDF par e-mail ». Sans droit d'export effectif, seul « Informer par e-mail » est proposé.
- **Après « Enregistrer la restitution »** : l'envoi par e-mail est proposé (« Envoyer par e-mail » / « Terminer ») ; un clic hors de la fenêtre vaut « Terminer ».
- Les deux écrans chargent désormais `storage.js`, qui porte déjà les fonctions d'e-mail et de PDF du tableau de bord (aucune duplication).

### 🐛 Correctif
- **Export PDF hors des listes** : `showExportLoader` supposait la présence du chargeur d'export, qui n'existe que sur les listes. Hors de celles-ci (fiche d'attribution, écrans de restitution), l'export échouait avant même d'appeler le serveur — ce qui cassait aussi « Télécharger le PDF » / « Envoyer par e-mail » sur la fiche d'une attribution signée. L'export fonctionne maintenant sans chargeur.
- **Menu « ⋯ » des listes rogné** : les deux dernières lignes ouvraient leur menu vers le haut (règle CSS fixe) et le cadre du tableau le coupait (section « Documents » invisible, ex. tableau de deux dossiers). Le volet ouvert est désormais rattaché à la page, placé vers le bas ou vers le haut selon la place disponible et toujours entièrement visible.
- **Droit d'export et portée « masquée » (RGPD)** : l'interface proposait les PDF et exports à un groupe ayant `forms.export` mais une portée de données « masked », alors que le serveur les refuse toujours (`can_export_unmasked`). Une seule règle côté interface, `canExportUnmasked` (`storage.js`), alignée sur le serveur : liste des dossiers, menu Exporter, fiche d'attribution signée, écrans de restitution (qui se replient alors sur l'e-mail d'information, sans PDF). Signalé par la relecture automatique de la PR #24.

### 🧪 Tests
- `tests/browser/check_restitution_email.py` : parcours réel Phase 1 → Phase 2 → enregistrement, e-mail avec PDF depuis la fiche d'attribution, absence d'envoi sur clic hors fenêtre.

## [3.61.0] - 2026-09-23

Première étape du chantier « ajuster les ressources d'un dossier déjà actif » (plan cadré avec 3 experts — process métier, base de données, architecture — voir `docs` et la mémoire du projet).

### 🧩 Identifiant de personne stable
- Nouvelle colonne `dotation_forms.person_id`, indexée : elle ne fait qu'exposer une valeur déjà calculée à chaque enregistrement (`meta.personId`), jamais devinée ni fusionnée. Migration 5, appliquée sans incident sur la copie de production (34 dossiers, 47 fiches « personne » existantes — la duplication déjà présente est désormais visible et interrogeable, pas encore corrigée : ce sera un chantier à part, optionnel).
- **Le formulaire « Mise à jour de ressources » transmet maintenant l'identité de la personne du dossier source** : rechercher et choisir un dossier existant relie le nouveau dossier à la **même** fiche « personne » au lieu d'en créer une nouvelle à chaque mise à jour. Un dossier sans rapport (nouvelle arrivée) continue de créer sa propre fiche, normalement.

### 🧪 Tests
- `tests/test_person_id_migration.py` (backfill, idempotence, tolérance à un schéma minimal), scénario HTTP (même personne entre un dossier et sa mise à jour, personne différente pour un dossier sans rapport), `tests/browser/check_person_id.py` (parcours réel : recherche, transmission, bouton « Changer »).

## [3.60.2] - 2026-09-23

### 🐛 Correctif
- **Limiteur de tentatives de connexion : la limite globale pouvait être dépassée sous forte charge concurrente.** `rate_store.hit()` compte les tentatives dans une base partagée entre les processus (verrou d'écriture SQLite) ; si ce verrou échouait momentanément à cause d'un afflux de connexions simultanées, le code basculait silencieusement sur un compteur propre à chaque processus, qui ne voit pas les tentatives déjà comptées ailleurs — la limite pouvait alors être dépassée précisément quand elle sert le plus. Découvert lors du tout premier passage réel de la CI GitHub Actions (`.github/workflows/tests.yml`), jamais exécutée jusqu'ici.
- Corrigé en réessayant quelques fois le verrou d'écriture (quelques dixièmes de seconde au total) avant de considérer la base réellement indisponible ; le repli en mémoire reste en place pour les vraies pannes (disque plein, verrou prolongé).
- Vérifié par une charge plus forte que le test existant (8 processus × 10 tentatives) : comptage exact à chaque essai.

## [3.60.1] - 2026-09-23

### 🐛 Correctif
- **Retrait de ressource via un dossier « mise à jour » : le parc et le stock du dossier d'origine n'étaient jamais resynchronisés.** L'objet ou la quantité rendus restaient affichés comme toujours détenus dans Parc/Stock alors que le dossier disait « restitué ». `_apply_retraits_to_source` modifiait le dossier source directement, en dehors du chemin habituel (`persist_form`), sans jamais appeler la resynchronisation du parc (`sync_units_for_form`) ni du stock (`sync_stock_for_form`) sur ce dossier. Corrigé en appelant les deux, avec la même garde qu'ailleurs dans le projet : une resynchronisation impossible ne doit jamais empêcher l'enregistrement.
- Test ajouté (`tests/_http_scenarios.py`, `test_retrait_via_mise_a_jour_resynchronise_le_parc_du_dossier_source`) : un objet suivi par numéro de série redevient bien « disponible » après un retrait via ce mécanisme.

## [3.60.0] - 2026-09-20

Performance mesurée et sûreté des mises à jour / restaurations (`tools/load_test.py` : base synthétique de 3 000 dossiers).

### ⚡ Performance (mesurée)
- **Démarrage : 38 s → 1 s** et **contrôle de santé : 22 s → 0,3 s** sur 3 000 dossiers. Causes : une requête par ressource sur une table sans index (comparaison écart dossier / copie à plat) et un contrôle de santé synchrone au démarrage (désormais en arrière-plan uniquement).
- **Migration 4 : index de performance** sur les colonnes de jointure et de tri (éléments de dossier, statut/date des dossiers, mouvements de stock, parc, journal). Additive et idempotente.
- Limite connue, mesurée : l'affichage de la liste de tous les dossiers demande environ 1,7 ms par dossier (5 s pour 3 000, 6 Mo) ; sans effet à l'échelle d'usage habituelle (quelques dizaines à quelques centaines).

### 🛡️ Mises à jour et restaurations
- **Une migration en échec est annulée proprement** (point de sauvegarde SQLite : aucune modification partielle), consignée, retentée au démarrage suivant ; l'application démarre quand même et les migrations suivantes ne sont pas tentées.
- **Restauration tout-ou-rien** : si le remplacement d'une base échoue, celles déjà remplacées retrouvent leur état d'avant.
- **Restauration refusée** pour une base d'une version plus récente de l'application, ou une base de comptes vide (personne ne pourrait se connecter).
- **Déploiement** : les fichiers de base que le script root fait apparaître (journaux, copies) gardent le propriétaire du service ; attente de santé portée à 60 essais avec délai maximal par requête ; sauvegarde de `dotation.db` obligatoire avant toute modification.

### 🧪 Tests
- Migration en échec, index, restauration tout-ou-rien, refus de restauration, batterie de charge reproductible.

## [3.59.0] - 2026-09-20

Ressources personnalisées saines quel que soit leur schéma (pré-mortem du 20/09).

### 🧩 Rôles de champs explicites
- Chaque champ peut avoir un **rôle** dans le suivi : *identifiant de l'objet*, *quantité* (stock) ou *variante* (taille, pointure…), choisi dans l'éditeur de champs. Un seul champ par rôle. Avant, le stock et le parc devinaient ces champs d'après leur **nom** (« quantite », « taille »…) : une ressource dont le champ s'appelait « Nombre de pièces » ou « Qté » comptait 1 par remise, en silence.
- **Migration numéro 3** : pour les ressources existantes, le rôle actuellement déduit des noms est écrit explicitement (le comportement ne change pas), puis ne dépend plus des noms : renommer un champ ne fausse plus les stocks.
- **Stock** : la variante d'un article est celle de la **remise** ; un changement de taille après signature ne fausse plus les soldes par taille.

### 🩺 Contrôle de santé enrichi
- Invariants des stocks et du parc : soldes négatifs, mouvements ou objets d'une ressource inconnue, objets sans identifiant, ressource saisie sur plusieurs lignes dans un même dossier (risque de calcul de stock faussé). Ils apparaissent dans le contrôle général et dans le paquet de diagnostic.

### 🧪 Tests
- Batterie de propriétés : 200 descriptions de champs hostiles (unicode, emoji, doublons, types et rôles invalides, 200 champs…) sans erreur, normalisation idempotente, un seul champ par rôle ; 100 allers-retours du catalogue sans perte ni changement d'identifiant ; stock avec noms de champs libres ; migration des rôles (idempotente, schémas cassés tolérés) ; invariants de santé.

## [3.58.0] - 2026-09-20

Support à distance sans jamais recevoir la base d'un client.

### 🩺 Paquet de diagnostic (Administration > Base de données > Support technique)
- **Un clic, un zip** (`diagnostic.json` + `LISEZMOI.txt` + empreinte SHA-256), relisible avant envoi (aperçu du contenu), **rien n'est envoyé automatiquement**. Contenu : versions, migrations, schéma de la base et volumes, état de santé, structure des ressources (codes, clés techniques, types, drapeaux : jamais les libellés ni les options), statistiques d'usage sans valeur, paramètres non identifiants, système (espace disque, droits, fuseau), performances, derniers événements techniques.
- **Anonymisé par construction** : liste blanche de collecteurs + verrou final qui refuse de produire le paquet au moindre motif suspect (e-mail, chemin réseau, adresse IP, URL, chemin de fichier). Testé avec une base remplie de valeurs « sentinelles » (noms, e-mail, numéro de série, libellés, options, chemin UNC, nom de l'organisation) : aucune ne sort.
- **Base squelette** : `python tools/build_skeleton.py aquai_diagnostic.zip dossier` reconstruit une base synthétique (mêmes ressources, mêmes champs, volumes et anomalies comparables, données fictives) pour reproduire un problème chez soi.

### 🧭 Erreurs communicables
- Toute erreur inattendue renvoie un **code court et stable** (« E-4F2A9C », le même défaut donne le même code) et un identifiant de requête (`X-Request-ID`, accepte celui du proxy). Le client communique le code ; le journal fichier structuré (`logs/aquai.log`, rotation 5 × 5 Mo, niveau `APP_LOG_LEVEL`) ne contient que type d'exception, positions dans le code, route, statut et durée : jamais de valeur, de message brut ni de code source. Plus de message d'erreur brut renvoyé au navigateur sur l'export des retraits.

### 🧪 Tests
- Diagnostic sans donnée personnelle, verrou de sécurité, réservé aux administrateurs ; codes d'erreur (stabilité, absence de valeur, identifiant de requête invalide remplacé) ; base squelette reconstruite puis démarrée ; aperçu du paquet dans le navigateur.

## [3.57.0] - 2026-09-20

Pré-crise : l'application ne doit jamais être empêchée de démarrer ni de fonctionner par une donnée atypique chez un client (réunion de pré-mortem du 20/09).

### 🛡️ Démarrage et données
- **Un dossier ou une description de champs abîmés n'empêchent plus le démarrage** : JSON illisible, `null`, liste au lieu d'objet, droits de groupe illisibles sont ignorés et consignés au journal. Chaque correction de données historique s'exécute isolément : l'échec de l'une n'arrête ni l'application ni les suivantes.
- **Démarrage plus rapide et moins bloquant** : les dossiers ne sont réécrits que s'ils changent ; l'initialisation est verrouillée entre processus (plusieurs workers), attente des verrous SQLite portée à 30 s ; le contrôle de santé quotidien ne tourne que dans un seul worker.
- **Base plus récente que l'application refusée** avec un message clair (au lieu d'être abîmée par une version plus ancienne).
- **Copie de sécurité avant migration** : contrôle de l'espace disque, jamais bloquante (erreur consignée si impossible), purge automatique (5 copies conservées par famille).
- **Quantités illisibles** (« inf », « 1e999 ») : plus d'erreur, bornées.
- **Descriptions de champs hostiles** : libellé sans lettre latine (cyrillique, arabe, chinois, emoji) conservé avec une clé `champ_N` (avant : champ supprimé en silence) ; 60 champs, 120 caractères de libellé et 200 options maximum ; description mal formée = vide plutôt qu'erreur 500.
- **Routes `/api/debug/*` fermées** (404) sauf `APP_DEBUG_ENDPOINTS=1` ; la collecte de la console du navigateur n'est plus automatique en local (elle pouvait écrire des données personnelles dans des fichiers).

### 🧪 Tests
- `tests/test_startup_robustness.py` : démarrage sur base empoisonnée (dossiers illisibles, schémas `null`/objet, droits illisibles, migrations rejouées), refus d'une base du futur, quantités et schémas hostiles.

## [3.56.0] - 2026-09-20

Finitions du chantier « champs et personnalisation » (décisions D8, D11, D14, D15, D17).

### 🏷️ Types de bénéficiaires avec mandat
- Le type « élu » n'est plus câblé dans le code : un type porte un mandat s'il est déclaré avec `|mandat` (Personnalisation, ex. `conseiller:Conseiller municipal|mandat`). Le formulaire demande alors le mandat et l'affiche à la place du service (titre du dossier, synthèse par service, régularisation). Les bases existantes sont inchangées : sans drapeau, `elu` garde son mandat.

### 📦 Paramétrage exportable
- Administration > Base de données : **export du paramétrage** (réglages d'organisation, services, ressources et champs, sans aucun dossier ni donnée personnelle) et **import additif** avec aperçu : il crée ce qui manque, ne modifie jamais une ressource déjà présente, et peut être rejoué sans effet.

### 🩺 Contrôle quotidien
- Contrôle de santé de la base toutes les 24 h en arrière-plan (désactivable : `APP_HEALTH_INTERVAL_HOURS=0`), consigné au journal seulement en cas de point à examiner.

### 🧪 Tests
- Profil « données masquées » (écriture refusée, vrai nom jamais remplacé par une valeur masquée), rejeu de l'initialisation (`init_db`) sans effet sur le schéma ni les données, types à mandat en formulaire (`check_mandate_type.py`), export/import du paramétrage (`check_config_transfer.py`).

## [3.55.0] - 2026-09-20

### 🏷️ Vocabulaire configurable (décision D14 du comité, première étape)
- **Types de bénéficiaires** : tout type configuré dans Personnalisation est accepté par le serveur (avant, un dossier de régularisation ramenait tout type autre que « Élu » à « Agent ») et ses libellés sont utilisés dans les exports et PDF.
- **Libellés de statut** définis une seule fois côté serveur (`models/vocab.py`) et publiés au navigateur (`statusLabels` dans `/api/settings/public`) ; le tableau de bord les utilise (la liste locale ne sert plus que de secours).
- Reste à faire (chantier suivant) : le type « élu » (mandat) est encore traité à part dans le code ; les autres copies des libellés de statut dans les pages JS seront branchées progressivement.

## [3.54.0] - 2026-09-20

### 💾 Export / import de la base (décision D12 du comité)
- **Export** : copie cohérente par l'API de sauvegarde SQLite (lire le fichier brut d'une base en mode WAL pouvait omettre les écritures récentes).
- **Import** : copie de sécurité cohérente avant, puis remplacement **en place** (plus de fichier déplacé sous une base ouverte, plus de journal WAL ancien rejoué sur la nouvelle base).
- **Remise à niveau immédiate après restauration** (import simple ou archive chiffrée) : tables, colonnes et migrations numérotées sont rejouées tout de suite, sans attendre un redémarrage. Testé avec une base « ancienne » sans table de migrations ni identifiants de champs.

## [3.53.0] - 2026-09-20

Fondations (décisions D9 à D11 et D15 du comité).

### 🧱 Identifiant de champ immuable
- Chaque champ d'une ressource a un **identifiant interne** (`id`) indépendant de sa clé et de son libellé : attribué automatiquement aux champs existants (migration), conservé aux sauvegardes, **hérité** quand la clé change. Un dossier est relu par cet identifiant en priorité (correspondance certaine, même si le libellé a changé), puis par libellé, puis en dernier recours par ressemblance de noms.

### 🗂️ Migrations numérotées
- Table `schema_migrations` + `PRAGMA user_version` : chaque migration est appliquée une fois, dans l'ordre, avec une **copie de sécurité de la base avant** (API de sauvegarde SQLite, fiable en mode WAL) dès que la base contient des dossiers.

### 🩺 Contrôle de santé
- `GET /api/admin/health` et bouton « Contrôle général de la base » (Administration > Base de données) : intégrité SQLite, références cassées, version des migrations, valeurs de champs orphelines, écarts entre un dossier et sa copie à plat. Contrôle aussi fait au démarrage (avertissement au journal).
- Intégration continue GitHub Actions : la suite de tests tourne à chaque push et pull request.

## [3.52.0] - 2026-09-20

Suite du chantier « fiabiliser l'édition » (décisions D5 à D8 et D13 du comité, `docs/audit/DECISIONS_COMITE.md`).

### 🛡️ Fiabilité
- **Deux personnes ou deux onglets sur le même dossier** : le serveur refuse d'enregistrer une version périmée (`form_conflict`, HTTP 409) avec un message clair, au lieu d'écraser en silence le travail de l'autre.
- **Ressource désactivée ou retirée du catalogue** : ses valeurs restent dans les dossiers déjà saisis au lieu de disparaître au premier enregistrement.
- **Suppression d'une ressource utilisée par des dossiers refusée** (`resource_in_use`) : il faut la désactiver.
- **Profils « données masquées »** : ne peuvent plus enregistrer un dossier (ils renverraient les valeurs masquées à la place des vraies).

### 🧩 Éditeur de champs (Administration > Ressources)
- Types **« Liste de valeurs »** et **« Adresse e-mail avec domaine »** disponibles ; ils ne repassent plus en « Texte » à l'enregistrement.
- Aide à la saisie et anciens noms (alias) des champs conservés à l'aller-retour de l'éditeur.

### 🔐 Sécurité des exports
- Cellules qui ressemblent à une formule (`=`, `+`, `-`, `@`) neutralisées dans les exports CSV (accès UNC, services) ; guillemets et séparateurs protégés.
- Chemin du fichier du manifeste de sauvegarde réduit à un nom simple (plus de traversée de répertoire).

### 🧪 Tests
- `tests/browser/check_editor_and_lock.py` (éditeur, ressource hors catalogue, deux onglets, bouton Enregistrer sans faux conflit), verrou optimiste, suppression de ressource, CSV.

## [3.51.0] - 2026-09-20

Chantier « ne plus jamais perdre une valeur de champ » (audit et comité du 20/09 : `docs/audit/`).

### 🛡️ Données de dossiers
- **Le formulaire n'efface plus les valeurs qu'il ne reconnaît pas** : toute valeur dont le nom de champ n'existe plus dans le catalogue est affichée dans « Autres informations enregistrées » et renvoyée telle quelle à l'enregistrement (avant, elle disparaissait au premier enregistrement).
- **Correspondance exacte** : chaque dossier embarque la description de ses champs ; un champ actuel est rattaché à l'ancien champ de **même libellé**, sans deviner. La ressemblance de noms ne sert plus qu'en dernier recours.
- **Alias de champ** : quand la clé d'un champ change, l'ancienne devient un alias (libellé identique uniquement, jamais « par position ») ; les alias sont conservés aux sauvegardes suivantes.
- **Clés de champ** : une clé déjà valide est gardée telle quelle (fin de la mise en minuscules qui faisait dériver `numeroSerie`) ; un seul générateur de clés côté Python et JS.
- **Suggestions de saisie** pilotées aussi par le réglage « suggérer » des champs des ressources personnalisées.

### 🩺 Santé des champs (Administration > Base de données)
- Analyse des valeurs de dossiers sans champ correspondant, puis rattachement aux noms actuels : ajout seulement (rien n'est supprimé ni écrasé), dossier **et** copie à plat mis à jour, copie de sécurité de la base par l'API SQLite (fiable en mode WAL), entrée au journal.

### 🧪 Tests
- Ressource personnalisée de bout en bout (tous types de champs, libellés atypiques) : saisie, relecture, PUT(GET) idempotent, valeur orpheline conservée, renommage de clé, alias, masquage, PDF, export.
- `tests/browser/check_field_health.py` (formulaire d'ancien dossier + page Santé des champs), tests unitaires des alias et de la réparation.

## [3.50.2] - 2026-09-20

### 🐛 Correctifs
- **Formulaire d'un ancien dossier : e-mail et numéros de série affichés vides alors que le survol les montrait** : les valeurs étaient enregistrées sous d'anciens noms de champs (`nomPoste`, `numeroSerie`, `adresse`) que le catalogue actuel ne connaît plus. Le serveur les présente désormais aussi sous les noms actuels (rien n'est retiré ni écrasé).
- **Tableau de bord : un dossier « en attente de signature » sans restitution n'avait pas de bouton de signature** (et proposait à tort « Informer de la restitution »). Boutons renommés : « Envoyer le lien de signature » / « Renvoyer le lien de signature ».

## [3.50.1] - 2026-09-20

### 🐛 Correctifs
- **Personnalisation : modifier uniquement le « Seuil d'alerte pilotage » (ou le délai de la phase 1, ou la conservation de l'historique du parc) n'enregistrait rien** : la page répondait « Aucune modification à enregistrer » (message affiché en haut, loin du bouton). Les trois réglages numériques sont désormais pris en compte, et le message « aucune modification » défile jusqu'à l'écran.
- Tests ajoutés : `tests/browser/check_personnalisation.py` (chaque champ de Personnalisation modifié seul, avec sauvegarde et remise en état des réglages quand il vise un serveur local), `tests/browser/check_admin_saves.py` (comptes, services, profil) et, côté serveur, le lien entre le seuil et l'état « En danger » des dossiers (la page Synthèse, elle, garde ses propres seuils).

## [3.50.0] - 2026-09-19

Chantier « Assistant d'organisation » : configuration de démarrage rejouable, adaptée à toute structure (y compris hors France : libellés dans toutes les langues, type « Autre / sur mesure », toutes les suggestions modifiables).

### 🧭 Assistant d'organisation (Administration > Personnalisation)
- **5 étapes** : type d'organisation, bénéficiaires, ressources à activer, réglages de départ, récapitulatif avec **aperçu exact** de ce qui sera modifié et confirmation.
- **Suggestions par type d'organisation** (collectivité, administration, entreprise, association, autre) : types de bénéficiaires, ressources recommandées, conservation. Ressources supplémentaires par modèle (vêtement, stock, accès…) ou **sur mesure**.
- **Ajout seulement** : rien de ce qui est utilisé n'est supprimé ni renommé ; une ressource déjà utilisée ne peut pas être masquée ; un type de bénéficiaire porté par des dossiers ne peut pas disparaître (seul son libellé change) ; une ressource équivalente existante n'est jamais recréée ; rejouer l'assistant sans rien changer ne fait rien.
- **Sécurité** : le serveur calcule le plan (`plan_org_wizard`) et n'applique que le plan aperçu (empreinte vérifiée) ; copie de sécurité de la base avant application ; une seule transaction ; entrée au journal d'audit ; droit `users.manage`, limitation de fréquence. API : `GET /api/admin/org-presets`, `POST /api/admin/org-wizard/preview` et `/apply`.
- **Checklist de démarrage** sur le portail admin (avancement calculé sur l'état réel : nom, assistant passé, ressources, DPO, sauvegarde automatique, support, domaines e-mail) ; l'installation initiale débouche sur l'assistant.

### 🧭 Navigation cohérente, moins de clics
- **Menu du compte identique sur toutes les pages**, généré par `ui.js` : Administration, Synthèse, Parc matériel et Base de données (selon les droits) puis Mon profil, Mode sombre, Changer le mot de passe, Aide générale, Déconnexion. Corrige les pages où « Administration » ou « Synthèse » manquaient (journal, corbeille, aide…).
- **Navigation d'administration commune** (`admin-nav.js`) : menu latéral groupé (Utilisateurs, Organisation, Apparence, Exploitation) identique sur toutes les sous-pages, ajouté au journal et à la corbeille ; page courante marquée ; **fil d'Ariane** Accueil › Administration › Page ; l'assistant d'organisation est accessible en un clic. Passer d'une sous-page à une autre : 1 clic au lieu de 2 ou 3.
- **Palette Ctrl+K étendue** : en plus des dossiers, on y trouve les **pages et actions** (Nouvelle attribution, Administration, Créer un compte, Ajouter une ressource, Assistant d'organisation, Sauvegarder maintenant, Restaurer une sauvegarde, Journal, Corbeille, Mon profil, Aide…), filtrées par droits, insensibles aux accents, avec des raccourcis dès l'ouverture. Ce sont de simples liens : aucune action sensible ne s'exécute depuis la palette. Toute tâche courante : 2 actions au clavier (Ctrl+K puis Entrée).
- **Portail d'administration regroupé** en trois sections identiques au menu latéral (Comptes et droits, Votre organisation, Suivi et exploitation), avec l'assistant d'organisation, le Parc, la Base de données, le Journal, la Corbeille et la Synthèse en cartes.
- **Personnalisation** : le bouton « Enregistrer la personnalisation », qui enregistre toute la page, n'est plus au milieu (sous la section Contact) mais dans une barre fixée en bas, toujours visible.
- **Mode sombre** : correction du menu latéral d'administration (titres blancs sur fond clair, illisibles) et du fil d'Ariane ; la liste de la palette Ctrl+K n'est plus écrasée par les filtres.
- **Comptes et droits en français simple** : chaque groupe est expliqué en une phrase, avec la liste de ce qu'il peut faire et de ce qu'il ne peut pas faire (fini les noms techniques comme `forms.read_list`) ; nouveau tableau « Qui peut faire quoi ? » qui compare tous les groupes ; formulaires reformulés (mot de passe, sauvegardes, accès réseau).
- Accessibilité : focus clavier visible, cibles de 44 px, onglets défilants sur mobile.

### 🔒 Sprint 1 : sécurité des réglages

### 🔒 Sécurité et robustesse des réglages
- Une mise à jour **partielle** des réglages n'efface plus les champs non envoyés (une valeur absente est conservée ; une chaîne vide vide bien le réglage). Les durées (restitution, alerte, conservation) ne se remettent plus à leur défaut quand elles sont absentes.
- **Types de bénéficiaires validés** côté serveur : identifiant `a-z 0-9 _ -`, libellé libre dans toutes les langues sauf la virgule, les deux-points, le point-virgule, `<`, `>`, `&`, les guillemets et l'antislash, doublons refusés, plus de retour silencieux sur Agent/Élu ; erreur 400 explicite.
- Textes de réglages limités à 200 caractères.
- L'**installation ne se rejoue plus** par mégarde : une fois terminée, `/api/setup/complete` répond 409 sauf confirmation explicite (`confirm_reconfigure`), tracée au journal.

## [3.49.1] - 2026-09-19

### 🗃️ Parc matériel
- Indicateurs simplifiés : « Objets dégradés » (nombre d'objets actuellement dégradés) remplace le pourcentage de restitutions dégradées, souvent trompeur sur un petit parc ; retrait de la durée moyenne de détention et des détentions de plus d'un an ; six cartes sur deux lignes de trois.
- Formulaire de dossier : rappel sous le champ identifiant — pour renuméroter un objet suivi, passer d'abord par Parc → Corriger l'identifiant afin d'éviter un doublon.

### 🎨 Interface
- Logo À Quai recadré sur son contenu (`a-quai-logo.png`) : il n'a plus de marge blanche et remplit son cadre dans les en-têtes.

## [3.49.0] - 2026-09-19

Cumul des versions 3.19 à 3.49 depuis la 3.18.3.

### 🗃️ Parc matériel et stocks
- **Assistant de création de ressource** en 5 étapes (mode de suivi, modèle, identité, champs, récapitulatif avec aperçu en direct) et écran « Qualité du catalogue ».
- **Suivi par objet** : historique de vie de chaque objet (attribué, restitué, dégradé, perdu, retrouvé, réparation, réformé, transféré), page *Parc matériel* avec frise chronologique, correction d'identifiant, fusion de doublons, réservation d'un objet choisi dans un brouillon (libérée après 30 jours), import CSV du parc initial, indicateurs.
- **Suivi par quantité** : stock par taille alimenté par les dossiers signés, réception / ajustement / perte, seuil d'alerte « Stock bas », historique des mouvements.
- Reprise d'un matériel déjà restitué dans le formulaire, avertissement de doublon de numéro de série.
- RGPD : anonymisation des anciens détenteurs après une durée réglable (5 ans par défaut). Nouveau droit `parc.manage`.

### 💾 Sauvegardes (Administration > Base de données)
- Sauvegarde multi-bases en une archive, **chiffrement par mot de passe** (AES-256-GCM), analyse avant restauration.
- Destinations réseau (partages SMB/NFS montés), test d'accès, envoi manuel, historique.
- **Sauvegarde automatique** planifiée (fréquence, jour, heure, rétention, alertes, script `backup_cli`).

### 👤 Comptes
- Adresse e-mail facultative, nom et prénom, page **Mon profil** (identifiant figé).

### ✍️ Signature et restitution
- « Enregistrer » séparé de la génération du lien de signature à distance, qui se fait depuis le tableau de bord.
- Restitution d'une personne **sans attribution enregistrée** (régularisation).
- Pages de signature publiques : plus d'informations internes (version, pied de page, pastille DEV).

### 🖥️ Interface
- Attributions et restitutions séparées, onglets à compteurs, tableaux compacts, actions de ligne + menu « Plus », actions groupées, édition des services et ressources en modale, tri par clic sur les en-têtes, raccourcis clavier, cibles tactiles de 44 px.
- Audit d'accessibilité outillé (axe-core) : correctifs sur ~18 pages.
- Seuil « En danger » configurable (Administration > Personnalisation).

### 🔒 Sécurité (audit du 19/09, voir `docs/AUDIT_SECURITE_2026-09.md`)
- **Limitation des tentatives de connexion non contournable** (elle reposait sur l'en-tête `X-Forwarded-For`, falsifiable) ; confiance dans les proxys **automatique** (`backend/proxy.py`).
- Exports refusés aux groupes à portée « masquée » ; alertes du tableau de bord masquées.
- Échappement HTML de données saisies, URL du logo limitée à http(s), plafond de taille des requêtes (`APP_MAX_UPLOAD_MB`), liste blanche de colonnes sur les comptes.

### 🚀 Déploiement
- `deploy.sh` (production, branche `prod` figée) et `deploy-dev.sh` (branche `dev`) : sauvegarde, code, dépendances dans le venv du service, redémarrage et **vérification que l'application répond**. Logique commune dans `setup/deploy-common.sh`.
- **Nouvelle version disponible** : bandeau dans l'administration (vérification toutes les 6 h, silencieuse sans Internet, désactivable).
- **Mise à jour depuis le navigateur** (facultative, désactivée par défaut) : l'application dépose une demande, une unité systemd lance le script en root (`setup/install-web-update.sh`) ; mot de passe exigé, journal d'audit, suivi de progression.
- **Retour arrière automatique** du code et des bases si la nouvelle version ne répond pas ; verrou contre les lancements simultanés.
- **Préproduction** : script `deploy-preprod.sh` (branche `preprod` figée), pastille **PREPROD** (version `-preprod`), et canal de mise à jour dédié.
- `cryptography` est importée à la demande : sans elle, l'application démarre (seules les sauvegardes chiffrées sont indisponibles).
- **Première mise à jour depuis une ancienne version : voir le README** (deux passages de `deploy.sh`, sauvegarde préalable).

## [3.18.3] - 2026-05-06

### 🐛 Bugfixes

#### Permissions manquantes dans les groupes
- **Problème** : Le groupe admin manquait permissions critiques (forms.delete, forms.edit, forms.restitution)
- **Cause** : Les groupes n'avaient pas toutes les permissions requises par les routes
- **Solution** : Audit complet + correction des permissions manquantes
- **Impact** : Admin et autres groupes (gestion, redaction) ont maintenant les bonnes permissions
- **Commit** : `0702f80`

#### Dossiers invisibles pour certains utilisateurs
- **Problème** : Les utilisateurs ne voyaient aucun dossier même avec les bonnes permissions
- **Cause** : Permissions `forms.read_list` et `forms.read_detail` manquantes
- **Solution** : Ajout de ces permissions à tous les groupes
- **Commit** : `00d7c87`

#### Visibilité inter-services
- **Problème** : Les utilisateurs de certains groupes ne voyaient pas les dossiers des autres services
- **Cause** : Permission `forms.view_all` manquante
- **Solution** : Ajout de `forms.view_all` à tous les groupes
- **Commit** : `a88fbc7`

### ✅ Validations

- ✅ Tous les dossiers visibles pour les administrateurs
- ✅ Permissions cohérentes entre groupes
- ✅ Routes critiques accessibles avec les bonnes permissions
- ✅ Audit complet des permissions effectué

---

## [3.18.2] - 2026-05-06

### 🐛 Bugfixes

#### Installation script — Permissions post-initialisation
- **Problème** : Le service ne démarrait pas avec l'erreur "Worker failed to boot"
- **Cause** : Les fichiers créés par `init_db()` (dotation.db, users.db, .app_secret_key) avaient les permissions root, empêchant www-data de les lire
- **Solution** : Ajouter une étape de correction des permissions immédiatement après l'initialisation de la base de données
- **Commit** : `e06b0cf`

### 📝 Modifications techniques

**Fichiers modifiés :**
- `setup/install-debian.sh` — Correction des permissions post-initialisation

### ✅ Validations

- ✅ Service démarre correctement après installation
- ✅ www-data a les permissions nécessaires pour lire/écrire les bases de données
- ✅ L'application Flask démarre sans erreur

---

## [3.18.1] - 2026-05-06

### 🐛 Bugfixes

#### Cases décochées non sauvegardées
- **Problème** : Les cases d'équipement décochées (Badge, Veste, etc.) reviendraient cochées après rechargement du dossier
- **Cause** : La fonction `extract_items()` ignorait complètement les items avec `selected: false`
- **Solution** : Modifier `extract_items()` pour persister TOUS les items avec leur état réel (`assigned: true/false`)
- **Commits** : `fe26203`, `3e6af34`, `b11f423`

#### Dossiers finalisés dégradés au redémarrage
- **Problème** : Après un redémarrage du service, les dossiers finalisés revenaient en "attribution en cours"
- **Cause** : La fonction de calcul de progression comptait TOUS les items au lieu de seulement ceux assignés
- **Solution** : Filtrer les items non assignés dans `summarize_assignment_progress()`
- **Commit** : `3e6af34`

#### Items décochés affichés dans les PDF
- **Problème** : Les PDFs de restitution affichaient les items décochés
- **Solution** : Ajouter un filtre pour exclure les items avec `assigned: false` du PDF
- **Commit** : `b11f423`

### 📝 Modifications techniques

**Fichiers modifiés :**
- `backend/models/workflow.py` — `extract_items()` et `summarize_assignment_progress()`
- `backend/pdf/restitution.py` — Filtrage des items assignés
- `frontend/js/branding.js` — Version 3.18.1-prod
- `tests/test_extract_items_fix.py` — Test unitaire pour les checkboxes

**Base de données :**
- Aucune migration requise
- Les items non assignés sont maintenant persistés avec `assigned = 0`

### ✅ Validations

- ✅ Checkboxes décochées se sauvegardent et se restituent correctement
- ✅ Les dossiers finalisés gardent leur statut après redémarrage
- ✅ Les PDFs n'affichent que les items assignés
- ✅ Tous les tests unitaires passent (3/3)
- ✅ Rétro-compatibilité : aucun changement API

---

## [3.18.0] - 2026-05-06

### ✨ Nouvelles fonctionnalités

#### Navigation restitution 5 onglets
- Phase 1 : Dates de restitution
- Phase 2 : État du matériel
- Signature électronique
- Vue récapitulative
- Archivage et audit

### 🔒 Sécurité

#### Signatures cachées avec authentification
- Les signatures sont maintenant protégées par authentification
- Auto-découverte des blueprints Flask
- Endpoints de signature sécurisés (dossiers + restitutions)

### 🐛 Bugfixes

- Correction des migrations SQLite avec idempotence garantie
- Fix: améliorer install-windows.ps1 avec vérifications robustes
- Fix: corriger install-debian.sh selon rapport de test

### 📚 Documentation

- Ajouter guide prochaines étapes pour validation tests installation
- Ajouter plans de test et synthèse améliorations installation

---

## [3.17.1] - 2026-04-20

### ✨ Améliorations UX

- Restitution Phase 1/Phase 2 split avec sécurité audit
- Amélioration du header de navigation
- Correctifs d'affichage et de responsivité

---

## [3.14.0] - 2026-03-15

### ✨ Nouvelles fonctionnalités

- Multi-sélection (Phases 1-4 complètes)
- Navigation 5 onglets pour restitutions
- Support ressources immatérielles
- Signatures protégées par authentification

---

## Politique de versionnement

À Quai suit [Semantic Versioning](https://semver.org/) :

- **MAJOR** (3.x.0) : Changements API ou fonctionnalités majeures
- **MINOR** (3.18.x) : Nouvelles fonctionnalités rétro-compatibles
- **PATCH** (3.18.1) : Bugfixes et corrections

### Suffixes de version

- `-dev` : Branche développement
- `-prod` : Release production

---

## Comment mettre à jour

### Debian / LXC (Automated)

```bash
cd /opt/dotation
git fetch origin
git checkout preprod
git pull origin preprod
sudo systemctl restart dotation
sudo systemctl status dotation
```

### Windows (Manual)

```powershell
cd C:\dotation
git fetch origin
git checkout preprod
git pull origin preprod
# Redémarrer l'application
```

---

## Support et signalements de bugs

Pour signaler un bug ou une suggestion :
1. Vérifiez le [CHANGELOG](CHANGELOG.md) (peut déjà être fixé)
2. Consultez les [Issues GitHub](https://github.com/roussim974100/dotation/issues)
3. Créez une nouvelle issue avec les détails du problème

---

**Dernière mise à jour :** 06 mai 2026
