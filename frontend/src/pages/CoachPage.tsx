/**
 * Coach IA : conversation en flux continu.
 *
 * `streamCoach` lit le flux SSE de l'API : les fragments de texte complètent la bulle en
 * cours, les événements d'outil affichent ce que le Coach consulte, une erreur s'affiche dans
 * le fil. Pendant la réponse, les messages sont tenus dans un état local (`pending`) ; à la
 * fin, la conversation est relue depuis le serveur, qui fait foi. La réponse peut être
 * interrompue (AbortController), et le flux est coupé si la page est quittée.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, MessagesSquare, Plus, SendHorizontal, Square, Trash2 } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { AiNotice, PageHeader } from "@/components/ui/feedback";
import { Button, Card, Skeleton, Textarea } from "@/components/ui/primitives";
import { api, ApiError, streamCoach } from "@/lib/api";
import { useMe } from "@/lib/hooks";
import type { Conversation } from "@/lib/types";
import { cn, formatRelative } from "@/lib/utils";

const SUGGESTIONS = [
  "Quelles offres correspondent le mieux à mon profil, et pourquoi ?",
  "Quelles compétences me manquent le plus souvent dans mes offres ?",
  "Quelles certifications seraient utiles pour un poste Power Platform ?",
  "Quelles différences entre travailler en Belgique et au Luxembourg ?",
  "Comment négocier mon salaire pour un premier CDI ?",
  "Comment préparer un entretien pour un poste de Business Analyst ?",
];
const TOOL_LABELS: Record<string, string> = {
  get_profile: "Consultation de votre profil",
  search_offers: "Recherche dans vos offres",
  get_offer: "Lecture d'une offre",
  list_applications: "Consultation de vos candidatures",
  get_salary_stats: "Calcul des statistiques de salaires",
};

interface ChatMessage {
  id: number | string;
  role: "user" | "assistant";
  text: string;
}

function Bubble({ message, streaming }: { message: ChatMessage; streaming?: boolean }) {
  const isUser = message.role === "user";
  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className={cn("flex gap-3", isUser && "justify-end")}>
      {!isUser && (
        <span className="bg-brand mt-1 grid h-8 w-8 shrink-0 place-items-center rounded-xl text-white">
          <Bot className="h-4 w-4" aria-hidden />
        </span>
      )}
      <div className={cn("max-w-[85%] rounded-2xl px-4 py-3 text-sm", isUser ? "bg-primary text-primary-fg" : "border border-line bg-surface-2/70")}>
        {isUser ? (
          <p className="whitespace-pre-line">{message.text}</p>
        ) : (
          <div className="prose-coach">
            <Markdown>{message.text}</Markdown>
            {streaming && <span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse rounded-sm bg-primary align-text-bottom" aria-hidden />}
          </div>
        )}
      </div>
    </motion.div>
  );
}

export default function CoachPage() {
  const [params, setParams] = useSearchParams();
  const conversationId = params.get("c") ? Number(params.get("c")) : null;
  const queryClient = useQueryClient();
  const { data: me } = useMe();
  const [input, setInput] = useState("");
  const [pending, setPending] = useState<ChatMessage[]>([]);
  const [activity, setActivity] = useState<string | null>(null);
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const abort = useRef<AbortController | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  const conversations = useQuery({ queryKey: ["conversations"], queryFn: () => api.get<Conversation[]>("/coach/conversations") });
  const conversation = useQuery({
    queryKey: ["conversation", conversationId],
    queryFn: () => api.get<Conversation>(`/coach/conversations/${conversationId}`),
    enabled: conversationId !== null,
  });
  const remove = useMutation({
    mutationFn: (id: number) => api.delete(`/coach/conversations/${id}`),
    onSuccess: (_d, id) => {
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
      if (id === conversationId) setParams({}, { replace: true });
    },
  });
  const messages: ChatMessage[] = [...(conversation.data?.messages ?? []), ...pending];

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length, pending]);
  useEffect(() => () => abort.current?.abort(), []);

  const send = async (text: string) => {
    const content = text.trim();
    if (!content || streaming) return;
    setError(null);
    setInput("");
    setStreaming(true);
    let id = conversationId;
    try {
      if (id === null) {
        id = (await api.post<Conversation>("/coach/conversations", {})).id;
        setParams({ c: String(id) }, { replace: true });
      }
      setPending([
        { id: "u", role: "user", text: content },
        { id: "a", role: "assistant", text: "" },
      ]);
      abort.current = new AbortController();
      await streamCoach(
        id,
        content,
        (event) => {
          if (event.type === "delta") {
            setActivity(null);
            setPending((p) => p.map((m) => (m.id === "a" ? { ...m, text: m.text + event.text } : m)));
          } else if (event.type === "tool") setActivity(TOOL_LABELS[event.name] ?? "Consultation de vos données");
          else if (event.type === "error") setError(new ApiError(502, event.message));
        },
        abort.current.signal,
      );
    } catch (e) {
      if (!(e instanceof DOMException && e.name === "AbortError"))
        setError(e instanceof ApiError ? e : new ApiError(0, "La connexion au Coach a été interrompue."));
    } finally {
      setStreaming(false);
      setActivity(null);
      await queryClient.invalidateQueries({ queryKey: ["conversation", id] });
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
      setPending([]);
    }
  };

  return (
    <>
      <PageHeader
        title="Coach IA"
        description="Un conseiller qui s'appuie sur votre profil, vos offres et vos candidatures. Il consulte vos données en lecture seule et ne candidate jamais à votre place."
      />
      {!me?.ai_configured && <AiNotice className="mb-5" />}
      <div className="grid gap-5 lg:grid-cols-[17rem_1fr]">
        <Card className="h-fit p-3 max-lg:order-2">
          <Button
            variant="secondary"
            className="w-full"
            onClick={() => {
              setParams({}, { replace: true });
              setError(null);
            }}
          >
            <Plus className="h-4 w-4" aria-hidden /> Nouvelle conversation
          </Button>
          <ul className="mt-3 space-y-1">
            {conversations.isLoading && <Skeleton className="h-10 w-full" />}
            {conversations.data?.map((c) => (
              <li
                key={c.id}
                className={cn("group flex items-center rounded-xl", c.id === conversationId ? "bg-primary-soft text-primary-text" : "hover:bg-surface-2")}
              >
                <button className="min-w-0 flex-1 px-3 py-2 text-left" onClick={() => setParams({ c: String(c.id) }, { replace: true })}>
                  <span className="block truncate text-sm font-medium">{c.title}</span>
                  <span className="block text-xs text-muted">{formatRelative(c.updated_at)}</span>
                </button>
                <button
                  aria-label={`Supprimer la conversation ${c.title}`}
                  className="mr-1 rounded-lg p-1.5 text-muted opacity-0 group-hover:opacity-100 hover:text-danger focus:opacity-100"
                  onClick={() => window.confirm("Supprimer cette conversation ?") && remove.mutate(c.id)}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </li>
            ))}
            {conversations.data?.length === 0 && <li className="px-3 py-4 text-center text-xs text-muted">Aucune conversation.</li>}
          </ul>
        </Card>

        <Card className="flex h-[calc(100dvh-16rem)] min-h-[28rem] flex-col">
          <div className="flex-1 space-y-4 overflow-y-auto p-4 sm:p-5" aria-live="polite">
            {conversation.isLoading ? (
              <Skeleton className="h-24 w-2/3" />
            ) : !messages.length ? (
              <div className="flex h-full flex-col items-center justify-center text-center">
                <span className="bg-brand grid h-14 w-14 place-items-center rounded-2xl text-white shadow-[0_0_40px_var(--glow)]">
                  <MessagesSquare className="h-6 w-6" aria-hidden />
                </span>
                <h2 className="mt-4 text-lg font-semibold">Par quoi commençons-nous ?</h2>
                <p className="mt-1 max-w-md text-sm text-muted">Posez une question sur une offre, votre CV, un entretien ou votre stratégie de recherche.</p>
                <div className="mt-5 grid w-full max-w-2xl gap-2 sm:grid-cols-2">
                  {SUGGESTIONS.map((s) => (
                    <button
                      key={s}
                      disabled={!me?.ai_configured}
                      onClick={() => send(s)}
                      className="rounded-xl border border-line bg-surface-2/50 p-3 text-left text-sm transition-colors hover:border-line-strong hover:bg-surface-2 disabled:opacity-50"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((m, i) => <Bubble key={m.id} message={m} streaming={streaming && i === messages.length - 1 && m.role === "assistant"} />)
            )}
            {activity && (
              <p role="status" className="ml-11 flex items-center gap-2 text-xs text-primary-text">
                <span className="h-3 w-3 rounded-full border-2 border-transparent border-t-primary [animation:orbit_0.9s_linear_infinite]" />
                {activity}…
              </p>
            )}
            {error && <AiNotice error={error} />}
            <div ref={bottom} />
          </div>
          <form
            className="flex items-end gap-2 border-t border-line p-3"
            onSubmit={(e) => {
              e.preventDefault();
              send(input);
            }}
          >
            <Textarea
              aria-label="Votre message au Coach"
              rows={1}
              placeholder={me?.ai_configured ? "Écrivez votre question…" : "Le Coach nécessite une clé API côté serveur"}
              disabled={!me?.ai_configured}
              className="max-h-40 min-h-11 resize-none"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  send(input);
                }
              }}
            />
            {streaming ? (
              <Button
                type="button"
                variant="secondary"
                size="icon"
                aria-label="Arrêter la réponse"
                onClick={() => {
                  abort.current?.abort();
                  toast.info("Réponse interrompue");
                }}
              >
                <Square className="h-4 w-4" />
              </Button>
            ) : (
              <Button type="submit" size="icon" aria-label="Envoyer" disabled={!input.trim() || !me?.ai_configured}>
                <SendHorizontal className="h-4 w-4" />
              </Button>
            )}
          </form>
        </Card>
      </div>
    </>
  );
}
