/**
 * Suivi des candidatures : tableau, Kanban, calendrier, et fiche détaillée en tiroir.
 *
 * Règle centrale : rien n'est envoyé par l'application. Passer une candidature à « Envoyée »
 * (sélecteur, bouton ou glisser-déposer) ouvre toujours `ConfirmSentDialog`, et l'envoi est
 * enregistré comme une déclaration de l'utilisatrice.
 *
 * L'URL porte l'état de la page : `id` (fiche ouverte), `vue` (kanban, calendrier), `filtre`
 * (a-terminer, relances : populations des compteurs de l'accueil, filtrées par le serveur) et
 * `statut` (liste de statuts, depuis « Ma progression »). Toute mutation invalide les caches
 * des candidatures, de l'accueil et de la progression.
 */
import { DndContext, PointerSensor, useDraggable, useDroppable, useSensor, useSensors, type DragEndEvent } from "@dnd-kit/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BriefcaseBusiness,
  CalendarDays,
  Check,
  ChevronLeft,
  ChevronRight,
  Copy,
  ExternalLink,
  KanbanSquare,
  Plus,
  Search,
  Send,
  ShieldCheck,
  Table2,
  Trash2,
} from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { EmptyState, ErrorState, ListSkeleton, PageHeader, StatCard } from "@/components/ui/feedback";
import { Dialog, Drawer, Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/overlays";
import { Badge, Button, Card, Field, Input, Select, Skeleton, Textarea } from "@/components/ui/primitives";
import { api, ApiError } from "@/lib/api";
import type { AppEvent, Application, ApplicationPackage, CalendarItem, CoverLetter, CVVersion } from "@/lib/types";
import { cn, countryLabel, formatDate, formatDateTime, STATUS_LABELS, toDateInput } from "@/lib/utils";

interface ListResponse {
  items: Application[];
  statuses: { key: string; label: string }[];
}
interface Stats {
  total: number;
  sent: number;
  response_rate: number | null;
  interviews: number;
  offers: number;
}

const STATUS_TONE: Record<string, "neutral" | "primary" | "success" | "warning" | "danger" | "info"> = {
  to_review: "neutral",
  favorite: "warning",
  preparing: "primary",
  ready: "info",
  sent: "primary",
  interview: "success",
  technical_test: "info",
  rejected: "danger",
  offer: "success",
  accepted: "success",
};
const EVENT_LABELS: Record<string, string> = { status: "Statut", note: "Note", interview: "Entretien", followup: "Relance", document: "Document" };

function useUpdateApplication() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...body }: { id: number } & Record<string, unknown>) => api.patch<Application>(`/applications/${id}`, body),
    onSuccess: () => {
      for (const key of ["applications", "application", "app-stats", "calendar", "home", "progress"]) queryClient.invalidateQueries({ queryKey: [key] });
    },
    onError: (error: ApiError) => toast.error(error.message),
  });
}

/** Passage au statut « Envoyée » : confirmation explicite obligatoire, jamais d'envoi automatique. */
function ConfirmSentDialog({ application, onClose }: { application: Application | null; onClose: () => void }) {
  const update = useUpdateApplication();
  return (
    <Dialog
      open={!!application}
      onOpenChange={(open) => !open && onClose()}
      title="Confirmer l'envoi de la candidature"
      description={application ? `${application.title}${application.company ? ` — ${application.company}` : ""}` : undefined}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Annuler
          </Button>
          <Button
            loading={update.isPending}
            onClick={() =>
              application &&
              update.mutate(
                { id: application.id, status: "sent", confirm_sent: true },
                {
                  onSuccess: () => {
                    toast.success("Candidature marquée comme envoyée");
                    onClose();
                  },
                },
              )
            }
          >
            <Check className="h-4 w-4" aria-hidden /> Oui, je l'ai envoyée
          </Button>
        </>
      }
    >
      <div className="flex gap-3 text-sm">
        <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0 text-primary-text" aria-hidden />
        <p className="leading-relaxed text-muted">
          ChassEmploi n'envoie aucune candidature à votre place. En confirmant, vous déclarez l'avoir <strong className="text-fg">vous-même soumise</strong> sur
          le site officiel de l'employeur. Elle sera enregistrée comme « envoi déclaré », sans accusé de réception technique.
        </p>
      </div>
    </Dialog>
  );
}

function NewApplicationDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const queryClient = useQueryClient();
  const [form, setForm] = useState({ title: "", company: "", url: "" });
  const create = useMutation({
    mutationFn: () => api.post<Application>("/applications", { ...form, company: form.company || null, url: form.url || null }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["applications"] });
      toast.success("Candidature créée");
      setForm({ title: "", company: "", url: "" });
      onOpenChange(false);
    },
    onError: (e: ApiError) => toast.error(e.message),
  });
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Nouvelle candidature"
      description="Pour une offre hors de ChassEmploi (candidature spontanée, cooptation…)."
      footer={
        <>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            Annuler
          </Button>
          <Button loading={create.isPending} disabled={!form.title.trim()} onClick={() => create.mutate()}>
            Créer
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <Field label="Intitulé du poste" htmlFor="na-title">
          <Input id="na-title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
        </Field>
        <Field label="Entreprise" htmlFor="na-company">
          <Input id="na-company" value={form.company} onChange={(e) => setForm({ ...form, company: e.target.value })} />
        </Field>
        <Field label="Lien de l'annonce ou du formulaire" htmlFor="na-url">
          <Input id="na-url" type="url" value={form.url} onChange={(e) => setForm({ ...form, url: e.target.value })} />
        </Field>
      </div>
    </Dialog>
  );
}

