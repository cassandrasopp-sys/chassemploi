import { useQuery } from "@tanstack/react-query";
import { ArrowRight, RotateCcw } from "lucide-react";
import type { ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ChartFrame, Columns, Definition, Donut, HorizontalBars, type BarDatum, type ChartState, type DonutSlice } from "@/components/ui/charts";
import { ErrorState, PageHeader } from "@/components/ui/feedback";
import { Button, Select, Skeleton } from "@/components/ui/primitives";
import { SectionHeading } from "@/components/ui/visuals";
import { api } from "@/lib/api";
import { DESTINATION_PHOTOS } from "@/lib/images";
import type { KpiDefinition, ProgressData, Rate } from "@/lib/types-kpi";
import { countryLabel, formatDate, formatEuro, formatRelative, STATUS_LABELS } from "@/lib/utils";

const PERIODS = [
  { days: 30, label: "30 derniers jours" },
  { days: 90, label: "90 derniers jours" },
  { days: 180, label: "6 derniers mois" },
  { days: 365, label: "12 derniers mois" },
];
const DEFAULT_DAYS = 90;

/**
 * Regroupement des dix statuts en cinq étapes lisibles sur l'anneau. Chaque étape garde la
 * liste de ses statuts : la légende mène à la liste des candidatures correspondantes.
 */
const STAGES: { key: string; label: string; statuses: string[] }[] = [
  { key: "preparation", label: "En préparation", statuses: ["to_review", "favorite", "preparing", "ready"] },
  { key: "sent", label: "Envoyées, en attente", statuses: ["sent"] },
  { key: "exchange", label: "Entretien ou test", statuses: ["interview", "technical_test"] },
  { key: "offer", label: "Proposition ou acceptée", statuses: ["offer", "accepted"] },
  { key: "rejected", label: "Refusées", statuses: ["rejected"] },
];

const SALARY_STATUS: { key: "met" | "to_verify" | "below" | "unknown"; label: string; color: string }[] = [
  { key: "met", label: "Seuil respecté (minimum publié ≥ seuil)", color: "var(--success)" },
  { key: "to_verify", label: "À vérifier (la fourchette chevauche le seuil)", color: "var(--warning)" },
  { key: "below", label: "Hors critère (plafond publié sous le seuil)", color: "var(--danger)" },
  { key: "unknown", label: "Salaire non communiqué", color: "var(--chart-7)" },
];

/** « 3 sur 12 (25 %) » — un taux n'est jamais affiché sans ses effectifs. */
function rateText(rate: Rate, noun: string): string {
  if (rate.denominator === 0) return "Non calculé : aucune candidature envoyée sur la période.";
  return `${rate.numerator} ${noun} sur ${rate.denominator} candidature${rate.denominator > 1 ? "s" : ""} envoyée${rate.denominator > 1 ? "s" : ""} (${rate.percent} %)`;
}

function Figure({ label, value, detail, definition }: { label: string; value: ReactNode; detail: ReactNode; definition?: KpiDefinition }) {
  return (
    <div className="rounded-2xl border border-line bg-surface p-5 shadow-soft">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 font-display text-3xl font-semibold tabular-nums">{value}</p>
      <p className="mt-1 text-sm text-muted">{detail}</p>
      {definition && <Definition definition={definition} />}
    </div>
  );
}

/**
 * « Ma progression » : indicateurs de résultat et qualité des opportunités.
 *
 * Deux paramètres d'URL pilotent les données, et rien d'autre : `periode` (jours, définit la
 * cohorte des candidatures envoyées) et `pays` (distribution des salaires). Ils sont transmis
 * au serveur, donc tout filtre visible modifie réellement les chiffres. Les blocs qui ne
 * dépendent pas de la période (étapes, qualité des offres) l'indiquent dans leur ligne « meta ».
 */
