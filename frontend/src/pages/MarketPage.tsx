/**
 * Destinations et marché : comparaison des pays de la recherche.
 *
 * Données réelles uniquement : salaires publiés dans les offres du compte, indices de niveau
 * des prix Eurostat, taux de change BCE. Le « pouvoir d'achat estimé » est étiqueté comme
 * estimation ; aucune fiscalité n'est calculée (liens vers les simulateurs officiels). La
 * réputation d'un employeur vient d'une recherche web par l'IA, chaque affirmation étant
 * classée fait vérifié, opinion ou estimation, avec sa source.
 */
import { useMutation, useQuery } from "@tanstack/react-query";
import { BadgeCheck, Building2, ExternalLink, Info, LineChart, MessageCircle, Scale, Sparkles } from "lucide-react";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip as ChartTooltip, XAxis, YAxis } from "recharts";
import { AiNotice, EmptyState, ErrorState, PageHeader } from "@/components/ui/feedback";
import { Drawer } from "@/components/ui/overlays";
import { Badge, Button, Card, CardHeader, Skeleton } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import { useMe } from "@/lib/hooks";
import type { MarketOverview, Reputation } from "@/lib/types";
import { countryLabel, formatDate, formatEuro } from "@/lib/utils";

interface Company {
  company: string;
  offers: number;
  best_score: number;
  country: string | null;
  has_insight: boolean;
}
const NATURE = {
  fait_verifie: { label: "Fait vérifié", tone: "success", icon: BadgeCheck },
  opinion: { label: "Opinion", tone: "info", icon: MessageCircle },
  estimation: { label: "Estimation", tone: "warning", icon: Scale },
} as const;
const SERIES = [
  { key: "A01", color: "#8B5CF6" },
  { key: "A0104", color: "#6366F1" },
  { key: "A0107", color: "#38BDF8" },
  { key: "A0101", color: "#34D399" },
];

