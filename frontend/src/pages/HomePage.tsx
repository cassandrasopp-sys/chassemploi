import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  BriefcaseBusiness,
  CalendarClock,
  Check,
  FileText,
  Info,
  Mail,
  MapPin,
  MessagesSquare,
  Play,
  Search,
  Send,
  Sparkles,
  type LucideIcon,
} from "lucide-react";
import { motion } from "motion/react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { OfferCard } from "@/components/jobs/OfferCard";
import { ErrorState } from "@/components/ui/feedback";
import { Button, Card, Input, Skeleton } from "@/components/ui/primitives";
import { CompanyLogo, DestinationCard, PathIllustration, PhotoCreditLine, SectionHeading } from "@/components/ui/visuals";
import { api } from "@/lib/api";
import { useAgentStatus, useRunAgent } from "@/lib/hooks";
import { ALL_CREDITS, HERO_PHOTO } from "@/lib/images";
import type { ActionCounters, HomeData, KpiDefinition, NextStep } from "@/lib/types-kpi";
import { cn, countryLabel, formatDateTime } from "@/lib/utils";

/* ------------------------------------------------------------------ A. Entrée et recherche */

/**
 * Bandeau d'accueil : titre personnalisé et recherche à gauche, photo à droite (dessous sur
 * mobile). La photo est la seule image chargée sans `loading="lazy"` : elle est visible dès
 * l'arrivée et préchargée dans index.html. La recherche ne propose que deux champs ; les
 * critères avancés restent sur la page Offres.
 */
function Hero({ firstName }: { firstName: string }) {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [place, setPlace] = useState("");
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const params = new URLSearchParams();
    if (query.trim()) params.set("q", query.trim());
    if (place.trim()) params.set("lieu", place.trim());
    navigate(`/offres${params.size ? `?${params}` : ""}`);
  };
  return (
    <section
      aria-labelledby="accueil-titre"
      className="grid grid-cols-1 overflow-hidden rounded-3xl border border-line bg-surface shadow-card lg:grid-cols-[1.15fr_1fr]"
    >
      <div className="flex min-w-0 flex-col justify-center p-5 sm:p-10">
        <p className="text-sm font-medium text-primary-text">Votre espace ChassEmploi</p>
        <h1 id="accueil-titre" className="mt-2 text-3xl leading-tight font-semibold sm:text-[2.6rem]">
          {firstName ? `${firstName}, trouvons` : "Trouvons"} votre <span className="text-brand">prochain poste.</span>
        </h1>
        <p className="mt-3 max-w-md text-muted">Cherchez parmi vos offres collectées, ou laissez-vous guider par votre prochaine étape, juste en dessous.</p>
        <form role="search" aria-label="Rechercher des offres" onSubmit={submit} className="mt-7 grid gap-2 sm:grid-cols-2 2xl:grid-cols-[1.3fr_1fr_auto]">
          <label className="relative block">
            <span className="sr-only">Métier ou mots-clés</span>
            <Search className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-muted" aria-hidden />
            <Input className="h-12 pl-10" placeholder="Métier, mots-clés" value={query} onChange={(e) => setQuery(e.target.value)} />
          </label>
          <label className="relative block">
            <span className="sr-only">Ville ou pays</span>
            <MapPin className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-muted" aria-hidden />
            <Input className="h-12 pl-10" placeholder="Ville ou pays" value={place} onChange={(e) => setPlace(e.target.value)} />
          </label>
          <Button type="submit" size="lg" className="sm:col-span-2 2xl:col-span-1">
            Trouver mes offres
          </Button>
        </form>
        <Link to="/offres" className="mt-3 inline-flex w-fit items-center gap-1 text-sm text-muted hover:text-fg">
          Recherche avancée <ArrowRight className="h-3.5 w-3.5" aria-hidden />
        </Link>
      </div>
      <figure className="relative w-full max-lg:order-first max-lg:aspect-[16/9] lg:min-h-[23rem]">
        <picture>
          <source media="(min-width: 640px)" srcSet={HERO_PHOTO.desktop} type="image/webp" />
          <img
            src={HERO_PHOTO.mobile}
            alt={HERO_PHOTO.alt}
            width={768}
            height={512}
            fetchPriority="high"
            decoding="async"
            className="absolute inset-0 h-full w-full object-cover"
          />
        </picture>
        <figcaption className="absolute right-2 bottom-2 rounded-md bg-black/55 px-1.5 py-0.5">
          <PhotoCreditLine credit={HERO_PHOTO} className="text-white/90" />
        </figcaption>
      </figure>
    </section>
  );
}

