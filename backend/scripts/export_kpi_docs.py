"""Génère docs/kpi.md à partir de `app.services.kpi.DEFINITIONS`.

La documentation des indicateurs est produite depuis le code qui les calcule : elle ne peut
pas diverger des définitions affichées dans l'interface. À relancer après toute modification
de `DEFINITIONS` :

    python scripts/export_kpi_docs.py
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.services import kpi  # noqa: E402

GROUPS = [
    ("Compteurs d'action (accueil)", "Répondent à « que dois-je faire maintenant ? ». Chacun mène à la liste de même effectif.",
     ["new_offers", "incomplete_applications", "followups_due", "upcoming_interviews"]),
    ("Indicateurs de résultat (Ma progression)", "Répondent à « où en est ma recherche ? ». Les taux portent tous sur la même cohorte : "
     "les candidatures envoyées pendant la période choisie.",
     ["applications_sent", "response_rate", "interview_rate", "median_response_delay", "offers_received", "by_stage", "activity"]),
    ("Qualité des opportunités", "Décrivent les offres actives conformes aux critères impératifs, à l'instant du calcul.",
     ["salary_threshold", "salary_distribution"]),
]  # fmt: skip

HEADER = f"""# Indicateurs (KPI)

> Fichier généré par `backend/scripts/export_kpi_docs.py` depuis `backend/app/services/kpi.py`.
> Ne pas le modifier à la main : corriger la définition dans le code, puis régénérer.

## Principes

- Tous les indicateurs sont calculés sur les données du compte connecté, jamais sur un catalogue global.
- Un taux est toujours livré avec son numérateur et son dénominateur (« 3 réponses sur 12 candidatures »).
- Sans données, la valeur est absente (`null`) et l'interface l'explique ; aucun 0 % ni tendance n'est fabriqué.
- Le score de compatibilité est une estimation sur 100, pas une probabilité d'embauche.
- Aucune « chance d'embauche », vue recruteur, temps économisé ou taux de réussite de l'IA n'est calculé.
- Les dates sont stockées en UTC ; les semaines sont découpées du lundi au dimanche dans le fuseau `{kpi.APP_TIMEZONE.key}`.

## Constantes

| Constante | Valeur | Rôle |
|---|---|---|
| `NEW_OFFERS_WINDOW_DAYS` | {kpi.NEW_OFFERS_WINDOW_DAYS} jours | Fenêtre des « nouvelles offres » |
| `INTERVIEW_WINDOW_DAYS` | {kpi.INTERVIEW_WINDOW_DAYS} jours | Fenêtre des « entretiens à venir » |
| `RECENT_APPLICATION_DAYS` | {kpi.RECENT_APPLICATION_DAYS} jours | En deçà, une candidature sans réponse est signalée comme récente |
| `MIN_SALARY_SAMPLE` | {kpi.MIN_SALARY_SAMPLE} annonces | Minimum pour tracer une distribution de salaires |
| `SALARY_BIN_EUR` | {kpi.SALARY_BIN_EUR} € | Largeur des tranches de salaire |

Statuts valant réponse humaine ou décision : {", ".join(sorted(kpi.RESPONSE_STATUSES))}.
Statuts clos (plus de relance) : {", ".join(sorted(kpi.CLOSED_STATUSES))}.
"""

FOOTER = """
## Seuil salarial : règle de classement

Fonction `classify_salary(minimum, maximum, seuil)`. Exemple avec le seuil français de 40 000 € brut annuel :

| Salaire publié | Classement | Raison |
|---|---|---|
| 40 000 – 45 000 € | Seuil respecté | Le minimum publié atteint le seuil |
| 38 000 – 45 000 € | À vérifier | La fourchette chevauche le seuil ; le maximum n'est pas garanti |
| 32 000 – 38 000 € | Hors critère | Le plafond publié est sous le seuil |
| 38 000 € (montant unique) | Hors critère | Un montant unique sous le seuil |
| Non communiqué | Inconnu | Aucune valeur n'est supposée |

La même fonction alimente la dimension « salaire » du score (100 / 70 / 35 / 50 points).

## Exemple chiffré : taux de réponse

Sur 90 jours, 14 candidatures ont une date d'envoi dans la période (la cohorte). Dans leur historique,
7 comportent un premier passage vers Entretien, Test technique, Refusée, Proposition ou Acceptée.
Taux de réponse = 7 ÷ 14 = 50 %, affiché « 7 réponse(s) sur 14 candidatures envoyées (50 %) ».
Une candidature ayant seulement reçu un accusé de réception automatique n'est pas comptée ; trois
candidatures de moins de 14 jours sans réponse sont signalées, car le taux peut encore monter.

## Où sont les calculs

| Élément | Emplacement |
|---|---|
| Définitions et calculs | `backend/app/services/kpi.py` |
| Routes | `GET /api/home`, `GET /api/progress` — `backend/app/api/routes/home.py` |
| Tests | `backend/tests/test_kpi.py` |
| Affichage | `frontend/src/pages/HomePage.tsx`, `frontend/src/pages/ProgressPage.tsx` |
"""

FIELDS = [("Formule", "formula"), ("Population", "population"), ("Période et dates", "period"), ("Exclusions", "exclusions"),
          ("Source", "source"), ("Sans données", "empty"), ("Au clic", "destination")]  # fmt: skip


def main() -> None:
    parts = [HEADER]
    for title, intro, keys in GROUPS:
        parts.append(f"\n## {title}\n\n{intro}\n")
        for key in keys:
            definition = kpi.DEFINITIONS[key]
            parts.append(f"\n### {definition['label']}\n\nIdentifiant : `{key}`\n\n| | |\n|---|---|")
            parts.extend(f"| {label} | {definition[field]} |" for label, field in FIELDS)
    undocumented = set(kpi.DEFINITIONS) - {key for _, _, keys in GROUPS for key in keys}
    assert not undocumented, f"Définitions absentes de la documentation : {undocumented}"
    parts.append(FOOTER)
    target = BACKEND_DIR.parent / "docs" / "kpi.md"
    target.write_text("\n".join(parts), encoding="utf-8")
    print(f"{target} — {len(kpi.DEFINITIONS)} définitions")


if __name__ == "__main__":
    main()
