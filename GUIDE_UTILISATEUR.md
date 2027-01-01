# Guide Utilisateur

Version de reference : `2.12.1`

## Objet

L'application permet de gerer :

- les dossiers d'attribution des agent(e)s et elu(e)s
- la signature de remise
- la validation RGPD
- la restitution des ressources materielles
- l'administration des comptes, des services et des ressources
- la creation de ressources personnalisees avec leurs propres champs
- le journal des actions pour la tracabilite
- la restauration d'elements supprimes via la corbeille admin
- les historiques dedies pour les dossiers et restitutions termines

## Connexion

1. Ouvrir `http://127.0.0.1:5000/`
2. Saisir l'identifiant et le mot de passe
3. Cliquer sur `Se connecter`

Si les identifiants sont incorrects, un message d'erreur s'affiche sur la page de connexion.

## Tableau de bord

Depuis l'accueil, il est possible de :

- creer un nouveau dossier
- rechercher un dossier existant
- filtrer par etat, qualite ou service
- ouvrir un dossier
- lancer une restitution sur une attribution active ou partielle
- exporter un `PDF dossier`
- exporter un `PDF restitution`
- exporter plusieurs `PDF dossier`
- exporter plusieurs `PDF restitution`
- supprimer plusieurs dossiers si le droit est present
- exporter les donnees en Excel

Le tableau de bord se met a jour automatiquement. Les nouveaux dossiers peuvent etre signales visuellement jusqu'a acquittement.

Les profils en consultation seule peuvent exporter les PDF, mais sans affichage des signatures.

## Creer un dossier

1. Cliquer sur `Gerer une dotation`, puis `Une personne arrive`
2. Saisir le nom et le prenom : si un dossier existe deja a ce nom, il est propose avant d'en creer un autre
3. Choisir la qualite `Agent` ou `Elu(e)`
4. Choisir le type de dossier
5. Renseigner les ressources attribuees
6. Completer les ressources personnalisees si elles ont ete definies dans le referentiel
7. Saisir la signature de remise si necessaire
8. Cocher la validation RGPD
9. Cliquer sur `Enregistrer`

Un dossier incomplet reste modifiable.

## Modifier un dossier ou enregistrer un depart

Le meme bouton `Gerer une dotation` propose :