function Statements({ title, items }: { title: string; items?: Reputation["statements"] }) {
  if (!items?.length) return null;
  return (
    <section>
      <h3 className="mb-2 text-sm font-semibold">{title}</h3>
      <ul className="space-y-2">
        {items.map((s, i) => {
          const nature = NATURE[s.nature];
          return (
            <li key={i} className="rounded-xl border border-line bg-surface-2/50 p-3 text-sm">
              <Badge tone={nature.tone}>
                <nature.icon className="h-3 w-3" aria-hidden />
                {nature.label}
              </Badge>
              <p className="mt-1.5">{s.statement}</p>
              <a
                href={s.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-1 inline-flex items-center gap-1 text-xs text-primary-text hover:underline"
              >
                <ExternalLink className="h-3 w-3" aria-hidden />
                {new URL(s.source_url).hostname}
              </a>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

export default function MarketPage() {
  const { data: me } = useMe();
  const [company, setCompany] = useState<Company | null>(null);
  const overview = useQuery({ queryKey: ["market", "overview"], queryFn: () => api.get<MarketOverview>("/market/overview") });
  const companies = useQuery({ queryKey: ["market", "companies"], queryFn: () => api.get<Company[]>("/market/companies") });
  const reputation = useMutation({
    mutationFn: (c: Company) => api.post<Reputation>("/market/company-reputation", { company: c.company, country: c.country }),
  });

  if (overview.error) return <ErrorState error={overview.error} onRetry={() => overview.refetch()} />;
  const data = overview.data;
  const categories = data?.price_data?.categories ?? {};
  const priceRows = (data?.countries ?? []).filter((c) => c.price_levels).map((c) => ({ name: c.label, ...c.price_levels }));
  const openCompany = (c: Company) => {
    setCompany(c);
    reputation.reset();
    if (c.has_insight) reputation.mutate(c);
  };

  return (
    <>
      <PageHeader
        title="Analyse du marché"
        description="Comparez les pays à partir de données réelles : salaires publiés dans vos offres, niveaux de prix Eurostat, taux de change BCE. Les estimations sont étiquetées comme telles."
      />

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {overview.isLoading
          ? Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-56 rounded-2xl" />)
          : data?.countries.map((c) => (
              <Card key={c.code} interactive className="p-5">
                <div className="flex items-center justify-between">
                  <h2 className="text-lg font-semibold">{c.label}</h2>
                  <Badge tone="primary">
                    {c.offers} offre{c.offers > 1 ? "s" : ""}
                  </Badge>
                </div>
                {c.salary ? (
                  <>
                    <p className="mt-3 font-display text-2xl font-semibold">{formatEuro(c.salary.median)}</p>
                    <p className="text-xs text-muted">
                      salaire médian publié · {c.offers_with_salary} offre(s) · de {formatEuro(c.salary.min)} à {formatEuro(c.salary.max)}
                    </p>
                  </>
                ) : (
                  <p className="mt-3 text-sm text-muted">Aucune offre collectée ne publie de salaire pour ce pays.</p>
                )}
                <dl className="mt-4 space-y-1.5 text-sm">
                  <div className="flex justify-between gap-2">
                    <dt className="text-muted">Seuil souhaité</dt>
                    <dd className="font-medium">{c.min_salary_eur ? formatEuro(c.min_salary_eur) : "Non défini"}</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-muted">Niveau des prix (UE = 100)</dt>
                    <dd className="font-medium tabular-nums">{c.price_levels?.A01 ?? "—"}</dd>
                  </div>
                  <div className="flex justify-between gap-2">
                    <dt className="text-muted">Logement (UE = 100)</dt>
                    <dd className="font-medium tabular-nums">{c.price_levels?.A0104 ?? "—"}</dd>
                  </div>
                  {c.purchasing_power_estimate != null && c.code !== data.reference_country && (
                    <div className="flex justify-between gap-2">
                      <dt className="text-muted">
                        Équivalent {countryLabel(data.reference_country)}{" "}
                        <Badge tone="warning" className="ml-1">
                          Estimation
                        </Badge>
                      </dt>
                      <dd className="font-medium">{formatEuro(c.purchasing_power_estimate)}</dd>
                    </div>
                  )}
                </dl>
              </Card>
            ))}
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-[1.5fr_1fr]">
        <Card>
          <CardHeader
            title="Coût de la vie comparé"
            description={data?.price_data ? `Indices de niveau des prix Eurostat, ${data.price_data.year} — UE27 = 100` : "Indices de niveau des prix Eurostat"}
            action={
              data?.price_data && (
                <a
                  href={data.price_data.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-xs text-primary-text hover:underline"
                >
                  <ExternalLink className="h-3 w-3" aria-hidden />
                  Source
                </a>
              )
            }
          />
          <div className="h-72 px-3 pt-3 pb-4">
            {overview.isLoading ? (
              <Skeleton className="h-full w-full" />
            ) : !priceRows.length ? (
              <div className="grid h-full place-items-center px-6 text-center text-sm text-muted">
                Données Eurostat momentanément indisponibles. Aucune valeur de substitution n'est affichée.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={priceRows} margin={{ left: -12, right: 8, top: 8 }}>
                  <CartesianGrid stroke="var(--line)" vertical={false} />
                  <XAxis dataKey="name" stroke="var(--muted)" fontSize={12} tickLine={false} axisLine={false} />
                  <YAxis stroke="var(--muted)" fontSize={11} tickLine={false} axisLine={false} />
                  <ChartTooltip
                    contentStyle={{ background: "var(--surface)", border: "1px solid var(--line-strong)", borderRadius: 12, fontSize: 12 }}
                    itemStyle={{ color: "var(--fg)" }}
                    labelStyle={{ color: "var(--muted)" }}
                    cursor={{ fill: "var(--primary-soft)" }}
                  />
                  <Legend wrapperStyle={{ fontSize: 11, color: "var(--muted)" }} />
                  {SERIES.filter((s) => categories[s.key]).map((s) => (
                    <Bar key={s.key} dataKey={s.key} name={categories[s.key]} fill={s.color} radius={[4, 4, 0, 0]} />
                  ))}
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </Card>

        <div className="space-y-5">
          <Card className="p-5">
            <h2 className="flex items-center gap-2 text-base font-semibold">
              <Info className="h-4 w-4 text-primary-text" aria-hidden /> Méthode et limites
            </h2>
            <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-muted">
              {data?.notes.map((n) => (
                <li key={n}>{n}</li>
              ))}
            </ul>
            {data?.fx && (
              <p className="mt-3 text-xs text-muted">
                Taux BCE du {formatDate(data.fx.date)} : 1 € = {data.fx.rates.CHF} CHF.
              </p>
            )}
          </Card>
          <Card className="p-5">
            <h2 className="text-base font-semibold">Fiscalité et démarches : sources officielles</h2>
            <ul className="mt-2 space-y-2 text-sm">
              {data?.official_resources.map((r) => (
                <li key={r.url}>
                  <a href={r.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-start gap-2 text-primary-text hover:underline">
                    <ExternalLink className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
                    <span>
                      <span className="text-muted">{r.country} ·</span> {r.label}
                    </span>
                  </a>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>

      <Card className="mt-5">
        <CardHeader title="Entreprises qui recrutent" description="D'après vos offres conformes. Ouvrez une fiche pour une synthèse de réputation sourcée." />
        <div className="px-5 pt-3 pb-5">
          {companies.isLoading ? (
            <Skeleton className="h-40 w-full" />
          ) : !companies.data?.length ? (
            <EmptyState
              icon={LineChart}
              title="Aucune entreprise pour l'instant"
              description="Les employeurs apparaîtront ici après une collecte d'offres."
              className="py-8"
            />
          ) : (
            <ul className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
              {companies.data.map((c) => (
                <li key={c.company}>
                  <button
                    onClick={() => openCompany(c)}
                    className="flex w-full items-center gap-3 rounded-xl border border-line bg-surface-2/40 p-3 text-left transition-colors hover:border-line-strong"
                  >
                    <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-primary-soft text-primary-text">
                      <Building2 className="h-4 w-4" aria-hidden />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-medium">{c.company}</span>
                      <span className="block text-xs text-muted">
                        {c.offers} offre(s) · meilleur score {c.best_score} %
                      </span>
                    </span>
                    {c.has_insight && <Badge tone="info">Fiche</Badge>}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </Card>

      <Drawer
        open={!!company}
        onOpenChange={(o) => !o && setCompany(null)}
        title={company?.company ?? ""}
        description="Réputation de l'employeur — recherche web sourcée"
      >
        {company && (
          <div className="space-y-5">
            {reputation.isPending ? (
              <div className="space-y-3" role="status">
                <p className="flex items-center gap-2 text-sm text-primary-text">
                  <Sparkles className="h-4 w-4 animate-pulse" aria-hidden /> Recherche et vérification des sources en cours…
                </p>
                <Skeleton className="h-24 w-full" />
                <Skeleton className="h-24 w-full" />
              </div>
            ) : reputation.data ? (
              <>
                <p className="text-sm leading-relaxed">{reputation.data.overview}</p>
                <Statements title="Informations" items={reputation.data.statements} />
                <Statements title="Conditions de travail" items={reputation.data.working_conditions} />
                {!!reputation.data.caveats?.length && (
                  <div className="rounded-xl border border-warning/30 bg-warning/8 p-3 text-sm">
                    <p className="font-medium">Limites de l'analyse</p>
                    <ul className="mt-1 list-disc pl-5 text-muted">
                      {reputation.data.caveats.map((c) => (
                        <li key={c}>{c}</li>
                      ))}
                    </ul>
                  </div>
                )}
                <p className="text-xs text-muted">
                  Générée le {formatDate(reputation.data.created_at)}
                  {reputation.data.model ? ` par ${reputation.data.model}` : ""} · {reputation.data.sources.length} source(s). Seules les affirmations
                  rattachées à une source consultée sont conservées.
                </p>
              </>
            ) : (
              <>
                <p className="text-sm text-muted">
                  Claude recherche des informations publiques (activité, actualité, avis de salariés) et classe chaque élément : fait vérifié, opinion ou
                  estimation, avec lien vers la source.
                </p>
                {reputation.isError ? <AiNotice error={reputation.error} /> : !me?.ai_configured && <AiNotice />}
                <Button disabled={!me?.ai_configured} onClick={() => reputation.mutate(company)}>
                  <Sparkles className="h-4 w-4" aria-hidden /> Lancer la recherche
                </Button>
              </>
            )}
          </div>
        )}
      </Drawer>
    </>
  );
}
