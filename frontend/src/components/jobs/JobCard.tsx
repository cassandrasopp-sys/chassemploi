/**
 * Carte d'offre des listes de recherche (dense, pensée pour être parcourue rapidement).
 * Toute la carte est un lien vers la fiche ; le favori reste un bouton distinct, au-dessus.
 * Une offre hors critères affiche son motif d'exclusion à la place du score.
 */
import { Banknote, Building2, CircleSlash, Clock, MapPin, Sparkles, Star } from "lucide-react";
import { motion } from "motion/react";
import { Link } from "react-router-dom";
import { Tooltip } from "@/components/ui/overlays";
import { Badge, Card } from "@/components/ui/primitives";
import { ScoreGauge } from "@/components/ui/score";
import { useToggleFavorite } from "@/lib/hooks";
import type { Job } from "@/lib/types";
import { cn, CONTRACT_LABELS, countryLabel, formatRelative, formatSalary, sourceLabel, WORK_MODE_LABELS } from "@/lib/utils";

export function JobCard({ job, index = 0 }: { job: Job; index?: number }) {
  const favorite = useToggleFavorite();
  const match = job.match;
  const salary = formatSalary(job.salary);
  const isFavorite = !!match?.is_favorite;
  return (
    <motion.article initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3, delay: Math.min(index, 8) * 0.04 }}>
      <Card interactive className="relative flex gap-4 p-4 sm:p-5">
        {match?.eligible ? (
          <ScoreGauge score={match.score} source={match.score_source} size={60} />
        ) : (
          <Tooltip label={match?.exclusion_reasons[0] ?? "Hors critères impératifs"}>
            <div
              className="grid h-[60px] w-[60px] shrink-0 place-items-center rounded-full border border-line bg-surface-2 text-muted"
              aria-label="Offre hors critères"
            >
              <CircleSlash className="h-5 w-5" />
            </div>
          </Tooltip>
        )}
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <h3 className="truncate text-[15px] leading-snug font-semibold">
                {/* Le lien couvre toute la carte : une seule cible de clic, large. */}
                <Link to={`/offres/${job.id}`} className="after:absolute after:inset-0 after:rounded-2xl hover:text-primary-text">
                  {job.title}
                </Link>
              </h3>
              <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">
                <span className="inline-flex items-center gap-1.5">
                  <Building2 className="h-3.5 w-3.5" aria-hidden />
                  {job.company ?? "Entreprise non précisée"}
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <MapPin className="h-3.5 w-3.5" aria-hidden />
                  {[job.city, countryLabel(job.country)].filter(Boolean).join(", ")}
                </span>
              </p>
            </div>
            <button
              onClick={() => favorite.mutate({ job, value: !isFavorite })}
              aria-pressed={isFavorite}
              aria-label={isFavorite ? "Retirer des favoris" : "Ajouter aux favoris"}
              className={cn("relative z-10 rounded-lg p-2 transition-colors hover:bg-surface-2", isFavorite ? "text-warning" : "text-muted hover:text-fg")}
            >
              <Star className="h-4.5 w-4.5" fill={isFavorite ? "currentColor" : "none"} />
            </button>
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-1.5">
            <Badge tone={job.contract_type ? "primary" : "neutral"}>{job.contract_type ? CONTRACT_LABELS[job.contract_type] : "Contrat non précisé"}</Badge>
            {job.work_mode && <Badge>{WORK_MODE_LABELS[job.work_mode]}</Badge>}
            {salary ? (
              <Badge tone="success">
                <Banknote className="h-3 w-3" aria-hidden />
                {salary}
              </Badge>
            ) : (
              <Badge>Salaire non communiqué</Badge>
            )}
            {match?.score_source === "ai" && (
              <Badge tone="info">
                <Sparkles className="h-3 w-3" aria-hidden />
                Analyse IA
              </Badge>
            )}
            {job.status === "expired" && <Badge tone="danger">Expirée</Badge>}
            {job.skills.slice(0, 3).map((skill) => (
              <Badge key={skill} className="hidden sm:inline-flex">
                {skill}
              </Badge>
            ))}
          </div>
          <p className="mt-3 flex items-center gap-1.5 text-xs text-muted">
            <Clock className="h-3 w-3" aria-hidden />
            {job.published_at ? `Publiée ${formatRelative(job.published_at)}` : `Collectée ${formatRelative(job.collected_at)}`} · {sourceLabel(job.source)}
          </p>
        </div>
      </Card>
    </motion.article>
  );
}
