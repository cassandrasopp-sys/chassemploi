# Indicateurs (KPI)

> Fichier généré par `backend/scripts/export_kpi_docs.py` depuis `backend/app/services/kpi.py`.
> Ne pas le modifier à la main : corriger la définition dans le code, puis régénérer.

## Principes

- Tous les indicateurs sont calculés sur les données du compte connecté, jamais sur un catalogue global.
- Un taux est toujours livré avec son numérateur et son dénominateur (« 3 réponses sur 12 candidatures »).
- Sans données, la valeur est absente (`null`) et l'interface l'explique ; aucun 0 % ni tendance n'est fabriqué.
- Le score de compatibilité est une estimation sur 100, pas une probabilité d'embauche.
- Aucune « chance d'embauche », vue recruteur, temps économisé ou taux de réussite de l'IA n'est calculé.
- Les dates sont stockées en UTC ; les semaines sont découpées du lundi au dimanche dans le fuseau `Europe/Paris`.

## Constantes

| Constante | Valeur | Rôle |
|---|---|---|
| `NEW_OFFERS_WINDOW_DAYS` | 14 jours | Fenêtre des « nouvelles offres » |
| `INTERVIEW_WINDOW_DAYS` | 14 jours | Fenêtre des « entretiens à venir » |
| `RECENT_APPLICATION_DAYS` | 14 jours | En deçà, une candidature sans réponse est signalée comme récente |
| `MIN_SALARY_SAMPLE` | 5 annonces | Minimum pour tracer une distribution de salaires |
| `SALARY_BIN_EUR` | 5000 € | Largeur des tranches de salaire |

Statuts valant réponse humaine ou décision : accepted, interview, offer, rejected, technical_test.
Statuts clos (plus de relance) : accepted, rejected.


## Compteurs d'action (accueil)

Répondent à « que dois-je faire maintenant ? ». Chacun mène à la liste de même effectif.


### Nouvelles offres à examiner

Identifiant : `new_offers`

| | |
|---|---|
| Formule | Nombre d'offres jamais ouvertes, découvertes sur la période. |
| Population | Offres actives, conformes à vos critères impératifs, non masquées, hors doublons. |
| Période et dates | 14 derniers jours, d'après la date de collecte. |
| Exclusions | Offres expirées, écartées par vos critères, masquées ou déjà consultées. |
| Source | Offres collectées par l'agent et correspondances de votre compte. |
| Sans données | 0 lorsque tout a été consulté ou qu'aucune collecte récente n'a eu lieu. |
| Au clic | Liste des offres filtrée sur « non consultées ». |

### Dossiers à terminer

Identifiant : `incomplete_applications`

| | |
|---|---|
| Formule | Candidatures « en préparation » auxquelles il manque au moins un élément de la checklist : CV sélectionné, CV adapté au pays de l'offre, lettre sélectionnée, lien officiel de candidature. |
| Population | Candidatures au statut « Dossier en préparation ». |
| Période et dates | État à l'instant du calcul. |
| Exclusions | Tous les autres statuts. |
| Source | Vos candidatures. |
| Sans données | 0 lorsqu'aucun dossier n'est en préparation ou que tous sont complets. |
| Au clic | Candidatures filtrées sur les dossiers incomplets. |

### Relances à effectuer

Identifiant : `followups_due`

| | |
|---|---|
| Formule | Échéances de relance arrivées à date : événements « relance » planifiés non marqués faits, plus dates de « prochaine relance » dépassées. |
| Population | Candidatures encore ouvertes (ni refusées ni acceptées). |
| Période et dates | Échéances dont la date est passée à l'instant du calcul. |
| Exclusions | Relances déjà faites, candidatures closes. |
| Source | Agenda de vos candidatures. |
| Sans données | 0 lorsqu'aucune relance n'est planifiée ou arrivée à date. |
| Au clic | Candidatures filtrées sur les relances dues. |

### Entretiens à venir

Identifiant : `upcoming_interviews`

| | |
|---|---|
| Formule | Événements « entretien » planifiés dans la fenêtre, non marqués faits. |
| Population | Événements d'agenda de type entretien, sur des candidatures non refusées. |
| Période et dates | 14 prochains jours. |
| Exclusions | Une candidature au statut « Entretien » sans événement daté n'est pas comptée. Un entretien annulé doit être supprimé de l'agenda. |
| Source | Agenda de vos candidatures. |
| Sans données | 0 lorsqu'aucun entretien daté n'est enregistré. |
| Au clic | Calendrier des candidatures. |

## Indicateurs de résultat (Ma progression)

Répondent à « où en est ma recherche ? ». Les taux portent tous sur la même cohorte : les candidatures envoyées pendant la période choisie.


### Candidatures envoyées

Identifiant : `applications_sent`

| | |
|---|---|
| Formule | Nombre de candidatures dont la date d'envoi tombe dans la période (la cohorte). |
| Population | Candidatures ayant une date d'envoi. |
| Période et dates | Période sélectionnée, d'après la date d'envoi. |
| Exclusions | Dossiers jamais envoyés. |
| Source | Vos candidatures. « Déclaré » = vous avez confirmé l'envoi ; « confirmé » = accusé technique d'une intégration (aucune n'est active aujourd'hui). |
| Sans données | 0 ; les taux qui en dépendent ne sont alors pas calculés. |
| Au clic | Candidatures. |

