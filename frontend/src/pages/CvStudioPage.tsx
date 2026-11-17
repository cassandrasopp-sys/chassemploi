/**
 * CV Studio : versions de CV, CV importés, lettres de motivation.
 *
 * - Versions : créées depuis le profil ou depuis un import structuré ; aperçu « papier »,
 *   choix du modèle, export PDF/DOCX, contrôle ATS déterministe.
 * - Adaptation à une offre : crée une NOUVELLE version dont chaque modification proposée par
 *   l'IA est acceptée ou refusée une à une ; celles qui touchent à un fait sont signalées.
 * - Imports : dépôt PDF/DOCX, texte extrait, contrôle ATS, structuration par l'IA à la demande.
 *
 * Sans clé API, les actions IA sont désactivées et un bandeau l'explique ; tout le reste
 * (création depuis le profil, export, contrôle ATS, rédaction manuelle) fonctionne.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Download, FileText, FileUp, Mail, Plus, ScanSearch, Sparkles, Star, Trash2, Wand2, X } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";
import { AiNotice, EmptyState, ListSkeleton, PageHeader } from "@/components/ui/feedback";
import { Dialog, Drawer, Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/overlays";
import { Badge, Button, Card, Field, Input, Progress, Select, Skeleton, Textarea } from "@/components/ui/primitives";
import { api, ApiError, download } from "@/lib/api";
import { useMe } from "@/lib/hooks";
import type { AtsReport, CoverLetter, CVChange, CVContent, CVDocument, CVVersion, Job, Paginated } from "@/lib/types";
import { cn, formatDate, SCORE_COLORS, scoreTone } from "@/lib/utils";

interface Template {
  key: string;
  label: string;
  description: string;
  accent: string;
}
const ORIGIN_LABELS = { profile: "Depuis le profil", import: "Depuis un import", tailored: "Adaptée à une offre" };
const CHANGE_KINDS: Record<string, string> = {
  reformulation: "Reformulation",
  reorder: "Réorganisation",
  keyword: "Mot-clé",
  emphasis: "Mise en avant",
  country_convention: "Convention du pays",
};

function useJobOptions() {
  return useQuery({ queryKey: ["jobs", "options"], queryFn: () => api.get<Paginated<Job>>("/jobs", { page_size: 60, sort: "score" }) });
}

function JobSelect({ id, value, onChange }: { id: string; value: string; onChange: (v: string) => void }) {
  const { data } = useJobOptions();
  return (
    <Select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{data?.items.length ? "Choisir une offre" : "Aucune offre collectée"}</option>
      {data?.items.map((job) => (
        <option key={job.id} value={job.id}>
          {job.match?.score ?? 0} % — {job.title.slice(0, 60)} ({job.company ?? "?"})
        </option>
      ))}
    </Select>
  );
}

function AtsPanel({ ats }: { ats: AtsReport }) {
  return (
    <div className="space-y-3">
      <div>
        <div className="flex items-baseline justify-between text-sm">
          <span className="font-semibold">Lisibilité ATS</span>
          <span className="font-semibold tabular-nums">{ats.score} / 100</span>
        </div>
        <Progress value={ats.score} color={SCORE_COLORS[scoreTone(ats.score)]} className="mt-1.5" label="Lisibilité ATS" />
        <p className="mt-1 text-xs text-muted">Contrôles déterministes sur le texte réellement extrait — sans IA.</p>
      </div>
      <ul className="space-y-1.5 text-sm">
        {ats.checks.map((check) => (
          <li key={check.label} className="flex gap-2">
            <span
              className={cn(
                "mt-0.5 grid h-4 w-4 shrink-0 place-items-center rounded-full",
                check.ok ? "bg-success/20 text-success" : "bg-danger/20 text-danger",
              )}
            >
              {check.ok ? <Check className="h-2.5 w-2.5" aria-hidden /> : <X className="h-2.5 w-2.5" aria-hidden />}
            </span>
            <span>
              <span className="font-medium">{check.label}</span> <span className="sr-only">{check.ok ? "conforme" : "à corriger"}</span>
              <span className="block text-xs text-muted">{check.detail}</span>
            </span>
          </li>
        ))}
      </ul>
      {ats.keywords && (
        <div className="border-t border-line pt-3 text-sm">
          <p className="font-semibold">
            Mots-clés de l'offre {ats.keywords.coverage != null && <span className="font-normal text-muted">· {ats.keywords.coverage} % couverts</span>}
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {ats.keywords.present.map((k) => (
              <Badge key={k} tone="success">
                {k}
              </Badge>
            ))}
            {ats.keywords.absent.map((k) => (
              <Badge key={k} tone="warning">
                {k} (absent)
              </Badge>
            ))}
            {!ats.keywords.present.length && !ats.keywords.absent.length && (
              <span className="text-xs text-muted">Aucune compétence détectée dans cette annonce.</span>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ Documents importés */

