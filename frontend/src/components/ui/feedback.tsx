/** États d'interface : en-tête de page, vide, erreur, IA indisponible, carte indicateur, saisie de mots-clés. */
import { AlertTriangle, Sparkles, X, type LucideIcon } from "lucide-react";
import { motion } from "motion/react";
import { useState, type KeyboardEvent, type ReactNode } from "react";
import { ApiError } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Button, Card, Skeleton } from "./primitives";

export function PageHeader({ title, description, actions }: { title: string; description?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <h1 className="text-2xl font-semibold sm:text-[1.75rem]">{title}</h1>
        {description && <p className="mt-1 max-w-2xl text-sm text-muted">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function EmptyState({
  icon: Icon,
  title,
  description,
  action,
  className,
}: {
  icon: LucideIcon;
  title: string;
  description?: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-center justify-center px-6 py-14 text-center", className)}>
      <div className="relative mb-4 grid h-14 w-14 place-items-center rounded-2xl border border-line bg-primary-soft text-primary-text">
        <Icon className="h-6 w-6" aria-hidden />
      </div>
      <h3 className="text-base font-semibold">{title}</h3>
      {description && <p className="mt-1.5 max-w-md text-sm text-muted">{description}</p>}
      {action && <div className="mt-5 flex flex-wrap justify-center gap-2">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const message = error instanceof Error ? error.message : "Une erreur est survenue.";
  return (
    <div role="alert" className="flex flex-col items-center px-6 py-12 text-center">
      <div className="mb-4 grid h-14 w-14 place-items-center rounded-2xl border border-danger/30 bg-danger/10 text-danger">
        <AlertTriangle className="h-6 w-6" aria-hidden />
      </div>
      <h3 className="text-base font-semibold">Chargement impossible</h3>
      <p className="mt-1.5 max-w-md text-sm text-muted">{message}</p>
      {onRetry && (
        <Button variant="secondary" className="mt-5" onClick={onRetry}>
          Réessayer
        </Button>
      )}
    </div>
  );
}

/** Bandeau affiché lorsqu'une fonction IA est appelée sans clé API serveur : explicite, jamais de faux résultat. */
export function AiNotice({ error, className }: { error?: unknown; className?: string }) {
  const unavailable = !error || (error instanceof ApiError && error.aiUnavailable);
  return (
    <div className={cn("flex gap-3 rounded-xl border border-warning/30 bg-warning/8 p-3.5 text-sm", className)}>
      <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-warning" aria-hidden />
      <div>
        <p className="font-medium text-fg">{unavailable ? "Fonction IA non configurée" : "L'appel IA a échoué"}</p>
        <p className="mt-0.5 text-muted">
          {unavailable
            ? "Ajoutez ANTHROPIC_API_KEY dans la configuration du serveur pour activer les analyses Claude. Le reste de l'application fonctionne sans."
            : error instanceof Error
              ? error.message
              : "Erreur inconnue."}
        </p>
      </div>
    </div>
  );
}

export function StatCard({
  label,
  value,
  hint,
  icon: Icon,
  loading,
  delay = 0,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  icon: LucideIcon;
  loading?: boolean;
  delay?: number;
}) {
  return (
    <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.35, delay }}>
      <Card interactive className="relative overflow-hidden p-4">
        <div aria-hidden className="absolute -top-8 -right-8 h-24 w-24 rounded-full bg-primary/15 blur-2xl" />
        <div className="flex items-center justify-between">
          <p className="text-xs font-medium tracking-wide text-muted uppercase">{label}</p>
          <span className="grid h-8 w-8 place-items-center rounded-lg bg-primary-soft text-primary-text">
            <Icon className="h-4 w-4" aria-hidden />
          </span>
        </div>
        {loading ? <Skeleton className="mt-3 h-8 w-20" /> : <p className="mt-2 font-display text-3xl font-semibold tabular-nums">{value}</p>}
        {hint && <p className="mt-1 text-xs text-muted">{hint}</p>}
      </Card>
    </motion.div>
  );
}

/** Saisie de liste (compétences, métiers, mots-clés) : Entrée ou virgule pour ajouter, Retour arrière pour retirer. */
export function TagInput({
  value,
  onChange,
  placeholder,
  id,
  ariaLabel,
}: {
  value: string[];
  onChange: (next: string[]) => void;
  placeholder?: string;
  id?: string;
  ariaLabel?: string;
}) {
  const [draft, setDraft] = useState("");
  const add = (raw: string) => {
    const items = raw
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    if (items.length) onChange([...new Set([...value, ...items])]);
    setDraft("");
  };
  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter" || event.key === ",") {
      event.preventDefault();
      add(draft);
    } else if (event.key === "Backspace" && !draft && value.length) {
      onChange(value.slice(0, -1));
    }
  };
  return (
    <div className="flex min-h-10 flex-wrap gap-1.5 rounded-xl border border-line-strong bg-surface p-1.5 transition-colors focus-within:border-primary focus-within:ring-2 focus-within:ring-primary/25">
      {value.map((item) => (
        <span key={item} className="inline-flex items-center gap-1 rounded-lg bg-primary-soft py-1 pr-1 pl-2.5 text-xs font-medium text-primary-text">
          {item}
          <button
            type="button"
            aria-label={`Retirer ${item}`}
            onClick={() => onChange(value.filter((v) => v !== item))}
            className="rounded p-0.5 hover:bg-primary/20"
          >
            <X className="h-3 w-3" />
          </button>
        </span>
      ))}
      <input
        id={id}
        aria-label={ariaLabel}
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={onKeyDown}
        onBlur={() => draft && add(draft)}
        placeholder={value.length ? "" : placeholder}
        className="min-w-32 flex-1 bg-transparent px-2 text-sm placeholder:text-muted/70 focus:outline-none"
      />
    </div>
  );
}

export function ListSkeleton({ rows = 5, className }: { rows?: number; className?: string }) {
  return (
    <div className={cn("space-y-3", className)} aria-busy="true" aria-label="Chargement">
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-24 w-full rounded-2xl" />
      ))}
    </div>
  );
}
