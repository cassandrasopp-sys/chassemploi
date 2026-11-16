import * as Popover from "@radix-ui/react-popover";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, ChevronsLeft, LogOut, Menu, Moon, Search, Settings, Sun, User } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { DropdownContent, DropdownItem, DropdownMenu, DropdownSeparator, DropdownTrigger, Drawer, Tooltip } from "@/components/ui/overlays";
import { Input } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import { useDebounced, useMe, useNotifications, useTheme } from "@/lib/hooks";
import { cn, STATUS_LABELS } from "@/lib/utils";
import { AgentPill } from "./AgentPill";
import { Logo } from "./Logo";
import { NAV } from "./nav";

interface SearchResults {
  jobs: { id: number; title: string; company: string | null; score: number; eligible: boolean }[];
  applications: { id: number; title: string; company: string | null; status: string }[];
}

function GlobalSearch() {
  const [term, setTerm] = useState("");
  const [open, setOpen] = useState(false);
  const debounced = useDebounced(term.trim());
  const navigate = useNavigate();
  const { data, isFetching } = useQuery({
    queryKey: ["search", debounced],
    queryFn: () => api.get<SearchResults>("/search", { q: debounced }),
    enabled: debounced.length >= 2,
  });
  const go = (path: string) => {
    setOpen(false);
    setTerm("");
    navigate(path);
  };
  const empty = data && !data.jobs.length && !data.applications.length;
  return (
    <Popover.Root open={open && debounced.length >= 2} onOpenChange={setOpen}>
      <Popover.Anchor asChild>
        <form
          role="search"
          className="relative w-full max-w-md"
          onSubmit={(e) => {
            e.preventDefault();
            if (term.trim()) go(`/offres?q=${encodeURIComponent(term.trim())}`);
          }}
        >
          <Search className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-muted" aria-hidden />
          <Input
            type="search"
            aria-label="Recherche globale"
            placeholder="Rechercher une offre, une entreprise…"
            className="pl-10"
            value={term}
            onChange={(e) => {
              setTerm(e.target.value);
              setOpen(true);
            }}
            onFocus={() => setOpen(true)}
          />
        </form>
      </Popover.Anchor>
      <Popover.Portal>
        <Popover.Content
          align="start"
          sideOffset={8}
          onOpenAutoFocus={(e) => e.preventDefault()}
          className="z-50 w-[var(--radix-popover-trigger-width)] min-w-72 rounded-2xl border border-line bg-surface p-2 shadow-2xl"
        >
          {isFetching && !data && <p className="px-3 py-4 text-sm text-muted">Recherche…</p>}
          {empty && <p className="px-3 py-4 text-sm text-muted">Aucun résultat pour « {debounced} ».</p>}
          {!!data?.jobs.length && <p className="px-3 pt-2 pb-1 text-[11px] font-semibold tracking-wider text-muted uppercase">Offres</p>}
          {data?.jobs.map((job) => (
            <button
              key={job.id}
              onClick={() => go(`/offres/${job.id}`)}
              className="flex w-full items-center justify-between gap-3 rounded-lg px-3 py-2 text-left text-sm hover:bg-surface-2"
            >
              <span className="min-w-0">
                <span className="block truncate font-medium">{job.title}</span>
                <span className="block truncate text-xs text-muted">{job.company ?? "Entreprise non précisée"}</span>
              </span>
              <span className="shrink-0 text-xs font-semibold text-primary-text tabular-nums">{job.eligible ? `${job.score} %` : "Exclue"}</span>
            </button>
          ))}
          {!!data?.applications.length && <p className="px-3 pt-3 pb-1 text-[11px] font-semibold tracking-wider text-muted uppercase">Candidatures</p>}
          {data?.applications.map((app) => (
            <button
              key={app.id}
              onClick={() => go(`/candidatures?id=${app.id}`)}
              className="flex w-full items-center justify-between gap-3 rounded-lg px-3 py-2 text-left text-sm hover:bg-surface-2"
            >
              <span className="truncate font-medium">{app.title}</span>
              <span className="shrink-0 text-xs text-muted">{STATUS_LABELS[app.status]}</span>
            </button>
          ))}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

function SidebarLinks({ collapsed, onNavigate }: { collapsed?: boolean; onNavigate?: () => void }) {
  const { data } = useNotifications();
  return (
    <nav aria-label="Navigation principale" className="flex flex-col gap-1">
      {NAV.map(({ to, label, icon: Icon }) => {
        const link = (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            onClick={onNavigate}
            className={({ isActive }) =>
              cn(
                "group relative flex h-10 items-center gap-3 rounded-xl px-3 text-sm font-medium transition-colors",
                collapsed && "justify-center px-0",
                isActive ? "bg-primary-soft text-primary-text" : "text-muted hover:bg-surface-2 hover:text-fg",
              )
            }
          >
            {({ isActive }) => (
              <>
                {isActive && (
                  <motion.span
                    layoutId={onNavigate ? "nav-active-mobile" : "nav-active"}
                    className="absolute top-2 bottom-2 left-0 w-1 rounded-full bg-brand"
                  />
                )}
                <Icon className="h-[18px] w-[18px] shrink-0" aria-hidden />
                {!collapsed && <span className="truncate">{label}</span>}
                {to === "/notifications" && !!data?.unread && (
                  <span
                    className={cn(
                      "grid h-5 min-w-5 place-items-center rounded-full bg-primary px-1 text-[10px] font-bold text-white",
                      collapsed ? "absolute top-1 right-1 h-4 min-w-4" : "ml-auto",
                    )}
                  >
                    {data.unread > 99 ? "99+" : data.unread}
                  </span>
                )}
              </>
            )}
          </NavLink>
        );
        return collapsed ? (
          <Tooltip key={to} label={label}>
            {link}
          </Tooltip>
        ) : (
          link
        );
      })}
    </nav>
  );
}

export function AppShell() {
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem("ce-sidebar") === "collapsed");
  const [mobileOpen, setMobileOpen] = useState(false);
  const { theme, setTheme } = useTheme();
  const { data: me } = useMe();
  const { data: notifications } = useNotifications();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();

  useEffect(() => {
    localStorage.setItem("ce-sidebar", collapsed ? "collapsed" : "open");
  }, [collapsed]);

  const logout = async () => {
    await api.post("/auth/logout");
    queryClient.clear();
    navigate("/connexion");
  };
  const initials =
    (me?.full_name ?? "")
      .split(" ")
      .map((p) => p[0])
      .slice(0, 2)
      .join("")
      .toUpperCase() || "?";

  return (
    <div className="flex min-h-dvh">
      <a
        href="#contenu"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-[70] focus:rounded-lg focus:bg-primary focus:px-3 focus:py-2 focus:text-white"
      >
        Aller au contenu
      </a>

      {/* Barre latérale (ordinateur et tablette) */}
      <aside
        className={cn(
          "glass sticky top-0 hidden h-dvh shrink-0 flex-col border-r border-line p-3 transition-[width] duration-300 md:flex",
          collapsed ? "w-[68px]" : "w-64",
        )}
      >
        <Link to="/" className={cn("mb-5 flex h-11 items-center", collapsed ? "justify-center" : "px-2")} aria-label="ChassEmploi — accueil">
          <Logo collapsed={collapsed} />
        </Link>
        <div className="flex-1 overflow-y-auto">
          <SidebarLinks collapsed={collapsed} />
        </div>
        <button
          onClick={() => setCollapsed((c) => !c)}
          aria-label={collapsed ? "Déplier la barre latérale" : "Replier la barre latérale"}
          aria-expanded={!collapsed}
          className={cn(
            "mt-2 flex h-10 items-center gap-3 rounded-xl px-3 text-sm text-muted hover:bg-surface-2 hover:text-fg",
            collapsed && "justify-center px-0",
          )}
        >
          <ChevronsLeft className={cn("h-[18px] w-[18px] transition-transform", collapsed && "rotate-180")} aria-hidden />
          {!collapsed && "Replier"}
        </button>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="glass sticky top-0 z-40 flex h-16 items-center gap-3 border-b border-line px-4 sm:px-6">
          <button className="rounded-lg p-2 text-muted hover:bg-surface-2 md:hidden" aria-label="Ouvrir le menu" onClick={() => setMobileOpen(true)}>
            <Menu className="h-5 w-5" />
          </button>
          <Link to="/" className="md:hidden" aria-label="ChassEmploi — accueil">
            <Logo collapsed />
          </Link>
          <div className="hidden flex-1 sm:block">
            <GlobalSearch />
          </div>
          <div className="ml-auto flex items-center gap-2">
            <AgentPill />
            <Tooltip label={theme === "dark" ? "Passer au thème clair" : "Passer au thème sombre"}>
              <button
                onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
                aria-label={theme === "dark" ? "Passer au thème clair" : "Passer au thème sombre"}
                className="grid h-10 w-10 place-items-center rounded-xl border border-line bg-surface-2/60 text-muted transition-colors hover:text-fg"
              >
                {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
              </button>
            </Tooltip>
            <Tooltip label="Notifications">
              <Link
                to="/notifications"
                aria-label={`Notifications${notifications?.unread ? ` (${notifications.unread} non lues)` : ""}`}
                className="relative grid h-10 w-10 place-items-center rounded-xl border border-line bg-surface-2/60 text-muted transition-colors hover:text-fg"
              >
                <Bell className="h-4 w-4" />
                {!!notifications?.unread && <span className="absolute top-2 right-2 h-2 w-2 rounded-full bg-primary ring-2 ring-surface" />}
              </Link>
            </Tooltip>
            <DropdownMenu>
              <DropdownTrigger asChild>
                <button aria-label="Menu du profil" className="grid h-10 w-10 place-items-center rounded-xl bg-brand text-sm font-semibold text-white">
                  {initials}
                </button>
              </DropdownTrigger>
              <DropdownContent>
                <div className="px-2.5 py-2">
                  <p className="text-sm font-semibold">{me?.full_name}</p>
                  <p className="text-xs text-muted">{me?.email}</p>
                </div>
                <DropdownSeparator />
                <DropdownItem onSelect={() => navigate("/parametres?onglet=profil")}>
                  <User className="h-4 w-4" aria-hidden /> Mon profil
                </DropdownItem>
                <DropdownItem onSelect={() => navigate("/parametres")}>
                  <Settings className="h-4 w-4" aria-hidden /> Paramètres
                </DropdownItem>
                <DropdownSeparator />
                <DropdownItem onSelect={logout}>
                  <LogOut className="h-4 w-4" aria-hidden /> Se déconnecter
                </DropdownItem>
              </DropdownContent>
            </DropdownMenu>
          </div>
        </header>

        <main id="contenu" className="mx-auto w-full max-w-[1400px] flex-1 px-4 pt-6 pb-24 sm:px-6 md:pb-10">
          <div className="mb-4 sm:hidden">
            <GlobalSearch />
          </div>
          <AnimatePresence mode="wait">
            <motion.div
              key={location.pathname}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.22 }}
            >
              <Outlet />
            </motion.div>
          </AnimatePresence>
        </main>
      </div>

      {/* Navigation mobile : barre d'onglets + menu complet dans un tiroir */}
      <nav aria-label="Navigation mobile" className="glass fixed inset-x-0 bottom-0 z-40 flex border-t border-line pb-[env(safe-area-inset-bottom)] md:hidden">
        {NAV.filter((item) => item.mobile).map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) =>
              cn("flex flex-1 flex-col items-center gap-1 py-2.5 text-[10px] font-medium", isActive ? "text-primary-text" : "text-muted")
            }
          >
            <Icon className="h-5 w-5" aria-hidden />
            {label
              .replace("Explorer les offres", "Offres")
              .replace("Mes candidatures", "Candidatures")
              .replace("Tableau de bord", "Accueil")
              .replace("Coach IA", "Coach")}
          </NavLink>
        ))}
      </nav>
      <Drawer open={mobileOpen} onOpenChange={setMobileOpen} title="Menu">
        <SidebarLinks onNavigate={() => setMobileOpen(false)} />
      </Drawer>
    </div>
  );
}
