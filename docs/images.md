# Images : origine, droits, ressources à fournir

## Photographies intégrées

Toutes viennent de Wikimedia Commons, sous licence libre. Les fichiers servis sont des recadrages convertis en WebP, dans `frontend/public/images`. Le registre, avec textes alternatifs et crédits, est `frontend/src/lib/images.ts`.

| Usage | Sujet réel | Auteur | Licence | Fichiers |
|---|---|---|---|---|
| Accueil | Paris au coucher du soleil, vu de la tour Montparnasse | Basile Morin | CC BY-SA 4.0 | `hero-paris-1280.webp`, `hero-paris-768.webp` |
| France | Paris vu de la tour Eiffel | Alexander Kachkaev | CC BY 2.0 | `dest-fr-640.webp`, `dest-fr-96.webp` |
| Belgique | Grand-Place de Bruxelles | Julian Lupyan | CC0 1.0 | `dest-be-640.webp`, `dest-be-96.webp` |
| Luxembourg | Quartier du Grund, Luxembourg-Ville | Pierre Blaché | CC0 1.0 | `dest-lu-640.webp`, `dest-lu-96.webp` |
| Suisse | Port de plaisance sur le lac Léman, Genève | Karlheinz Klingbeil | CC BY 4.0 | `dest-ch-640.webp`, `dest-ch-96.webp` |

Pages sources :

- https://commons.wikimedia.org/wiki/File:Panoramic_view_on_the_illuminated_7th_arrondissement_of_Paris_at_sunset_in_France.jpg
- https://commons.wikimedia.org/wiki/File:Panorama_from_the_Eiffel_Tower_at_the_sunset,_Paris_20_April_2013.jpg
- https://commons.wikimedia.org/wiki/File:Grand_Place_1-7,_Brussels,_Belgium.jpg
- https://commons.wikimedia.org/wiki/File:Grund,_Luxembourg_City_(54540538196).jpg
- https://commons.wikimedia.org/wiki/File:Lake_Geneva,_Geneva,_2025_(55068767651).jpg

### Obligations respectées

- **Attribution** (CC BY, CC BY-SA) : auteur et licence sont affichés sur chaque image, avec un lien vers la source, et repris dans « Crédits photo » en bas de l'accueil.
- **Modification signalée** : les crédits précisent que les images sont recadrées.
- **Partage à l'identique** (CC BY-SA, image d'accueil) : le recadrage reste sous CC BY-SA 4.0. Cette obligation porte sur l'image, pas sur le code de l'application.

Les licences ont été lues dans les métadonnées de Wikimedia Commons au moment du téléchargement. Si l'application devient publique ou commerciale, revérifier chaque page source.

### Traitement technique

- Recadrage et conversion par Pillow : 1280 × 853 et 768 × 512 pour l'accueil, 640 × 480 et 96 × 96 pour les destinations.
- Dimensions déclarées sur chaque `<img>` : aucun décalage de mise en page au chargement.
- L'image d'accueil est préchargée et n'est pas différée ; toutes les autres le sont (`loading="lazy"`).
- Poids : 253 Ko (accueil, grand écran), 86 Ko (accueil, mobile), 53 à 77 Ko par carte de destination.

## Remplacements graphiques

| Emplacement | Ce qui est affiché | Pourquoi |
|---|---|---|
| Logos d'entreprise | Monogramme : initiales sur une teinte dérivée du nom | Aucune source de logos autorisée n'est branchée |
| Pays sans photo | Aplat dégradé avec le code du pays | Aucun emplacement vide ni image cassée |
| Parcours de démarrage, états vides | Illustration vectorielle dessinée avec les couleurs du thème | Correcte en Jour comme en Nuit |
| Aperçu de CV (accueil) | Miniature dessinée reprenant la structure exportée | Les aperçus réels, à l'échelle, sont dans CV Studio |

## Ressources restant à fournir

1. **Photo de personnes au travail pour l'accueil.** Demandée dans le brief (collaboration, diversité). Aucune photo libre et de qualité sans visages identifiables n'a été trouvée ; utiliser l'image de personnes reconnaissables pose une question de droit à l'image que la licence du photographe ne règle pas. À fournir : une photo dont vous détenez les droits, ou issue d'une banque d'images avec autorisation des personnes. L'accueil utilise en attendant une vue de Paris.
2. **Logos d'entreprise.** À brancher uniquement depuis une source autorisée. Le composant `CompanyLogo` accepte déjà une `src` et pose le logo sur un support neutre pour conserver ses couleurs dans les deux thèmes.
3. **Photos de villes.** Seuls les quatre pays de la recherche sont illustrés. Marseille, Lyon, Toulouse, Nantes ou Bruxelles n'ont pas de photo propre.
4. **Photos d'entreprises.** Volontairement absentes : une photo générique ne doit pas être présentée comme les locaux réels d'un employeur.

## Ajouter une photo

1. Vérifier la licence sur la page source et noter auteur, licence et adresse.
2. Recadrer et convertir en WebP aux dimensions du tableau ci-dessus.
3. Déposer les fichiers dans `frontend/public/images`.
4. Ajouter l'entrée dans `frontend/src/lib/images.ts`, avec un texte alternatif décrivant le sujet réel.
5. Compléter le tableau de ce document.

HelloWork a servi de référence d'organisation uniquement, de mémoire : son site n'a pas été consulté pendant ce travail, et aucun de ses textes, visuels ou éléments d'identité n'est repris.
