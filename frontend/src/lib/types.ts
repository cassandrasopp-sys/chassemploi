/** Types des réponses de l'API (miroir de backend/app/api/serializers.py). */

export interface Me {
  id: number;
  email: string;
  full_name: string;
  theme: "dark" | "light";
  ai_configured: boolean;
  ai_model: string;
}

export interface Dimension {
  label: string;
  score: number;
  weight: number;
  details: string[];
}

export interface Breakdown {
  method: "heuristic" | "ai";
  dimensions: Record<string, Dimension>;
  matched_skills: string[];
  missing_skills: string[];
  strengths: string[];
  risks: string[];
  recommendations: string[];
  summary?: string;
  language_requirements?: string;
  seniority?: string;
}

export interface Match {
  score: number;
  heuristic_score: number;
  score_source: "ai" | "heuristic";
  eligible: boolean;
  exclusion_reasons: string[];
  is_favorite: boolean;
  is_hidden: boolean;
  ai_status: "none" | "done" | "error" | "refused";
  seen: boolean;
  breakdown?: Breakdown;
  ai_result?: Breakdown | null;
  ai_model?: string | null;
  ai_prompt_version?: string | null;
  ai_analyzed_at?: string | null;
  ai_error?: string | null;
}

export interface Salary {
  min: number | null;
  max: number | null;
  currency?: string | null;
  period?: string | null;
  raw?: string | null;
  annual_eur_min: number | null;
  annual_eur_max: number | null;
  annualized_estimate?: boolean;
}

export interface LanguageRequirement {
  language: string;
  level: string | null;
  required: boolean;
  evidence?: string;
}

export interface Job {
  id: number;
  source: string;
  title: string;
  company: string | null;
  country: string | null;
  city: string | null;
  work_mode: string | null;
  contract_type: string | null;
  contract_inferred: boolean;
  salary: Salary | null;
  salary_estimate: { min: number; max: number; by: string } | null;
  experience_min_years: number | null;
  experience_max_years: number | null;
  experience_raw: string | null;
  skills: string[];
  url: string;
  published_at: string | null;
  collected_at: string;
  status: "active" | "expired" | "unverified";
  match: Match | null;
  // Détail uniquement
  description?: string | null;
  description_note?: string | null;
  apply_url?: string | null;
  languages?: LanguageRequirement[];
  text_language?: string | null;
  link_checked_at?: string | null;
  link_status_code?: number | null;
  other_sources?: { source: string; url: string }[];
}

export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface Facet {
  value: string;
  count: number;
}

export interface SourceRunInfo {
  source: string;
  status: "success" | "error" | "skipped";
  fetched: number;
  created: number;
  updated: number;
  unchanged: number;
  filtered_out: number;
  duplicates: number;
  message: string | null;
  duration_ms: number;
}

export interface TaskRun {
  id: number;
  kind: string;
  trigger: "manual" | "scheduled";
  status: "running" | "success" | "partial" | "error" | "interrupted";
  step: string;
  stats: Record<string, unknown>;
  error: string | null;
  started_at: string;
  finished_at: string | null;
  sources?: SourceRunInfo[];
}

export interface AgentStatus {
  state: "running" | "idle";
  current: TaskRun | null;
  last: TaskRun | null;
  ai_configured: boolean;
  ai_model: string | null;
  worker_alive: boolean;
  next_scheduled_run: string | null;
  collect_interval_hours: number;
  auto_collect: boolean;
}

export interface CountLabel {
  label: string;
  count: number;
}

export interface Dashboard {
  period_days: number;
  totals: {
    collected: number;
    eligible: number;
    new: number;
    high_match: number;
    favorites: number;
    ai_analyzed: number;
    applications: number;
    applications_sent: number;
    interviews: number;
    response_rate: number | null;
  };
  high_match_threshold: number;
  by_country: CountLabel[];
  by_source: CountLabel[];
  by_contract: CountLabel[];
  by_role: CountLabel[];
  score_distribution: CountLabel[];
  salaries: { country: string; count: number; min: number; avg: number; max: number }[];
  timeline: { date: string; count: number }[];
  application_statuses: CountLabel[];
  top_matches: Job[];
  agent_runs: TaskRun[];
}

