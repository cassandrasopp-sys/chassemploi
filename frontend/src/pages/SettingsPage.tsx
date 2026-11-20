/**
 * Paramètres : profil, critères, sources, agent, compte.
 *
 * Profil et critères sont édités dans un brouillon local ; la barre « Modifications non
 * enregistrées » n'apparaît que si le brouillon diffère des données du serveur. Enregistrer
 * déclenche un recalcul immédiat des filtres et des scores (`/agent/rescore`), puis invalide
 * les listes d'offres. L'onglet Sources montre l'état réel de chaque connecteur et la liste
 * des sites sans accès automatisé. L'onglet Compte porte l'export et la suppression RGPD.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, Download, ExternalLink, Link2, Play, Plus, RefreshCw, Trash2 } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { ErrorState, PageHeader, TagInput } from "@/components/ui/feedback";
import { Dialog, Switch, Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/overlays";
import { Badge, Button, Card, CardHeader, Field, Input, Select, Skeleton, Textarea } from "@/components/ui/primitives";
import { api, ApiError } from "@/lib/api";
import { useAgentStatus, useMe, useRunAgent } from "@/lib/hooks";
import type { CountryRule, Criteria, Profile, SkillGroup, SourceInfo, TaskRun } from "@/lib/types";
import { CONTRACT_LABELS, COUNTRY_LABELS, formatDateTime, formatRelative, sourceLabel } from "@/lib/utils";

const WEIGHT_LABELS: Record<string, string> = {
  skills: "Compétences techniques",
  experience: "Expérience",
  role: "Métier et missions",
  languages: "Langues",
  contract_location: "Contrat et localisation",
  salary: "Salaire",
};
const RUN_TONES = { success: "success", partial: "warning", error: "danger", interrupted: "warning", running: "primary" } as const;
const RUN_LABELS = { success: "Réussie", partial: "Partielle", error: "Échec", interrupted: "Interrompue", running: "En cours" } as const;
const LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2", "natif"];

function Section({ title, description, children }: { title: string; description?: string; children: ReactNode }) {
  return (
    <Card>
      <CardHeader title={title} description={description} />
      <div className="space-y-4 px-5 pt-4 pb-5">{children}</div>
    </Card>
  );
}

function SaveBar({ dirty, saving, onSave }: { dirty: boolean; saving: boolean; onSave: () => void }) {
  if (!dirty) return null;
  return (
    <div className="glass sticky bottom-20 z-30 flex items-center justify-between gap-3 rounded-2xl border border-primary/40 px-4 py-3 shadow-2xl md:bottom-4">
      <p className="text-sm">Modifications non enregistrées</p>
      <Button loading={saving} onClick={onSave}>
        Enregistrer
      </Button>
    </div>
  );
}

/* ------------------------------------------------------------------ Profil */

