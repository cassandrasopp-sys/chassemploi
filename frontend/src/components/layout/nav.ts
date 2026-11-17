import {
  Bell,
  BriefcaseBusiness,
  CalendarDays,
  FileText,
  Home,
  LineChart,
  Map,
  MessagesSquare,
  Search,
  Settings,
  Sparkles,
  Star,
  UserSearch,
  type LucideIcon,
} from "lucide-react";

/**
 * Navigation de l'application, organisée autour du parcours de recherche :
 * Découvrir (trouver des offres) → Préparer (documents et contacts) → Suivre (candidatures).
 * Aucune page n'a été créée pour remplir un groupe : « Calendrier » est une vue de la page
 * Candidatures, « Destinations et marché » est la page d'analyse du marché.
 */
export interface NavItem {
  to: string;
  label: string;
  /** Libellé court de la barre d'onglets mobile. */
  short?: string;
  icon: LucideIcon;
  /**
   * Décide si l'entrée est active. Nécessaire quand deux entrées partagent un chemin
   * (Candidatures / Calendrier se distinguent par le paramètre `vue`).
   */
  match?: (pathname: string, search: URLSearchParams) => boolean;
}

export interface NavGroup {
  label: string | null;
  items: NavItem[];
}

export const NAV_GROUPS: NavGroup[] = [
  { label: null, items: [{ to: "/", label: "Accueil", icon: Home, match: (path) => path === "/" }] },
  {
    label: "Découvrir",
    items: [
      { to: "/offres", label: "Offres", icon: Search },
      { to: "/recommandations", label: "Recommandations", icon: Sparkles },
      { to: "/favoris", label: "Favoris", icon: Star },
      { to: "/marche", label: "Destinations et marché", icon: Map },
    ],
  },
  {
    label: "Préparer",
    items: [
      { to: "/cv", label: "CV Studio", icon: FileText },
      { to: "/recruteurs", label: "Recruteurs", icon: UserSearch },
      { to: "/coach", label: "Coach IA", short: "Coach", icon: MessagesSquare },
    ],
  },
  {
    label: "Suivre",
    items: [
      {
        to: "/candidatures",
        label: "Candidatures",
        icon: BriefcaseBusiness,
        match: (path, search) => path === "/candidatures" && search.get("vue") !== "calendrier",
      },
      {
        to: "/candidatures?vue=calendrier",
        label: "Calendrier",
        icon: CalendarDays,
        match: (path, search) => path === "/candidatures" && search.get("vue") === "calendrier",
      },
      { to: "/progression", label: "Ma progression", icon: LineChart },
    ],
  },
  {
    label: null,
    items: [
      { to: "/notifications", label: "Notifications", icon: Bell },
      { to: "/parametres", label: "Paramètres", icon: Settings },
    ],
  },
];

/** Entrées de la barre d'onglets mobile (le reste est dans le menu). */
export const MOBILE_TABS = ["/", "/offres", "/candidatures", "/coach"];

export function isActive(item: NavItem, pathname: string, search: URLSearchParams): boolean {
  if (item.match) return item.match(pathname, search);
  return pathname === item.to || pathname.startsWith(`${item.to}/`);
}
