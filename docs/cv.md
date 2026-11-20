# CV : modèle LaTeX, projets et usages par pays

## Du profil au CV

Le CV est construit **uniquement** à partir du profil (Paramètres > Profil) ou d'un CV importé et analysé. Rien n'est ajouté ni déduit.

| Rubrique du profil | Sur le CV |
| --- | --- |
| Titre, résumé, ville, téléphone, LinkedIn | En-tête centré et rubrique « Profil » |
| Expériences | « Expérience et projets » : intitulé en gras, dates à droite, entreprise dessous, une puce par ligne de description |
| **Projets** | Même rubrique que les expériences, l'ensemble trié par date de fin (« Présent » en tête) |
| Formation | « Formation » |
| Compétences par catégorie | « Langages : Python, PHP » ; si au moins une catégorie existe, elle remplace la liste simple |
| Qualités | « Rigueur \| Autonomie \| … » |
| Langues, certifications | Rubriques du même nom |
| Nationalité, date de naissance, autorisation de travail | Seulement pour les pays où c'est l'usage (voir plus bas), et seulement si elles sont remplies |

Dans les descriptions, `**mot**` met le mot en gras à l'export (PDF et Word).

Un CV déjà prêt peut remplir le profil : CV Studio > CV importés > Analyser avec Claude, puis « Remplir mon profil avec ce CV » en cochant les rubriques à remplacer. Une rubrique vide dans le CV ne vide pas le profil.

## Le modèle « LaTeX classique »

C'est le modèle par défaut (`backend/app/services/cv_export.py`, `TEMPLATES["latex"]`). Il reproduit un CV composé avec LaTeX : police Computer Modern, nom en capitales centré, intitulés de rubrique en capitales grasses, dates alignées à droite, puces « • ». L'ancien nom `classique` renvoie vers ce modèle.

La police utilisée est **CMU (Computer Modern Unicode)**, sous licence SIL Open Font License 1.1 (`backend/app/assets/fonts/OFL.txt`). Elle est intégrée au PDF. Le fichier Word la demande sous le nom « CMU Serif » : Word l'affiche si elle est installée sur l'ordinateur (fichiers `.ttf` du même dossier), sinon il utilise une police de remplacement.

L'aperçu de CV Studio affiche **le PDF réellement exporté** (route `GET /api/cv/versions/{id}/preview`), dans le lecteur PDF du navigateur. Sur téléphone, où ce lecteur n'est pas toujours intégré, le lien « Ouvrir le PDF en grand » l'ouvre à part.

## Usages par pays

Chaque version de CV a un pays. Les usages de ce pays s'appliquent **à l'export**, sans modifier le texte saisi (`backend/app/services/cv_conventions.py`) :

| Pays | Intitulés | Informations personnelles (si remplies) | Niveaux de langue | Autres |
| --- | --- | --- | --- | --- |
| France | Français | Aucune | Tels que saisis | Une page visée |
| Belgique | Français | Autorisation de travail | Échelle européenne (« B2 – avancé ») | Néerlandais signalé comme atout |
| Luxembourg | Français | Nationalité, autorisation de travail | Échelle européenne | Langues placées après le profil, deux pages acceptées |
| Suisse | Français | Nationalité, permis, date de naissance | Échelle européenne | Deux pages acceptées |
| Autres pays | Anglais | Aucune | Échelle européenne | Le texte reste en français : à faire traduire |

Ces règles sont des repères tirés des usages de recrutement couramment documentés, pas des obligations. Elles sont affichées dans CV Studio et dans la fiche de chaque candidature.

Le pays est fixé :

- à la création depuis le profil (choix « Pour le pays ») ;
- automatiquement lors d'une adaptation à une offre : la nouvelle version prend le pays de l'offre, et Claude reçoit les usages du pays pour ses propositions ;
- depuis une candidature : la liste « Dossier de candidature » contient « CV aux usages du pays de l'offre ». S'il manque, « Préparer ce CV » copie le CV choisi (ou le profil), lui donne le pays de l'offre et le sélectionne.

Ce dernier point compte aussi dans l'indicateur « Candidatures à terminer » (`docs/kpi.md`).

## Limites

- La traduction n'est pas automatique : pour un pays non francophone, seuls les intitulés passent en anglais.
- La photo, attendue en Suisse et parfois au Luxembourg, n'est pas gérée.
- Le pays d'une offre vient de sa source ; s'il est inconnu, l'élément « CV aux usages du pays » est considéré comme rempli.
