# rgaa-audit

Skill d'audit d'accessibilité RGAA 4.1.2, conçu pour être copié d'un projet à l'autre sans modification du cœur.

## Architecture

- `referentiel/` — critères RGAA couverts, indépendants de tout projet.
- `moteur/` — extraction DOM (`dom_query.py`) et génération de rapport (`rapport.py`, `comparaison.py`). Générique.
- `regles/` — une fonction d'évaluation par thématique, opérant sur des structures Python simples (pas de dépendance
  à Selenium ni à un projet). Testables avec des fixtures synthétiques.
- `adaptateurs/` — **le seul point à écrire pour un nouveau projet**. Un adaptateur sait démarrer/joindre
  l'application et rendre un `webdriver.Chrome` prêt à l'emploi.
- `scripts/run_audit.py` — CLI qui enchaîne : adaptateur → navigation → extraction DOM → règles → rapport.

## Écrire un adaptateur pour un nouveau projet

Voir `adaptateurs/exemple.py`. Un adaptateur expose :

```python
class MonAdaptateur:
    def __enter__(self): ...   # démarre l'application si besoin (instance isolée, jamais de données réelles)
    def __exit__(self, *exc): ...
    def url(self, page: str) -> str: ...     # URL absolue pour une page relative ("index.html")
    def driver(self): ...                     # renvoie un webdriver.Chrome déjà positionné/connecté
```

Puis l'ajouter au choix `--adapter` de `run_audit.py` (import conditionnel, par nom).

## Piège pour qui écrit un adaptateur : drivers Selenium et sessions

Si votre adaptateur authentifie un `webdriver` par cookie de session signé (plutôt que par un vrai login), et
que la génération de ce cookie dépend d'un hash de mot de passe recalculé à chaque fois (cas de
`tests/browser/browser_harness.py` d'À Quai, qui régénère le sel bcrypt à chaque `driver()`), créez TOUTES vos
données de préparation (dossiers, comptes...) **avant** le premier driver que `run_audit.py` utilisera pour
naviguer — jamais après. Sinon, un cookie déjà injecté dans un driver existant est invalidé par la régénération
du hash, et la page auditée redirige silencieusement vers la page de connexion (`adaptateurs/aquai.py` fait
cette préparation dans `__enter__`, précisément pour cette raison).

## Pourquoi pas de bibliothèque de scan toute faite (axe-core, etc.) ?

Pour rester sans nouvelle dépendance ni appel réseau tant que ce n'est pas explicitement demandé et validé. Les
règles de ce skill sont volontairement plus modestes qu'un moteur complet : elles couvrent un sous-ensemble
automatisable des critères RGAA et déclarent honnêtement le reste comme `a_verifier_manuellement`.
