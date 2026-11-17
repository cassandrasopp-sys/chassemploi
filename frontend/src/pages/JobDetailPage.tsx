/**
 * Fiche d'une offre : l'essentiel d'abord (score, contrat, salaire, actions), puis l'annonce
 * et le détail de la compatibilité par dimension.
 *
 * Ouvrir la fiche marque l'offre comme consultée côté serveur. L'analyse affichée est celle
 * de Claude si elle existe pour l'état actuel de l'offre et du profil, sinon le score
 * heuristique ; la provenance est toujours indiquée. Mutations : analyse IA à la demande,
 * création du dossier de candidature, favori, masquage, ouverture d'une conversation du Coach.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeft,
  Banknote,
  BriefcaseBusiness,
  Building2,
  Check,
  CircleSlash,
  ExternalLink,
  EyeOff,
  Globe2,
  Languages,
  Lightbulb,
  MapPin,
  MessagesSquare,
  Sparkles,
  Star,
  UserSearch,
} from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { toast } from "sonner";
import { AiNotice, ErrorState } from "@/components/ui/feedback";
import { Badge, Button, Card, CardHeader, Progress, Skeleton } from "@/components/ui/primitives";
import { ScoreGauge } from "@/components/ui/score";
import { api, ApiError } from "@/lib/api";
import { useMe, useToggleFavorite } from "@/lib/hooks";
import type { Application, Breakdown, Conversation, Job } from "@/lib/types";
import {
  CONTRACT_LABELS,
  countryLabel,
  formatDate,
  formatDateTime,
  formatSalary,
  LANGUAGE_LABELS,
  SCORE_COLORS,
  SCORE_LABELS,
  scoreTone,
  sourceLabel,
  WORK_MODE_LABELS,
} from "@/lib/utils";

export default function JobDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { data: me } = useMe();
  const favorite = useToggleFavorite();
  const { data: job, isLoading, error, refetch } = useQuery({ queryKey: ["job", id], queryFn: () => api.get<Job>(`/jobs/${id}`) });

  const analyze = useMutation({
    mutationFn: () => api.post<Job>(`/jobs/${id}/analyze`),
    onSuccess: (data) => {
      queryClient.setQueryData(["job", id], (previous: Job | undefined) => ({ ...previous, ...data }));
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      toast.success("Analyse IA terminée");
    },
  });
  const apply = useMutation({
    mutationFn: () => api.post<Application>(`/applications/from-job/${id}`),
    onSuccess: (app) => {
      queryClient.invalidateQueries({ queryKey: ["applications"] });
      navigate(`/candidatures?id=${app.id}`);
    },
    onError: (e: ApiError) => toast.error(e.message),
  });
  const hide = useMutation({
    mutationFn: () => api.post(`/jobs/${id}/hide`, { value: true }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      toast.success("Offre masquée");
      navigate(-1);
    },
  });
  const coach = useMutation({
    mutationFn: () => api.post<Conversation>("/coach/conversations", { job_id: Number(id) }),
    onSuccess: (conversation) => navigate(`/coach?c=${conversation.id}`),
  });

  if (isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-40 w-full rounded-2xl" />
        <Skeleton className="h-96 w-full rounded-2xl" />
      </div>
    );
  }
  if (error || !job) return <ErrorState error={error} onRetry={() => refetch()} />;

  const match = job.match;
  const analysis: Breakdown | undefined = match?.ai_result ?? match?.breakdown;
  const salary = formatSalary(job.salary);
  const isFavorite = !!match?.is_favorite;

  return (
    <div className="space-y-5">
      <button onClick={() => navigate(-1)} className="inline-flex items-center gap-1.5 text-sm text-muted hover:text-fg">
        <ArrowLeft className="h-4 w-4" aria-hidden /> Retour
      </button>

      <Card className="relative overflow-hidden p-5 sm:p-6">
        <div aria-hidden className="absolute -top-20 -right-20 h-56 w-56 rounded-full bg-primary/15 blur-3xl" />
        <div className="relative flex flex-wrap items-start gap-5">
          {match?.eligible ? (
            <div className="flex flex-col items-center gap-1.5">
              <ScoreGauge score={match.score} source={match.score_source} size={96} />
              <span className="text-xs font-medium" style={{ color: SCORE_COLORS[scoreTone(match.score)] }}>
                {SCORE_LABELS[scoreTone(match.score)]}
              </span>
            </div>
          ) : (
            <div className="grid h-24 w-24 place-items-center rounded-full border border-line bg-surface-2 text-muted">
              <CircleSlash className="h-8 w-8" aria-hidden />
            </div>
          )}
          <div className="min-w-0 flex-1">
            <h1 className="text-xl font-semibold sm:text-2xl">{job.title}</h1>
            <p className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-sm text-muted">
              <span className="inline-flex items-center gap-1.5">
                <Building2 className="h-4 w-4" aria-hidden />
                {job.company ?? "Entreprise non précisée"}
              </span>
              <span className="inline-flex items-center gap-1.5">
                <MapPin className="h-4 w-4" aria-hidden />
                {[job.city, countryLabel(job.country)].filter(Boolean).join(", ")}
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Globe2 className="h-4 w-4" aria-hidden />
                {sourceLabel(job.source)}
              </span>
            </p>
            <div className="mt-3 flex flex-wrap gap-1.5">
              <Badge tone={job.contract_type ? "primary" : "neutral"}>
                {job.contract_type ? CONTRACT_LABELS[job.contract_type] : "Contrat non précisé"}
                {job.contract_inferred && " (déduit du texte)"}
              </Badge>
              {job.work_mode && <Badge>{WORK_MODE_LABELS[job.work_mode]}</Badge>}
              <Badge tone={salary ? "success" : "neutral"}>
                <Banknote className="h-3 w-3" aria-hidden />
                {salary ?? "Salaire non communiqué"}
              </Badge>
              {job.salary?.annualized_estimate && <Badge tone="warning">Annualisation estimée</Badge>}
              {job.experience_raw && <Badge>Expérience : {job.experience_raw}</Badge>}
              {job.status === "expired" && <Badge tone="danger">Annonce expirée</Badge>}
            </div>
            {job.salary_estimate && (
              <p className="mt-2 text-xs text-muted">
                Estimation {job.salary_estimate.by} (non communiquée par l'employeur) : {Math.round(job.salary_estimate.min).toLocaleString("fr-FR")} –{" "}
                {Math.round(job.salary_estimate.max).toLocaleString("fr-FR")} / an.
              </p>
            )}
            <div className="mt-5 flex flex-wrap gap-2">
              <Button loading={apply.isPending} onClick={() => apply.mutate()}>
                <BriefcaseBusiness className="h-4 w-4" aria-hidden /> Préparer ma candidature
              </Button>
              <a
                href={job.url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex h-10 items-center gap-2 rounded-xl border border-line bg-surface-2 px-4 text-sm font-medium hover:border-line-strong"
              >
                <ExternalLink className="h-4 w-4" aria-hidden /> Voir l'annonce d'origine
              </a>
              <Button variant="secondary" aria-pressed={isFavorite} onClick={() => favorite.mutate({ job, value: !isFavorite })}>
                <Star className="h-4 w-4" fill={isFavorite ? "currentColor" : "none"} aria-hidden /> {isFavorite ? "Favori" : "Ajouter aux favoris"}
              </Button>
              <Link
                to={`/recruteurs?job=${job.id}`}
                className="inline-flex h-10 items-center gap-2 rounded-xl px-3 text-sm font-medium text-muted hover:bg-surface-2 hover:text-fg"
              >
                <UserSearch className="h-4 w-4" aria-hidden /> Contacts
              </Link>
              <Button variant="ghost" loading={coach.isPending} onClick={() => coach.mutate()}>
                <MessagesSquare className="h-4 w-4" aria-hidden /> Demander au Coach
              </Button>
              <Button variant="ghost" loading={hide.isPending} onClick={() => hide.mutate()}>
                <EyeOff className="h-4 w-4" aria-hidden /> Masquer
              </Button>
            </div>
          </div>
        </div>
      </Card>

      {match && !match.eligible && (
        <div role="note" className="rounded-2xl border border-danger/30 bg-danger/8 p-4">
          <p className="flex items-center gap-2 text-sm font-semibold text-danger">
            <CircleSlash className="h-4 w-4" aria-hidden /> Offre écartée par vos contraintes impératives
          </p>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
            {match.exclusion_reasons.map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-[1.25fr_1fr]">
        <Card>
          <CardHeader
            title="Annonce"
            description={
              job.published_at
                ? `Publiée le ${formatDate(job.published_at)} · collectée le ${formatDate(job.collected_at)}`
                : `Collectée le ${formatDate(job.collected_at)}`
            }
          />
          <div className="px-5 pt-3 pb-5">
            {job.description_note && <p className="mb-3 rounded-xl border border-line bg-surface-2 p-3 text-sm text-muted">{job.description_note}</p>}
            {job.description ? (
              <div className="max-h-[36rem] overflow-y-auto pr-2 text-sm leading-relaxed whitespace-pre-line">{job.description}</div>
            ) : (
              !job.description_note && <p className="text-sm text-muted">Aucun texte fourni par la source.</p>
            )}
            {!!job.languages?.length && (
              <div className="mt-5 border-t border-line pt-4">
                <p className="flex items-center gap-2 text-sm font-semibold">
                  <Languages className="h-4 w-4 text-primary-text" aria-hidden /> Exigences linguistiques détectées
                </p>
                <ul className="mt-2 space-y-1.5 text-sm">
                  {job.languages.map((lang) => (
                    <li key={lang.language} className="flex flex-wrap items-center gap-2">
                      <Badge tone={lang.required ? "primary" : "neutral"}>
                        {LANGUAGE_LABELS[lang.language] ?? lang.language}
                        {lang.level ? ` · ${lang.level}` : ""}
                      </Badge>
                      <span className="text-muted">
                        {lang.required ? "Requis" : "Apprécié"}
                        {lang.evidence ? ` — « ${lang.evidence} »` : ""}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {!!job.other_sources?.length && (
              <p className="mt-4 text-xs text-muted">Également publiée sur : {job.other_sources.map((s) => sourceLabel(s.source)).join(", ")}.</p>
            )}
            <p className="mt-4 text-xs text-muted">
              Lien{" "}
              {job.link_checked_at
                ? `vérifié le ${formatDateTime(job.link_checked_at)}${job.link_status_code ? ` (HTTP ${job.link_status_code})` : " (injoignable)"}`
                : "pas encore vérifié"}
              .
            </p>
          </div>
        </Card>

        <div className="space-y-5">
          <Card>
            <CardHeader
              title="Compatibilité"
              description={
                match?.score_source === "ai"
                  ? `Analyse ${match.ai_model} · ${formatDateTime(match.ai_analyzed_at)}`
                  : "Score heuristique (règles déterministes)"
              }
              action={
                match?.score_source === "ai" ? (
                  <Badge tone="info">
                    <Sparkles className="h-3 w-3" aria-hidden />
                    IA
                  </Badge>
                ) : undefined
              }
            />
            <div className="space-y-4 px-5 pt-4 pb-5">
              <p className="text-xs text-muted">
                Estimation de la compatibilité entre l'annonce et votre profil, sur 100. Ce n'est pas une probabilité d'embauche.
              </p>
              {analysis?.summary && <p className="text-sm leading-relaxed">{analysis.summary}</p>}
              {analysis &&
                Object.entries(analysis.dimensions).map(([key, dim]) => (
                  <div key={key}>
                    <div className="flex items-baseline justify-between gap-3 text-sm">
                      <span className="font-medium">
                        {dim.label} <span className="text-xs font-normal text-muted">· poids {dim.weight} %</span>
                      </span>
                      <span className="font-semibold tabular-nums">{dim.score}</span>
                    </div>
                    <Progress value={dim.score} color={SCORE_COLORS[scoreTone(dim.score)]} className="mt-1.5" label={dim.label} />
                    {dim.details.map((detail) => (
                      <p key={detail} className="mt-1 text-xs text-muted">
                        {detail}
                      </p>
                    ))}
                  </div>
                ))}
              {match?.score_source !== "ai" && (
                <div className="border-t border-line pt-4">
                  {analyze.isError ? <AiNotice error={analyze.error} className="mb-3" /> : !me?.ai_configured && <AiNotice className="mb-3" />}
                  <Button variant="outline" className="w-full" loading={analyze.isPending} disabled={!me?.ai_configured} onClick={() => analyze.mutate()}>
                    <Sparkles className="h-4 w-4" aria-hidden /> {analyze.isPending ? "Analyse en cours…" : "Analyser avec Claude"}
                  </Button>
                </div>
              )}
            </div>
          </Card>

          {analysis && (
            <Card className="space-y-4 p-5">
              <InsightList icon={Check} tone="text-success" title="Points forts" items={analysis.strengths} empty="Aucun point fort identifié." />
              <SkillRow title="Compétences présentes" items={analysis.matched_skills} tone="success" />
              <SkillRow title="Compétences manquantes" items={analysis.missing_skills} tone="warning" />
              <InsightList icon={AlertTriangle} tone="text-warning" title="Risques" items={analysis.risks} empty="Aucun risque particulier détecté." />
              <InsightList icon={Lightbulb} tone="text-primary-text" title="Recommandations" items={analysis.recommendations} empty="Aucune recommandation." />
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}

function InsightList({ icon: Icon, tone, title, items, empty }: { icon: typeof Check; tone: string; title: string; items: string[]; empty: string }) {
  return (
    <div>
      <p className="flex items-center gap-2 text-sm font-semibold">
        <Icon className={`h-4 w-4 ${tone}`} aria-hidden /> {title}
      </p>
      {items.length ? (
        <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm text-muted">
          {items.map((item) => (
            <li key={item}>{item}</li>
          ))}
        </ul>
      ) : (
        <p className="mt-1 text-sm text-muted">{empty}</p>
      )}
    </div>
  );
}

function SkillRow({ title, items, tone }: { title: string; items: string[]; tone: "success" | "warning" }) {
  if (!items.length) return null;
  return (
    <div>
      <p className="text-sm font-semibold">{title}</p>
      <div className="mt-1.5 flex flex-wrap gap-1.5">
        {items.map((item) => (
          <Badge key={item} tone={tone}>
            {item}
          </Badge>
        ))}
      </div>
    </div>
  );
}