function ProfileTab() {
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ["profile"], queryFn: () => api.get<Profile>("/profile") });
  const [draft, setDraft] = useState<Profile | null>(null);
  useEffect(() => {
    if (query.data) setDraft(query.data);
  }, [query.data]);
  const save = useMutation({
    mutationFn: async (profile: Profile) => {
      // updated_at est calculé par le serveur : retiré de l'envoi (undefined n'est pas sérialisé).
      const saved = await api.put<Profile>("/profile", { ...profile, updated_at: undefined });
      await api.post("/agent/rescore");
      return saved;
    },
    onSuccess: (saved) => {
      queryClient.setQueryData(["profile"], saved);
      for (const key of ["jobs", "dashboard", "job"]) queryClient.invalidateQueries({ queryKey: [key] });
      toast.success("Profil enregistré", { description: "Les scores de compatibilité ont été recalculés." });
    },
    onError: (e: ApiError) => toast.error(e.message),
  });
  if (query.error) return <ErrorState error={query.error} onRetry={() => query.refetch()} />;
  if (!draft) return <Skeleton className="h-96 w-full rounded-2xl" />;
  const set = <K extends keyof Profile>(key: K, value: Profile[K]) => setDraft({ ...draft, [key]: value });
  const setItem = (key: "experiences" | "education", index: number, field: string, value: string) =>
    set(
      key,
      draft[key].map((item, i) => (i === index ? { ...item, [field]: value } : item)),
    );
  const setProject = (index: number, field: keyof Profile["projects"][number], value: string) =>
    set(
      "projects",
      draft.projects.map((item, i) => (i === index ? { ...item, [field]: value } : item)),
    );
  const setGroup = (index: number, value: Partial<SkillGroup>) =>
    set(
      "skill_groups",
      draft.skill_groups.map((group, i) => (i === index ? { ...group, ...value } : group)),
    );
  const dirty = JSON.stringify(draft) !== JSON.stringify(query.data);

  return (
    <div className="space-y-5">
      <Section title="Identité professionnelle" description="Ces informations alimentent le score, les CV et les lettres. Rien n'y est ajouté automatiquement.">
        <Field label="Titre" htmlFor="p-headline">
          <Input id="p-headline" value={draft.headline} onChange={(e) => set("headline", e.target.value)} />
        </Field>
        <Field label="Résumé" htmlFor="p-summary">
          <Textarea id="p-summary" rows={3} value={draft.summary} onChange={(e) => set("summary", e.target.value)} />
        </Field>
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Ville" htmlFor="p-location">
            <Input id="p-location" value={draft.location} onChange={(e) => set("location", e.target.value)} />
          </Field>
          <Field label="Téléphone" htmlFor="p-phone">
            <Input id="p-phone" type="tel" value={draft.phone} onChange={(e) => set("phone", e.target.value)} />
          </Field>
          <Field label="Profil LinkedIn" htmlFor="p-linkedin">
            <Input id="p-linkedin" type="url" value={draft.linkedin_url} onChange={(e) => set("linkedin_url", e.target.value)} />
          </Field>
        </div>
      </Section>

      <Section title="Compétences et certifications" description="Entrée ou virgule pour ajouter.">
        <Field label="Compétences" htmlFor="p-skills">
          <TagInput id="p-skills" value={draft.skills} onChange={(v) => set("skills", v)} placeholder="Power BI, SQL…" />
        </Field>
        <Field label="Certifications obtenues" htmlFor="p-certs" hint="Uniquement celles que vous détenez réellement.">
          <TagInput id="p-certs" value={draft.certifications} onChange={(v) => set("certifications", v)} placeholder="PL-900…" />
        </Field>
        <Field label="Qualités" htmlFor="p-qualities" hint="Affichées sur le CV séparées par « | ».">
          <TagInput id="p-qualities" value={draft.qualities} onChange={(v) => set("qualities", v)} placeholder="Rigueur, Autonomie…" />
        </Field>
      </Section>

      <Section
        title="Compétences par catégorie"
        description="Présentation du CV : « Langages : Python, PHP ». Si vous en créez, elles remplacent la liste simple sur le CV ; elles comptent aussi dans le score."
      >
        {draft.skill_groups.map((group, i) => (
          <div key={i} className="grid gap-2 rounded-xl border border-line p-3 sm:grid-cols-[11rem_1fr_auto] sm:items-start">
            <Input aria-label="Catégorie" placeholder="Catégorie (ex. Langages)" value={group.label} onChange={(e) => setGroup(i, { label: e.target.value })} />
            <TagInput id={`p-group-${i}`} value={group.items} onChange={(items) => setGroup(i, { items })} placeholder="Python, PHP…" />
            <Button
              variant="ghost"
              size="icon"
              aria-label="Retirer la catégorie"
              onClick={() =>
                set(
                  "skill_groups",
                  draft.skill_groups.filter((_, j) => j !== i),
                )
              }
            >
              <Trash2 className="h-4 w-4" />
            </Button>
          </div>
        ))}
        <Button variant="secondary" size="sm" onClick={() => set("skill_groups", [...draft.skill_groups, { label: "", items: [] }])}>
          <Plus className="h-3.5 w-3.5" aria-hidden /> Ajouter une catégorie
        </Button>
      </Section>

      <Section title="Langues">
        {draft.languages.map((lang, i) => (
          <div key={i} className="flex gap-2">
            <Input
              aria-label="Langue"
              value={lang.name}
              onChange={(e) =>
                set(
                  "languages",
                  draft.languages.map((l, j) => (j === i ? { ...l, name: e.target.value } : l)),
                )
              }
            />
            <Select
              aria-label="Niveau"
              className="w-32"
              value={lang.level}
              onChange={(e) =>
                set(
                  "languages",
                  draft.languages.map((l, j) => (j === i ? { ...l, level: e.target.value } : l)),
                )
              }
            >
              {!LEVELS.includes(lang.level) && <option value={lang.level}>{lang.level}</option>}
              {LEVELS.map((level) => (
                <option key={level} value={level}>
                  {level}
                </option>
              ))}
            </Select>
            <Button
              variant="ghost"
              size="icon"
              aria-label="Retirer la langue"
              onClick={() =>
                set(
                  "languages",
                  draft.languages.filter((_, j) => j !== i),
                )
              }
            >
              <Trash2 className="h-4 w-4" />
            </Button>
          </div>
        ))}
        <Button variant="secondary" size="sm" onClick={() => set("languages", [...draft.languages, { name: "", level: "B1" }])}>
          <Plus className="h-3.5 w-3.5" aria-hidden /> Ajouter une langue
        </Button>
      </Section>

      <Section title="Expériences">
        {draft.experiences.map((exp, i) => (
          <div key={i} className="space-y-3 rounded-xl border border-line p-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <Input
                aria-label="Intitulé"
                placeholder="Intitulé"
                value={exp.title ?? ""}
                onChange={(e) => setItem("experiences", i, "title", e.target.value)}
              />
              <Input
                aria-label="Entreprise"
                placeholder="Entreprise"
                value={exp.company ?? ""}
                onChange={(e) => setItem("experiences", i, "company", e.target.value)}
              />
              <Input
                aria-label="Début"
                placeholder="Début (ex. 09/2023)"
                value={exp.start ?? ""}
                onChange={(e) => setItem("experiences", i, "start", e.target.value)}
              />
              <Input
                aria-label="Fin"
                placeholder="Fin (ex. 08/2026)"
                value={exp.end ?? ""}
                onChange={(e) => setItem("experiences", i, "end", e.target.value)}
              />
            </div>
            <Textarea
              aria-label="Description"
              placeholder="Réalisations — une par ligne, **mot** pour le mettre en gras"
              rows={3}
              value={exp.description ?? ""}
              onChange={(e) => setItem("experiences", i, "description", e.target.value)}
            />
            <Button
              variant="ghost"
              size="sm"
              onClick={() =>
                set(
                  "experiences",
                  draft.experiences.filter((_, j) => j !== i),
                )
              }
            >
              <Trash2 className="h-3.5 w-3.5" aria-hidden /> Retirer
            </Button>
          </div>
        ))}
        <Button
          variant="secondary"
          size="sm"
          onClick={() => set("experiences", [...draft.experiences, { title: "", company: "", location: "", start: "", end: "", description: "" }])}
        >
          <Plus className="h-3.5 w-3.5" aria-hidden /> Ajouter une expérience
        </Button>
      </Section>

      <Section title="Projets" description="Projets académiques ou personnels. Sur le CV, ils rejoignent la rubrique « Expérience et projets », triés par date.">
        {draft.projects.map((project, i) => (
          <div key={i} className="space-y-3 rounded-xl border border-line p-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <Input aria-label="Nom du projet" placeholder="Nom du projet" value={project.title} onChange={(e) => setProject(i, "title", e.target.value)} />
              <Input
                aria-label="Cadre du projet"
                placeholder="Cadre (école, association…)"
                value={project.organization}
                onChange={(e) => setProject(i, "organization", e.target.value)}
              />
              <Input aria-label="Début" placeholder="Début (ex. 2025)" value={project.start} onChange={(e) => setProject(i, "start", e.target.value)} />
              <Input aria-label="Fin" placeholder="Fin (ex. Présent)" value={project.end} onChange={(e) => setProject(i, "end", e.target.value)} />
            </div>
            <Textarea
              aria-label="Description du projet"
              placeholder="Réalisations — une par ligne, **mot** pour le mettre en gras"
              rows={4}
              value={project.description}
              onChange={(e) => setProject(i, "description", e.target.value)}
            />
            <Button
              variant="ghost"
              size="sm"
              onClick={() =>
                set(
                  "projects",
                  draft.projects.filter((_, j) => j !== i),
                )
              }
            >
              <Trash2 className="h-3.5 w-3.5" aria-hidden /> Retirer
            </Button>
          </div>
        ))}
        <Button
          variant="secondary"
          size="sm"
          onClick={() => set("projects", [...draft.projects, { title: "", organization: "", start: "", end: "", description: "" }])}
        >
          <Plus className="h-3.5 w-3.5" aria-hidden /> Ajouter un projet
        </Button>
      </Section>

      <Section title="Formation">
        {draft.education.map((edu, i) => (
          <div key={i} className="grid gap-3 rounded-xl border border-line p-3 sm:grid-cols-[1fr_1fr_7rem_7rem_auto]">
            <Input aria-label="Diplôme" placeholder="Diplôme" value={edu.degree ?? ""} onChange={(e) => setItem("education", i, "degree", e.target.value)} />
            <Input aria-label="École" placeholder="École" value={edu.school ?? ""} onChange={(e) => setItem("education", i, "school", e.target.value)} />
            <Input aria-label="Début" placeholder="Début" value={edu.start ?? ""} onChange={(e) => setItem("education", i, "start", e.target.value)} />
            <Input aria-label="Fin" placeholder="Fin" value={edu.end ?? ""} onChange={(e) => setItem("education", i, "end", e.target.value)} />
            <Button
              variant="ghost"
              size="icon"
              aria-label="Retirer la formation"
              onClick={() =>
                set(
                  "education",
                  draft.education.filter((_, j) => j !== i),
                )
              }
            >
              <Trash2 className="h-4 w-4" />
            </Button>
          </div>
        ))}
        <Button
          variant="secondary"
          size="sm"
          onClick={() => set("education", [...draft.education, { degree: "", school: "", start: "", end: "", description: "" }])}
        >
          <Plus className="h-3.5 w-3.5" aria-hidden /> Ajouter une formation
        </Button>
      </Section>
      <Section
        title="Informations personnelles (facultatives)"
        description="Jamais affichées sur un CV pour la France. Elles n'apparaissent que pour les pays où c'est l'usage (Suisse, Luxembourg, Belgique), et seulement si vous les remplissez."
      >
        <div className="grid gap-4 sm:grid-cols-3">
          <Field label="Nationalité" htmlFor="p-nationality">
            <Input id="p-nationality" value={draft.nationality} onChange={(e) => set("nationality", e.target.value)} />
          </Field>
          <Field label="Date de naissance" htmlFor="p-birth" hint="Usage suisse uniquement.">
            <Input id="p-birth" placeholder="jj/mm/aaaa" value={draft.birth_date} onChange={(e) => set("birth_date", e.target.value)} />
          </Field>
          <Field label="Autorisation de travail" htmlFor="p-permit" hint="Ex. citoyenne UE, permis B.">
            <Input id="p-permit" value={draft.work_permit} onChange={(e) => set("work_permit", e.target.value)} />
          </Field>
        </div>
      </Section>
      <SaveBar dirty={dirty} saving={save.isPending} onSave={() => save.mutate(draft)} />
    </div>
  );
}