export interface AppEvent {
  id: number | string;
  kind: "status" | "note" | "interview" | "followup" | "document";
  label: string;
  occurred_at?: string;
  scheduled_for: string | null;
  done: boolean;
}

export interface Application {
  id: number;
  job_id: number | null;
  title: string;
  company: string | null;
  country: string | null;
  city: string | null;
  url: string | null;
  status: string;
  mode: "assisted" | "prefill" | "api";
  cv_version_id: number | null;
  cover_letter_id: number | null;
  notes: string;
  sent_at: string | null;
  sent_confirmation: "user_declared" | "api_confirmed" | null;
  confirmation_ref: string | null;
  next_followup_at: string | null;
  created_at: string;
  updated_at: string;
  events?: AppEvent[];
}

export interface CalendarItem extends AppEvent {
  application_id: number;
  application_title: string;
  company: string | null;
}

export interface ApplicationPackage {
  application: Application;
  official_url: string | null;
  checklist: { key: string; label: string; done: boolean }[];
  /** Usages de CV du pays de l'offre (null si le pays est inconnu). */
  country: CountryConvention | null;
  ready: boolean;
  profile_fields: { label: string; value: string }[];
  form_fields: { label: string; required: boolean; suggested_value: string | null }[] | null;
  form_fields_source: string | null;
  modes: Record<"assisted" | "prefill" | "api", { available: boolean; detail: string }>;
}

export interface AtsReport {
  score: number;
  checks: { label: string; ok: boolean; detail: string }[];
  keywords?: { present: string[]; absent: string[]; coverage: number | null };
}

export interface CVContent {
  full_name: string;
  headline: string;
  email: string;
  phone: string;
  location: string;
  linkedin: string;
  summary: string;
  experiences: { title: string; company: string; location: string; start: string; end: string; bullets: string[] }[];
  education: { degree: string; school: string; start: string; end: string; details: string }[];
  skills: string[];
  languages: { name: string; level: string }[];
  certifications: string[];
  interests: string[];
  projects?: { title: string; organization: string; start: string; end: string; bullets: string[] }[];
  skill_groups?: SkillGroup[];
  qualities?: string[];
  personal?: { nationality?: string; birth_date?: string; work_permit?: string };
}

export interface SkillGroup {
  label: string;
  items: string[];
}

/** Usages de CV d'un pays (backend/app/services/cv_conventions.py). */
export interface CountryConvention {
  code: string;
  label: string;
  language: "fr" | "en";
  personal_fields: ("nationality" | "birth_date" | "work_permit")[];
  cefr_levels: boolean;
  languages_first: boolean;
  max_pages: number;
  notes: string[];
  working_language_note: string | null;
}

export interface CVDocument {
  id: number;
  filename: string;
  mime_type: string;
  is_primary: boolean;
  created_at: string;
  analyzed: boolean;
  characters: number;
  text?: string;
  parsed?: {
    content: CVContent;
    missing_information: string[];
    ats_issues: string[];
    improvement_suggestions: string[];
    model: string;
  } | null;
  ats?: AtsReport;
}

export interface CVChange {
  id: number | "meta";
  status: "pending" | "accepted" | "rejected" | "info";
  section?: string;
  kind?: string;
  target?: string;
  original?: string;
  proposed?: string;
  reason?: string;
  alters_facts?: boolean;
  applied?: boolean;
  ats_keywords?: string[];
  keywords_missing_from_cv?: string[];
  country_conventions?: string[];
}

