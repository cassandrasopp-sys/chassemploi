import { ArrowRight, MapPin, Sparkles, Star } from "lucide-react";
import { Link } from "react-router-dom";
import { Card } from "@/components/ui/primitives";
import { CompanyLogo } from "@/components/ui/visuals";
import { useToggleFavorite } from "@/lib/hooks";
import type { Job } from "@/lib/types";
import { cn, CONTRACT_LABELS, countryLabel, formatSalary, SCORE_COLORS, scoreTone, WORK_MODE_LABELS } from "@/lib/utils";

/**
 * Carte d'offre de la sélection d'accueil.
 *
 * Volontairement plus légère que `JobCard` (liste de recherche) : l'essentiel pour décider
 * d'ouvrir la fiche — entreprise, lieu, contrat, salaire publié, score et sa provenance, et
 * une raison concise tirée de l'analyse enregistrée. Le détail reste sur la fiche.
 *
 * Le salaire n'est affiché que s'il est publié ; sinon « Non communiqué ». Le score est une
 * estimation de compatibilité sur 100, jamais présentée comme une probabilité d'embauche.
 */
export function OfferCard({ job, reason }: { job: Job; reason?: string | null }) {
  const favorite = useToggleFavorite();
  const match = job.match;
  const isFavorite = !!match?.is_favorite;
  const salary = formatSalary(job.salary);
  const place = [job.city, countryLabel(job.country)].filter(Boolean).join(", ");
  const facts = [job.contract_type ? CONTRACT_LABELS[job.contract_type] : null, job.work_mode ? WORK_MODE_LABELS[job.work_mode] : null].filter(Boolean);
  return (
    <Card interactive className="relative flex h-full flex-col p-5">
      <div className="flex items-start gap-3">
        <CompanyLogo name={job.company} />
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm text-muted">{job.company ?? "Entreprise non précisée"}</p>
          <h3 className="mt-0.5 line-clamp-2 text-base leading-snug font-semibold">
            <Link to={`/offres/${job.id}`} className="after:absolute after:inset-0 after:rounded-2xl hover:text-primary-text">
              {job.title}
            </Link>
          </h3>
        </div>
        <button
          onClick={() => favorite.mutate({ job, value: !isFavorite })}
          aria-pressed={isFavorite}
          aria-label={isFavorite ? "Retirer des favoris" : "Ajouter aux favoris"}
          className={cn(
            "relative z-10 -mt-1 -mr-1 grid h-10 w-10 shrink-0 place-items-center rounded-xl transition-colors hover:bg-surface-2",
            isFavorite ? "text-warning" : "text-muted",
          )}
        >
          <Star className="h-5 w-5" fill={isFavorite ? "currentColor" : "none"} />
        </button>
      </div>

      <p className="mt-3 flex items-center gap-1.5 text-sm text-muted">
        <MapPin className="h-3.5 w-3.5 shrink-0" aria-hidden />
        <span className="truncate">{[place, ...facts].join(" · ")}</span>
      </p>
      <p className="mt-1 text-sm">
        <span className="text-muted">Salaire : </span>
        <span className={salary ? "font-medium" : "text-muted"}>{salary ?? "Non communiqué"}</span>
      </p>

      {reason && (
        <p className="mt-3 rounded-xl bg-surface-2 px-3 py-2 text-sm">
          <span className="line-clamp-2">{reason}</span>
        </p>
      )}

      <div className="mt-auto flex items-center justify-between gap-3 pt-4">
        {match?.eligible ? (
          <p
            className="flex items-baseline gap-1.5"
            aria-label={`Compatibilité estimée : ${match.score} sur 100, ${match.score_source === "ai" ? "analyse IA" : "score heuristique"}`}
          >
            <span className="font-display text-2xl font-semibold tabular-nums" style={{ color: SCORE_COLORS[scoreTone(match.score)] }}>
              {match.score}
            </span>
            <span className="text-xs text-muted">/100</span>
            <span className="ml-1 inline-flex items-center gap-1 text-xs text-muted">
              {match.score_source === "ai" && <Sparkles className="h-3 w-3" aria-hidden />}
              {match.score_source === "ai" ? "analyse IA" : "heuristique"}
            </span>
          </p>
        ) : (
          <span className="text-xs text-muted">Hors critères</span>
        )}
        <span className="inline-flex shrink-0 items-center gap-1 text-sm font-medium whitespace-nowrap text-primary-text" aria-hidden>
          Voir l'offre <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
        </span>
      </div>
    </Card>
  );
}