/* ------------------------------------------------------------------ B. Compteurs d'action */

interface CounterSpec {
  key: keyof ActionCounters;
  icon: LucideIcon;
  to: string;
  /** Précision de période ou de périmètre affichée sous le libellé. */
  hint: (counters: ActionCounters) => string;
}

const COUNTERS: CounterSpec[] = [
  { key: "new_offers", icon: Sparkles, to: "/offres?nouvelles=1", hint: (c) => `non consultées, ${c.new_offers.window_days} derniers jours` },
  { key: "incomplete_applications", icon: FileText, to: "/candidatures?filtre=a-terminer", hint: () => "CV, lettre ou lien manquant" },
  { key: "followups_due", icon: Send, to: "/candidatures?filtre=relances", hint: () => "échéance arrivée à date" },
  {
    key: "upcoming_interviews",
    icon: CalendarClock,
    to: "/candidatures?vue=calendrier",
    hint: (c) => `planifiés, ${c.upcoming_interviews.window_days} prochains jours`,
  },
];

/**
 * Les quatre compteurs d'action. Chacun est un lien vers la liste de même effectif (les
 * filtres côté serveur reprennent la population du compteur). Un compteur à zéro reste
 * affiché, atténué : son absence serait ambiguë.
 */
function ActionCountersRow({ counters, definitions }: { counters: ActionCounters; definitions: Record<string, KpiDefinition> }) {
  return (
    <section aria-label="À faire" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {COUNTERS.map(({ key, icon: Icon, to, hint }) => {
        const value = counters[key].value;
        return (
          <Link
            key={key}
            to={to}
            title={definitions[key]?.formula}
            className={cn(
              "group flex min-w-0 flex-col gap-2 rounded-2xl border bg-surface p-4 shadow-soft transition-[border-color,transform] hover:-translate-y-0.5 hover:border-primary/60 motion-reduce:transform-none sm:flex-row sm:items-center sm:gap-3",
              value > 0 ? "border-line-strong" : "border-line",
            )}
          >
            <span
              className={cn(
                "grid h-9 w-9 shrink-0 place-items-center rounded-xl sm:h-11 sm:w-11",
                value > 0 ? "bg-primary-soft text-primary-text" : "bg-surface-2 text-muted",
              )}
            >
              <Icon className="h-5 w-5" aria-hidden />
            </span>
            <span className="min-w-0">
              <span className={cn("block font-display text-2xl leading-none font-semibold tabular-nums", value === 0 && "text-muted")}>{value}</span>
              <span className="mt-1 block text-sm leading-tight font-medium">{definitions[key]?.label}</span>
              <span className="block text-xs leading-tight text-muted">{hint(counters)}</span>
            </span>
          </Link>
        );
      })}
    </section>
  );
}

/* ------------------------------------------------------------------ C. Prochaine étape */

/**
 * « Votre prochaine étape » : une seule recommandation, calculée côté serveur d'après l'état
 * réel du compte (kpi.next_step). Le lien spécial « #collecte » lance l'agent au lieu de
 * naviguer.
 */
