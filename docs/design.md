# Interface : thèmes, navigation, graphiques

## Intention

Chaque écran a une intention principale et un ordre de lecture. L'accueil répond à « que faire maintenant ? » ; « Ma progression » répond à « où en suis-je ? ». Les statistiques techniques de collecte restent dans Paramètres › Agent.

## Thèmes Jour, Nuit, Système

### Jetons

Les composants n'utilisent que des jetons sémantiques définis dans `frontend/src/index.css`. Chaque thème redéfinit les mêmes jetons ; aucun composant ne contient de variante propre à un thème.

| Jeton | Rôle | Jour | Nuit |
|---|---|---|---|
| `bg` | Fond de page | `#f7f5fc` | `#0b1020` |
| `surface` | Cartes, panneaux | `#ffffff` | `#161c31` |
| `surface-2`, `surface-3` | Zones en retrait, pistes | `#f5f2fc`, `#ebe5fa` | `#1e2540`, `#2a3252` |
| `fg` | Texte principal | `#1f1433` | `#efedf9` |
| `muted` | Texte secondaire | `#5b5375` | `#aeabc9` |
| `line` | Séparation de surfaces (décoratif) | `#e4ddf3` | lavande 14 % |
| `line-strong` | Contour d'un contrôle (≥ 3:1) | `#8f80bd` | `#6b7099` |
| `primary`, `primary-text` | Accent, liens | `#6d31a2`, `#6429a0` | `#8b5cf6`, `#c8bbfd` |
| `success`, `warning`, `danger`, `info` | États | tons foncés | tons lumineux |
| `focus` | Anneau de focus | `#6d31a2` | `#c4b5fd` |
| `chart-1` … `chart-7` | Séries des graphiques | palette foncée | palette lumineuse |

Les deux palettes sont conçues séparément : le mode Jour n'est pas une inversion du mode Nuit.

### Contrastes mesurés

Rapports calculés (formule WCAG 2) sur les couples réellement utilisés :

| Couple | Jour | Nuit | Seuil |
|---|---|---|---|
| Texte principal sur fond | 16,1 | 16,4 | 4,5 |
| Texte secondaire sur surface | 7,2 | 7,6 | 4,5 |
| Texte secondaire sur surface-2 | 6,5 | 6,8 | 4,5 |
| Lien sur surface | 8,9 | 9,6 | 4,5 |
| Texte blanc sur bouton principal (extrémités du dégradé) | 8,0 et 5,5 | 5,7 | 4,5 |
| Succès, alerte, danger sur surface | 5,5 – 6,6 | 6,1 – 10,1 | 4,5 |
| Anneau de focus sur fond | 7,4 | 10,3 | 3 |
| Contour de champ (`line-strong`) sur surface | 3,5 | 3,5 | 3 |

Non mesuré automatiquement : texte posé sur les photographies (protégé par un voile dégradé, `--scrim`) et chaque état survolé ou désactivé.

### Priorité et persistance de la préférence

Implémentation : `frontend/src/lib/theme.ts`, plus le script d'amorçage de `frontend/index.html`.

1. La préférence enregistrée sur l'appareil (`localStorage`, clé `ce-theme`) fait foi.
2. À défaut, la préférence du compte est adoptée à la connexion, puis copiée localement.
3. À défaut des deux, « Système ».

Chaque changement est écrit localement, puis envoyé au compte en arrière-plan (`PATCH /api/account`). Un nouvel appareil démarre donc avec le dernier choix connu, sans qu'un appareil déjà réglé soit modifié à distance.

« Système » suit `prefers-color-scheme` en direct. « Jour » et « Nuit » l'ignorent.

Le script d'amorçage applique le thème avant le premier rendu, ce qui évite le flash du mauvais thème. Il duplique volontairement la règle de `theme.ts` : toute évolution doit être reportée aux deux endroits.

### Contrôle

`ThemeSwitcher` est un groupe de trois boutons radio, visible dans l'en-tête à toutes les largeurs (icônes seules sous 1024 px, libellés lus par les lecteurs d'écran) et repris avec ses libellés dans le menu mobile. Flèches gauche et droite pour changer.

## Navigation

Trois ensembles, définis dans `frontend/src/components/layout/nav.ts` :

- **Découvrir** : Offres, Recommandations, Favoris, Destinations et marché.
- **Préparer** : CV Studio, Recruteurs, Coach IA.
- **Suivre** : Candidatures, Calendrier, Ma progression.

Aucune page n'a été créée pour remplir un groupe. « Calendrier » est la vue calendrier de la page Candidatures (`?vue=calendrier`). Sur mobile : barre d'onglets (Accueil, Offres, Coach, Candidatures) et un bouton Menu ouvrant la navigation complète.

## Accueil

Ordre : recherche → quatre compteurs d'action → prochaine étape → parcours de démarrage (tant qu'il n'est pas terminé) → sélection d'offres → destinations → entreprises → préparation. Aucun graphique.

La « prochaine étape » est calculée par le serveur (`kpi.next_step`) selon cette priorité : entretien dans les 72 heures, relance arrivée à date, dossier incomplet, profil incomplet, source à configurer ou première collecte, nouvelles offres. Sans rien à signaler, l'accueil le dit.

## Graphiques

Briques : `frontend/src/components/ui/charts.tsx`.

| Question | Représentation | Population et période |
|---|---|---|
| Où en sont mes candidatures ? | Anneau, total au centre, légende cliquable | Toutes les candidatures, état actuel |
| Que deviennent mes candidatures envoyées ? | Barres horizontales | Cohorte de la période |
| À quel rythme est-ce que je candidate ? | Histogramme hebdomadaire | Envois de la période |
| Mes offres respectent-elles mon seuil ? | Barres horizontales par situation | Offres conformes, état actuel |
| Combien les annonces proposent-elles ? | Histogramme par tranches de 5 000 € | Offres conformes du pays choisi |
| Où se trouvent mes offres ? | Barres horizontales avec vignettes | Offres conformes, état actuel |

Règles appliquées à tous :

- le titre est une question, la description dit ce qui est mesuré, la ligne suivante donne période, périmètre et taille d'échantillon ;
- « Voir les données » remplace le graphique par un tableau accessible ; un résumé textuel est fourni aux lecteurs d'écran ;
- cinq états distincts : chargement, erreur, aucune donnée, données insuffisantes, données ;
- « Comment c'est calculé » affiche la définition renvoyée par le serveur ;
- la semaine en cours, incomplète, est hachurée ; les tranches de salaire sous le seuil sont atténuées et le seuil est tracé ;
- la distribution des salaires n'est pas tracée en dessous de 5 annonces ;
- les animations sont coupées lorsque le système demande un mouvement réduit.

Le sélecteur de période et le choix du pays sont des paramètres d'URL transmis au serveur : un filtre visible modifie toujours les chiffres. Les blocs qui ne dépendent pas de la période l'indiquent.

L'anneau est dessiné en SVG natif : le composant de la bibliothèque ne rend pas un secteur unique de 360°, cas qui se produit dès qu'une seule étape contient toutes les candidatures.

## Largeurs vérifiées

Absence de débordement horizontal contrôlée par script à 320, 390, 768 et 1280 px sur l'accueil, la progression et la liste d'offres. Les grilles déclarent une colonne unique explicite (`grid-cols-1`) pour qu'un contenu long ne pousse pas la page.