function DocumentsTab() {
  const queryClient = useQueryClient();
  const { data: me } = useMe();
  const fileInput = useRef<HTMLInputElement>(null);
  const [openId, setOpenId] = useState<number | null>(null);
  const [jobId, setJobId] = useState("");
  const [dragging, setDragging] = useState(false);
  const documents = useQuery({ queryKey: ["cv-documents"], queryFn: () => api.get<CVDocument[]>("/cv/documents") });
  const detail = useQuery({
    queryKey: ["cv-document", openId, jobId],
    queryFn: () => api.get<CVDocument>(`/cv/documents/${openId}`, { job_id: jobId || undefined }),
    enabled: openId !== null,
  });
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["cv-documents"] });
    queryClient.invalidateQueries({ queryKey: ["cv-document"] });
  };

  const upload = useMutation({
    mutationFn: (file: File) => api.upload<CVDocument>("/cv/documents", file),
    onSuccess: (doc) => {
      refresh();
      toast.success("CV importé", { description: `${doc.characters} caractères extraits.` });
      setOpenId(doc.id);
    },
    onError: (e: ApiError) => toast.error(e.message),
  });
  const analyze = useMutation({
    mutationFn: () => api.post<CVDocument>(`/cv/documents/${openId}/analyze`),
    onSuccess: () => {
      refresh();
      toast.success("Structure du CV extraite");
    },
  });
  const remove = useMutation({
    mutationFn: (id: number) => api.delete(`/cv/documents/${id}`),
    onSuccess: () => {
      refresh();
      setOpenId(null);
      toast.success("Document supprimé");
    },
  });
  const primary = useMutation({ mutationFn: (id: number) => api.post(`/cv/documents/${id}/primary`), onSuccess: refresh });
  const toVersion = useMutation({
    mutationFn: (doc: CVDocument) =>
      api.post<CVVersion>("/cv/versions", { title: doc.filename.replace(/\.(pdf|docx)$/i, ""), source: "document", document_id: doc.id }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["cv-versions"] });
      toast.success("Version éditable créée", { description: "Retrouvez-la dans l'onglet Versions." });
    },
    onError: (e: ApiError) => toast.error(e.message),
  });
  const pick = (files: FileList | null) => files?.[0] && upload.mutate(files[0]);
  const doc = detail.data;

  return (
    <>
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          pick(e.dataTransfer.files);
        }}
        className={cn(
          "mb-5 flex flex-col items-center rounded-2xl border-2 border-dashed border-line-strong p-8 text-center transition-colors",
          dragging && "border-primary bg-primary-soft",
        )}
      >
        <FileUp className="h-8 w-8 text-primary-text" aria-hidden />
        <p className="mt-3 text-sm font-semibold">Déposez votre CV ici</p>
        <p className="mt-1 text-xs text-muted">PDF ou DOCX, 5 Mo maximum. Le fichier est stocké de façon privée sur votre instance.</p>
        <input
          ref={fileInput}
          type="file"
          accept=".pdf,.docx"
          className="sr-only"
          aria-label="Choisir un fichier de CV"
          onChange={(e) => {
            pick(e.target.files);
            e.target.value = "";
          }}
        />
        <Button className="mt-4" loading={upload.isPending} onClick={() => fileInput.current?.click()}>
          Choisir un fichier
        </Button>
      </div>

      {documents.isLoading ? (
        <ListSkeleton rows={2} />
      ) : !documents.data?.length ? (
        <Card>
          <EmptyState
            icon={FileText}
            title="Aucun CV importé"
            description="Importez votre CV pour contrôler sa lisibilité par les ATS et en extraire la structure. Vous pouvez aussi créer un CV directement depuis votre profil, dans l'onglet Versions."
          />
        </Card>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          {documents.data.map((d) => (
            <Card key={d.id} interactive className="flex items-center gap-3 p-4">
              <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-primary-soft text-primary-text">
                <FileText className="h-5 w-5" aria-hidden />
              </span>
              <button className="min-w-0 flex-1 text-left" onClick={() => setOpenId(d.id)}>
                <p className="truncate text-sm font-medium">{d.filename}</p>
                <p className="text-xs text-muted">
                  Importé le {formatDate(d.created_at)} · {d.analyzed ? "structure extraite" : "non analysé"}
                </p>
              </button>
              {d.is_primary ? (
                <Badge tone="primary">Principal</Badge>
              ) : (
                <Button variant="ghost" size="icon-sm" aria-label="Définir comme CV principal" onClick={() => primary.mutate(d.id)}>
                  <Star className="h-4 w-4" />
                </Button>
              )}
            </Card>
          ))}
        </div>
      )}

      <Drawer open={openId !== null} onOpenChange={(o) => !o && setOpenId(null)} title={doc?.filename ?? "CV"} description="Contrôle ATS et structure extraite">
        {!doc ? (
          <Skeleton className="h-64 w-full" />
        ) : (
          <div className="space-y-6">
            <Field label="Comparer aux mots-clés d'une offre (facultatif)" htmlFor="doc-job">
              <JobSelect id="doc-job" value={jobId} onChange={setJobId} />
            </Field>
            {doc.ats && <AtsPanel ats={doc.ats} />}
            <div className="border-t border-line pt-4">
              <h3 className="text-sm font-semibold">Structure du CV</h3>
              {doc.parsed ? (
                <div className="mt-2 space-y-3 text-sm">
                  <p className="text-xs text-muted">Extraite par {doc.parsed.model}. Vérifiez avant utilisation.</p>
                  <ParsedList title="Informations manquantes" items={doc.parsed.missing_information} />
                  <ParsedList title="Problèmes de lisibilité relevés" items={doc.parsed.ats_issues} />
                  <ParsedList title="Pistes d'amélioration" items={doc.parsed.improvement_suggestions} />
                  <p className="text-muted">
                    {doc.parsed.content.experiences.length} expérience(s), {doc.parsed.content.education.length} formation(s),{" "}
                    {doc.parsed.content.skills.length} compétence(s) repérées.
                  </p>
                  <Button variant="outline" loading={toVersion.isPending} onClick={() => toVersion.mutate(doc)}>
                    <Plus className="h-4 w-4" aria-hidden /> Créer une version éditable
                  </Button>
                </div>
              ) : (
                <div className="mt-2 space-y-3">
                  <p className="text-sm text-muted">
                    L'analyse IA structure les expériences, formations et compétences, et signale les informations manquantes.
                  </p>
                  {analyze.isError ? <AiNotice error={analyze.error} /> : !me?.ai_configured && <AiNotice />}
                  <Button loading={analyze.isPending} disabled={!me?.ai_configured} onClick={() => analyze.mutate()}>
                    <ScanSearch className="h-4 w-4" aria-hidden /> Analyser avec Claude
                  </Button>
                </div>
              )}
            </div>
            <details className="rounded-xl border border-line p-3 text-sm">
              <summary className="font-medium">Texte extrait ({doc.characters} caractères)</summary>
              <pre className="mt-2 max-h-72 overflow-auto font-sans text-xs leading-relaxed whitespace-pre-wrap text-muted">{doc.text}</pre>
            </details>
            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" onClick={() => download(`/cv/documents/${doc.id}/file`, doc.filename).catch((e: ApiError) => toast.error(e.message))}>
                <Download className="h-4 w-4" aria-hidden /> Fichier d'origine
              </Button>
              <Button
                variant="danger"
                loading={remove.isPending}
                onClick={() => window.confirm("Supprimer ce document et son fichier ?") && remove.mutate(doc.id)}
              >
                <Trash2 className="h-4 w-4" aria-hidden /> Supprimer
              </Button>
            </div>
          </div>
        )}
      </Drawer>
    </>
  );
}