function NextStepCard({ step }: { step: NextStep }) {
  const runAgent = useRunAgent();
  const { data: agent } = useAgentStatus();
  const running = agent?.state === "running";
  const isCollect = step.link === "#collecte";
  return (
    <section aria-labelledby="prochaine-etape" className="relative overflow-hidden rounded-2xl border border-primary/40 bg-surface p-5 shadow-card sm:p-6">
      <div aria-hidden className="absolute -top-16 -right-10 h-44 w-44 rounded-full bg-primary/15 blur-3xl" />
      <div className="relative flex flex-wrap items-center gap-x-6 gap-y-4">
        <div className="min-w-0 flex-1 basis-64">
          <p id="prochaine-etape" className="text-xs font-semibold tracking-wider text-primary-text uppercase">
            Votre prochaine étape
          </p>
          <p className="mt-1 font-display text-xl font-semibold">{step.title}</p>
          <p className="mt-1 text-sm text-muted">
            {step.detail}
            {step.due_at && <span className="font-medium text-fg"> · {formatDateTime(step.due_at)}</span>}
          </p>
        </div>
        {isCollect ? (
          <Button size="lg" loading={runAgent.isPending} disabled={running} onClick={() => runAgent.mutate({})}>
            <Play className="h-4 w-4" aria-hidden /> {running ? "Collecte en cours…" : step.action}
          </Button>
        ) : (
          <Link
            to={step.link}
            className="bg-brand inline-flex h-12 items-center gap-2 rounded-xl px-6 font-medium text-white shadow-[0_6px_20px_-8px_var(--glow)] hover:brightness-110"
          >
            {step.action} <ArrowRight className="h-4 w-4" aria-hidden />
          </Link>
        )}
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ Parcours de démarrage */

/**
 * Parcours illustré en trois étapes, affiché tant qu'il n'est pas terminé. Il remplace les
 * graphiques vides d'un compte qui débute et rappelle ce qui reste indisponible sans IA.
 */
function Onboarding({ data }: { data: HomeData }) {
  const done = data.onboarding.steps.filter((step) => step.done).length;
  return (
    <section
      aria-labelledby="demarrage"
      className="grid items-center gap-6 rounded-2xl border border-line bg-surface p-5 shadow-soft sm:p-6 md:grid-cols-[14rem_1fr]"
    >
      <PathIllustration className="mx-auto w-full max-w-56" />
      <div>
        <h2 id="demarrage" className="text-lg font-semibold">
          Bien démarrer — {done} étape{done > 1 ? "s" : ""} sur 3
        </h2>
        <ol className="mt-3 space-y-2.5">
          {data.onboarding.steps.map((step, index) => (
            <li key={step.key} className="flex gap-3">
              <span
                className={cn(
                  "mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full text-xs font-semibold",
                  step.done ? "bg-success/20 text-success" : "border border-line-strong text-muted",
                )}
              >
                {step.done ? <Check className="h-3.5 w-3.5" aria-hidden /> : index + 1}
              </span>
              <span className="min-w-0">
                <Link to={step.link} className={cn("text-sm font-medium hover:text-primary-text", step.done && "text-muted line-through")}>
                  {step.label}
                </Link>
                <span className="sr-only">{step.done ? " — terminée" : " — à faire"}</span>
                {!step.done && <span className="block text-sm text-muted">{step.detail}</span>}
              </span>
            </li>
          ))}
        </ol>
        {!data.ai_configured && (
          <p className="mt-4 flex gap-2 text-xs text-muted">
            <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
            L'analyse par Claude n'est pas configurée sur ce serveur : les scores affichés sont heuristiques, et le Coach comme la génération de lettres sont
            indisponibles.
          </p>
        )}
      </div>
    </section>
  );
}

/* ------------------------------------------------------------------ E. Découverte */

function PrepareCard({
  icon: Icon,
  title,
  text,
  to,
  action,
  children,
}: {
  icon: LucideIcon;
  title: string;
  text: string;
  to: string;
  action: string;
  children?: React.ReactNode;
}) {
  return (
    <Card interactive className="relative flex flex-col p-5">
      {children}
      <span className="grid h-10 w-10 place-items-center rounded-xl bg-primary-soft text-primary-text">
        <Icon className="h-5 w-5" aria-hidden />
      </span>
      <h3 className="mt-3 font-semibold">
        <Link to={to} className="after:absolute after:inset-0 after:rounded-2xl">
          {title}
        </Link>
      </h3>
      <p className="mt-1 text-sm text-muted">{text}</p>
      <span className="mt-auto inline-flex items-center gap-1 pt-4 text-sm font-medium text-primary-text" aria-hidden>
        {action} <ArrowRight className="h-4 w-4" />
      </span>
    </Card>
  );
}

/** Miniature d'un CV « papier » : aperçu fidèle de la structure exportée (colonne unique, rubriques standards). */
function CvThumbnail() {
  const line = (width: string, strong = false) => <span className={cn("block h-1 rounded-full", strong ? "bg-[#6d31a2]" : "bg-[#d5cfe3]")} style={{ width }} />;
  return (
    <span aria-hidden className="absolute top-4 right-4 flex w-16 flex-col gap-1 rounded-md bg-white p-2 shadow-soft ring-1 ring-black/5">
      {line("70%", true)}
      {line("45%")}
      <span className="h-1" />
      {line("35%", true)}
      {line("100%")}
      {line("85%")}
      {line("92%")}
      <span className="h-0.5" />
      {line("35%", true)}
      {line("78%")}
      {line("60%")}
    </span>
  );
}

/* ------------------------------------------------------------------ Page */

function HomeSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Chargement de l'accueil">
      <Skeleton className="h-80 w-full rounded-3xl" />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {Array.from({ length: 4 }, (_, i) => (
          <Skeleton key={i} className="h-20 rounded-2xl" />
        ))}
      </div>
      <Skeleton className="h-28 w-full rounded-2xl" />
    </div>
  );
}