- `Modifier un dossier` : la personne reste. Rechercher son nom, puis `Reprendre` un dossier incomplet, `Gerer les ressources` d'un dossier actif (ajout, retrait, changement de service) ou `Signer l'ajustement`
- `Une personne nous quitte` : choisir son attribution, ou `Personne sans attribution`, pour recuperer tout son materiel

Seules les actions permises par votre profil sont affichees.

## Signature a distance

Depuis la fiche dossier, un gestionnaire peut :

- generer un lien de signature de remise
- generer un lien de signature de restitution
- copier le lien
- revoquer le lien
- regenerer le lien si necessaire

La personne qui ouvre ce lien peut uniquement :

- consulter le dossier
- prendre connaissance des ressources remises
- valider le RGPD
- signer

Le lien devient inutilisable apres validation.


### Signature en face à face : QR code

Si la personne est présente, inutile de lui envoyer le lien : dans le menu « ⋯ » du dossier, section **« Signature en face à face »**,
choisir **« QR code de signature »**. Elle scanne le code avec l'appareil photo de son téléphone et la page de signature s'ouvre.
Le même bouton « QR code » existe dans la bannière « Lien de signature prêt ». Si l'application est ouverte avec l'adresse
`localhost`, un avertissement rappelle que le téléphone ne pourra pas ouvrir le lien : ouvrir l'application avec l'adresse du serveur.

## Reouverture d'un dossier

Quand un dossier encore modifiable est rouvert :

- la reouverture est tracee
- la date de derniere reouverture est conservee
- l'utilisateur ayant rouvert le dossier est memorise

## Ajuster un dossier actif (ajouter, retirer, changer de service)

Pour une personne qui a déjà un dossier actif (signé), on n'ouvre plus de « mise à jour de ressources » : on **ajuste son dossier**.
Le bouton **« Ajuster les ressources / le service »** est dans le menu « ⋯ » du dossier, et **« Ajuster »** dans la barre du bas de
sa fiche (réservé aux profils qui ont le droit « Ajuster un dossier actif »).

Dans la fenêtre :

- **Ressources à retirer** : cocher la ressource, choisir son état à la reprise (conforme, dégradé, autre) et, si besoin, une remarque.
- **Ressource à ajouter** : choisir la ressource, renseigner ses champs obligatoires.
- **Service** : choisir le nouveau service (facultatif).
- **Signature** de ce geste :
  - *en présentiel* : la personne signe sur l'écran ;
  - *à distance* : l'ajustement est enregistré « en attente » ; la signature est recueillie plus tard avec **« Signer l'ajustement en attente »** ;
  - *impossible* : indiquer le motif et le nom (et la qualité) du responsable qui signe à la place.

Le dossier reste actif. Le parc et les stocks sont mis à jour tout de suite. L'**historique des ajustements** (date, auteur,
gestes, état de la signature) est visible dans la fenêtre d'ajustement et sur la fiche. Les anciens dossiers « mise à jour » restent
consultables.

### Après un changement de service : le contrôle

Changer le service ouvre un **contrôle** en haut de la fiche. Pour chaque ressource que la personne garde, choisir :

- **Inchangé** : vérifié, rien à faire (la mention est conservée) ;
- **À modifier** : reste à faire jusqu'au clic sur « Fait » ;
- **À retirer** : se termine quand la ressource est retirée avec « Ajuster » ;
- **À remplacer** : retirer l'ancienne, ajouter la nouvelle, puis cliquer « Fait ».

Un commentaire est possible. L'auteur et la date de chaque réponse sont affichés. Le contrôle **ne bloque rien**. Il apparaît dans
« Mes tâches » des personnes qui ont le droit « Répondre aux contrôles après un changement de service » (Admin > Comptes).

Pour un **départ**, le haut de la fiche montre ce qui est réglé et ce qui reste : matériel, accès, signature.

## Restitution

La restitution se fait depuis le bouton `Restitution`.

Pour chaque materiel :

- choisir un etat rapide
- `Conforme`
- `Endommage`
- `Non restitue`
- `Perdu`
- `Autre`

Si l'etat n'est pas `Conforme`, un commentaire peut etre saisi.

La restitution comprend aussi :

- une date de restitution
- une signature de restitution
- ou un motif si la signature est impossible ou differee

Un `PDF restitution` peut etre exporte separement.

## Administration

Les administrateurs peuvent :

- gerer les comptes
- modifier les mots de passe
- gerer les services proposes dans les formulaires
- gerer les ressources attribuables
- consulter le journal
- acceder a la corbeille

L'administration est decoupee en sous-pages :

- `admin.html` pour la vue d'ensemble
- `admin-comptes.html` pour les comptes
- `admin-services.html` pour les services
- `admin-ressources.html` pour les ressources

## Groupe lecture

Le groupe `lecture` peut :

- consulter les dossiers
- exporter un `PDF dossier`
- exporter un `PDF restitution`

Le groupe `lecture` ne peut pas :

- modifier un dossier
- enregistrer une fiche
- saisir une restitution
- supprimer
- administrer l'application

Dans les PDF exportes par un profil `lecture`, les signatures sont masquees et remplacees par une mention reservee aux personnes autorisees.

## Parc matériel et stocks

Menu *Mon compte > Parc matériel* (visible pour qui consulte les dossiers).

**Objets suivis un par un** (ordinateur, badge, véhicule…) : la liste montre l'état de chaque objet (en stock, réservé, attribué, dégradé, perdu, en réparation, réformé). Cliquer sur *Fiche* ouvre sa frise chronologique. Les personnes disposant du droit de gestion peuvent déclarer un objet perdu, retrouvé, en réparation ou réformé, ajouter une note, corriger son identifiant, le transférer ou fusionner un doublon. Un objet choisi dans un brouillon est **réservé** : un autre dossier ne peut pas le choisir en même temps (la réservation est libérée après 30 jours sans activité).

**Stocks par quantité** (vêtements, consommables) : la section *Stocks par quantité* affiche, par taille, le nombre en stock et le nombre détenu par des agents. Le stock baisse à la signature d'un dossier, remonte à la restitution en bon état, et revient si le dossier est supprimé. Les personnes autorisées enregistrent une **réception**, un **ajustement d'inventaire** (note obligatoire) ou une **perte**, et règlent un **seuil d'alerte** : « Stock bas » s'affiche quand le total l'atteint. Un stock négatif est signalé « à vérifier ».

**Import du parc initial** : un fichier CSV peut être analysé à blanc puis importé (droit de gestion du parc).

Les noms des détenteurs sont masqués pour les profils à données masquées et anonymisés après la durée de conservation réglée par l'administrateur.

## Mon profil

Menu *Mon compte > Mon profil* : modifier son adresse e-mail (facultative) et renseigner son nom et prénom (une seule fois). L'identifiant de connexion ne peut pas être modifié.

## Sauvegardes (administrateurs)

*Administration > Base de données* : créer une sauvegarde (avec un mot de passe pour la chiffrer), la télécharger, en analyser une avant de la restaurer, l'envoyer vers un dossier réseau, et programmer une **sauvegarde automatique** (fréquence, jour, heure, durée de conservation). Conserver le mot de passe : sans lui, une sauvegarde chiffrée ne peut pas être restaurée.

## Journal

La page `Journal` permet de :

- rechercher dans les actions
- consulter les traces systeme et utilisateur
- faciliter le debug ou le forensic

## Corbeille

La corbeille est reservee aux administrateurs.

Elle permet de restaurer :

- un dossier supprime
- un utilisateur supprime
- une ressource supprimee

## Archives documentaires

Les versions documentaires sont archivees dans `version/versions/`.
Chaque version dispose de son propre dossier et de fichiers suffixes par la version.