export interface CVVersion {
  id: number;
  title: string;
  template: string;
  /** Pays dont les usages s'appliquent à l'export (ISO-2). */
  country: string;
  country_label: string;
  origin: "profile" | "import" | "tailored";
  job_id: number | null;
  pending_changes: number;
  created_at: string;
  updated_at: string;
  content?: CVContent;
  changes?: CVChange[];
  ai_model?: string | null;
  ats?: AtsReport;
}

export interface CoverLetter {
  id: number;
  job_id: number | null;
  title: string;
  content: string;
  origin: "manual" | "ai";
  ai_model: string | null;
  updated_at: string;
  subject?: string;
  facts_to_verify?: string[];
}

export interface Contact {
  id: number;
  job_id: number | null;
  company: string | null;
  kind: "person" | "hr_email" | "careers_page" | "linkedin_search";
  name: string | null;
  role: string | null;
  email: string | null;
  url: string | null;
  source_label: string;
  source_url: string | null;
  confidence: "high" | "medium" | "low";
  origin: "posting" | "derived" | "ai_search";
}

export interface Notification {
  id: number;
  kind: "match" | "followup" | "agent" | "system";
  title: string;
  body: string;
  link: string | null;
  read: boolean;
  created_at: string;
}

export interface Profile {
  headline: string;
  summary: string;
  location: string;
  phone: string;
  linkedin_url: string;
  skills: string[];
  experiences: Record<string, string>[];
  education: Record<string, string>[];
  certifications: string[];
  languages: { name: string; level: string }[];
  /** Projets académiques ou personnels ; description : une ligne = une puce, **mot** en gras. */
  projects: { title: string; organization: string; start: string; end: string; description: string }[];
  skill_groups: SkillGroup[];
  qualities: string[];
  /** Affichées sur le CV uniquement dans les pays où c'est l'usage (jamais en France). */
  nationality: string;
  birth_date: string;
  work_permit: string;
}

export interface CountryRule {
  code: string;
  label: string;
  contracts: string[];
  min_salary_eur: number | null;
  priority: number;
}

export interface Criteria {
  target_roles: string[];
  search_keywords: string[];
  excluded_keywords: string[];
  countries: CountryRule[];
  experience_min_years: number;
  experience_max_years: number;
  weights: Record<string, number>;
  enabled_sources: Record<string, boolean>;
  ats_boards: Record<string, string[]>;
  alert_min_score: number;
  email_alerts: boolean;
  auto_collect: boolean;
}

export interface SourceInfo {
  key: string;
  label: string;
  description: string;
  homepage: string;
  requires_credentials: boolean;
  uses_boards: boolean;
  enabled: boolean;
  available: boolean;
  availability_reason: string;
  boards: string[] | null;
  job_count: number;
  last_run: { status: string; fetched: number; created: number; message: string | null; at: string } | null;
}

export interface MarketOverview {
  countries: {
    code: string;
    label: string;
    min_salary_eur: number | null;
    offers: number;
    offers_with_salary: number;
    salary: { min: number; median: number; max: number } | null;
    price_levels: Record<string, number> | null;
    purchasing_power_estimate: number | null;
  }[];
  reference_country: string | null;
  price_data: { year: string; categories: Record<string, string>; source_url: string; fetched_at: string } | null;
  fx: { date: string; rates: Record<string, number>; source_url: string } | null;
  official_resources: { country: string; label: string; url: string }[];
  notes: string[];
}

export interface Reputation {
  available: boolean;
  overview: string;
  statements?: { nature: "fait_verifie" | "opinion" | "estimation"; statement: string; source_url: string }[];
  working_conditions?: { nature: "fait_verifie" | "opinion" | "estimation"; statement: string; source_url: string }[];
  caveats?: string[];
  sources: { url: string; title: string }[];
  model?: string;
  created_at: string;
}

export interface Conversation {
  id: number;
  title: string;
  job_id: number | null;
  updated_at: string;
  messages?: { id: number; role: "user" | "assistant"; text: string; created_at: string }[];
}