/* ------------------------------------------------------------------ Critères et sources (même ressource) */

function useCriteria() {
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ["criteria"], queryFn: () => api.get<Criteria>("/criteria") });
  const [draft, setDraft] = useState<Criteria | null>(null);
  useEffect(() => {
    if (query.data) setDraft(query.data);
  }, [query.data]);
  const save = useMutation({
    mutationFn: async (criteria: Criteria) => {
      const body = { ...criteria } as Record<string, unknown>;
      delete body.updated_at;
      const saved = await api.put<Criteria>("/criteria", body);
      await api.post("/agent/rescore");
      return saved;
    },
    onSuccess: (saved) => {
      queryClient.setQueryData(["criteria"], saved);
      for (const key of ["jobs", "dashboard", "job", "sources", "facets", "market"]) queryClient.invalidateQueries({ queryKey: [key] });
      toast.success("Paramètres enregistrés", { description: "Filtres et scores recalculés." });
    },
    onError: (e: ApiError) => toast.error(e.message),
  });
  return { query, draft, setDraft, save, dirty: !!draft && JSON.stringify(draft) !== JSON.stringify(query.data) };
}

function CriteriaTab() {
  const { query, draft, setDraft, save, dirty } = useCriteria();
  if (query.error) return <ErrorState error={query.error} onRetry={() => query.refetch()} />;
  if (!draft) return <Skeleton className="h-96 w-full rounded-2xl" />;
  const set = <K extends keyof Criteria>(key: K, value: Criteria[K]) => setDraft({ ...draft, [key]: value });
  const setCountry = (index: number, patch: Partial<CountryRule>) =>
    set(
      "countries",
      draft.countries.map((c, i) => (i === index ? { ...c, ...patch } : c)),
    );
  const totalWeight = Object.values(draft.weights).reduce((a, b) => a + b, 0);
  const available = Object.keys(COUNTRY_LABELS).filter((code) => !draft.countries.some((c) => c.code === code));

  return (
    <div className="space-y-5">
      <Section
        title="Pays, contrats et salaires"
        description="Contraintes impératives : appliquées avant tout calcul de score. Une offre qui ne les respecte pas est écartée, avec le motif."
      >
        {draft.countries.map((country, i) => (
          <div key={country.code} className="grid gap-3 rounded-xl border border-line p-3 lg:grid-cols-[9rem_1fr_11rem_9rem_auto] lg:items-end">
            <p className="font-semibold lg:pb-2.5">{country.label}</p>
            <fieldset>
              <legend className="mb-1.5 text-xs font-medium text-muted">Contrats acceptés</legend>
              <div className="flex flex-wrap gap-x-4 gap-y-1.5">
                {Object.entries(CONTRACT_LABELS).map(([key, label]) => (
                  <label key={key} className="flex items-center gap-1.5 text-sm">
                    <input
                      type="checkbox"
                      className="h-4 w-4 accent-[var(--primary)]"
                      checked={country.contracts.includes(key)}
                      onChange={(e) =>
                        setCountry(i, { contracts: e.target.checked ? [...country.contracts, key] : country.contracts.filter((c) => c !== key) })
                      }
                    />
                    {label}
                  </label>
                ))}
              </div>
            </fieldset>
            <Field label="Salaire min. (€ brut/an)" htmlFor={`c-sal-${country.code}`}>
              <Input
                id={`c-sal-${country.code}`}
                type="number"
                min={0}
                step={1000}
                placeholder="Aucun seuil"
                value={country.min_salary_eur ?? ""}
                onChange={(e) => setCountry(i, { min_salary_eur: e.target.value ? Number(e.target.value) : null })}
              />
            </Field>
            <Field label="Priorité" htmlFor={`c-prio-${country.code}`}>
              <Select id={`c-prio-${country.code}`} value={country.priority} onChange={(e) => setCountry(i, { priority: Number(e.target.value) })}>
                <option value={1}>Prioritaire</option>
                <option value={2}>Secondaire</option>
              </Select>
            </Field>
            <Button
              variant="ghost"
              size="icon"
              aria-label={`Retirer ${country.label}`}
              disabled={draft.countries.length <= 1}
              onClick={() =>
                set(
                  "countries",
                  draft.countries.filter((_, j) => j !== i),
                )
              }
            >
              <Trash2 className="h-4 w-4" />
            </Button>
          </div>
        ))}
        {!!available.length && (
          <Select
            aria-label="Ajouter un pays"
            className="w-auto"
            value=""
            onChange={(e) =>
              e.target.value &&
              set("countries", [
                ...draft.countries,
                { code: e.target.value, label: COUNTRY_LABELS[e.target.value], contracts: ["cdi"], min_salary_eur: null, priority: 2 },
              ])
            }
          >
            <option value="">+ Ajouter un pays</option>
            {available.map((code) => (
              <option key={code} value={code}>
                {COUNTRY_LABELS[code]}
              </option>
            ))}
          </Select>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Expérience minimale acceptée (années)" htmlFor="c-exp-min">
            <Input
              id="c-exp-min"
              type="number"
              min={0}
              max={40}
              value={draft.experience_min_years}
              onChange={(e) => set("experience_min_years", Number(e.target.value))}
            />
          </Field>
          <Field
            label="Expérience maximale acceptée (années)"
            htmlFor="c-exp-max"
            hint="Seule une exigence chiffrée supérieure exclut l'offre ; une formulation vague ne l'exclut jamais."
          >
            <Input
              id="c-exp-max"
              type="number"
              min={0}
              max={40}
              value={draft.experience_max_years}
              onChange={(e) => set("experience_max_years", Number(e.target.value))}
            />
          </Field>
        </div>
      </Section>

      <Section title="Métiers" description="Les métiers visés orientent le score ; les mots-clés de recherche sont envoyés aux sources.">
        <Field label="Métiers visés" htmlFor="c-roles">
          <TagInput id="c-roles" value={draft.target_roles} onChange={(v) => set("target_roles", v)} />
        </Field>
        <Field label="Mots-clés de recherche" htmlFor="c-keywords" hint="Une requête par mot-clé sur France Travail, Adzuna et Le Forem.">
          <TagInput id="c-keywords" value={draft.search_keywords} onChange={(v) => set("search_keywords", v)} />
        </Field>
        <Field label="Intitulés exclus" htmlFor="c-excluded" hint="Une offre dont l'intitulé contient l'un de ces termes est écartée.">
          <TagInput id="c-excluded" value={draft.excluded_keywords} onChange={(v) => set("excluded_keywords", v)} />
        </Field>
      </Section>

      <Section title="Pondération du score" description={`Total actuel : ${totalWeight}. Les poids sont renormalisés automatiquement.`}>
        {Object.entries(WEIGHT_LABELS).map(([key, label]) => (
          <div key={key} className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 sm:grid-cols-[14rem_1fr_3.5rem]">
            <label htmlFor={`w-${key}`} className="text-sm font-medium">
              {label}
            </label>
            <input
              id={`w-${key}`}
              type="range"
              min={0}
              max={60}
              step={5}
              value={draft.weights[key] ?? 0}
              onChange={(e) => set("weights", { ...draft.weights, [key]: Number(e.target.value) })}
              className="col-span-2 accent-[var(--primary)] sm:col-span-1"
            />
            <span className="text-right text-sm tabular-nums max-sm:col-start-2 max-sm:row-start-1">
              {totalWeight ? Math.round(((draft.weights[key] ?? 0) / totalWeight) * 100) : 0} %
            </span>
          </div>
        ))}
      </Section>

      <Section title="Alertes">
        <Field
          label={`Seuil d'alerte : score ≥ ${draft.alert_min_score}`}
          htmlFor="c-alert"
          hint="Une notification est créée pour chaque nouvelle offre conforme atteignant ce score."
        >
          <input
            id="c-alert"
            type="range"
            min={40}
            max={95}
            step={5}
            value={draft.alert_min_score}
            onChange={(e) => set("alert_min_score", Number(e.target.value))}
            className="w-full accent-[var(--primary)]"
          />
        </Field>
        <div className="flex items-center justify-between gap-4">
          <div>
            <p className="text-sm font-medium">Alertes par email</p>
            <p className="text-xs text-muted">Nécessite un serveur SMTP configuré côté serveur.</p>
          </div>
          <Switch label="Alertes par email" checked={draft.email_alerts} onCheckedChange={(v) => set("email_alerts", v)} />
        </div>
        <div className="flex items-center justify-between gap-4">
          <div>
            <p className="text-sm font-medium">Collecte automatique</p>
            <p className="text-xs text-muted">Le worker planifié lance l'agent même lorsque votre ordinateur est éteint.</p>
          </div>
          <Switch label="Collecte automatique" checked={draft.auto_collect} onCheckedChange={(v) => set("auto_collect", v)} />
        </div>
      </Section>
      <SaveBar dirty={dirty} saving={save.isPending} onSave={() => save.mutate(draft)} />
    </div>
  );
}

function SourcesTab() {
  const { draft, setDraft, save, dirty } = useCriteria();
  const sources = useQuery({
    queryKey: ["sources"],
    queryFn: () => api.get<{ connectors: SourceInfo[]; unavailable: { key: string; label: string; reason: string }[] }>("/sources"),
  });
  if (sources.error) return <ErrorState error={sources.error} onRetry={() => sources.refetch()} />;
  if (!draft || !sources.data) return <Skeleton className="h-96 w-full rounded-2xl" />;
  return (
    <div className="space-y-5">
      <Section
        title="Sources connectées"
        description="Uniquement des API officielles ou des données ouvertes. Une source non configurée est ignorée — jamais remplacée par des données fictives."
      >
        {sources.data.connectors.map((source) => {
          const enabled = !!draft.enabled_sources[source.key];
          return (
            <div key={source.key} className="rounded-xl border border-line p-4">
              <div className="flex items-start justify-between gap-4">
                <div className="min-w-0">
                  <p className="flex flex-wrap items-center gap-2 text-sm font-semibold">
                    {source.label}
                    <Badge tone={source.available ? "success" : source.requires_credentials ? "warning" : "neutral"}>
                      {source.available ? "Opérationnelle" : source.requires_credentials ? "Identifiants requis" : "Non disponible"}
                    </Badge>
                    <span className="text-xs font-normal text-muted">{source.job_count} offre(s) en base</span>
                  </p>
                  <p className="mt-1 text-sm text-muted">{source.description}</p>
                  <p className="mt-1 text-xs text-muted">
                    {source.availability_reason}{" "}
                    <a
                      href={source.homepage}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-primary-text hover:underline"
                    >
                      Documentation <ExternalLink className="h-3 w-3" aria-hidden />
                    </a>
                  </p>
                  {source.last_run && (
                    <p className="mt-1 text-xs text-muted">
                      Dernière collecte {formatRelative(source.last_run.at)} :{" "}
                      {source.last_run.status === "success"
                        ? `${source.last_run.fetched} lue(s), ${source.last_run.created} nouvelle(s)`
                        : (source.last_run.message ?? source.last_run.status)}
                    </p>
                  )}
                </div>
                <Switch
                  label={`Activer ${source.label}`}
                  checked={enabled}
                  onCheckedChange={(v) => setDraft({ ...draft, enabled_sources: { ...draft.enabled_sources, [source.key]: v } })}
                />
              </div>
              {source.uses_boards && (
                <Field
                  label="Entreprises suivies (identifiant de leur page carrière)"
                  htmlFor={`b-${source.key}`}
                  className="mt-3"
                  hint="Identifiant visible dans l'URL de la page carrière de l'entreprise."
                >
                  <TagInput
                    id={`b-${source.key}`}
                    value={draft.ats_boards[source.key] ?? []}
                    onChange={(v) => setDraft({ ...draft, ats_boards: { ...draft.ats_boards, [source.key]: v } })}
                    placeholder="ex. nom-entreprise"
                  />
                </Field>
              )}
            </div>
          );
        })}
      </Section>
      <Section
        title="Sources étudiées, non intégrées"
        description="Ces sites n'offrent pas d'accès automatisé autorisé. Leurs offres peuvent être ajoutées à la main depuis « Explorer les offres »."
      >
        <ul className="divide-y divide-line">
          {sources.data.unavailable.map((s) => (
            <li key={s.key} className="py-3 first:pt-0 last:pb-0">
              <p className="flex items-center gap-2 text-sm font-medium">
                <Link2 className="h-3.5 w-3.5 text-muted" aria-hidden />
                {s.label}
              </p>
              <p className="mt-0.5 text-sm text-muted">{s.reason}</p>
            </li>
          ))}
        </ul>
      </Section>
      <SaveBar dirty={dirty} saving={save.isPending} onSave={() => save.mutate(draft)} />
    </div>
  );
}

/* ------------------------------------------------------------------ Agent */

function AgentTab() {
  const { data: status } = useAgentStatus();
  const queryClient = useQueryClient();
  const runAgent = useRunAgent();
  const runs = useQuery({
    queryKey: ["agent-runs"],
    queryFn: () => api.get<TaskRun[]>("/agent/runs"),
    refetchInterval: status?.state === "running" ? 4000 : false,
  });
  const checkLinks = useMutation({
    mutationFn: () => api.post("/agent/check-links"),
    onSuccess: () => {
      toast.info("Vérification des liens lancée");
      queryClient.invalidateQueries({ queryKey: ["agent-runs"] });
    },
    onError: (e: ApiError) => toast.error(e.message),
  });
  return (
    <div className="space-y-5">
      <Section title="État de l'agent">
        <dl className="grid gap-3 text-sm sm:grid-cols-2">
          <div className="rounded-xl border border-line p-3">
            <dt className="text-xs text-muted">Analyse sémantique</dt>
            <dd className="mt-0.5 font-medium">{status?.ai_configured ? `Claude — ${status.ai_model}` : "Non configurée : score heuristique uniquement"}</dd>
          </div>
          <div className="rounded-xl border border-line p-3">
            <dt className="text-xs text-muted">Worker planifié</dt>
            <dd className="mt-0.5 font-medium">
              {status?.worker_alive
                ? `Actif — collecte toutes les ${status.collect_interval_hours} h${status.next_scheduled_run ? `, prochaine ${formatDateTime(status.next_scheduled_run)}` : ""}`
                : "Non détecté : lancez le processus worker pour les collectes automatiques"}
            </dd>
          </div>
        </dl>
        <div className="flex flex-wrap gap-2">
          <Button loading={runAgent.isPending} disabled={status?.state === "running"} onClick={() => runAgent.mutate({})}>
            <Play className="h-4 w-4" aria-hidden /> Lancer une collecte
          </Button>
          <Button variant="secondary" loading={checkLinks.isPending} onClick={() => checkLinks.mutate()}>
            <RefreshCw className="h-4 w-4" aria-hidden /> Vérifier les liens des offres
          </Button>
        </div>
      </Section>
      <Section title="Historique des exécutions" description="Chaque exécution conserve ses statistiques, source par source.">
        {runs.isLoading ? (
          <Skeleton className="h-40 w-full" />
        ) : !runs.data?.length ? (
          <p className="py-6 text-center text-sm text-muted">Aucune exécution pour l'instant.</p>
        ) : (
          <ul className="space-y-2">
            {runs.data.map((run) => (
              <li key={run.id}>
                <details className="rounded-xl border border-line">
                  <summary className="flex flex-wrap items-center gap-2 px-3 py-2.5 text-sm">
                    <Bot className="h-4 w-4 text-primary-text" aria-hidden />
                    <span className="font-medium">{run.kind === "link_check" ? "Vérification des liens" : "Collecte et analyse"}</span>
                    <Badge tone={RUN_TONES[run.status]}>{RUN_LABELS[run.status]}</Badge>
                    <span className="ml-auto text-xs text-muted">
                      {formatDateTime(run.started_at)} · {run.trigger === "scheduled" ? "planifiée" : "manuelle"}
                    </span>
                  </summary>
                  <div className="border-t border-line px-3 py-3 text-sm">
                    {run.status === "running" && <p className="mb-2 text-primary-text">{run.step}…</p>}
                    {run.error && <p className="mb-2 rounded-lg bg-warning/10 p-2 text-xs text-warning">{run.error}</p>}
                    {!!run.sources?.length && (
                      <div className="overflow-x-auto">
                        <table className="w-full text-left text-xs">
                          <thead className="text-muted">
                            <tr>
                              <th className="py-1 pr-3 font-medium">Source</th>
                              <th className="pr-3 font-medium">État</th>
                              <th className="pr-3 font-medium">Lues</th>
                              <th className="pr-3 font-medium">Nouvelles</th>
                              <th className="pr-3 font-medium">Mises à jour</th>
                              <th className="pr-3 font-medium">Hors périmètre</th>
                              <th className="pr-3 font-medium">Doublons</th>
                              <th className="font-medium">Durée</th>
                            </tr>
                          </thead>
                          <tbody>
                            {run.sources.map((s) => (
                              <tr key={s.source} className="border-t border-line">
                                <td className="py-1.5 pr-3 font-medium">{sourceLabel(s.source)}</td>
                                <td className="pr-3">{s.status === "success" ? "OK" : s.status === "skipped" ? "Ignorée" : "Erreur"}</td>
                                <td className="pr-3 tabular-nums">{s.fetched}</td>
                                <td className="pr-3 tabular-nums">{s.created}</td>
                                <td className="pr-3 tabular-nums">{s.updated}</td>
                                <td className="pr-3 tabular-nums">{s.filtered_out}</td>
                                <td className="pr-3 tabular-nums">{s.duplicates}</td>
                                <td className="tabular-nums">{(s.duration_ms / 1000).toFixed(1)} s</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                        {run.sources
                          .filter((s) => s.message)
                          .map((s) => (
                            <p key={s.source} className="mt-1.5 text-xs text-muted">
                              {sourceLabel(s.source)} : {s.message}
                            </p>
                          ))}
                      </div>
                    )}
                    {run.kind === "link_check" && run.status === "success" && (
                      <p className="text-xs text-muted">
                        {Number(run.stats.checked ?? 0)} lien(s) vérifié(s), {Number(run.stats.expired ?? 0)} offre(s) expirée(s),{" "}
                        {Number(run.stats.unreachable ?? 0)} injoignable(s).
                      </p>
                    )}
                  </div>
                </details>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}

/* ------------------------------------------------------------------ Compte */

function AccountTab() {
  const { data: me } = useMe();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [name, setName] = useState(me?.full_name ?? "");
  const [passwords, setPasswords] = useState({ current_password: "", new_password: "" });
  const [deleting, setDeleting] = useState(false);
  const [confirmPassword, setConfirmPassword] = useState("");
  const rename = useMutation({
    mutationFn: () => api.patch("/account", { full_name: name }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["me"] });
      toast.success("Nom mis à jour");
    },
    onError: (e: ApiError) => toast.error(e.message),
  });
  const changePassword = useMutation({
    mutationFn: () => api.post("/auth/password", passwords),
    onSuccess: () => {
      setPasswords({ current_password: "", new_password: "" });
      toast.success("Mot de passe modifié", { description: "Les autres sessions ont été déconnectées." });
    },
    onError: (e: ApiError) => toast.error(e.message),
  });
  const exportData = useMutation({
    mutationFn: () => api.get<unknown>("/account/export"),
    onSuccess: (data) => {
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
      Object.assign(document.createElement("a"), { href: url, download: "chassemploi-mes-donnees.json" }).click();
      URL.revokeObjectURL(url);
    },
    onError: (e: ApiError) => toast.error(e.message),
  });
  const deleteAccount = useMutation({
    mutationFn: () => api.delete("/account", { email: me?.email, password: confirmPassword }),
    onSuccess: () => {
      queryClient.clear();
      navigate("/connexion");
    },
    onError: (e: ApiError) => toast.error(e.message),
  });

  return (
    <div className="space-y-5">
      <Section title="Compte">
        <div className="grid gap-4 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
          <Field label="Nom complet" htmlFor="a-name">
            <Input id="a-name" value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          <Field label="Adresse email" htmlFor="a-email">
            <Input id="a-email" value={me?.email ?? ""} disabled />
          </Field>
          <Button variant="secondary" loading={rename.isPending} disabled={!name.trim() || name === me?.full_name} onClick={() => rename.mutate()}>
            Enregistrer
          </Button>
        </div>
      </Section>
      <Section title="Mot de passe">
        <div className="grid gap-4 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
          <Field label="Mot de passe actuel" htmlFor="a-current">
            <Input
              id="a-current"
              type="password"
              autoComplete="current-password"
              value={passwords.current_password}
              onChange={(e) => setPasswords({ ...passwords, current_password: e.target.value })}
            />
          </Field>
          <Field label="Nouveau mot de passe" htmlFor="a-new">
            <Input
              id="a-new"
              type="password"
              autoComplete="new-password"
              value={passwords.new_password}
              onChange={(e) => setPasswords({ ...passwords, new_password: e.target.value })}
            />
          </Field>
          <Button
            variant="secondary"
            loading={changePassword.isPending}
            disabled={!passwords.current_password || passwords.new_password.length < 10}
            onClick={() => changePassword.mutate()}
          >
            Modifier
          </Button>
        </div>
        <p className="text-xs text-muted">10 caractères minimum. Le changement déconnecte toutes les autres sessions.</p>
      </Section>
      <Section title="Mes données (RGPD)" description="Vous pouvez à tout moment récupérer ou effacer l'ensemble de vos données personnelles.">
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" loading={exportData.isPending} onClick={() => exportData.mutate()}>
            <Download className="h-4 w-4" aria-hidden /> Exporter mes données (JSON)
          </Button>
          <Button variant="danger" onClick={() => setDeleting(true)}>
            <Trash2 className="h-4 w-4" aria-hidden /> Supprimer mon compte
          </Button>
        </div>
      </Section>
      <Dialog
        open={deleting}
        onOpenChange={setDeleting}
        title="Supprimer définitivement mon compte"
        description="Profil, candidatures, CV, lettres, conversations et fichiers seront effacés. Cette action est irréversible."
        footer={
          <>
            <Button variant="ghost" onClick={() => setDeleting(false)}>
              Annuler
            </Button>
            <Button variant="danger" loading={deleteAccount.isPending} disabled={!confirmPassword} onClick={() => deleteAccount.mutate()}>
              Supprimer définitivement
            </Button>
          </>
        }
      >
        <Field label="Confirmez avec votre mot de passe" htmlFor="a-confirm">
          <Input id="a-confirm" type="password" autoComplete="current-password" value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} />
        </Field>
      </Dialog>
    </div>
  );
}

export default function SettingsPage() {
  const [params, setParams] = useSearchParams();
  const tab = params.get("onglet") ?? "profil";
  return (
    <>
      <PageHeader title="Paramètres" description="Profil, critères de recherche, sources d'offres, agent et compte." />
      <Tabs value={tab} onValueChange={(value) => setParams({ onglet: value }, { replace: true })}>
        <TabsList className="mb-5">
          <TabsTrigger value="profil">Profil</TabsTrigger>
          <TabsTrigger value="criteres">Critères</TabsTrigger>
          <TabsTrigger value="sources">Sources</TabsTrigger>
          <TabsTrigger value="agent">Agent</TabsTrigger>
          <TabsTrigger value="compte">Compte</TabsTrigger>
        </TabsList>
        <TabsContent value="profil">
          <ProfileTab />
        </TabsContent>
        <TabsContent value="criteres">
          <CriteriaTab />
        </TabsContent>
        <TabsContent value="sources">
          <SourcesTab />
        </TabsContent>
        <TabsContent value="agent">
          <AgentTab />
        </TabsContent>
        <TabsContent value="compte">
          <AccountTab />
        </TabsContent>
      </Tabs>
    </>
  );
}
