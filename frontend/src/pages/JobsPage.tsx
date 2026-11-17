/**
 * Liste des offres, déclinée en trois vues : Explorer, Recommandations, Favoris.
 *
 * Tous les filtres vivent dans l'URL (partageable, conservée au retour arrière) et sont
 * appliqués côté serveur : `q`, `country`, `contract`, `source`, `work_mode`, `min_score`,
 * `eligibility`, `with_salary`, `analyzed`, `sort`, `page`, plus `lieu` (recherche d'accueil)
 * et `nouvelles=1` (compteur « Nouvelles offres à examiner »). La saisie libre est envoyée
 * 300 ms après la dernière frappe ; pendant un rechargement, la liste précédente reste
 * affichée pour éviter un saut de mise en page.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Play, Plus, Search, SlidersHorizontal, Sparkles, Star } from "lucide-react";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { JobCard } from "@/components/jobs/JobCard";
import { EmptyState, ErrorState, ListSkeleton, PageHeader } from "@/components/ui/feedback";
import { Dialog } from "@/components/ui/overlays";
import { Button, Card, Field, Input, Select, Textarea } from "@/components/ui/primitives";
import { api, ApiError } from "@/lib/api";
import { useAgentStatus, useDebounced, useRunAgent } from "@/lib/hooks";
import type { Facet, Job, Paginated } from "@/lib/types";
import { CONTRACT_LABELS, COUNTRY_LABELS, countryLabel, sourceLabel, WORK_MODE_LABELS } from "@/lib/utils";

type View = "explore" | "recommendations" | "favorites";

const VIEWS: Record<View, { title: string; description: string }> = {
  explore: {
    title: "Explorer les offres",
    description: "Toutes les offres collectées, filtrées par vos contraintes impératives puis classées par compatibilité.",
  },
  recommendations: {
    title: "Mes recommandations IA",
    description: "Les offres éligibles les mieux notées. Le badge « Analyse IA » distingue les analyses Claude du score heuristique.",
  },
  favorites: { title: "Mes favoris", description: "Les offres que vous avez mises de côté." },
};

interface Facets {
  countries: Facet[];
  contracts: Facet[];
  sources: Facet[];
  work_modes: Facet[];
}

function ManualJobDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [form, setForm] = useState({ url: "", title: "", company: "", country: "FR", city: "", contract: "CDI", salary: "", description: "" });
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [key]: e.target.value }));
  const mutation = useMutation({
    mutationFn: () => api.post<Job>("/jobs/manual", Object.fromEntries(Object.entries(form).map(([k, v]) => [k, v.trim() || null]))),
    onSuccess: (job) => {
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      toast.success("Offre ajoutée et notée");
      onOpenChange(false);
      navigate(`/offres/${job.id}`);
    },
    onError: (error: ApiError) => toast.error(error.message),
  });
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Ajouter une offre manuellement"
      description="Pour les sites sans intégration autorisée (LinkedIn, Indeed, APEC, Welcome to the Jungle…) : collez le lien et les informations de l'annonce."
      footer={
        <>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            Annuler
          </Button>
          <Button loading={mutation.isPending} disabled={!form.url || form.title.length < 2} onClick={() => mutation.mutate()}>
            Ajouter l'offre
          </Button>
        </>
      }
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Lien de l'annonce" htmlFor="m-url" className="sm:col-span-2">
          <Input id="m-url" type="url" placeholder="https://…" value={form.url} onChange={set("url")} />
        </Field>
        <Field label="Intitulé du poste" htmlFor="m-title" className="sm:col-span-2">
          <Input id="m-title" value={form.title} onChange={set("title")} />
        </Field>
        <Field label="Entreprise" htmlFor="m-company">
          <Input id="m-company" value={form.company} onChange={set("company")} />
        </Field>
        <Field label="Ville" htmlFor="m-city">
          <Input id="m-city" value={form.city} onChange={set("city")} />
        </Field>
        <Field label="Pays" htmlFor="m-country">
          <Select id="m-country" value={form.country} onChange={set("country")}>
            {Object.entries(COUNTRY_LABELS).map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Contrat" htmlFor="m-contract">
          <Input id="m-contract" value={form.contract} onChange={set("contract")} />
        </Field>
        <Field label="Salaire (tel qu'indiqué)" htmlFor="m-salary" hint="Laissez vide s'il n'est pas communiqué." className="sm:col-span-2">
          <Input id="m-salary" placeholder="ex. 42 000 € brut annuel" value={form.salary} onChange={set("salary")} />
        </Field>
        <Field label="Texte de l'annonce" htmlFor="m-desc" className="sm:col-span-2">
          <Textarea id="m-desc" rows={6} value={form.description} onChange={set("description")} />
        </Field>
      </div>
    </Dialog>
  );
}

export default function JobsPage({ view }: { view: View }) {
  const [params, setParams] = useSearchParams();
  const [showFilters, setShowFilters] = useState(false);
  const [manualOpen, setManualOpen] = useState(false);
  const [search, setSearch] = useState(params.get("q") ?? "");
  const debouncedSearch = useDebounced(search.trim());
  const runAgent = useRunAgent();
  const { data: agent } = useAgentStatus();

  const get = (key: string) => params.get(key) ?? "";
  const update = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    setParams(next, { replace: true });
  };
  const page = Number(get("page") || 1);
  const query = {
    q: debouncedSearch,
    // « lieu » vient de la recherche d'accueil ; « nouvelles » du compteur d'action (même population).
    location: get("lieu"),
    unseen: get("nouvelles") === "1",
    new_since_days: get("nouvelles") === "1" ? 14 : undefined,
    country: get("country") ? [get("country")] : undefined,
    contract: get("contract") ? [get("contract")] : undefined,
    source: get("source") ? [get("source")] : undefined,
    work_mode: get("work_mode"),
    min_score: view === "recommendations" ? Number(get("min_score") || 65) : Number(get("min_score") || 0),
    eligibility: view === "explore" ? get("eligibility") || "eligible" : view === "favorites" ? "all" : "eligible",
    favorites: view === "favorites",
    with_salary: get("with_salary") === "1",
    analyzed: get("analyzed") === "1",
    include_expired: view === "favorites",
    sort: get("sort") || "score",
    page,
    page_size: 20,
  };

  const jobs = useQuery({ queryKey: ["jobs", view, query], queryFn: () => api.get<Paginated<Job>>("/jobs", query), placeholderData: (previous) => previous });
  const facets = useQuery({ queryKey: ["facets"], queryFn: () => api.get<Facets>("/jobs/facets") });
  const totalPages = jobs.data ? Math.max(1, Math.ceil(jobs.data.total / jobs.data.page_size)) : 1;
  const hasFilters =
    ["country", "contract", "source", "work_mode", "min_score", "with_salary", "analyzed", "eligibility", "lieu", "nouvelles"].some((k) => params.has(k)) ||
    !!debouncedSearch;

  return (
    <>
      <PageHeader
        title={VIEWS[view].title}
        description={VIEWS[view].description}
        actions={
          <>
            <Button variant="secondary" onClick={() => setManualOpen(true)}>
              <Plus className="h-4 w-4" aria-hidden /> Ajouter une offre
            </Button>
            <Button loading={runAgent.isPending} disabled={agent?.state === "running"} onClick={() => runAgent.mutate({})}>
              <Play className="h-4 w-4" aria-hidden /> {agent?.state === "running" ? "Collecte en cours…" : "Lancer une collecte"}
            </Button>
          </>
        }
      />

      <Card className="mb-5 p-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative min-w-52 flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-muted" aria-hidden />
            <Input
              aria-label="Filtrer par intitulé, entreprise ou ville"
              placeholder="Intitulé, entreprise, ville…"
              className="pl-10"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <Select
            aria-label="Trier"
            className="w-auto"
            value={get("sort") || "score"}
            onChange={(e) => update("sort", e.target.value === "score" ? "" : e.target.value)}
          >
            <option value="score">Tri : compatibilité</option>
            <option value="date">Tri : plus récentes</option>
            <option value="salary">Tri : salaire</option>
          </Select>
          <Button variant={showFilters ? "outline" : "secondary"} onClick={() => setShowFilters((s) => !s)} aria-expanded={showFilters}>
            <SlidersHorizontal className="h-4 w-4" aria-hidden /> Filtres
          </Button>
        </div>
        {showFilters && (
          <div className="mt-3 grid gap-3 border-t border-line pt-3 sm:grid-cols-2 lg:grid-cols-4">
            <FacetSelect label="Pays" value={get("country")} onChange={(v) => update("country", v)} facets={facets.data?.countries} format={countryLabel} />
            <FacetSelect
              label="Contrat"
              value={get("contract")}
              onChange={(v) => update("contract", v)}
              facets={facets.data?.contracts}
              format={(v) => CONTRACT_LABELS[v] ?? v}
            />
            <FacetSelect label="Source" value={get("source")} onChange={(v) => update("source", v)} facets={facets.data?.sources} format={sourceLabel} />
            <FacetSelect
              label="Mode de travail"
              value={get("work_mode")}
              onChange={(v) => update("work_mode", v)}
              facets={facets.data?.work_modes}
              format={(v) => WORK_MODE_LABELS[v] ?? v}
            />
            <Field label={`Score minimum : ${query.min_score}`} htmlFor="f-score">
              <input
                id="f-score"
                type="range"
                min={0}
                max={95}
                step={5}
                value={query.min_score}
                onChange={(e) => update("min_score", e.target.value === "0" ? "" : e.target.value)}
                className="h-10 w-full accent-[var(--primary)]"
              />
            </Field>
            {view === "explore" && (
              <Field label="Éligibilité" htmlFor="f-elig">
                <Select
                  id="f-elig"
                  value={get("eligibility") || "eligible"}
                  onChange={(e) => update("eligibility", e.target.value === "eligible" ? "" : e.target.value)}
                >
                  <option value="eligible">Conformes à mes critères</option>
                  <option value="excluded">Écartées (avec motif)</option>
                  <option value="all">Toutes</option>
                </Select>
              </Field>
            )}
            <label className="flex h-10 items-center gap-2.5 self-end text-sm">
              <input
                type="checkbox"
                checked={query.with_salary}
                onChange={(e) => update("with_salary", e.target.checked ? "1" : "")}
                className="h-4 w-4 accent-[var(--primary)]"
              />
              Salaire communiqué
            </label>
            <label className="flex h-10 items-center gap-2.5 self-end text-sm">
              <input
                type="checkbox"
                checked={query.analyzed}
                onChange={(e) => update("analyzed", e.target.checked ? "1" : "")}
                className="h-4 w-4 accent-[var(--primary)]"
              />
              Analysées par l'IA
            </label>
          </div>
        )}
      </Card>

      {jobs.isLoading ? (
        <ListSkeleton />
      ) : jobs.isError ? (
        <ErrorState error={jobs.error} onRetry={() => jobs.refetch()} />
      ) : !jobs.data?.items.length ? (
        <Card>
          {hasFilters ? (
            <EmptyState
              icon={Search}
              title="Aucune offre ne correspond à ces filtres"
              description="Élargissez la recherche ou réinitialisez les filtres."
              action={
                <Button
                  variant="secondary"
                  onClick={() => {
                    setSearch("");
                    setParams({}, { replace: true });
                  }}
                >
                  Réinitialiser
                </Button>
              }
            />
          ) : view === "favorites" ? (
            <EmptyState icon={Star} title="Aucun favori pour l'instant" description="Cliquez sur l'étoile d'une offre pour la retrouver ici." />
          ) : (
            <EmptyState
              icon={view === "recommendations" ? Sparkles : Search}
              title={view === "recommendations" ? "Aucune recommandation pour l'instant" : "Aucune offre collectée"}
              description="La base ne contient pas encore d'annonce correspondant à cette vue. Lancez une collecte : l'agent interroge les sources activées, applique vos contraintes et calcule les scores."
              action={
                <Button loading={runAgent.isPending} disabled={agent?.state === "running"} onClick={() => runAgent.mutate({})}>
                  <Play className="h-4 w-4" aria-hidden /> Lancer une collecte
                </Button>
              }
            />
          )}
        </Card>
      ) : (
        <>
          <p className="mb-3 text-sm text-muted" aria-live="polite">
            {jobs.data.total} offre{jobs.data.total > 1 ? "s" : ""}
            {jobs.isFetching && " · mise à jour…"}
          </p>
          <div className="space-y-3">
            {jobs.data.items.map((job, index) => (
              <JobCard key={job.id} job={job} index={index} />
            ))}
          </div>
          {totalPages > 1 && (
            <nav aria-label="Pagination" className="mt-6 flex items-center justify-center gap-3">
              <Button variant="secondary" size="icon" aria-label="Page précédente" disabled={page <= 1} onClick={() => update("page", String(page - 1))}>
                <ChevronLeft className="h-4 w-4" />
              </Button>
              <span className="text-sm text-muted tabular-nums">
                Page {page} / {totalPages}
              </span>
              <Button variant="secondary" size="icon" aria-label="Page suivante" disabled={page >= totalPages} onClick={() => update("page", String(page + 1))}>
                <ChevronRight className="h-4 w-4" />
              </Button>
            </nav>
          )}
        </>
      )}
      <ManualJobDialog open={manualOpen} onOpenChange={setManualOpen} />
    </>
  );
}

function FacetSelect({
  label,
  value,
  onChange,
  facets,
  format,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  facets?: Facet[];
  format: (value: string) => string;
}) {
  const id = `facet-${label}`;
  return (
    <Field label={label} htmlFor={id}>
      <Select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Tous</option>
        {facets?.map((facet) => (
          <option key={facet.value} value={facet.value}>
            {format(facet.value)} ({facet.count})
          </option>
        ))}
      </Select>
    </Field>
  );
}
