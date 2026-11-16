import { useQuery } from "@tanstack/react-query";
import { Bot, BriefcaseBusiness, CalendarCheck, Database, Play, Radar, Reply, Send, Sparkles, Star, Target } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip as ChartTooltip, XAxis, YAxis } from "recharts";
import { JobCard } from "@/components/jobs/JobCard";
import { EmptyState, ErrorState, PageHeader, StatCard } from "@/components/ui/feedback";
import { Badge, Button, Card, CardHeader, Select, Skeleton } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import { useAgentStatus, useMe, useRunAgent } from "@/lib/hooks";
import type { CountLabel, Dashboard } from "@/lib/types";
import { CONTRACT_LABELS, countryLabel, formatEuro, formatRelative, sourceLabel, STATUS_LABELS } from "@/lib/utils";
import { useState } from "react";

// Palette catégorielle dérivée de l'identité (violet → indigo → lavande), lisible sur les deux thèmes.
const PALETTE = ["#8B5CF6", "#6366F1", "#C084FC", "#38BDF8", "#34D399", "#FBBF24", "#F472B6", "#94A3B8"];
const RUN_TONES = { success: "success", partial: "warning", error: "danger", interrupted: "warning", running: "primary" } as const;
const RUN_LABELS = { success: "Réussie", partial: "Partielle", error: "Échec", interrupted: "Interrompue", running: "En cours" } as const;

const tooltipStyle = {
  contentStyle: { background: "var(--surface)", border: "1px solid var(--line-strong)", borderRadius: 12, fontSize: 12, color: "var(--fg)" },
  itemStyle: { color: "var(--fg)" },
  labelStyle: { color: "var(--muted)" },
  cursor: { fill: "var(--primary-soft)" },
};
const axis = { stroke: "var(--muted)", fontSize: 11, tickLine: false, axisLine: false };

function ChartCard({
  title,
  description,
  empty,
  children,
  className,
}: {
  title: string;
  description?: string;
  empty: boolean;
  children: ReactNode;
  className?: string;
}) {
  return (
    <Card className={className}>
      <CardHeader title={title} description={description} />
      <div className="h-64 px-3 pt-2 pb-4">
        {empty ? <div className="grid h-full place-items-center text-sm text-muted">Pas encore de données.</div> : children}
      </div>
    </Card>
  );
}