function ParsedList({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <div>
      <p className="font-medium">{title}</p>
      <ul className="mt-1 list-disc space-y-0.5 pl-5 text-muted">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

/* ------------------------------------------------------------------ Versions */

function CvPreview({ content, accent }: { content: CVContent; accent: string }) {
  const Section = ({ title, children }: { title: string; children: React.ReactNode }) => (
    <section className="mt-4">
      <h4 className="border-b pb-1 text-[11px] font-bold tracking-wider uppercase" style={{ color: accent, borderColor: accent }}>
        {title}
      </h4>
      <div className="mt-1.5">{children}</div>
    </section>
  );
  // Aperçu « papier » : fond blanc quel que soit le thème, comme le document exporté.
  return (
    <div className="rounded-xl bg-white p-6 text-[12.5px] leading-relaxed text-[#1f2937] shadow-inner">
      <p className="text-xl font-bold" style={{ color: accent }}>
        {content.full_name || "Nom à compléter"}
      </p>
      {content.headline && <p className="font-medium">{content.headline}</p>}
      <p className="text-[11px] text-[#4b5563]">{[content.email, content.phone, content.location, content.linkedin].filter(Boolean).join("  |  ")}</p>
      {content.summary && (
        <Section title="Profil">
          <p>{content.summary}</p>
        </Section>
      )}
      {!!content.experiences.length && (
        <Section title="Expérience professionnelle">
          {content.experiences.map((exp, i) => (
            <div key={i} className="mb-2">
              <p className="font-semibold">{[exp.title, exp.company].filter(Boolean).join(" — ")}</p>
              <p className="text-[11px] text-[#4b5563] italic">
                {[[exp.start, exp.end].filter(Boolean).join(" – "), exp.location].filter(Boolean).join("  |  ")}
              </p>
              <ul className="list-disc pl-4">
                {exp.bullets.map((b, j) => (
                  <li key={j}>{b}</li>
                ))}
              </ul>
            </div>
          ))}
        </Section>
      )}
      {!!content.education.length && (
        <Section title="Formation">
          {content.education.map((edu, i) => (
            <p key={i}>
              <span className="font-semibold">{[edu.degree, edu.school].filter(Boolean).join(" — ")}</span>{" "}
              <span className="text-[11px] text-[#4b5563]">{[edu.start, edu.end].filter(Boolean).join(" – ")}</span>
            </p>
          ))}
        </Section>
      )}
      {!!content.skills.length && (
        <Section title="Compétences">
          <p>{content.skills.join(", ")}</p>
        </Section>
      )}
      {!!content.languages.length && (
        <Section title="Langues">
          <p>{content.languages.map((l) => (l.level ? `${l.name} (${l.level})` : l.name)).join(", ")}</p>
        </Section>
      )}
      {!!content.certifications.length && (
        <Section title="Certifications">
          <p>{content.certifications.join(", ")}</p>
        </Section>
      )}
    </div>
  );
}

function VersionDrawer({ id, onClose }: { id: number | null; onClose: () => void }) {
  const queryClient = useQueryClient();
  const { data: me } = useMe();
  const [jobId, setJobId] = useState("");
  const templates = useQuery({ queryKey: ["cv-templates"], queryFn: () => api.get<Template[]>("/cv/templates"), staleTime: Infinity });
  const { data: version } = useQuery({ queryKey: ["cv-version", id], queryFn: () => api.get<CVVersion>(`/cv/versions/${id}`), enabled: id !== null });
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["cv-versions"] });
    queryClient.invalidateQueries({ queryKey: ["cv-version"] });
  };
  const patch = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.patch<CVVersion>(`/cv/versions/${id}`, body),
    onSuccess: refresh,
    onError: (e: ApiError) => toast.error(e.message),
  });
  const decide = useMutation({
    mutationFn: ({ change, status }: { change: number; status: string }) => api.post<CVVersion>(`/cv/versions/${id}/changes/${change}`, { status }),
    onSuccess: refresh,
  });
  const tailor = useMutation({
    mutationFn: () => api.post<CVVersion>(`/cv/versions/${id}/tailor`, { job_id: Number(jobId) }),
    onSuccess: () => {
      refresh();
      toast.success("Version adaptée créée", { description: "Validez chaque proposition dans la nouvelle version." });
      onClose();
    },
  });
  const remove = useMutation({
    mutationFn: () => api.delete(`/cv/versions/${id}`),
    onSuccess: () => {
      refresh();
      toast.success("Version supprimée");
      onClose();
    },
  });
  const accent = templates.data?.find((t) => t.key === version?.template)?.accent ?? "#6D31A2";
  const changes = (version?.changes ?? []).filter((c): c is CVChange & { id: number } => c.id !== "meta");
  const meta = version?.changes?.find((c) => c.id === "meta");
  const exportAs = (format: "pdf" | "docx") =>
    download(`/cv/versions/${id}/export?format=${format}`, `cv.${format}`).catch((e: ApiError) => toast.error(e.message));

  return (
    <Drawer
      open={id !== null}
      onOpenChange={(o) => !o && onClose()}
      title={version?.title ?? "Version de CV"}
      description={version ? ORIGIN_LABELS[version.origin] : undefined}
      className="max-w-3xl"
    >
      {!version?.content ? (
        <Skeleton className="h-96 w-full" />
      ) : (
        <div className="space-y-6">
          <div className="grid gap-3 sm:grid-cols-[1fr_auto_auto] sm:items-end">
            <Field label="Modèle" htmlFor="v-template">
              <Select id="v-template" value={version.template} onChange={(e) => patch.mutate({ template: e.target.value })}>
                {templates.data?.map((t) => (
                  <option key={t.key} value={t.key}>
                    {t.label} — {t.description}
                  </option>
                ))}
              </Select>
            </Field>
            <Button variant="secondary" onClick={() => exportAs("pdf")}>
              <Download className="h-4 w-4" aria-hidden /> PDF
            </Button>
            <Button variant="secondary" onClick={() => exportAs("docx")}>
              <Download className="h-4 w-4" aria-hidden /> DOCX
            </Button>
          </div>

          {!!changes.length && (
            <section>
              <h3 className="text-sm font-semibold">Modifications proposées par l'IA</h3>
              <p className="mb-3 text-xs text-muted">Rien n'est appliqué sans votre accord. Les propositions qui touchent à un fait sont signalées.</p>
              <ul className="space-y-3">
                {changes.map((change) => (
                  <li
                    key={change.id}
                    className={cn(
                      "rounded-xl border p-3 text-sm",
                      change.status === "accepted"
                        ? "border-success/40 bg-success/5"
                        : change.status === "rejected"
                          ? "border-line opacity-60"
                          : "border-line-strong",
                    )}
                  >
                    <div className="mb-2 flex flex-wrap items-center gap-1.5">
                      <Badge tone="primary">{CHANGE_KINDS[change.kind ?? ""] ?? change.kind}</Badge>
                      {change.target && <Badge>{change.target}</Badge>}
                      {change.alters_facts && <Badge tone="danger">Modifie un fait — à vérifier</Badge>}
                      {change.status === "accepted" && change.applied === false && <Badge tone="warning">À reporter manuellement</Badge>}
                    </div>
                    {change.original && <p className="text-muted line-through decoration-danger/60">{change.original}</p>}
                    <p className="mt-1">{change.proposed}</p>
                    <p className="mt-1.5 text-xs text-muted">{change.reason}</p>
                    <div className="mt-2 flex gap-2">
                      <Button
                        size="sm"
                        variant={change.status === "accepted" ? "primary" : "secondary"}
                        onClick={() => decide.mutate({ change: change.id, status: change.status === "accepted" ? "pending" : "accepted" })}
                      >
                        <Check className="h-3.5 w-3.5" aria-hidden /> {change.status === "accepted" ? "Acceptée" : "Accepter"}
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => decide.mutate({ change: change.id, status: change.status === "rejected" ? "pending" : "rejected" })}
                      >
                        <X className="h-3.5 w-3.5" aria-hidden /> {change.status === "rejected" ? "Refusée" : "Refuser"}
                      </Button>
                    </div>
                  </li>
                ))}
              </ul>
              {meta && (
                <div className="mt-3 space-y-2 rounded-xl border border-line bg-surface-2/50 p-3 text-sm">
                  {!!meta.ats_keywords?.length && (
                    <p>
                      <span className="font-medium">Mots-clés ATS de l'annonce :</span> <span className="text-muted">{meta.ats_keywords.join(", ")}</span>
                    </p>
                  )}
                  {!!meta.keywords_missing_from_cv?.length && (
                    <p>
                      <span className="font-medium">Absents de votre CV</span>{" "}
                      <span className="text-muted">(à n'ajouter que si vous les maîtrisez) : {meta.keywords_missing_from_cv.join(", ")}</span>
                    </p>
                  )}
                  {!!meta.country_conventions?.length && (
                    <ul className="list-disc pl-5 text-muted">
                      {meta.country_conventions.map((c) => (
                        <li key={c}>{c}</li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </section>
          )}

          <section>
            <h3 className="mb-2 text-sm font-semibold">Aperçu avant export</h3>
            <CvPreview content={version.content} accent={accent} />
          </section>

          {version.ats && (
            <section className="border-t border-line pt-4">
              <AtsPanel ats={version.ats} />
            </section>
          )}

          <section className="border-t border-line pt-4">
            <h3 className="text-sm font-semibold">Adapter à une offre</h3>
            <p className="mb-3 text-xs text-muted">
              Claude propose des reformulations et mises en avant ciblées, sans inventer de compétence ni d'expérience. Une nouvelle version est créée ;
              celle-ci reste intacte.
            </p>
            {tailor.isError ? <AiNotice error={tailor.error} className="mb-3" /> : !me?.ai_configured && <AiNotice className="mb-3" />}
            <div className="flex flex-wrap gap-2">
              <div className="min-w-56 flex-1">
                <JobSelect id="v-job" value={jobId} onChange={setJobId} />
              </div>
              <Button loading={tailor.isPending} disabled={!jobId || !me?.ai_configured} onClick={() => tailor.mutate()}>
                <Wand2 className="h-4 w-4" aria-hidden /> {tailor.isPending ? "Adaptation…" : "Adapter"}
              </Button>
            </div>
          </section>

          <Button variant="danger" loading={remove.isPending} onClick={() => window.confirm("Supprimer cette version ?") && remove.mutate()}>
            <Trash2 className="h-4 w-4" aria-hidden /> Supprimer la version
          </Button>
        </div>
      )}
    </Drawer>
  );
}

function VersionsTab() {
  const queryClient = useQueryClient();
  const [openId, setOpenId] = useState<number | null>(null);
  const versions = useQuery({ queryKey: ["cv-versions"], queryFn: () => api.get<CVVersion[]>("/cv/versions") });
  const create = useMutation({
    mutationFn: () => api.post<CVVersion>("/cv/versions", { title: `CV — ${new Date().toLocaleDateString("fr-FR")}`, source: "profile" }),
    onSuccess: (v) => {
      queryClient.invalidateQueries({ queryKey: ["cv-versions"] });
      setOpenId(v.id);
    },
    onError: (e: ApiError) => toast.error(e.message),
  });
  return (
    <>
      <div className="mb-4 flex justify-end">
        <Button loading={create.isPending} onClick={() => create.mutate()}>
          <Plus className="h-4 w-4" aria-hidden /> Créer depuis mon profil
        </Button>
      </div>
      {versions.isLoading ? (
        <ListSkeleton rows={3} />
      ) : !versions.data?.length ? (
        <Card>
          <EmptyState
            icon={FileText}
            title="Aucune version de CV"
            description="Créez une première version à partir de votre profil : elle reprend exactement les informations que vous avez saisies, prête à être exportée ou adaptée à une offre."
          />
        </Card>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {versions.data.map((v) => (
            <Card key={v.id} interactive className="relative p-4">
              <h3 className="truncate text-sm font-semibold">
                <button className="after:absolute after:inset-0 after:rounded-2xl" onClick={() => setOpenId(v.id)}>
                  {v.title}
                </button>
              </h3>
              <p className="mt-1 text-xs text-muted">Modifiée le {formatDate(v.updated_at)}</p>
              <div className="mt-3 flex flex-wrap gap-1.5">
                <Badge tone={v.origin === "tailored" ? "info" : "neutral"}>{ORIGIN_LABELS[v.origin]}</Badge>
                {v.pending_changes > 0 && <Badge tone="warning">{v.pending_changes} proposition(s) à valider</Badge>}
              </div>
            </Card>
          ))}
        </div>
      )}
      <VersionDrawer key={openId ?? "none"} id={openId} onClose={() => setOpenId(null)} />
    </>
  );
}

/* ------------------------------------------------------------------ Lettres */

function LettersTab() {
  const queryClient = useQueryClient();
  const { data: me } = useMe();
  const [editing, setEditing] = useState<CoverLetter | null>(null);
  const [creating, setCreating] = useState(false);
  const [draft, setDraft] = useState({ title: "", jobId: "", generate: true });
  const letters = useQuery({ queryKey: ["letters"], queryFn: () => api.get<CoverLetter[]>("/cv/letters") });
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["letters"] });
  const create = useMutation({
    mutationFn: () =>
      api.post<CoverLetter>("/cv/letters", {
        title: draft.title || "Lettre de motivation",
        job_id: draft.jobId ? Number(draft.jobId) : null,
        generate: draft.generate && !!draft.jobId,
      }),
    onSuccess: (letter) => {
      refresh();
      setCreating(false);
      setEditing(letter);
      create.reset();
    },
  });
  const save = useMutation({
    mutationFn: (letter: CoverLetter) => api.patch<CoverLetter>(`/cv/letters/${letter.id}`, { title: letter.title, content: letter.content }),
    onSuccess: () => {
      refresh();
      toast.success("Lettre enregistrée");
    },
    onError: (e: ApiError) => toast.error(e.message),
  });
  const remove = useMutation({
    mutationFn: (id: number) => api.delete(`/cv/letters/${id}`),
    onSuccess: () => {
      refresh();
      setEditing(null);
    },
  });
  const willGenerate = draft.generate && !!draft.jobId;

  return (
    <>
      <div className="mb-4 flex justify-end">
        <Button onClick={() => setCreating(true)}>
          <Plus className="h-4 w-4" aria-hidden /> Nouvelle lettre
        </Button>
      </div>
      {letters.isLoading ? (
        <ListSkeleton rows={2} />
      ) : !letters.data?.length ? (
        <Card>
          <EmptyState
            icon={Mail}
            title="Aucune lettre de motivation"
            description="Rédigez une lettre vous-même ou faites-la générer à partir de votre profil et d'une offre, puis relisez-la avant envoi."
          />
        </Card>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2">
          {letters.data.map((letter) => (
            <Card key={letter.id} interactive className="relative p-4">
              <h3 className="truncate text-sm font-semibold">
                <button className="after:absolute after:inset-0 after:rounded-2xl" onClick={() => setEditing(letter)}>
                  {letter.title}
                </button>
              </h3>
              <p className="mt-1 line-clamp-2 text-xs text-muted">{letter.content || "Lettre vide"}</p>
              <div className="mt-3 flex gap-1.5">
                <Badge tone={letter.origin === "ai" ? "info" : "neutral"}>{letter.origin === "ai" ? "Générée par l'IA" : "Rédigée à la main"}</Badge>
              </div>
            </Card>
          ))}
        </div>
      )}

      <Dialog
        open={creating}
        onOpenChange={setCreating}
        title="Nouvelle lettre de motivation"
        footer={
          <>
            <Button variant="ghost" onClick={() => setCreating(false)}>
              Annuler
            </Button>
            <Button loading={create.isPending} disabled={willGenerate && !me?.ai_configured} onClick={() => create.mutate()}>
              {willGenerate ? (
                <>
                  <Sparkles className="h-4 w-4" aria-hidden /> Générer
                </>
              ) : (
                "Créer"
              )}
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <Field label="Titre" htmlFor="l-title">
            <Input id="l-title" placeholder="Lettre — Entreprise" value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} />
          </Field>
          <Field label="Offre visée" htmlFor="l-job">
            <JobSelect id="l-job" value={draft.jobId} onChange={(jobId) => setDraft({ ...draft, jobId })} />
          </Field>
          <label className="flex items-center gap-2.5 text-sm">
            <input
              type="checkbox"
              className="h-4 w-4 accent-[var(--primary)]"
              checked={draft.generate}
              onChange={(e) => setDraft({ ...draft, generate: e.target.checked })}
            />{" "}
            Générer un premier jet avec Claude (offre requise)
          </label>
          {create.isError ? <AiNotice error={create.error} /> : willGenerate && !me?.ai_configured && <AiNotice />}
        </div>
      </Dialog>

      <Drawer
        open={!!editing}
        onOpenChange={(o) => !o && setEditing(null)}
        title="Lettre de motivation"
        description={editing?.origin === "ai" ? `Générée par ${editing.ai_model} — relisez avant envoi` : undefined}
        footer={
          editing && (
            <>
              <Button variant="danger" onClick={() => window.confirm("Supprimer cette lettre ?") && remove.mutate(editing.id)}>
                <Trash2 className="h-4 w-4" aria-hidden />
              </Button>
              <Button
                variant="secondary"
                onClick={() => download(`/cv/letters/${editing.id}/export?format=docx`, "lettre.docx").catch((e: ApiError) => toast.error(e.message))}
              >
                <Download className="h-4 w-4" aria-hidden /> DOCX
              </Button>
              <Button
                variant="secondary"
                onClick={() => download(`/cv/letters/${editing.id}/export?format=pdf`, "lettre.pdf").catch((e: ApiError) => toast.error(e.message))}
              >
                <Download className="h-4 w-4" aria-hidden /> PDF
              </Button>
              <Button loading={save.isPending} onClick={() => save.mutate(editing)}>
                Enregistrer
              </Button>
            </>
          )
        }
      >
        {editing && (
          <div className="space-y-4">
            {!!editing.facts_to_verify?.length && (
              <div className="rounded-xl border border-warning/30 bg-warning/8 p-3 text-sm">
                <p className="font-medium">Points à vérifier avant envoi</p>
                <ul className="mt-1 list-disc pl-5 text-muted">
                  {editing.facts_to_verify.map((f) => (
                    <li key={f}>{f}</li>
                  ))}
                </ul>
              </div>
            )}
            <Field label="Titre" htmlFor="le-title">
              <Input id="le-title" value={editing.title} onChange={(e) => setEditing({ ...editing, title: e.target.value })} />
            </Field>
            <Field label="Contenu" htmlFor="le-content" hint="Enregistrez avant d'exporter : l'export utilise la dernière version enregistrée.">
              <Textarea id="le-content" rows={18} value={editing.content} onChange={(e) => setEditing({ ...editing, content: e.target.value })} />
            </Field>
          </div>
        )}
      </Drawer>
    </>
  );
}

export default function CvStudioPage() {
  return (
    <>
      <PageHeader
        title="CV Studio"
        description="Importez, analysez et adaptez vos CV et lettres. Vos faits professionnels ne sont jamais modifiés sans validation."
      />
      <Tabs defaultValue="versions">
        <TabsList className="mb-5">
          <TabsTrigger value="versions">Versions de CV</TabsTrigger>
          <TabsTrigger value="documents">CV importés</TabsTrigger>
          <TabsTrigger value="letters">Lettres de motivation</TabsTrigger>
        </TabsList>
        <TabsContent value="versions">
          <VersionsTab />
        </TabsContent>
        <TabsContent value="documents">
          <DocumentsTab />
        </TabsContent>
        <TabsContent value="letters">
          <LettersTab />
        </TabsContent>
      </Tabs>
    </>
  );
}
