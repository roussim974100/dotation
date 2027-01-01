# Feuille de route — rgaa-audit

État actuel : **0.2.0**, premier jalon validé (contrastes résolus via les ancêtres, données fictives pour
`restitution.html`, sélecteurs stables, trois corrections de pertinence de règles). Voir `CHANGELOG.md` pour le
détail. Rien ci-dessous n'est engagé : chaque point est soumis à validation avant d'être codé, comme pour les
versions précédentes.

## Candidats pour 0.3.0

1. **Déclencher réellement une erreur de validation pour tester 11.10.** Aujourd'hui, sur une page jamais
   soumise, le contrôle renvoie `non_teste` faute de message d'erreur visible. Simuler une soumission invalide
   (ex. champ requis laissé vide) permettrait de tester pour de vrai l'association `aria-describedby`/
   `role="alert"`. Risque à évaluer : ne doit déclencher aucune écriture en base ni effet de bord réel.
2. **Étendre le périmètre de pages au-delà de `index.html`, `form.html`, `restitution.html`** (prévu depuis le
   plan initial : extension progressive à l'ensemble des pages de l'application). Prioriser avec le
   propriétaire du dépôt plutôt que d'étendre unilatéralement.
3. **Réduire la variabilité d'une exécution à l'autre** sur la séquence de tabulation (`moteur/dom_query.py`,
   `tab_sequence`) : la détection d'arrêt (répétition de l'élément actif) est sensible au timing en mode
   headless ; deux audits consécutifs sur une page identique ne donnent pas exactement le même nombre
   d'étapes. À creuser avant de promettre une comparaison parfaitement stable.
4. **3.3 (texte en image) plus fin** : distinguer une icône purement décorative mais mal étiquetée (alt non
   vide alors qu'elle devrait être vide) d'une image porteuse de texte réel — actuellement tout est renvoyé en
   `a_verifier_manuellement` dès qu'il y a une image non décorative, sans tri plus fin.
5. **Rendre la liste de pages et le réglage des seuils configurables** par un fichier au lieu d'arguments CLI
   uniquement, si l'usage régulier le justifie.

## Hors périmètre tant que non demandé

- Un moteur de règles plus riche (type axe-core vendoré) : seulement si explicitement validé (voir
  `CLAUDE.md` du dépôt À Quai, règle sur les nouvelles dépendances).
- Intégration dans une CI/pipeline automatique : à discuter séparément, le skill reste pensé pour un
  déclenchement manuel pour l'instant.
- Rendre le skill indépendant d'À Quai et le publier dans son propre dépôt : voir `PUBLICATION.md`, qui traite
  cette question à part (c'est un changement de portée, pas une évolution de fonctionnalité).