### Taux de réponse

Identifiant : `response_rate`

| | |
|---|---|
| Formule | Candidatures de la cohorte ayant reçu une réponse ÷ candidatures de la cohorte. |
| Population | Cohorte des candidatures envoyées pendant la période. |
| Période et dates | Réponses connues à l'instant du calcul, quelle que soit leur date. |
| Exclusions | Une réponse = premier passage au statut Entretien, Test technique, Refusée, Proposition ou Acceptée après l'envoi. Les accusés de réception automatiques sont comptés à part. |
| Source | Historique des changements de statut. |
| Sans données | Non calculé sans candidature envoyée sur la période. |
| Au clic | Candidatures. |

### Candidatures ayant conduit à un entretien

Identifiant : `interview_rate`

| | |
|---|---|
| Formule | Candidatures de la cohorte passées par Entretien ou Test technique, ou ayant un entretien planifié ÷ candidatures de la cohorte. |
| Population | Cohorte des candidatures envoyées pendant la période. |
| Période et dates | Entretiens connus à l'instant du calcul. |
| Exclusions | Chaque candidature est comptée une seule fois. |
| Source | Historique des statuts et agenda. |
| Sans données | Non calculé sans candidature envoyée sur la période. |
| Au clic | Candidatures. |

### Délai médian avant première réponse

Identifiant : `median_response_delay`

| | |
|---|---|
| Formule | Médiane, en jours, de (date de première réponse − date d'envoi). |
| Population | Candidatures de la cohorte ayant reçu une réponse. |
| Période et dates | Période sélectionnée. |
| Exclusions | Candidatures sans réponse : le délai réel est donc sous-estimé tant que des réponses sont en attente. |
| Source | Date d'envoi et historique des statuts. |
| Sans données | Non calculé sans réponse enregistrée. |
| Au clic | Candidatures. |

### Propositions reçues

Identifiant : `offers_received`

| | |
|---|---|
| Formule | Candidatures de la cohorte passées par le statut Proposition reçue ou Acceptée. |
| Population | Cohorte des candidatures envoyées pendant la période. |
| Période et dates | À l'instant du calcul. |
| Exclusions | Le montant des propositions n'est pas enregistré par l'application : aucun salaire proposé n'est donc affiché. |
| Source | Historique des statuts. |
| Sans données | 0. |
| Au clic | Candidatures. |

### Candidatures par étape

Identifiant : `by_stage`

| | |
|---|---|
| Formule | Nombre de candidatures par statut actuel. |
| Population | Toutes vos candidatures, quelle que soit leur date. |
| Période et dates | État à l'instant du calcul (indépendant de la période sélectionnée). |
| Exclusions | Aucune. |
| Source | Vos candidatures. |
| Sans données | Aucune candidature enregistrée. |
| Au clic | Candidatures filtrées par statut. |

### Activité de candidature

Identifiant : `activity`

| | |
|---|---|
| Formule | Nombre de candidatures envoyées par semaine (lundi à dimanche, heure de Paris). |
| Population | Candidatures ayant une date d'envoi dans la période. |
| Période et dates | Période sélectionnée ; la semaine en cours, incomplète, est signalée. |
| Exclusions | Dossiers non envoyés. |
| Source | Date d'envoi des candidatures. |
| Sans données | Aucune candidature envoyée sur la période. |
| Au clic | Candidatures. |

## Qualité des opportunités

Décrivent les offres actives conformes aux critères impératifs, à l'instant du calcul.


### Respect du seuil salarial

Identifiant : `salary_threshold`

| | |
|---|---|
| Formule | Seuil respecté : minimum publié ≥ seuil. À vérifier : la fourchette chevauche le seuil. Hors critère : plafond publié < seuil. Inconnu : salaire non communiqué. |
| Population | Offres actives conformes à vos critères, dans les pays ayant un seuil défini. |
| Période et dates | État à l'instant du calcul. |
| Exclusions | Le maximum d'une fourchette n'est jamais traité comme un salaire garanti. |
| Source | Salaire publié dans l'annonce, annualisé et converti en euros (taux BCE). |
| Sans données | Aucune offre collectée. |
| Au clic | Offres. |

### Distribution des salaires publiés

Identifiant : `salary_distribution`

| | |
|---|---|
| Formule | Répartition du minimum publié, annualisé en euros, par tranches de 5000 €. |
| Population | Offres actives conformes à vos critères, du pays choisi, publiant un salaire. |
| Période et dates | État à l'instant du calcul. |
| Exclusions | Non tracée en dessous de 5 annonces. Les estimations de tiers ne sont pas incluses. |
| Source | Salaire publié ; les montants horaires ou journaliers annualisés sont signalés. |
| Sans données | Échantillon insuffisant : le nombre d'annonces disponibles est indiqué. |
| Au clic | Offres avec salaire communiqué. |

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
