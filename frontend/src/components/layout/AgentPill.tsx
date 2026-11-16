import * as Popover from "@radix-ui/react-popover";
import { Bot, Play } from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/primitives";
import { useAgentStatus, useRunAgent } from "@/lib/hooks";
import { cn, formatDateTime, formatRelative } from "@/lib/utils";

const RUN_LABELS: Record<string, string> = {
  success: "Réussie",
  partial: "Partielle",
  error: "En échec",
  interrupted: "Interrompue",
  running: "En cours",
};

/** Indicateur d'activité de l'agent dans l'en-tête : orbe animé pendant une exécution, détails au clic. */
export function AgentPill() {
  const { data } = useAgentStatus();
  const run = useRunAgent();
  const running = data?.state === "running";
  return (
    <Popover.Root>
      <Popover.Trigger asChild>
        <button
          className={cn(
            "flex h-10 items-center gap-2.5 rounded-xl border px-3 text-sm transition-colors",
            running ? "border-primary/40 bg-primary-soft text-primary-text" : "border-line bg-surface-2/60 text-muted hover:text-fg",
          )}
          aria-label={running ? `Agent en cours : ${data?.current?.step ?? ""}` : "Agent IA au repos"}
        >
          <span className="relative grid h-5 w-5 place-items-center">
            {running && <span className="absolute h-3 w-3 rounded-full bg-primary [animation:pulse-ring_1.6s_ease-out_infinite]" />}
            {running && <span className="absolute inset-0 rounded-full border-2 border-transparent border-t-primary [animation:orbit_1s_linear_infinite]" />}
            <span className={cn("h-2 w-2 rounded-full", running ? "bg-primary" : data?.last?.status === "error" ? "bg-danger" : "bg-success")} />
          </span>
          <span className="hidden max-w-44 truncate lg:inline">{running ? data?.current?.step || "Agent en cours" : "Agent au repos"}</span>
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content align="end" sideOffset={8} className="z-50 w-80 rounded-2xl border border-line bg-surface p-4 shadow-2xl">
          <div className="flex items-center gap-2.5">
            <span className="grid h-9 w-9 place-items-center rounded-xl bg-primary-soft text-primary-text">
              <Bot className="h-4.5 w-4.5" aria-hidden />
            </span>
            <div>
              <p className="text-sm font-semibold">Agent ChassEmploi</p>
              <p className="text-xs text-muted">{running ? data?.current?.step : "Au repos"}</p>
            </div>
          </div>
          <dl className="mt-4 space-y-2 text-xs">
            <Row
              label="Dernière exécution"
              value={
                data?.last ? `${RUN_LABELS[data.last.status]} · ${formatRelative(data.last.finished_at ?? data.last.started_at)}` : "Aucune pour l'instant"
              }
            />
            <Row label="Analyse IA" value={data?.ai_configured ? (data.ai_model ?? "Active") : "Non configurée (score heuristique)"} />
            <Row
              label="Collecte planifiée"
              value={
                data?.worker_alive
                  ? data.next_scheduled_run
                    ? `Prochaine : ${formatDateTime(data.next_scheduled_run)}`
                    : `Toutes les ${data.collect_interval_hours} h`
                  : "Worker non détecté (lancements manuels uniquement)"
              }
            />
          </dl>
          {data?.last?.error && <p className="mt-3 rounded-lg bg-warning/10 p-2 text-xs text-warning">{data.last.error}</p>}
          <div className="mt-4 flex gap-2">
            <Button size="sm" className="flex-1" loading={run.isPending} disabled={running} onClick={() => run.mutate({})}>
              <Play className="h-3.5 w-3.5" aria-hidden /> Lancer une collecte
            </Button>
            <Popover.Close asChild>
              <Link
                to="/parametres?onglet=agent"
                className="inline-flex h-8 items-center rounded-xl border border-line px-3 text-xs font-medium text-muted hover:text-fg"
              >
                Historique
              </Link>
            </Popover.Close>
          </div>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-3">
      <dt className="text-muted">{label}</dt>
      <dd className="text-right font-medium">{value}</dd>
    </div>
  );
}
