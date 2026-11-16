import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export const COUNTRY_LABELS: Record<string, string> = {
  FR: "France",
  BE: "Belgique",
  LU: "Luxembourg",
  CH: "Suisse",
  DE: "Allemagne",
  NL: "Pays-Bas",
  ES: "Espagne",
  IT: "Italie",
  AT: "Autriche",
  IE: "Irlande",
  PT: "Portugal",
  GB: "Royaume-Uni",
};

export const CONTRACT_LABELS: Record<string, string> = {
  cdi: "CDI",
  cdd: "CDD",
  interim: "Intérim",
  internship: "Stage",
  apprenticeship: "Alternance",
  freelance: "Freelance",
};

export const WORK_MODE_LABELS: Record<string, string> = { onsite: "Sur site", hybrid: "Hybride", remote: "Télétravail" };

export const SOURCE_LABELS: Record<string, string> = {
  france_travail: "France Travail",
  adzuna: "Adzuna",
  forem: "Le Forem",
  greenhouse: "Greenhouse",
  lever: "Lever",
  smartrecruiters: "SmartRecruiters",
  recruitee: "Recruitee",
  arbeitnow: "Arbeitnow",
  manual: "Ajout manuel",
};

export const STATUS_LABELS: Record<string, string> = {
  to_review: "À examiner",
  favorite: "Favori",
  preparing: "Dossier en préparation",
  ready: "Prête à envoyer",
  sent: "Envoyée",
  interview: "Entretien",
  technical_test: "Test technique",
  rejected: "Refusée",
  offer: "Proposition reçue",
  accepted: "Acceptée",
};

export const LANGUAGE_LABELS: Record<string, string> = {
  fr: "Français",
  en: "Anglais",
  nl: "Néerlandais",
  de: "Allemand",
  lb: "Luxembourgeois",
  it: "Italien",
  es: "Espagnol",
};

export const countryLabel = (code: string | null | undefined) => (code ? (COUNTRY_LABELS[code] ?? code) : "Pays non précisé");
export const sourceLabel = (key: string) => SOURCE_LABELS[key] ?? key;

const euro = new Intl.NumberFormat("fr-FR", { style: "currency", currency: "EUR", maximumFractionDigits: 0 });
const number = new Intl.NumberFormat("fr-FR");
const dateFormat = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "short", year: "numeric" });
const dateTimeFormat = new Intl.DateTimeFormat("fr-FR", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const relative = new Intl.RelativeTimeFormat("fr", { numeric: "auto" });

export const formatEuro = (value: number) => euro.format(value);
export const formatNumber = (value: number) => number.format(value);
export const formatDate = (iso: string | null | undefined) => (iso ? dateFormat.format(new Date(iso)) : "—");
export const formatDateTime = (iso: string | null | undefined) => (iso ? dateTimeFormat.format(new Date(iso)) : "—");

export function formatRelative(iso: string | null | undefined): string {
  if (!iso) return "—";
  const seconds = (new Date(iso).getTime() - Date.now()) / 1000;
  const steps: [number, Intl.RelativeTimeFormatUnit][] = [
    [60, "second"],
    [60, "minute"],
    [24, "hour"],
    [30, "day"],
    [12, "month"],
  ];
  let value = seconds;
  for (const [size, unit] of steps) {
    if (Math.abs(value) < size) return relative.format(Math.round(value), unit);
    value /= size;
  }
  return relative.format(Math.round(value), "year");
}

/** Salaire annuel en euros, tel que publié ; null si l'annonce ne le communique pas. */
export function formatSalary(salary: { annual_eur_min: number | null; annual_eur_max: number | null; raw?: string | null } | null): string | null {
  if (!salary) return null;
  if (salary.annual_eur_min == null) return salary.raw ?? null;
  const low = formatEuro(salary.annual_eur_min);
  return salary.annual_eur_max && salary.annual_eur_max !== salary.annual_eur_min ? `${low} – ${formatEuro(salary.annual_eur_max)} / an` : `${low} / an`;
}

export type ScoreTone = "high" | "good" | "medium" | "low";

/** Seuils de lecture du score, partagés par les jauges, badges et graphiques. */
export function scoreTone(score: number): ScoreTone {
  if (score >= 80) return "high";
  if (score >= 65) return "good";
  if (score >= 45) return "medium";
  return "low";
}

export const SCORE_COLORS: Record<ScoreTone, string> = {
  high: "var(--success)",
  good: "var(--primary)",
  medium: "var(--warning)",
  low: "var(--danger)",
};

export const SCORE_LABELS: Record<ScoreTone, string> = {
  high: "Excellente compatibilité",
  good: "Bonne compatibilité",
  medium: "Compatibilité moyenne",
  low: "Compatibilité faible",
};

export function toDateInput(iso: string | null | undefined): string {
  return iso ? new Date(iso).toISOString().slice(0, 10) : "";
}