/**
 * Accueil connecté. Ordre de lecture : recherche → compteurs d'action → prochaine étape →
 * (parcours de démarrage) → sélection d'offres → découverte. Les graphiques vivent dans
 * « Ma progression » : l'accueil répond à « que faire maintenant ? », pas « où en suis-je ? ».
 *
 * Données : un seul appel `/api/home` (cache 30 s, invalidé à la fin d'une collecte et à
 * chaque changement de favori par les hooks partagés).
 */
export default function HomePage() {
  const { data, isLoading, error, refetch } = useQuery({ queryKey: ["home"], queryFn: () => api.get<HomeData>("/home") });
  const [showCredits, setShowCredits] = useState(false);

  if (isLoading) return <HomeSkeleton />;
  if (error || !data) return <ErrorState error={error} onRetry={() => refetch()} />;

  const destinations = data.discovery.destinations;
  const hasOffers = data.selection.length > 0;

  return (
    <div className="space-y-8">
      <Hero firstName={data.first_name} />
      <ActionCountersRow counters={data.counters} definitions={data.definitions} />
      <NextStepCard step={data.next_step} />
      {!data.onboarding.complete && <Onboarding data={data} />}

      {hasOffers && (
        <section aria-labelledby="selection">
          <SectionHeading
            id="selection"
            title="Une sélection pour vous"
            description="Vos offres conformes les mieux notées. Le score estime la compatibilité avec votre profil ; ce n'est pas une probabilité d'embauche."
            action={
              <Link to="/recommandations" className="inline-flex items-center gap-1 text-sm font-medium text-primary-text hover:underline">
                Toutes mes recommandations <ArrowRight className="h-4 w-4" aria-hidden />
              </Link>
            }
          />
          <ul className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {data.selection.map((job, index) => (
              <motion.li
                key={job.id}
                className="group min-w-0"
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: index * 0.04, duration: 0.3 }}
              >
                <OfferCard job={job} reason={job.reason} />
              </motion.li>
            ))}
          </ul>
        </section>
      )}

      <section aria-labelledby="destinations">
        <SectionHeading
          id="destinations"
          title="Explorer vos destinations"
          description={
            hasOffers
              ? "Les pays de votre recherche et le nombre d'offres conformes dans chacun."
              : "Les pays de votre recherche. Les offres apparaîtront après une première collecte."
          }
          action={
            <Link to="/marche" className="inline-flex items-center gap-1 text-sm font-medium text-primary-text hover:underline">
              Comparer les pays <ArrowRight className="h-4 w-4" aria-hidden />
            </Link>
          }
        />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {destinations.map((destination) => (
            <DestinationCard
              key={destination.code}
              code={destination.code}
              label={destination.label || countryLabel(destination.code)}
              offers={destination.offers}
              cities={destination.top_cities.map((c) => c.city)}
              to={`/offres?country=${destination.code}`}
            />
          ))}
        </div>
      </section>

      {data.discovery.companies.length > 0 && (
        <section aria-labelledby="entreprises">
          <SectionHeading
            id="entreprises"
            title="Découvrir des entreprises"
            description="Celles qui publient le plus d'offres conformes à vos critères. Classement issu de vos offres collectées, sans partenariat."
          />
          <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {data.discovery.companies.map((company) => (
              <li key={company.company}>
                <Link
                  to={`/offres?q=${encodeURIComponent(company.company)}`}
                  className="flex items-center gap-3 rounded-2xl border border-line bg-surface p-4 shadow-soft transition-colors hover:border-line-strong"
                >
                  <CompanyLogo name={company.company} size={48} />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-semibold">{company.company}</span>
                    <span className="block text-sm text-muted">
                      {company.offers} offre{company.offers > 1 ? "s" : ""} · meilleur score {company.best_score}/100
                    </span>
                  </span>
                  <ArrowRight className="h-4 w-4 shrink-0 text-muted" aria-hidden />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section aria-labelledby="preparer">
        <SectionHeading id="preparer" title="Préparer votre candidature" description="Les outils disponibles dans votre espace." />
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <PrepareCard
            icon={FileText}
            title="CV Studio"
            text={
              data.preparation.cv_versions
                ? `${data.preparation.cv_versions} version(s) de CV prête(s) à exporter ou à adapter.`
                : "Créez un CV depuis votre profil, contrôlez sa lisibilité ATS, exportez en PDF ou DOCX."
            }
            to="/cv"
            action="Ouvrir CV Studio"
          >
            <CvThumbnail />
          </PrepareCard>
          <PrepareCard
            icon={Mail}
            title="Lettres de motivation"
            text={
              data.preparation.cover_letters
                ? `${data.preparation.cover_letters} lettre(s) enregistrée(s).`
                : "Rédigez vos lettres et exportez-les. La génération assistée nécessite l'IA."
            }
            to="/cv"
            action="Gérer mes lettres"
          />
          <PrepareCard
            icon={data.ai_configured ? MessagesSquare : BriefcaseBusiness}
            title={data.ai_configured ? "Coach IA" : "Suivi des candidatures"}
            text={
              data.ai_configured
                ? "Posez vos questions sur une offre, votre CV ou un entretien : il s'appuie sur vos données."
                : "Suivez chaque dossier : statut, relances, entretiens et notes."
            }
            to={data.ai_configured ? "/coach" : "/candidatures"}
            action={data.ai_configured ? "Parler au Coach" : "Voir mes candidatures"}
          />
        </div>
      </section>

      <footer className="border-t border-line pt-4 text-xs text-muted">
        <button onClick={() => setShowCredits((open) => !open)} aria-expanded={showCredits} className="underline-offset-2 hover:text-fg hover:underline">
          Crédits photo
        </button>
        {showCredits && (
          <ul className="mt-2 space-y-1">
            {ALL_CREDITS.map((credit) => (
              <li key={credit.label}>
                {credit.label} —{" "}
                <a href={credit.sourceUrl} target="_blank" rel="noopener noreferrer" className="underline hover:text-fg">
                  {credit.author}
                </a>
                ,{" "}
                <a href={credit.licenseUrl} target="_blank" rel="noopener noreferrer" className="underline hover:text-fg">
                  {credit.license}
                </a>{" "}
                (Wikimedia Commons, image recadrée)
              </li>
            ))}
          </ul>
        )}
      </footer>
    </div>
  );
}