export default function ProgressPage() {
  const [params, setParams] = useSearchParams();
  const days = Number(params.get("periode")) || DEFAULT_DAYS;
  const country = params.get("pays") ?? "";
  const update = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };
  const { data, isLoading, error, refetch, isFetching } = useQuery({
    queryKey: ["progress", days, country],
    queryFn: () => api.get<ProgressData>("/progress", { days, country: country || undefined }),
    placeholderData: (previous) => previous,
  });

  if (error && !data) return <ErrorState error={error} onRetry={() => refetch()} />;

  const results = data?.results;
  const quality = data?.quality;
  const defs = data?.definitions ?? {};
  const periodLabel = PERIODS.find((p) => p.days === days)?.label.toLowerCase() ?? `${days} derniers jours`;
  const filtersActive = days !== DEFAULT_DAYS || !!country;

  /* --- Candidatures par étape (toutes candidatures, état actuel) --- */
  const stageCounts = new Map(results?.by_stage.items.map((item) => [item.status, item.count]));
  const slices: DonutSlice[] = STAGES.map((stage) => ({
    key: stage.key,
    label: stage.label,
    value: stage.statuses.reduce((sum, status) => sum + (stageCounts.get(status) ?? 0), 0),
    href: `/candidatures?statut=${stage.statuses.join(",")}`,
  }));
  const totalApplications = results?.by_stage.total ?? 0;

  /* --- Résultats de la cohorte --- */
  const sent = results?.sent.value ?? 0;
  const cohortRows = results
    ? [
        {
          key: "sent",
          label: "Candidatures envoyées",
          value: sent,
          note: `${results.sent.declared} envoi(s) déclaré(s) par vous · ${results.sent.confirmed} confirmé(s) techniquement`,
        },
        {
          key: "responses",
          label: "Ayant reçu une réponse",
          value: results.responses.numerator,
          note: `${results.responses.percent ?? 0} % · ${results.responses.acknowledgements} accusé(s) automatique(s) comptés à part`,
        },
        {
          key: "interviews",
          label: "Ayant conduit à un entretien",
          value: results.interviews.numerator,
          note: `${results.interviews.percent ?? 0} % des candidatures envoyées`,
        },
      ]
    : [];

  /* --- Activité hebdomadaire --- */
  const activity: BarDatum[] = (results?.activity ?? []).map((week) => ({
    label: new Date(`${week.week_start}T12:00:00`).toLocaleDateString("fr-FR", { day: "numeric", month: "short" }),
    value: week.count,
    partial: week.partial,
  }));

  /* --- Salaires --- */
  const distribution = quality?.salary_distribution;
  const bins: BarDatum[] = (distribution?.bins ?? []).map((bin) => ({
    label: `${bin.from / 1000}–${bin.to / 1000} k€`,
    value: bin.count,
    color: distribution?.threshold && bin.from < distribution.threshold ? "var(--chart-muted)" : "var(--chart-1)",
  }));
  const thresholdIndex = distribution?.threshold ? (distribution.bins ?? []).findIndex((bin) => bin.from >= (distribution.threshold ?? 0)) : -1;
  const salaryState: ChartState = isLoading
    ? "loading"
    : !distribution || distribution.sample === 0
      ? "empty"
      : distribution.sample < distribution.minimum_sample
        ? "insufficient"
        : "ready";

  /* --- Destinations --- */
  const destinations = data?.destinations.destinations ?? [];
  const destinationTotal = destinations.reduce((sum, d) => sum + d.offers, 0);

  return (
    <>
      <PageHeader
        title="Ma progression"
        description="Où en est votre recherche, et que valent les offres collectées. Tous les chiffres viennent de votre compte ; chaque bloc précise sa période et sa méthode."
        actions={
          <>
            <label className="sr-only" htmlFor="periode">
              Période
            </label>
            <Select
              id="periode"
              className="w-auto"
              value={days}
              onChange={(e) => update("periode", Number(e.target.value) === DEFAULT_DAYS ? "" : e.target.value)}
            >
              {PERIODS.map((period) => (
                <option key={period.days} value={period.days}>
                  {period.label}
                </option>
              ))}
            </Select>
            {filtersActive && (
              <Button variant="ghost" onClick={() => setParams({}, { replace: true })}>
                <RotateCcw className="h-4 w-4" aria-hidden /> Réinitialiser
              </Button>
            )}
          </>
        }
      />
      <p className="-mt-3 mb-6 text-xs text-muted" aria-live="polite">
        Période active : {periodLabel}
        {country && ` · salaires : ${countryLabel(country)}`}
        {results && ` · calculé ${formatRelative(results.computed_at)}`}
        {isFetching && !isLoading && " · mise à jour…"}
      </p>

      {/* ---------------------------------------------------------------- Résultats */}
      <section aria-labelledby="resultats">
        <SectionHeading
          id="resultats"
          title="Mes candidatures"
          description={`Cohorte : les candidatures envoyées sur les ${periodLabel}. Les candidatures récentes peuvent encore recevoir une réponse.`}
        />

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <ChartFrame
            className="lg:col-span-2"
            title="Où en sont mes candidatures ?"
            description="Répartition de toutes vos candidatures selon leur étape actuelle."
            meta={`Toutes les candidatures du compte, état actuel — indépendant de la période sélectionnée.`}
            state={isLoading ? "loading" : totalApplications === 0 ? "empty" : "ready"}
            message={
              <>
                Aucune candidature enregistrée. Depuis une offre, choisissez « Préparer ma candidature ».{" "}
                <Link to="/recommandations" className="font-medium text-primary-text underline">
                  Voir mes recommandations
                </Link>
              </>
            }
            summary={`${totalApplications} candidatures : ${slices.map((s) => `${s.label} ${s.value}`).join(", ")}.`}
            table={{
              caption: "Candidatures par étape",
              columns: ["Étape", "Candidatures", "Part"],
              rows: slices.map((s) => [s.label, s.value, `${totalApplications ? Math.round((s.value / totalApplications) * 100) : 0} %`]),
            }}
            definition={defs.by_stage}
            height={270}
          >
            <Donut
              slices={slices}
              centerLabel={`candidature${totalApplications > 1 ? "s" : ""}`}
              renderLink={(slice, children) => (
                <Link
                  to={slice.href ?? "/candidatures"}
                  className="block rounded-lg transition-colors hover:bg-surface-2"
                  aria-label={`${slice.label} : ${slice.value} candidatures, voir la liste`}
                >
                  {children}
                </Link>
              )}
            />
          </ChartFrame>

          <ChartFrame
            title="Que deviennent mes candidatures envoyées ?"
            description="Sur une même cohorte, chaque candidature comptée une fois."
            meta={`Envoyées sur les ${periodLabel} · réponses lues dans l'historique des statuts.`}
            state={isLoading ? "loading" : sent === 0 ? "empty" : "ready"}
            message="Aucune candidature envoyée sur cette période : les taux ne sont pas calculés."
            summary={results ? `${rateText(results.responses, "réponse(s)")}. ${rateText(results.interviews, "entretien(s)")}.` : undefined}
            table={{
              caption: "Résultats de la cohorte",
              columns: ["Indicateur", "Candidatures", "Part des envois"],
              rows: cohortRows.map((r) => [r.label, r.value, sent ? `${Math.round((r.value / sent) * 100)} %` : "—"]),
            }}
            definition={defs.response_rate}
            footer={
              results && results.responses.recent_waiting > 0
                ? `${results.responses.recent_waiting} candidature(s) de moins de 14 jours sont encore sans réponse : ces taux peuvent monter.`
                : undefined
            }
            height={230}
          >
            <HorizontalBars rows={cohortRows} max={sent} />
          </ChartFrame>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-3">
          {isLoading || !results ? (
            Array.from({ length: 3 }, (_, i) => <Skeleton key={i} className="h-32 rounded-2xl" />)
          ) : (
            <>
              <Figure
                label="Taux de réponse"
                value={results.responses.percent == null ? "—" : `${results.responses.percent} %`}
                detail={rateText(results.responses, "réponse(s)")}
                definition={defs.response_rate}
              />
              <Figure
                label="Délai médian avant première réponse"
                value={results.median_response_delay_days.value == null ? "—" : `${results.median_response_delay_days.value} j`}
                detail={
                  results.median_response_delay_days.sample === 0
                    ? "Non calculé : aucune réponse enregistrée sur la période."
                    : `Sur ${results.median_response_delay_days.sample} réponse(s)${results.median_response_delay_days.sample < 5 ? " — petit échantillon, à lire avec prudence" : ""}.`
                }
                definition={defs.median_response_delay}
              />
              <Figure
                label="Propositions reçues"
                value={results.offers.value}
                detail="Candidatures de la cohorte passées par « Proposition reçue ». Le montant des propositions n'est pas enregistré."
                definition={defs.offers_received}
              />
            </>
          )}
        </div>

        <ChartFrame
          className="mt-4"
          title="À quel rythme est-ce que je candidate ?"
          description="Nombre de candidatures envoyées chaque semaine (du lundi au dimanche, heure de Paris)."
          meta={
            <>
              {periodLabel.charAt(0).toUpperCase() + periodLabel.slice(1)} · {sent} envoi(s)
              {results?.sent.previous_period != null && ` · période précédente : ${results.sent.previous_period} envoi(s)`} · la semaine en cours, incomplète,
              est hachurée.
            </>
          }
          state={isLoading ? "loading" : sent === 0 ? "empty" : "ready"}
          message="Aucune candidature envoyée sur cette période."
          summary={`${sent} candidatures envoyées sur ${activity.length} semaines.`}
          table={{
            caption: "Candidatures envoyées par semaine",
            columns: ["Semaine du", "Candidatures"],
            rows: activity.map((w) => [w.partial ? `${w.label} (en cours)` : w.label, w.value]),
          }}
          definition={defs.activity}
          height={260}
        >
          <Columns data={activity} unit="candidature(s)" />
        </ChartFrame>
      </section>

      {/* ---------------------------------------------------------------- Opportunités */}
      <section aria-labelledby="opportunites" className="mt-10">
        <SectionHeading
          id="opportunites"
          title="Mes opportunités"
          description="Qualité des offres actives conformes à vos critères impératifs. État actuel, indépendant de la période."
          action={
            <Link to="/offres" className="inline-flex items-center gap-1 text-sm font-medium text-primary-text hover:underline">
              Voir les offres <ArrowRight className="h-4 w-4" aria-hidden />
            </Link>
          }
        />
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <ChartFrame
            title="Mes offres respectent-elles mon seuil salarial ?"
            description="Classement des offres selon le salaire publié, comparé au seuil souhaité de leur pays."
            meta={
              quality
                ? `${quality.total} offre(s) conforme(s) · ${quality.with_salary} avec salaire communiqué · dernière collecte ${formatRelative(quality.last_collected)}.`
                : undefined
            }
            state={isLoading ? "loading" : !quality || quality.total === 0 ? "empty" : "ready"}
            message="Aucune offre collectée. Lancez une collecte depuis l'accueil."
            summary={quality ? SALARY_STATUS.map((s) => `${s.label} : ${quality.salary_status[s.key]}`).join(". ") : undefined}
            table={
              quality
                ? {
                    caption: "Offres par situation salariale",
                    columns: ["Situation", "Offres"],
                    rows: [
                      ...SALARY_STATUS.map((s) => [s.label, quality.salary_status[s.key]] as (string | number)[]),
                      ["Pays sans seuil défini", quality.salary_status.no_threshold],
                    ],
                  }
                : undefined
            }
            definition={defs.salary_threshold}
            footer={
              quality && (
                <>
                  {quality.to_verify_information} offre(s) ont une information à vérifier (contrat non précisé ou déduit du texte, annonce sans description).
                  {quality.salary_status.no_threshold > 0 &&
                    ` ${quality.salary_status.no_threshold} offre(s) avec salaire sont dans un pays sans seuil défini.`}
                </>
              )
            }
            height={250}
          >
            <HorizontalBars
              rows={SALARY_STATUS.map((s) => ({ key: s.key, label: s.label, value: quality?.salary_status[s.key] ?? 0, color: s.color }))}
              unit="offre(s)"
            />
          </ChartFrame>

          <ChartFrame
            title="Combien les annonces proposent-elles ?"
            description="Distribution du salaire minimum publié, brut annuel en euros."
            meta={
              distribution
                ? `${countryLabel(distribution.country)} · ${distribution.sample} annonce(s) avec salaire · ${distribution.annualized_estimates} annualisée(s) par convention · ${distribution.converted} convertie(s) depuis une autre devise.`
                : undefined
            }
            controls={
              <>
                <label className="sr-only" htmlFor="pays-salaires">
                  Pays de la distribution
                </label>
                <Select id="pays-salaires" className="h-9 w-auto text-xs" value={distribution?.country ?? ""} onChange={(e) => update("pays", e.target.value)}>
                  {data?.countries.map((c) => (
                    <option key={c.code} value={c.code}>
                      {c.label}
                    </option>
                  ))}
                </Select>
              </>
            }
            state={salaryState}
            message={
              salaryState === "empty"
                ? `Aucune offre conforme en ${countryLabel(distribution?.country ?? null)} ne communique de salaire. Les sources France Travail et Adzuna en publient davantage.`
                : `${distribution?.sample} annonce(s) seulement publient un salaire ; il en faut au moins ${distribution?.minimum_sample} pour tracer une distribution sans surinterpréter.`
            }
            summary={`Distribution sur ${distribution?.sample} annonces : ${bins.map((b) => `${b.label} ${b.value}`).join(", ")}.`}
            table={{
              caption: "Annonces par tranche de salaire minimum publié",
              columns: ["Tranche (brut annuel)", "Annonces"],
              rows: bins.map((b) => [b.label, b.value]),
            }}
            definition={defs.salary_distribution}
            footer={
              distribution?.threshold
                ? `Seuil souhaité : ${formatEuro(distribution.threshold)}. Les tranches sous le seuil sont atténuées.`
                : "Aucun seuil défini pour ce pays."
            }
            height={250}
          >
            <Columns
              data={bins}
              unit="annonce(s)"
              threshold={
                thresholdIndex >= 0 && distribution?.threshold ? { index: thresholdIndex, label: `Seuil ${distribution.threshold / 1000} k€` } : undefined
              }
            />
          </ChartFrame>

          <ChartFrame
            className="lg:col-span-2"
            title="Où se trouvent mes offres ?"
            description="Offres conformes par pays de votre recherche, avec les villes les plus représentées."
            meta={`${destinationTotal} offre(s) conforme(s) · état actuel.`}
            state={isLoading ? "loading" : destinationTotal === 0 ? "empty" : "ready"}
            message="Aucune offre collectée pour l'instant."
            summary={destinations.map((d) => `${d.label} : ${d.offers}`).join(", ")}
            table={{
              caption: "Offres conformes par pays",
              columns: ["Pays", "Offres", "Villes principales"],
              rows: destinations.map((d) => [d.label, d.offers, d.top_cities.map((c) => `${c.city} (${c.offers})`).join(", ") || "—"]),
            }}
            footer={
              quality && (
                <>
                  Fraîcheur : {quality.freshness.last_7_days} publiée(s) depuis moins de 7 jours, {quality.freshness.last_30_days} entre 7 et 30 jours,{" "}
                  {quality.freshness.older} plus anciennes, {quality.freshness.undated} sans date. Dernière vérification des liens :{" "}
                  {quality.last_link_check ? formatDate(quality.last_link_check) : "jamais effectuée"}.
                </>
              )
            }
            height={Math.max(180, destinations.length * 62)}
          >
            <HorizontalBars
              unit="offre(s)"
              rows={destinations.map((d) => ({
                key: d.code,
                label: (
                  <Link to={`/offres?country=${d.code}`} className="hover:text-primary-text hover:underline">
                    {d.label}
                  </Link>
                ),
                value: d.offers,
                note: d.top_cities.map((c) => `${c.city} (${c.offers})`).join(" · ") || undefined,
                color: "var(--chart-2)",
                thumb: DESTINATION_PHOTOS[d.code] ? (
                  <img
                    src={DESTINATION_PHOTOS[d.code].thumb}
                    alt=""
                    width={48}
                    height={48}
                    loading="lazy"
                    decoding="async"
                    className="h-12 w-12 shrink-0 rounded-xl object-cover"
                  />
                ) : (
                  <span aria-hidden className="grid h-12 w-12 shrink-0 place-items-center rounded-xl bg-surface-3 text-xs font-semibold text-muted">
                    {d.code}
                  </span>
                ),
              }))}
            />
          </ChartFrame>
        </div>
      </section>

      <p className="mt-8 text-xs text-muted">
        Statuts regroupés sur l'anneau : {STAGES.map((stage) => `${stage.label} = ${stage.statuses.map((s) => STATUS_LABELS[s]).join(", ")}`).join(" ; ")}. Les
        statistiques techniques de collecte (sources, exécutions) sont dans{" "}
        <Link to="/parametres?onglet=agent" className="underline hover:text-fg">
          Paramètres › Agent
        </Link>
        .
      </p>
    </>
  );
}
