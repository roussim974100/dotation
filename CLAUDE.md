# CLAUDE.md — règles pour l'assistant de code

Ce fichier complète `AGENTS.md` (point d'entrée principal du dépôt, à lire en premier). Les règles ci-dessous sont
spécifiques à l'usage des *skills* (compétences d'agent) sur ce projet.

## Règles permanentes — skills tiers

1. **Ne jamais installer, mettre à jour ou exécuter un skill tiers sans autorisation explicite** du propriétaire du
   dépôt, à chaque fois (une autorisation donnée une fois ne vaut pas pour les fois suivantes).
2. **Auditer intégralement le contenu d'un skill avant son installation** : lire tous ses fichiers (SKILL.md, scripts,
   dépendances), pas seulement sa description.
3. **Installer les skills uniquement dans le périmètre du projet** (répertoire local du dépôt), jamais au niveau
   utilisateur/global.
4. **Ne jamais utiliser les options `-g` (global) et `-y` (sans confirmation)** lors de l'installation d'un skill.
5. **La popularité, le nombre d'installations ou les étoiles GitHub ne sont pas des garanties de sécurité** : ne pas
   s'y fier pour juger un skill fiable.
6. **Vérifier avant installation** : risques de sécurité, dépendances, permissions demandées, et tout transfert de
   données vers des services externes (API, télémétrie, CDN...).
7. **Préférer les solutions open source, souveraines et compatibles avec l'auto-hébergement**, cohérentes avec la
   politique « aucune ressource externe » du projet (voir AGENTS.md §4, "Cookies").