function HorizontalBars({ data, format }: { data: CountLabel[]; format?: (label: string) => string }) {
  const rows = data.map((d) => ({ ...d, name: format ? format(d.label) : d.label }));
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={rows} layout="vertical" margin={{ left: 8, right: 24 }}>
        <XAxis type="number" hide allowDecimals={false} />
        <YAxis type="category" dataKey="name" width={150} {...axis} tick={{ fill: "var(--muted)" }} />
        <ChartTooltip {...tooltipStyle} formatter={(value) => [`${value} offre(s)`, ""]} separator="" />
        <Bar dataKey="count" radius={[0, 6, 6, 0]} barSize={14} label={{ position: "right", fill: "var(--fg)", fontSize: 11 }}>
          {rows.map((_, i) => (
            <Cell key={i} fill={PALETTE[i % PALETTE.length]} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export default function DashboardPage() {
  const [days, setDays] = useState(30);
  const { data: me } = useMe();
  const { data: agent } = useAgentStatus();
  const runAgent = useRunAgent();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["dashboard", days], queryFn: () => api.get<Dashboard>("/dashboard", { days }) });

  if (error) return <ErrorState error={error} onRetry={() => refetch()} />;
  const totals = data?.totals;
  const isEmpty = !isLoading && totals?.collected === 0;
  const firstName = me?.full_name.split(" ")[0];

  return (
    <>
      <PageHeader
        title={firstName ? `Bonjour ${firstName}` : "Tableau de bord"}
        description="Vue d'ensemble de votre recherche. Tous les indicateurs proviennent des données réellement collectées."
        actions={
          <>
            <Select aria-label="Période" className="w-auto" value={days} onChange={(e) => setDays(Number(e.target.value))}>
              <option value={7}>7 derniers jours</option>
              <option value={30}>30 derniers jours</option>
              <option value={90}>90 derniers jours</option>
              <option value={365}>12 derniers mois</option>
            </Select>
            <Button loading={runAgent.isPending} disabled={agent?.state === "running"} onClick={() => runAgent.mutate({})}>
              <Play className="h-4 w-4" aria-hidden /> {agent?.state === "running" ? "Collecte en cours…" : "Lancer une collecte"}
            </Button>
          </>
        }
      />

      {isEmpty && (
        <Card className="mb-6">
          <EmptyState
            icon={Radar}
            title="Votre base ne contient encore aucune annonce"
            description="Lancez une première collecte : l'agent interroge les sources activées, écarte les offres hors critères et calcule un score de compatibilité pour chacune des autres."
            action={
              <>
                <Button loading={runAgent.isPending} disabled={agent?.state === "running"} onClick={() => runAgent.mutate({})}>
                  <Play className="h-4 w-4" aria-hidden /> Lancer la première collecte
                </Button>
                <Link
                  to="/parametres?onglet=sources"
                  className="inline-flex h-10 items-center rounded-xl border border-line px-4 text-sm font-medium text-muted hover:text-fg"
                >
                  Configurer les sources
                </Link>
              </>
            }
          />
        </Card>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard
          icon={Database}
          label="Offres collectées"
          value={totals?.collected ?? 0}
          hint={`${totals?.eligible ?? 0} conformes à vos critères`}
          loading={isLoading}
        />
        <StatCard icon={Sparkles} label="Nouvelles offres" value={totals?.new ?? 0} hint={`sur ${days} jours`} loading={isLoading} delay={0.04} />
        <StatCard
          icon={Target}
          label="Fortement compatibles"
          value={totals?.high_match ?? 0}
          hint={`score ≥ ${data?.high_match_threshold ?? "—"}`}
          loading={isLoading}
          delay={0.08}
        />
        <StatCard icon={Star} label="Offres sauvegardées" value={totals?.favorites ?? 0} loading={isLoading} delay={0.12} />
        <StatCard
          icon={Send}
          label="Candidatures envoyées"
          value={totals?.applications_sent ?? 0}
          hint={`${totals?.applications ?? 0} dossier(s) au total`}
          loading={isLoading}
          delay={0.16}
        />
        <StatCard icon={CalendarCheck} label="Entretiens obtenus" value={totals?.interviews ?? 0} loading={isLoading} delay={0.2} />
        <StatCard
          icon={Reply}
          label="Taux de réponse"
          value={totals?.response_rate == null ? "—" : `${totals.response_rate} %`}
          hint={totals?.response_rate == null ? "Aucune candidature envoyée" : "réponses / envois"}
          loading={isLoading}
          delay={0.24}
        />
        <StatCard
          icon={Bot}
          label="Analysées par l'IA"
          value={totals?.ai_analyzed ?? 0}
          hint={me?.ai_configured ? me.ai_model : "IA non configurée"}
          loading={isLoading}
          delay={0.28}
        />
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-3">
        <ChartCard
          title="Offres collectées dans le temps"
          description={`Par jour de collecte, ${days} derniers jours`}
          empty={!data?.timeline.length}
          className="lg:col-span-2"
        >
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data?.timeline} margin={{ left: -16, right: 12, top: 8 }}>
              <defs>
                <linearGradient id="area" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0" stopColor="#8B5CF6" stopOpacity={0.5} />
                  <stop offset="1" stopColor="#8B5CF6" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="var(--line)" vertical={false} />
              <XAxis dataKey="date" {...axis} tickFormatter={(d: string) => new Date(d).toLocaleDateString("fr-FR", { day: "numeric", month: "short" })} />
              <YAxis {...axis} allowDecimals={false} />
              <ChartTooltip
                {...tooltipStyle}
                cursor={{ stroke: "var(--line-strong)" }}
                labelFormatter={(d) => new Date(String(d)).toLocaleDateString("fr-FR", { dateStyle: "long" })}
                formatter={(v) => [`${v} offre(s)`, ""]}
                separator=""
              />
              <Area type="monotone" dataKey="count" stroke="#8B5CF6" strokeWidth={2} fill="url(#area)" />
            </AreaChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Répartition par pays" description="Offres conformes à vos critères" empty={!data?.by_country.length}>
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={data?.by_country.map((d) => ({ ...d, name: countryLabel(d.label) }))}
                dataKey="count"
                nameKey="name"
                innerRadius="52%"
                outerRadius="80%"
                paddingAngle={3}
                stroke="none"
                label={({ name, value }) => `${name} · ${value}`}
                labelLine={false}
                fontSize={11}
              >
                {data?.by_country.map((_, i) => (
                  <Cell key={i} fill={PALETTE[i % PALETTE.length]} />
                ))}
              </Pie>
              <ChartTooltip {...tooltipStyle} />
            </PieChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard
          title="Répartition par métier visé"
          description="Intitulés rapprochés de vos métiers cibles"
          empty={!data?.by_role.length}
          className="lg:col-span-2"
        >
          <HorizontalBars data={data?.by_role ?? []} />
        </ChartCard>

        <ChartCard title="Distribution des scores" description="Offres conformes, par tranche" empty={!data?.score_distribution.some((b) => b.count)}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data?.score_distribution} margin={{ left: -20, right: 8, top: 16 }}>
              <CartesianGrid stroke="var(--line)" vertical={false} />
              <XAxis dataKey="label" {...axis} />
              <YAxis {...axis} allowDecimals={false} />
              <ChartTooltip {...tooltipStyle} formatter={(v) => [`${v} offre(s)`, ""]} separator="" />
              <Bar dataKey="count" radius={[6, 6, 0, 0]} label={{ position: "top", fill: "var(--fg)", fontSize: 11 }}>
                {["#F87171", "#FBBF24", "#A78BFA", "#8B5CF6", "#34D399"].map((color) => (
                  <Cell key={color} fill={color} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Sources" description="Toutes offres collectées" empty={!data?.by_source.length}>
          <HorizontalBars data={data?.by_source ?? []} format={sourceLabel} />
        </ChartCard>
        <ChartCard title="Contrats" description="Offres conformes" empty={!data?.by_contract.length}>
          <HorizontalBars data={data?.by_contract ?? []} format={(l) => CONTRACT_LABELS[l] ?? l} />
        </ChartCard>

        <Card>
          <CardHeader title="Salaires disponibles" description="Brut annuel publié dans les annonces" />
          <div className="px-5 pt-3 pb-5">
            {isLoading ? (
              <Skeleton className="h-32 w-full" />
            ) : !data?.salaries.length ? (
              <p className="py-10 text-center text-sm text-muted">Aucune offre collectée ne communique de salaire pour l'instant.</p>
            ) : (
              <ul className="space-y-3">
                {data.salaries.map((row) => (
                  <li key={row.country} className="rounded-xl border border-line bg-surface-2/50 p-3">
                    <div className="flex items-baseline justify-between">
                      <span className="text-sm font-semibold">{countryLabel(row.country)}</span>
                      <span className="text-xs text-muted">{row.count} offre(s)</span>
                    </div>
                    <p className="mt-1 font-display text-lg font-semibold">
                      {formatEuro(row.avg)} <span className="text-xs font-normal text-muted">en moyenne</span>
                    </p>
                    <p className="text-xs text-muted">
                      de {formatEuro(row.min)} à {formatEuro(row.max)}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Card>
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-[1.6fr_1fr]">
        <section aria-labelledby="top-matches">
          <div className="mb-3 flex items-center justify-between">
            <h2 id="top-matches" className="text-base font-semibold">
              Meilleures correspondances
            </h2>
            <Link to="/recommandations" className="text-sm font-medium text-primary-text hover:underline">
              Tout voir
            </Link>
          </div>
          {isLoading ? (
            <Skeleton className="h-64 w-full rounded-2xl" />
          ) : data?.top_matches.length ? (
            <div className="space-y-3">
              {data.top_matches.map((job, i) => (
                <JobCard key={job.id} job={job} index={i} />
              ))}
            </div>
          ) : (
            <Card>
              <EmptyState
                icon={Target}
                title="Aucune correspondance pour l'instant"
                description="Les offres les mieux notées apparaîtront ici après une collecte."
              />
            </Card>
          )}
        </section>

        <div className="space-y-5">
          <Card>
            <CardHeader
              title="Activité de l'agent"
              description={
                agent?.worker_alive ? `Collecte automatique toutes les ${agent.collect_interval_hours} h` : "Lancements manuels (worker planifié non détecté)"
              }
            />
            <div className="px-5 pt-3 pb-5">
              {!data?.agent_runs.length ? (
                <p className="py-6 text-center text-sm text-muted">Aucune exécution enregistrée.</p>
              ) : (
                <ol className="space-y-3">
                  {data.agent_runs.map((run) => (
                    <li key={run.id} className="flex items-start gap-3 text-sm">
                      <span className="mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-primary-soft text-primary-text">
                        <Bot className="h-3.5 w-3.5" aria-hidden />
                      </span>
                      <div className="min-w-0 flex-1">
                        <p className="flex flex-wrap items-center gap-2 font-medium">
                          {run.kind === "link_check" ? "Vérification des liens" : "Collecte et analyse"}
                          <Badge tone={RUN_TONES[run.status]}>{RUN_LABELS[run.status]}</Badge>
                        </p>
                        <p className="text-xs text-muted">
                          {formatRelative(run.started_at)} · {run.trigger === "scheduled" ? "planifiée" : "manuelle"}
                          {run.kind === "pipeline" && run.status !== "running" && ` · ${Number(run.stats.new_jobs ?? 0)} nouvelle(s) offre(s)`}
                        </p>
                      </div>
                    </li>
                  ))}
                </ol>
              )}
            </div>
          </Card>
          <Card>
            <CardHeader
              title="Candidatures"
              description="Répartition par statut"
              action={
                <Link to="/candidatures" aria-label="Voir les candidatures" className="text-primary-text">
                  <BriefcaseBusiness className="h-4 w-4" />
                </Link>
              }
            />
            <div className="px-5 pt-3 pb-5">
              {!data?.application_statuses.length ? (
                <p className="py-6 text-center text-sm text-muted">Aucune candidature en cours.</p>
              ) : (
                <ul className="space-y-2 text-sm">
                  {data.application_statuses.map((s) => (
                    <li key={s.label} className="flex items-center justify-between">
                      <span>{STATUS_LABELS[s.label] ?? s.label}</span>
                      <span className="font-semibold tabular-nums">{s.count}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}
