/**
 * Notifications de l'agent : nouvelles offres au-dessus du seuil d'alerte, relances et
 * entretiens à venir, incidents de collecte. Ouvrir une notification la marque comme lue et
 * mène à l'élément concerné ; l'état « non lue » est donné par un texte et une pastille.
 */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Bell, Bot, CalendarClock, CheckCheck, Sparkles, Trash2 } from "lucide-react";
import { motion } from "motion/react";
import { useNavigate } from "react-router-dom";
import { EmptyState, ErrorState, ListSkeleton, PageHeader } from "@/components/ui/feedback";
import { Button, Card } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import { useNotifications } from "@/lib/hooks";
import type { Notification } from "@/lib/types";
import { cn, formatRelative } from "@/lib/utils";

const ICONS = { match: Sparkles, followup: CalendarClock, agent: Bot, system: Bell };

export default function NotificationsPage() {
  const { data, isLoading, error, refetch } = useNotifications();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["notifications"] });
  const readAll = useMutation({ mutationFn: () => api.post("/notifications/read-all"), onSuccess: refresh });
  const read = useMutation({ mutationFn: (id: number) => api.post(`/notifications/${id}/read`), onSuccess: refresh });
  const remove = useMutation({ mutationFn: (id: number) => api.delete(`/notifications/${id}`), onSuccess: refresh });
  const open = (n: Notification) => {
    if (!n.read) read.mutate(n.id);
    if (n.link) navigate(n.link);
  };

  return (
    <>
      <PageHeader
        title="Notifications"
        description="Alertes de l'agent : nouvelles offres compatibles, relances et entretiens à venir, incidents de collecte."
        actions={
          <Button variant="secondary" disabled={!data?.unread} loading={readAll.isPending} onClick={() => readAll.mutate()}>
            <CheckCheck className="h-4 w-4" aria-hidden /> Tout marquer comme lu
          </Button>
        }
      />
      {isLoading ? (
        <ListSkeleton rows={4} />
      ) : error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : !data?.items.length ? (
        <Card>
          <EmptyState
            icon={Bell}
            title="Aucune notification"
            description="Vous serez prévenue ici dès qu'une offre dépasse votre seuil d'alerte ou qu'une échéance approche. Le seuil se règle dans Paramètres."
          />
        </Card>
      ) : (
        <ul className="space-y-2">
          {data.items.map((n, i) => {
            const Icon = ICONS[n.kind] ?? Bell;
            return (
              <motion.li key={n.id} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(i, 8) * 0.03 }}>
                <Card className={cn("flex items-start gap-3 p-4", !n.read && "border-primary/40")}>
                  <span
                    className={cn(
                      "grid h-10 w-10 shrink-0 place-items-center rounded-xl",
                      n.read ? "bg-surface-3 text-muted" : "bg-primary-soft text-primary-text",
                    )}
                  >
                    <Icon className="h-4.5 w-4.5" aria-hidden />
                  </span>
                  <button className="min-w-0 flex-1 text-left" onClick={() => open(n)}>
                    <p className={cn("text-sm", n.read ? "font-medium" : "font-semibold")}>
                      {n.title}
                      {!n.read && <span className="sr-only"> (non lue)</span>}
                    </p>
                    {n.body && <p className="mt-0.5 text-sm text-muted">{n.body}</p>}
                    <p className="mt-1 text-xs text-muted">{formatRelative(n.created_at)}</p>
                  </button>
                  {!n.read && <span aria-hidden className="mt-2 h-2 w-2 shrink-0 rounded-full bg-primary" />}
                  <Button variant="ghost" size="icon-sm" aria-label="Supprimer la notification" onClick={() => remove.mutate(n.id)}>
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </Card>
              </motion.li>
            );
          })}
        </ul>
      )}
    </>
  );
}
