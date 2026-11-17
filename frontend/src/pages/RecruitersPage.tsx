/**
 * Recruiter Finder : contacts professionnels publics liés à une offre.
 *
 * Deux origines, toujours distinguées à l'écran : « Extraire de l'annonce » (ce que
 * l'employeur a publié, plus des liens de recherche à ouvrir soi-même — sans IA) et la
 * recherche web par l'IA, dont chaque contact garde l'URL où il a été trouvé. Le niveau de
 * confiance et la source sont visibles sur chaque carte. Aucune adresse n'est devinée.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Copy, ExternalLink, Globe, Mail, MessageSquareText, ScanSearch, Sparkles, Trash2, User, Users, UserSearch } from "lucide-react";
import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { AiNotice, EmptyState, ListSkeleton, PageHeader } from "@/components/ui/feedback";
import { Dialog } from "@/components/ui/overlays";
import { Badge, Button, Card, Field, Select } from "@/components/ui/primitives";
import { api, ApiError } from "@/lib/api";
import { useMe } from "@/lib/hooks";
import type { Contact, Job, Paginated } from "@/lib/types";

const KIND = {
  person: { label: "Personne", icon: User },
  hr_email: { label: "Contact RH", icon: Mail },
  careers_page: { label: "Site employeur", icon: Globe },
  linkedin_search: { label: "Recherche LinkedIn", icon: Users },
} as const;
const CONFIDENCE = {
  high: { label: "Confiance élevée", tone: "success" },
  medium: { label: "Confiance moyenne", tone: "warning" },
  low: { label: "À vérifier", tone: "neutral" },
} as const;

interface Messages {
  linkedin_note: string;
  linkedin_message: string;
  email_subject: string;
  email_body: string;
  model: string;
}

function CopyBlock({ title, text, counter }: { title: string; text: string; counter?: boolean }) {
  return (
    <div className="rounded-xl border border-line bg-surface-2/50 p-3">
      <div className="mb-1.5 flex items-center justify-between">
        <p className="text-xs font-semibold tracking-wide text-muted uppercase">
          {title}
          {counter && ` · ${text.length}/300`}
        </p>
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label={`Copier : ${title}`}
          onClick={() => navigator.clipboard.writeText(text).then(() => toast.success("Copié"))}
        >
          <Copy className="h-3.5 w-3.5" />
        </Button>
      </div>
      <p className="text-sm leading-relaxed whitespace-pre-line">{text}</p>
    </div>
  );
}

export default function RecruitersPage() {
  const [params, setParams] = useSearchParams();
  const jobId = params.get("job") ?? "";
  const queryClient = useQueryClient();
  const { data: me } = useMe();
  const [messages, setMessages] = useState<Messages | null>(null);
  const [searchInfo, setSearchInfo] = useState<{ summary: string; sources: { url: string; title: string }[] } | null>(null);

  const jobs = useQuery({ queryKey: ["jobs", "options"], queryFn: () => api.get<Paginated<Job>>("/jobs", { page_size: 60, sort: "score" }) });
  const contacts = useQuery({ queryKey: ["contacts", jobId], queryFn: () => api.get<Contact[]>("/recruiters", { job_id: jobId }), enabled: !!jobId });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["contacts"] });
  const job = jobs.data?.items.find((j) => String(j.id) === jobId);

  const extract = useMutation({
    mutationFn: () => api.post<Contact[]>("/recruiters/extract", { job_id: Number(jobId) }),
    onSuccess: (list) => {
      refresh();
      toast.success(`${list.length} élément(s) pour cette offre`);
    },
    onError: (e: ApiError) => toast.error(e.message),
  });
  const search = useMutation({
    mutationFn: () =>
      api.post<{ contacts: Contact[]; summary: string; sources: { url: string; title: string }[] }>("/recruiters/search", { job_id: Number(jobId) }),
    onSuccess: (result) => {
      refresh();
      setSearchInfo(result);
    },
  });
  const write = useMutation({
    mutationFn: (contactId?: number) => api.post<Messages>("/recruiters/messages", { job_id: Number(jobId), contact_id: contactId ?? null }),
    onSuccess: setMessages,
  });
  const remove = useMutation({ mutationFn: (id: number) => api.delete(`/recruiters/${id}`), onSuccess: refresh });
  const aiError = search.error ?? write.error;

  return (
    <>
      <PageHeader
        title="Recruiter Finder"
        description="Contacts professionnels publics liés à une offre. Chaque information affiche sa source ; aucune adresse n'est devinée."
      />

      <Card className="mb-5 p-4">
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Offre" htmlFor="r-job" className="min-w-64 flex-1">
            <Select
              id="r-job"
              value={jobId}
              onChange={(e) => {
                setParams(e.target.value ? { job: e.target.value } : {}, { replace: true });
                setSearchInfo(null);
                search.reset();
                write.reset();
              }}
            >
              <option value="">{jobs.data?.items.length ? "Choisir une offre" : "Aucune offre collectée"}</option>
              {jobs.data?.items.map((j) => (
                <option key={j.id} value={j.id}>
                  {j.title.slice(0, 70)} — {j.company ?? "?"}
                </option>
              ))}
            </Select>
          </Field>
          <Button variant="secondary" disabled={!jobId} loading={extract.isPending} onClick={() => extract.mutate()}>
            <ScanSearch className="h-4 w-4" aria-hidden /> Extraire de l'annonce
          </Button>
          <Button disabled={!jobId || !me?.ai_configured} loading={search.isPending} onClick={() => search.mutate()}>
            <Sparkles className="h-4 w-4" aria-hidden /> {search.isPending ? "Recherche web…" : "Recherche web par l'IA"}
          </Button>
          <Button
            variant="outline"
            disabled={!jobId || !me?.ai_configured}
            loading={write.isPending && write.variables === undefined}
            onClick={() => write.mutate(undefined)}
          >
            <MessageSquareText className="h-4 w-4" aria-hidden /> Rédiger un message
          </Button>
        </div>
        {job && (
          <p className="mt-3 flex items-center gap-1.5 text-xs text-muted">
            <Building2 className="h-3.5 w-3.5" aria-hidden /> {job.company ?? "Entreprise non précisée"} ·{" "}
            <a href={job.url} target="_blank" rel="noopener noreferrer" className="text-primary-text hover:underline">
              annonce d'origine
            </a>
          </p>
        )}
        {aiError ? <AiNotice error={aiError} className="mt-3" /> : jobId && !me?.ai_configured && <AiNotice className="mt-3" />}
      </Card>

      {searchInfo && (
        <Card className="mb-5 p-4 text-sm">
          <p className="font-semibold">Synthèse de la recherche</p>
          <p className="mt-1 text-muted">{searchInfo.summary}</p>
          {!!searchInfo.sources.length && (
            <details className="mt-2">
              <summary className="text-xs font-medium text-primary-text">{searchInfo.sources.length} source(s) consultée(s)</summary>
              <ul className="mt-1.5 space-y-1 text-xs">
                {searchInfo.sources.map((s) => (
                  <li key={s.url}>
                    <a href={s.url} target="_blank" rel="noopener noreferrer" className="text-muted underline hover:text-fg">
                      {s.title}
                    </a>
                  </li>
                ))}
              </ul>
            </details>
          )}
        </Card>
      )}

      {!jobId ? (
        <Card>
          <EmptyState
            icon={UserSearch}
            title="Choisissez une offre"
            description="Sélectionnez une offre pour retrouver les contacts publiés dans l'annonce, le site de l'employeur et des liens de recherche LinkedIn — puis, si l'IA est configurée, une recherche web sourcée."
          />
        </Card>
      ) : contacts.isLoading ? (
        <ListSkeleton rows={3} />
      ) : !contacts.data?.length ? (
        <Card>
          <EmptyState
            icon={UserSearch}
            title="Aucun contact enregistré pour cette offre"
            description="Commencez par « Extraire de l'annonce » : seules les informations réellement publiées sont retenues."
            action={
              <Button loading={extract.isPending} onClick={() => extract.mutate()}>
                Extraire de l'annonce
              </Button>
            }
          />
        </Card>
      ) : (
        <div className="grid gap-3 md:grid-cols-2">
          {contacts.data.map((c) => {
            const Icon = KIND[c.kind].icon;
            return (
              <Card key={c.id} className="p-4">
                <div className="flex items-start gap-3">
                  <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-primary-soft text-primary-text">
                    <Icon className="h-4.5 w-4.5" aria-hidden />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold">{c.name ?? KIND[c.kind].label}</p>
                    <p className="text-xs text-muted">{c.role}</p>
                    {c.email && (
                      <a href={`mailto:${c.email}`} className="mt-1.5 block truncate text-sm text-primary-text hover:underline">
                        {c.email}
                      </a>
                    )}
                    {c.url && (
                      <a
                        href={c.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="mt-1.5 inline-flex max-w-full items-center gap-1.5 truncate text-sm text-primary-text hover:underline"
                      >
                        <ExternalLink className="h-3.5 w-3.5 shrink-0" aria-hidden />
                        {c.kind === "linkedin_search" ? "Ouvrir la recherche" : new URL(c.url).hostname}
                      </a>
                    )}
                    <div className="mt-2.5 flex flex-wrap gap-1.5">
                      <Badge tone={CONFIDENCE[c.confidence].tone}>{CONFIDENCE[c.confidence].label}</Badge>
                      {c.origin === "ai_search" && (
                        <Badge tone="info">
                          <Sparkles className="h-3 w-3" aria-hidden />
                          Recherche IA
                        </Badge>
                      )}
                    </div>
                    <p className="mt-2 text-xs text-muted">
                      Source :{" "}
                      {c.source_url ? (
                        <a href={c.source_url} target="_blank" rel="noopener noreferrer" className="underline hover:text-fg">
                          {c.source_label}
                        </a>
                      ) : (
                        c.source_label
                      )}
                    </p>
                  </div>
                  <div className="flex flex-col gap-1">
                    {c.kind === "person" && (
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        aria-label="Rédiger un message pour ce contact"
                        disabled={!me?.ai_configured}
                        onClick={() => write.mutate(c.id)}
                      >
                        <MessageSquareText className="h-4 w-4" />
                      </Button>
                    )}
                    <Button variant="ghost" size="icon-sm" aria-label="Retirer ce contact" onClick={() => remove.mutate(c.id)}>
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </div>
              </Card>
            );
          })}
        </div>
      )}

      <Dialog
        open={!!messages}
        onOpenChange={(o) => !o && setMessages(null)}
        title="Messages de prise de contact"
        description={messages ? `Rédigés par ${messages.model} — relisez et personnalisez avant envoi.` : undefined}
        className="max-w-2xl"
      >
        {messages && (
          <div className="space-y-3">
            <CopyBlock title="Note d'invitation LinkedIn" text={messages.linkedin_note} counter />
            <CopyBlock title="Message LinkedIn" text={messages.linkedin_message} />
            <CopyBlock title="Objet de l'email" text={messages.email_subject} />
            <CopyBlock title="Email" text={messages.email_body} />
          </div>
        )}
      </Dialog>
    </>
  );
}
