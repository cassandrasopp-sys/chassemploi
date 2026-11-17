import * as Popover from "@radix-ui/react-popover";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, ChevronsLeft, LogOut, Menu, Search, Settings, User } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { DropdownContent, DropdownItem, DropdownMenu, DropdownSeparator, DropdownTrigger, Drawer, Tooltip } from "@/components/ui/overlays";
import { Input } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import { useDebounced, useMe, useNotifications } from "@/lib/hooks";
import { adoptAccountPreference } from "@/lib/theme";
import { cn, STATUS_LABELS } from "@/lib/utils";
import { AgentPill } from "./AgentPill";
import { Logo } from "./Logo";
import { isActive, MOBILE_TABS, NAV_GROUPS } from "./nav";
import { ThemeSwitcher } from "./ThemeSwitcher";

interface SearchResults {
  jobs: { id: number; title: string; company: string | null; score: number; eligible: boolean }[];
  applications: { id: number; title: string; company: string | null; status: string }[];
}

/**
 * Recherche globale (offres et candidatures du compte). La requête part 300 ms après la
 * dernière frappe et à partir de 2 caractères ; Entrée ouvre la liste des offres filtrée.
 */
function GlobalSearch({ onNavigate }: { onNavigate?: () => void }) {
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
    onNavigate?.();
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

/**
 * Liens de navigation groupés (barre latérale et menu mobile).
 * `collapsed` n'affiche que les icônes, avec le libellé en infobulle et en `aria-label`.
 */
function NavLinks({ collapsed, onNavigate }: { collapsed?: boolean; onNavigate?: () => void }) {
  const { data } = useNotifications();
  const location = useLocation();
  const search = new URLSearchParams(location.search);
  return (
    <nav aria-label="Navigation principale" className="flex flex-col gap-4">
      {NAV_GROUPS.map((group, index) => (
        <div key={group.label ?? index} role="group" aria-label={group.label ?? undefined} className="flex flex-col gap-0.5">
          {group.label && !collapsed && <p className="px-3 pb-1 text-[11px] font-semibold tracking-wider text-muted uppercase">{group.label}</p>}
          {group.label && collapsed && <span aria-hidden className="mx-3 mb-1 h-px bg-line" />}
          {group.items.map((item) => {
            const active = isActive(item, location.pathname, search);
            const Icon = item.icon;
            const link = (
              <Link
                key={item.to}
                to={item.to}
                onClick={onNavigate}
                aria-current={active ? "page" : undefined}
                aria-label={collapsed ? item.label : undefined}
                className={cn(
                  "relative flex h-10 items-center gap-3 rounded-xl px-3 text-sm font-medium transition-colors",
                  collapsed && "justify-center px-0",
                  active ? "bg-primary-soft text-primary-text" : "text-muted hover:bg-surface-2 hover:text-fg",
                )}
              >
                {active && <span aria-hidden className="bg-brand absolute top-2 bottom-2 left-0 w-1 rounded-full" />}
                <Icon className="h-[18px] w-[18px] shrink-0" aria-hidden />
                {!collapsed && <span className="truncate">{item.label}</span>}
                {item.to === "/notifications" && !!data?.unread && (
                  <span
                    className={cn(
                      "grid h-5 min-w-5 place-items-center rounded-full bg-primary px-1 text-[10px] font-bold text-primary-fg",
                      collapsed ? "absolute top-1 right-1 h-4 min-w-4" : "ml-auto",
                    )}
                  >
                    {data.unread > 99 ? "99+" : data.unread}
                    <span className="sr-only"> non lues</span>
                  </span>
                )}
              </Link>
            );
            return collapsed ? (
              <Tooltip key={item.to} label={item.label}>
                {link}
              </Tooltip>
            ) : (
              link
            );
          })}
        </div>
      ))}
    </nav>
  );
}

/**
 * Coque de l'application connectée : barre latérale repliable (≥ 768 px), en-tête, zone de
 * contenu, et sur mobile une barre d'onglets plus un menu complet en tiroir.
 *
 * État local : repli de la barre latérale (mémorisé dans `localStorage`) et ouverture du
 * menu mobile. Effet : à l'arrivée des données du compte, la préférence de thème du compte
 * est adoptée si l'appareil n'en a pas encore (voir lib/theme.ts).
 */
export function AppShell() {
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem("ce-sidebar") === "collapsed");
  const [mobileOpen, setMobileOpen] = useState(false);
  const { data: me } = useMe();
  const { data: notifications } = useNotifications();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const location = useLocation();
  const search = new URLSearchParams(location.search);

  useEffect(() => {
    localStorage.setItem("ce-sidebar", collapsed ? "collapsed" : "open");
  }, [collapsed]);

  useEffect(() => {
    if (me) adoptAccountPreference(me.theme);
  }, [me]);

  const logout = async () => {
    await api.post("/auth/logout");
    queryClient.clear();
    navigate("/connexion");
  };
  const initials =
    (me?.full_name ?? "")
      .split(" ")
      .map((part) => part[0])
      .slice(0, 2)
      .join("")
      .toUpperCase() || "?";
  const tabs = NAV_GROUPS.flatMap((group) => group.items).filter((item) => MOBILE_TABS.includes(item.to));

  return (
    <div className="flex min-h-dvh">
      <a
        href="#contenu"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-[70] focus:rounded-lg focus:bg-primary focus:px-3 focus:py-2 focus:text-primary-fg"
      >
        Aller au contenu
      </a>

      <aside
        className={cn(
          "sticky top-0 hidden h-dvh shrink-0 flex-col border-r border-line bg-surface p-3 transition-[width] duration-300 md:flex",
          collapsed ? "w-[68px]" : "w-64",
        )}
      >
        <Link to="/" className={cn("mb-5 flex h-11 items-center", collapsed ? "justify-center" : "px-2")} aria-label="ChassEmploi — accueil">
          <Logo collapsed={collapsed} />
        </Link>
        <div className="flex-1 overflow-y-auto">
          <NavLinks collapsed={collapsed} />
        </div>
        <button
          onClick={() => setCollapsed((value) => !value)}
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
        <header className="glass sticky top-0 z-40 flex h-16 items-center gap-2 border-b border-line px-3 sm:gap-3 sm:px-6">
          <Link to="/" className="md:hidden" aria-label="ChassEmploi — accueil">
            <Logo collapsed />
          </Link>
          <div className="hidden flex-1 sm:block">
            <GlobalSearch />
          </div>
          <div className="ml-auto flex items-center gap-2">
            <AgentPill />
            {/* Sélecteur de thème toujours visible : libellés à partir de 1024 px, icônes en dessous. */}
            <ThemeSwitcher />
            <Tooltip label="Notifications">
              <Link
                to="/notifications"
                aria-label={`Notifications${notifications?.unread ? ` (${notifications.unread} non lues)` : ""}`}
                className="relative hidden h-10 w-10 place-items-center rounded-xl border border-line bg-surface-2 text-muted transition-colors hover:text-fg min-[420px]:grid"
              >
                <Bell className="h-4 w-4" />
                {!!notifications?.unread && <span className="absolute top-2 right-2 h-2 w-2 rounded-full bg-primary ring-2 ring-surface" />}
              </Link>
            </Tooltip>
            <DropdownMenu>
              <DropdownTrigger asChild>
                <button aria-label="Menu du profil" className="bg-brand grid h-10 w-10 shrink-0 place-items-center rounded-xl text-sm font-semibold text-white">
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

        <main id="contenu" className="mx-auto w-full max-w-[1320px] flex-1 px-4 pt-6 pb-28 sm:px-6 md:pb-12">
          <AnimatePresence mode="wait">
            <motion.div
              key={location.pathname}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.2 }}
            >
              <Outlet />
            </motion.div>
          </AnimatePresence>
        </main>
      </div>

      <nav aria-label="Navigation mobile" className="glass fixed inset-x-0 bottom-0 z-40 flex border-t border-line pb-[env(safe-area-inset-bottom)] md:hidden">
        {tabs.map((item) => {
          const active = isActive(item, location.pathname, search);
          const Icon = item.icon;
          return (
            <Link
              key={item.to}
              to={item.to}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex min-h-14 flex-1 flex-col items-center justify-center gap-1 text-[11px] font-medium",
                active ? "text-primary-text" : "text-muted",
              )}
            >
              <Icon className="h-5 w-5" aria-hidden />
              {item.short ?? item.label}
            </Link>
          );
        })}
        <button
          onClick={() => setMobileOpen(true)}
          aria-haspopup="dialog"
          className="flex min-h-14 flex-1 flex-col items-center justify-center gap-1 text-[11px] font-medium text-muted"
        >
          <Menu className="h-5 w-5" aria-hidden />
          Menu
        </button>
      </nav>
      <Drawer open={mobileOpen} onOpenChange={setMobileOpen} title="Menu">
        <div className="mb-5">
          <GlobalSearch onNavigate={() => setMobileOpen(false)} />
        </div>
        <NavLinks onNavigate={() => setMobileOpen(false)} />
        <div className="mt-6 border-t border-line pt-4">
          <p className="mb-2 text-xs font-medium text-muted">Thème d'affichage</p>
          <ThemeSwitcher showLabels />
        </div>
      </Drawer>
    </div>
  );
}