function ApplicationDrawer({ id, onClose, onAskSent }: { id: number | null; onClose: () => void; onAskSent: (a: Application) => void }) {
  const queryClient = useQueryClient();
  const update = useUpdateApplication();
  const { data: pack, isLoading } = useQuery({
    queryKey: ["application", id],
    queryFn: () => api.get<ApplicationPackage>(`/applications/${id}/package`),
    enabled: id !== null,
  });
  const versions = useQuery({ queryKey: ["cv-versions"], queryFn: () => api.get<CVVersion[]>("/cv/versions"), enabled: id !== null });
  const letters = useQuery({ queryKey: ["letters"], queryFn: () => api.get<CoverLetter[]>("/cv/letters"), enabled: id !== null });
  const [event, setEvent] = useState({ kind: "note", label: "", scheduled_for: "" });
  const [notes, setNotes] = useState<string | null>(null);
  const app = pack?.application;
  const refresh = () => {
    for (const key of ["application", "calendar", "applications"]) queryClient.invalidateQueries({ queryKey: [key] });
  };

  const addEvent = useMutation({
    mutationFn: () =>
      api.post(`/applications/${id}/events`, {
        kind: event.kind,
        label: event.label,
        scheduled_for: event.scheduled_for ? new Date(event.scheduled_for).toISOString() : null,
      }),
    onSuccess: () => {
      setEvent({ kind: "note", label: "", scheduled_for: "" });
      refresh();
    },
    onError: (e: ApiError) => toast.error(e.message),
  });
  const countryCv = useMutation({
    mutationFn: () => api.post<Application>(`/applications/${id}/country-cv`),
    onSuccess: () => {
      refresh();
      queryClient.invalidateQueries({ queryKey: ["cv-versions"] });
      toast.success(`CV prêt pour : ${pack?.country?.label ?? "le pays de l'offre"}`, {
        description: "Il reprend le contenu du CV choisi ; vérifiez l'aperçu dans CV Studio avant d'envoyer.",
      });
    },
    onError: (e: ApiError) => toast.error(e.message),
  });
  const toggleEvent = useMutation({ mutationFn: (e: AppEvent) => api.patch(`/applications/${id}/events/${e.id}`, { done: !e.done }), onSuccess: refresh });
  const remove = useMutation({
    mutationFn: () => api.delete(`/applications/${id}`),
    onSuccess: () => {
      refresh();
      toast.success("Candidature supprimée");
      onClose();
    },
  });
  const copy = (value: string) =>
    navigator.clipboard.writeText(value).then(
      () => toast.success("Copié"),
      () => toast.error("Copie impossible"),
    );
  const changeStatus = (status: string) => {
    if (!app) return;
    if (status === "sent") onAskSent(app);
    else update.mutate({ id: app.id, status });
  };

  return (
    <Drawer
      open={id !== null}
      onOpenChange={(open) => !open && onClose()}
      title={app?.title ?? "Candidature"}
      description={app ? [app.company, app.city, app.country && countryLabel(app.country)].filter(Boolean).join(" · ") : undefined}
    >
      {isLoading || !pack || !app ? (
        <div className="space-y-3">
          <Skeleton className="h-24 w-full" />
          <Skeleton className="h-48 w-full" />
        </div>
      ) : (
        <div className="space-y-6 text-sm">
          <section className="grid gap-3 sm:grid-cols-2">
            <Field label="Statut" htmlFor="d-status">
              <Select id="d-status" value={app.status} onChange={(e) => changeStatus(e.target.value)}>
                {Object.entries(STATUS_LABELS).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Prochaine relance" htmlFor="d-followup">
              <Input
                id="d-followup"
                type="date"
                value={toDateInput(app.next_followup_at)}
                onChange={(e) =>
                  update.mutate(
                    e.target.value ? { id: app.id, next_followup_at: new Date(e.target.value).toISOString() } : { id: app.id, clear_followup: true },
                  )
                }
              />
            </Field>
            {app.sent_at && (
              <p className="rounded-xl border border-line bg-surface-2 p-3 text-xs text-muted sm:col-span-2">
                Envoyée le {formatDate(app.sent_at)} —{" "}
                {app.sent_confirmation === "api_confirmed"
                  ? `accusé de réception : ${app.confirmation_ref}`
                  : "envoi déclaré par vous (aucun accusé de réception technique)"}
                .
              </p>
            )}
          </section>

          <section>
            <h3 className="mb-2 font-semibold">Dossier de candidature</h3>
            <ul className="space-y-1.5">
              {pack.checklist.map((item) => (
                <li key={item.label} className="flex items-center gap-2">
                  <span className={cn("grid h-5 w-5 place-items-center rounded-full", item.done ? "bg-success/20 text-success" : "bg-surface-3 text-muted")}>
                    <Check className="h-3 w-3" aria-hidden />
                  </span>
                  <span className={item.done ? "" : "text-muted"}>
                    {item.key === "cv_country" && pack.country ? `CV aux usages du pays de l'offre (${pack.country.label})` : item.label}
                  </span>
                  {item.key === "cv_country" && !item.done && pack.country && (
                    <Button size="sm" variant="secondary" className="ml-auto" loading={countryCv.isPending} onClick={() => countryCv.mutate()}>
                      Préparer ce CV
                    </Button>
                  )}
                </li>
              ))}
            </ul>
            {pack.country && (
              <details className="mt-2 rounded-xl border border-line p-3 text-xs">
                <summary className="cursor-pointer font-medium">Usages de CV : {pack.country.label}</summary>
                <ul className="mt-1.5 list-disc space-y-0.5 pl-5 text-muted">
                  {pack.country.notes.map((note) => (
                    <li key={note}>{note}</li>
                  ))}
                </ul>
                {pack.country.working_language_note && <p className="mt-1.5 text-warning">{pack.country.working_language_note}</p>}
              </details>
            )}
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <Field label="CV" htmlFor="d-cv">
                <Select
                  id="d-cv"
                  value={app.cv_version_id ?? ""}
                  onChange={(e) => e.target.value && update.mutate({ id: app.id, cv_version_id: Number(e.target.value) })}
                >
                  <option value="">{versions.data?.length ? "Choisir une version" : "Aucune version (CV Studio)"}</option>
                  {versions.data?.map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.title} ({v.country_label})
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Lettre de motivation" htmlFor="d-letter">
                <Select
                  id="d-letter"
                  value={app.cover_letter_id ?? ""}
                  onChange={(e) => e.target.value && update.mutate({ id: app.id, cover_letter_id: Number(e.target.value) })}
                >
                  <option value="">{letters.data?.length ? "Choisir une lettre" : "Aucune lettre (CV Studio)"}</option>
                  {letters.data?.map((l) => (
                    <option key={l.id} value={l.id}>
                      {l.title}
                    </option>
                  ))}
                </Select>
              </Field>
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              {pack.official_url && (
                <a
                  href={pack.official_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="bg-brand inline-flex h-10 items-center gap-2 rounded-xl px-4 font-medium text-white"
                >
                  <ExternalLink className="h-4 w-4" aria-hidden /> Ouvrir le formulaire officiel
                </a>
              )}
              {app.status !== "sent" && !app.sent_at && (
                <Button variant="outline" onClick={() => onAskSent(app)}>
                  <Send className="h-4 w-4" aria-hidden /> J'ai envoyé ma candidature
                </Button>
              )}
              <Link to="/cv" className="inline-flex h-10 items-center rounded-xl px-3 font-medium text-muted hover:bg-surface-2 hover:text-fg">
                CV Studio
              </Link>
            </div>
          </section>

          <section>
            <h3 className="mb-1 font-semibold">Préremplissage</h3>
            <p className="mb-2 text-xs text-muted">
              {pack.modes.prefill.detail}
              {pack.form_fields_source ? ` Source : ${pack.form_fields_source}.` : ""}
            </p>
            <ul className="divide-y divide-line rounded-xl border border-line">
              {(pack.form_fields ?? pack.profile_fields.map((f) => ({ label: f.label, required: false, suggested_value: f.value }))).map((field) => (
                <li key={field.label} className="flex items-center justify-between gap-3 px-3 py-2">
                  <span className="min-w-0">
                    <span className="block text-xs text-muted">
                      {field.label}
                      {field.required && " *"}
                    </span>
                    <span className="block truncate">{field.suggested_value ?? <span className="text-muted">À renseigner sur le formulaire</span>}</span>
                  </span>
                  {field.suggested_value && (
                    <Button variant="ghost" size="icon-sm" aria-label={`Copier ${field.label}`} onClick={() => copy(field.suggested_value!)}>
                      <Copy className="h-3.5 w-3.5" />
                    </Button>
                  )}
                </li>
              ))}
            </ul>
            <p className="mt-2 text-xs text-muted">Soumission par API officielle : {pack.modes.api.detail}</p>
          </section>

          <section>
            <h3 className="mb-2 font-semibold">Notes</h3>
            <Textarea
              aria-label="Notes"
              rows={4}
              value={notes ?? app.notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Interlocuteurs, impressions, points à préparer…"
            />
            {notes !== null && notes !== app.notes && (
              <Button
                size="sm"
                className="mt-2"
                loading={update.isPending}
                onClick={() =>
                  update.mutate(
                    { id: app.id, notes },
                    {
                      onSuccess: () => {
                        setNotes(null);
                        toast.success("Notes enregistrées");
                      },
                    },
                  )
                }
              >
                Enregistrer
              </Button>
            )}
          </section>

          <section>
            <h3 className="mb-2 font-semibold">Historique et agenda</h3>
            <div className="mb-3 grid gap-2 sm:grid-cols-[8rem_1fr_10rem_auto]">
              <Select aria-label="Type" value={event.kind} onChange={(e) => setEvent({ ...event, kind: e.target.value })}>
                <option value="note">Note</option>
                <option value="interview">Entretien</option>
                <option value="followup">Relance</option>
                <option value="document">Document</option>
              </Select>
              <Input aria-label="Libellé" placeholder="Libellé" value={event.label} onChange={(e) => setEvent({ ...event, label: e.target.value })} />
              <Input
                aria-label="Date et heure"
                type="datetime-local"
                value={event.scheduled_for}
                onChange={(e) => setEvent({ ...event, scheduled_for: e.target.value })}
              />
              <Button variant="secondary" loading={addEvent.isPending} disabled={!event.label.trim()} onClick={() => addEvent.mutate()}>
                Ajouter
              </Button>
            </div>
            <ol className="space-y-2">
              {app.events?.map((e) => (
                <li key={e.id} className="flex items-start gap-3 rounded-xl border border-line bg-surface-2/50 px-3 py-2">
                  <Badge tone={e.kind === "interview" ? "success" : e.kind === "followup" ? "warning" : "neutral"}>{EVENT_LABELS[e.kind]}</Badge>
                  <div className="min-w-0 flex-1">
                    <p className={cn(e.done && "text-muted line-through")}>{e.label}</p>
                    <p className="text-xs text-muted">{e.scheduled_for ? `Prévu le ${formatDateTime(e.scheduled_for)}` : formatDateTime(e.occurred_at)}</p>
                  </div>
                  {e.scheduled_for && (
                    <Button variant="ghost" size="sm" onClick={() => toggleEvent.mutate(e)}>
                      {e.done ? "Rouvrir" : "Fait"}
                    </Button>
                  )}
                </li>
              ))}
            </ol>
          </section>

          <Button
            variant="danger"
            loading={remove.isPending}
            onClick={() => window.confirm("Supprimer définitivement cette candidature et son historique ?") && remove.mutate()}
          >
            <Trash2 className="h-4 w-4" aria-hidden /> Supprimer la candidature
          </Button>
        </div>
      )}
    </Drawer>
  );
}

function KanbanCard({ application, onOpen }: { application: Application; onOpen: () => void }) {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({ id: application.id });
  return (
    <div
      ref={setNodeRef}
      style={transform ? { transform: `translate(${transform.x}px, ${transform.y}px)`, zIndex: 30 } : undefined}
      className={cn("rounded-xl border border-line bg-surface p-3 text-sm shadow-sm", isDragging && "border-primary shadow-2xl")}
    >
      <div {...listeners} {...attributes} className="cursor-grab touch-none active:cursor-grabbing" aria-label={`Déplacer ${application.title}`}>
        <p className="line-clamp-2 font-medium">{application.title}</p>
        <p className="mt-0.5 truncate text-xs text-muted">{application.company ?? "Entreprise non précisée"}</p>
      </div>
      <button onClick={onOpen} className="mt-2 text-xs font-medium text-primary-text hover:underline">
        Ouvrir
      </button>
    </div>
  );
}

function KanbanColumn({ status, label, items, onOpen }: { status: string; label: string; items: Application[]; onOpen: (id: number) => void }) {
  const { setNodeRef, isOver } = useDroppable({ id: status });
  return (
    <div
      ref={setNodeRef}
      className={cn(
        "flex w-64 shrink-0 flex-col rounded-2xl border border-line bg-surface-2/40 p-2.5 transition-colors",
        isOver && "border-primary bg-primary-soft",
      )}
    >
      <div className="mb-2 flex items-center justify-between px-1">
        <h3 className="text-xs font-semibold tracking-wide uppercase">{label}</h3>
        <span className="text-xs text-muted tabular-nums">{items.length}</span>
      </div>
      <div className="flex min-h-24 flex-col gap-2">
        {items.map((a) => (
          <KanbanCard key={a.id} application={a} onOpen={() => onOpen(a.id)} />
        ))}
      </div>
    </div>
  );
}

function CalendarView({ onOpen }: { onOpen: (id: number) => void }) {
  const [cursor, setCursor] = useState(() => new Date(new Date().getFullYear(), new Date().getMonth(), 1));
  const { data, isLoading } = useQuery({ queryKey: ["calendar"], queryFn: () => api.get<CalendarItem[]>("/applications/calendar") });
  const days = useMemo(() => {
    const offset = (cursor.getDay() + 6) % 7; // semaine commençant le lundi
    const count = new Date(cursor.getFullYear(), cursor.getMonth() + 1, 0).getDate();
    return [...Array<null>(offset).fill(null), ...Array.from({ length: count }, (_, i) => new Date(cursor.getFullYear(), cursor.getMonth(), i + 1))];
  }, [cursor]);
  const eventsOf = (day: Date) => (data ?? []).filter((e) => e.scheduled_for && new Date(e.scheduled_for).toDateString() === day.toDateString());
  const today = new Date().toDateString();
  if (isLoading) return <Skeleton className="h-96 w-full rounded-2xl" />;
  return (
    <Card className="p-4">
      <div className="mb-4 flex items-center justify-between">
        <h3 className="font-display text-lg font-semibold capitalize">{cursor.toLocaleDateString("fr-FR", { month: "long", year: "numeric" })}</h3>
        <div className="flex gap-1.5">
          <Button
            variant="secondary"
            size="icon-sm"
            aria-label="Mois précédent"
            onClick={() => setCursor(new Date(cursor.getFullYear(), cursor.getMonth() - 1, 1))}
          >
            <ChevronLeft className="h-4 w-4" />
          </Button>
          <Button variant="secondary" size="sm" onClick={() => setCursor(new Date(new Date().getFullYear(), new Date().getMonth(), 1))}>
            Aujourd'hui
          </Button>
          <Button
            variant="secondary"
            size="icon-sm"
            aria-label="Mois suivant"
            onClick={() => setCursor(new Date(cursor.getFullYear(), cursor.getMonth() + 1, 1))}
          >
            <ChevronRight className="h-4 w-4" />
          </Button>
        </div>
      </div>
      {/* Grille mensuelle sur grand écran, liste chronologique sur mobile. */}
      <div className="hidden grid-cols-7 gap-1.5 sm:grid">
        {["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"].map((d) => (
          <div key={d} className="pb-1 text-center text-xs font-medium text-muted">
            {d}
          </div>
        ))}
        {days.map((day, i) =>
          day ? (
            <div key={i} className={cn("min-h-24 rounded-xl border border-line p-1.5", day.toDateString() === today && "border-primary bg-primary-soft")}>
              <span className="text-xs text-muted tabular-nums">{day.getDate()}</span>
              {eventsOf(day).map((e) => (
                <button
                  key={e.id}
                  onClick={() => onOpen(e.application_id)}
                  className={cn(
                    "mt-1 block w-full truncate rounded-md px-1.5 py-0.5 text-left text-[11px] font-medium",
                    e.kind === "interview" ? "bg-success/20 text-success" : "bg-warning/20 text-warning",
                    e.done && "opacity-50 line-through",
                  )}
                >
                  {e.label} · {e.application_title}
                </button>
              ))}
            </div>
          ) : (
            <div key={i} />
          ),
        )}
      </div>
      <ul className="space-y-2 sm:hidden">
        {days
          .filter((d): d is Date => !!d)
          .flatMap((day) =>
            eventsOf(day).map((e) => (
              <li key={e.id}>
                <button onClick={() => onOpen(e.application_id)} className="flex w-full items-center gap-3 rounded-xl border border-line p-3 text-left text-sm">
                  <span className="font-display text-lg font-semibold tabular-nums">{day.getDate()}</span>
                  <span className="min-w-0">
                    <span className="block truncate font-medium">{e.label}</span>
                    <span className="block truncate text-xs text-muted">{e.application_title}</span>
                  </span>
                </button>
              </li>
            )),
          )}
      </ul>
      {!data?.length && (
        <p className="py-6 text-center text-sm text-muted">Aucune échéance planifiée. Ajoutez un entretien ou une relance depuis une candidature.</p>
      )}
    </Card>
  );
}

export default function ApplicationsPage() {
  const [params, setParams] = useSearchParams();
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [creating, setCreating] = useState(false);
  const [confirming, setConfirming] = useState<Application | null>(null);
  const update = useUpdateApplication();
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }));
  const openId = params.get("id") ? Number(params.get("id")) : null;
  // Paramètres d'URL : `id` (fiche ouverte), `vue` (onglet), `filtre` (population d'un compteur de
  // l'accueil, appliquée côté serveur) et `statut` (liste de statuts, depuis « Ma progression »).
  const view = params.get("vue") === "calendrier" ? "calendar" : params.get("vue") === "kanban" ? "kanban" : "table";
  const focus = params.get("filtre") === "a-terminer" ? "incomplete" : params.get("filtre") === "relances" ? "followups" : undefined;
  const statuses = params.get("statut")?.split(",").filter(Boolean) ?? [];
  const setParam = (key: string, value: string | null) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };
  const open = (id: number | null) => setParam("id", id ? String(id) : null);

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["applications", focus ?? "all"],
    queryFn: () => api.get<ListResponse>("/applications", { focus }),
  });
  const stats = useQuery({ queryKey: ["app-stats"], queryFn: () => api.get<Stats>("/applications/stats/summary") });
  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    return (data?.items ?? []).filter(
      (a) =>
        (!statusFilter || a.status === statusFilter) &&
        (!statuses.length || statuses.includes(a.status)) &&
        (!term || `${a.title} ${a.company ?? ""}`.toLowerCase().includes(term)),
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `statuses` est dérivé de `params`
  }, [data, search, statusFilter, params]);

  const onDragEnd = ({ active, over }: DragEndEvent) => {
    const app = data?.items.find((a) => a.id === active.id);
    if (!app || !over || over.id === app.status) return;
    if (over.id === "sent") setConfirming(app);
    else update.mutate({ id: app.id, status: String(over.id) });
  };

  return (
    <>
      <PageHeader
        title="Mes candidatures"
        description="Préparez, envoyez et suivez vos candidatures. Rien n'est envoyé sans votre confirmation explicite."
        actions={
          <Button onClick={() => setCreating(true)}>
            <Plus className="h-4 w-4" aria-hidden /> Nouvelle candidature
          </Button>
        }
      />

      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard icon={BriefcaseBusiness} label="Dossiers" value={stats.data?.total ?? 0} loading={stats.isLoading} />
        <StatCard icon={Send} label="Envoyées" value={stats.data?.sent ?? 0} loading={stats.isLoading} delay={0.04} />
        <StatCard icon={CalendarDays} label="Entretiens" value={stats.data?.interviews ?? 0} loading={stats.isLoading} delay={0.08} />
        <StatCard
          icon={Check}
          label="Taux de réponse"
          value={stats.data?.response_rate == null ? "—" : `${stats.data.response_rate} %`}
          loading={stats.isLoading}
          delay={0.12}
        />
      </div>

      {isLoading ? (
        <ListSkeleton rows={4} />
      ) : error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : !data?.items.length ? (
        <Card>
          <EmptyState
            icon={BriefcaseBusiness}
            title="Aucune candidature pour l'instant"
            description="Depuis une offre, cliquez sur « Préparer ma candidature » : le dossier apparaîtra ici avec son suivi."
            action={
              <>
                <Link to="/recommandations" className="bg-brand inline-flex h-10 items-center rounded-xl px-4 text-sm font-medium text-white">
                  Voir mes recommandations
                </Link>
                <Button variant="secondary" onClick={() => setCreating(true)}>
                  Candidature libre
                </Button>
              </>
            }
          />
        </Card>
      ) : (
        <Tabs value={view} onValueChange={(value) => setParam("vue", value === "calendar" ? "calendrier" : value === "kanban" ? "kanban" : null)}>
          <div className="mb-4 flex flex-wrap items-center gap-2">
            <TabsList>
              <TabsTrigger value="table">
                <Table2 className="h-4 w-4" aria-hidden /> Tableau
              </TabsTrigger>
              <TabsTrigger value="kanban">
                <KanbanSquare className="h-4 w-4" aria-hidden /> Kanban
              </TabsTrigger>
              <TabsTrigger value="calendar">
                <CalendarDays className="h-4 w-4" aria-hidden /> Calendrier
              </TabsTrigger>
            </TabsList>
            <div className="relative ml-auto min-w-48">
              <Search className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-muted" aria-hidden />
              <Input
                aria-label="Rechercher une candidature"
                placeholder="Rechercher…"
                className="pl-10"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <Select aria-label="Filtrer par statut" className="w-auto" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="">Tous les statuts</option>
              {data.statuses.map((s) => (
                <option key={s.key} value={s.key}>
                  {s.label}
                </option>
              ))}
            </Select>
          </div>

          <TabsContent value="table">
            {/* Tableau sur grand écran ; cartes empilées sur mobile pour rester lisible. */}
            <Card className="hidden overflow-hidden md:block">
              <table className="w-full text-sm">
                <thead className="border-b border-line text-left text-xs tracking-wide text-muted uppercase">
                  <tr>
                    <th className="px-4 py-3 font-medium">Poste</th>
                    <th className="px-4 py-3 font-medium">Statut</th>
                    <th className="px-4 py-3 font-medium">Envoyée</th>
                    <th className="px-4 py-3 font-medium">Relance</th>
                    <th className="px-4 py-3 font-medium">Mise à jour</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {filtered.map((a) => (
                    <tr key={a.id} onClick={() => open(a.id)} className="cursor-pointer transition-colors hover:bg-surface-2/60">
                      <td className="px-4 py-3">
                        <button className="text-left font-medium hover:text-primary-text">{a.title}</button>
                        <p className="text-xs text-muted">{a.company ?? "Entreprise non précisée"}</p>
                      </td>
                      <td className="px-4 py-3">
                        <Badge tone={STATUS_TONE[a.status]}>{STATUS_LABELS[a.status]}</Badge>
                      </td>
                      <td className="px-4 py-3 text-muted">{formatDate(a.sent_at)}</td>
                      <td className="px-4 py-3 text-muted">{formatDate(a.next_followup_at)}</td>
                      <td className="px-4 py-3 text-muted">{formatDate(a.updated_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {!filtered.length && <p className="p-8 text-center text-sm text-muted">Aucune candidature ne correspond à ces filtres.</p>}
            </Card>
            <div className="space-y-2 md:hidden">
              {filtered.map((a) => (
                <Card key={a.id} interactive className="p-4" onClick={() => open(a.id)}>
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="truncate font-medium">{a.title}</p>
                      <p className="truncate text-xs text-muted">{a.company ?? "Entreprise non précisée"}</p>
                    </div>
                    <Badge tone={STATUS_TONE[a.status]}>{STATUS_LABELS[a.status]}</Badge>
                  </div>
                </Card>
              ))}
            </div>
          </TabsContent>

          <TabsContent value="kanban">
            <p className="mb-2 text-xs text-muted">
              Glissez une carte vers une colonne pour changer son statut (sur mobile, utilisez le sélecteur de statut dans la fiche).
            </p>
            <DndContext sensors={sensors} onDragEnd={onDragEnd}>
              <div className="flex gap-3 overflow-x-auto pb-4">
                {data.statuses.map((s) => (
                  <KanbanColumn key={s.key} status={s.key} label={s.label} items={filtered.filter((a) => a.status === s.key)} onOpen={open} />
                ))}
              </div>
            </DndContext>
          </TabsContent>

          <TabsContent value="calendar">
            <CalendarView onOpen={open} />
          </TabsContent>
        </Tabs>
      )}

      <ApplicationDrawer key={openId ?? "none"} id={openId} onClose={() => open(null)} onAskSent={setConfirming} />
      <ConfirmSentDialog application={confirming} onClose={() => setConfirming(null)} />
      <NewApplicationDialog open={creating} onOpenChange={setCreating} />
    </>
  );
}
