import {
  Bell,
  BriefcaseBusiness,
  FileText,
  LayoutDashboard,
  LineChart,
  MessagesSquare,
  Search,
  Settings,
  Sparkles,
  Star,
  UserSearch,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  /** Affiché dans la barre d'onglets mobile (les autres entrées sont dans le menu). */
  mobile?: boolean;
}

export const NAV: NavItem[] = [
  { to: "/", label: "Tableau de bord", icon: LayoutDashboard, mobile: true },
  { to: "/offres", label: "Explorer les offres", icon: Search, mobile: true },
  { to: "/recommandations", label: "Mes recommandations IA", icon: Sparkles },
  { to: "/favoris", label: "Mes favoris", icon: Star },
  { to: "/candidatures", label: "Mes candidatures", icon: BriefcaseBusiness, mobile: true },
  { to: "/cv", label: "CV Studio", icon: FileText },
  { to: "/recruteurs", label: "Recruiter Finder", icon: UserSearch },
  { to: "/marche", label: "Analyse du marché", icon: LineChart },
  { to: "/coach", label: "Coach IA", icon: MessagesSquare, mobile: true },
  { to: "/notifications", label: "Notifications", icon: Bell },
  { to: "/parametres", label: "Paramètres", icon: Settings },
];
