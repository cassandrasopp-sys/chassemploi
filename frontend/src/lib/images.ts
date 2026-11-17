/**
 * Registre des photographies de l'application, avec leur origine et leur licence.
 *
 * Toutes proviennent de Wikimedia Commons sous licence libre ; les fichiers servis sont des
 * recadrages WebP stockés dans `public/images`. Le crédit (auteur + licence) est affiché dans
 * l'interface à côté de chaque image, comme l'exigent les licences CC BY et CC BY-SA.
 * Détail complet et procédure d'ajout : docs/images.md.
 *
 * Aucune photo ne représente une entreprise : un pays sans photo retombe sur un visuel
 * graphique (voir `DestinationCard`), jamais sur une image générique présentée comme réelle.
 */
export interface PhotoCredit {
  /** Sujet réel de la photo, utilisé comme texte alternatif. */
  alt: string;
  author: string;
  license: string;
  licenseUrl: string;
  /** Page du fichier d'origine sur Wikimedia Commons. */
  sourceUrl: string;
}

export interface DestinationPhoto extends PhotoCredit {
  /** 640 × 480, carte de destination. */
  card: string;
  /** 96 × 96, vignette accompagnant un graphique. */
  thumb: string;
}

const COMMONS = "https://commons.wikimedia.org/wiki/File:";

export const HERO_PHOTO: PhotoCredit & { desktop: string; mobile: string } = {
  desktop: "/images/hero-paris-1280.webp",
  mobile: "/images/hero-paris-768.webp",
  alt: "Vue de Paris au coucher du soleil depuis la tour Montparnasse, avec la tour Eiffel et La Défense à l'horizon",
  author: "Basile Morin",
  license: "CC BY-SA 4.0",
  licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0/",
  sourceUrl: `${COMMONS}Panoramic_view_on_the_illuminated_7th_arrondissement_of_Paris_at_sunset_in_France.jpg`,
};

export const DESTINATION_PHOTOS: Record<string, DestinationPhoto> = {
  FR: {
    card: "/images/dest-fr-640.webp",
    thumb: "/images/dest-fr-96.webp",
    alt: "Paris vu de la tour Eiffel au coucher du soleil, le Trocadéro au centre",
    author: "Alexander Kachkaev",
    license: "CC BY 2.0",
    licenseUrl: "https://creativecommons.org/licenses/by/2.0/",
    sourceUrl: `${COMMONS}Panorama_from_the_Eiffel_Tower_at_the_sunset,_Paris_20_April_2013.jpg`,
  },
  BE: {
    card: "/images/dest-be-640.webp",
    thumb: "/images/dest-be-96.webp",
    alt: "Façades dorées des maisons de la Grand-Place de Bruxelles",
    author: "Julian Lupyan",
    license: "CC0 1.0",
    licenseUrl: "https://creativecommons.org/publicdomain/zero/1.0/",
    sourceUrl: `${COMMONS}Grand_Place_1-7,_Brussels,_Belgium.jpg`,
  },
  LU: {
    card: "/images/dest-lu-640.webp",
    thumb: "/images/dest-lu-96.webp",
    alt: "Le quartier du Grund à Luxembourg-Ville, à la tombée de la nuit",
    author: "Pierre Blaché",
    license: "CC0 1.0",
    licenseUrl: "https://creativecommons.org/publicdomain/zero/1.0/",
    sourceUrl: `${COMMONS}Grund,_Luxembourg_City_(54540538196).jpg`,
  },
  CH: {
    card: "/images/dest-ch-640.webp",
    thumb: "/images/dest-ch-96.webp",
    alt: "Port de plaisance sur le lac Léman à Genève",
    author: "Karlheinz Klingbeil",
    license: "CC BY 4.0",
    licenseUrl: "https://creativecommons.org/licenses/by/4.0/",
    sourceUrl: `${COMMONS}Lake_Geneva,_Geneva,_2025_(55068767651).jpg`,
  },
};

/** Tous les crédits, pour la liste « Crédits photo ». */
export const ALL_CREDITS: (PhotoCredit & { label: string })[] = [
  { label: "Accueil — Paris", ...HERO_PHOTO },
  { label: "France", ...DESTINATION_PHOTOS.FR },
  { label: "Belgique", ...DESTINATION_PHOTOS.BE },
  { label: "Luxembourg", ...DESTINATION_PHOTOS.LU },
  { label: "Suisse", ...DESTINATION_PHOTOS.CH },
];
