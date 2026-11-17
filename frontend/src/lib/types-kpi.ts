/** Types des réponses de /api/home et /api/progress (miroir de backend/app/services/kpi.py). */
import type { Job } from "./types";

/** Définition métier d'un indicateur, affichée telle quelle dans « Comment c'est calculé ». */
export interface KpiDefinition {
  label: string;
  formula: string;
  population: string;
  period: string;
  exclusions: string;
  source: string;
  empty: string;
  destination: string;
}

export interface CounterItem {
  application_id: number;
  title: string;
  company?: string | null;
  label?: string;
  at?: string;
}

export interface ActionCounters {
  new_offers: { value: number; window_days: number };
  incomplete_applications: { value: number; items: CounterItem[] };
  followups_due: { value: number; items: CounterItem[] };
  upcoming_interviews: { value: number; window_days: number; items: CounterItem[] };
}

export interface NextStep {
  key: string;
  title: string;
  detail: string;
  due_at: string | null;
  action: string;
  /** Chemin interne, ou « #collecte » pour lancer une collecte. */
  link: string;
}

export interface Destination {
  code: string;
  label: string;
  offers: number;
  top_cities: { city: string; offers: number }[];
}

export interface Discovery {
  destinations: Destination[];
  top_cities: { country: string; city: string; offers: number }[];
  companies: { company: string; offers: number; best_score: number; country: string | null }[];
}

export interface HomeData {
  first_name: string;
  counters: ActionCounters;
  next_step: NextStep;
  selection: (Job & { reason: string | null })[];
  discovery: Discovery;
  onboarding: { steps: { key: string; label: string; detail: string; done: boolean; link: string }[]; complete: boolean };
  preparation: { cv_versions: number; cover_letters: number };
  offers_total: number;
  ai_configured: boolean;
  definitions: Record<string, KpiDefinition>;
  computed_at: string;
}

/** Taux toujours livré avec ses effectifs ; `percent` vaut null sans dénominateur. */
export interface Rate {
  numerator: number;
  denominator: number;
  percent: number | null;
}

export interface ProgressData {
  results: {
    period_days: number;
    period_start: string;
    computed_at: string;
    sent: { value: number; declared: number; confirmed: number; previous_period: number | null };
    responses: Rate & { acknowledgements: number; recent_waiting: number };
    interviews: Rate;
    offers: { value: number };
    median_response_delay_days: { value: number | null; sample: number };
    by_stage: { total: number; items: { status: string; count: number }[] };
    activity: { week_start: string; count: number; partial: boolean }[];
  };
  quality: {
    total: number;
    with_salary: number;
    salary_status: Record<"met" | "to_verify" | "below" | "unknown" | "no_threshold", number>;
    to_verify_information: number;
    freshness: { last_7_days: number; last_30_days: number; older: number; undated: number };
    last_link_check: string | null;
    last_collected: string | null;
    salary_distribution: {
      country: string | null;
      threshold: number | null;
      sample: number;
      minimum_sample: number;
      bin_size: number;
      annualized_estimates: number;
      converted: number;
      bins: { from: number; to: number; count: number }[];
    };
    computed_at: string;
  };
  destinations: Discovery;
  countries: { code: string; label: string }[];
  definitions: Record<string, KpiDefinition>;
}
