/** Hooks de données partagés entre plusieurs pages (TanStack Query). */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { api, ApiError } from "./api";
import type { AgentStatus, Job, Me, Notification, TaskRun } from "./types";

/**
 * Compte connecté (`/auth/me`). Sert aussi de test de session : en cas de 401, `data` reste
 * vide et les routes protégées redirigent. Pas de nouvel essai, cache de 5 minutes.
 */
export function useMe() {
  return useQuery({
    queryKey: ["me"],
    queryFn: () => api.get<Me>("/auth/me"),
    retry: false,
    staleTime: 5 * 60_000,
  });
}

/** État de l'agent : interrogé toutes les 3 s pendant une exécution, toutes les 30 s au repos. */
export function useAgentStatus() {
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: ["agent-status"],
    queryFn: () => api.get<AgentStatus>("/agent/status"),
    refetchInterval: (q) => (q.state.data?.state === "running" ? 3000 : 30_000),
  });
  const state = query.data?.state;
  const [previous, setPrevious] = useState(state);
  useEffect(() => {
    // Fin d'exécution : les listes d'offres et le tableau de bord sont rafraîchis.
    if (previous === "running" && state === "idle") {
      for (const key of ["jobs", "home", "progress", "facets", "sources", "notifications", "agent-runs", "market"]) {
        queryClient.invalidateQueries({ queryKey: [key] });
      }
      const last = query.data?.last;
      if (last?.status === "success") toast.success("Collecte terminée", { description: `${Number(last.stats.new_jobs ?? 0)} nouvelle(s) offre(s).` });
      else if (last) toast.warning("Collecte terminée avec des réserves", { description: last.error ?? undefined });
    }
    setPrevious(state);
  }, [state, previous, query.data, queryClient]);
  return query;
}

/**
 * Lance une collecte. L'API répond dès que la tâche de fond est créée ; le suivi passe par
 * `useAgentStatus`, dont l'état est invalidé ici pour démarrer l'interrogation rapprochée.
 */
export function useRunAgent() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (options: { sources?: string[]; analyze?: boolean } = {}) => api.post<TaskRun>("/agent/run", { analyze: true, ...options }),
    onSuccess: () => {
      toast.info("L'agent démarre la collecte", { description: "Vous pouvez continuer à naviguer." });
      queryClient.invalidateQueries({ queryKey: ["agent-status"] });
    },
    onError: (error: ApiError) => toast.error(error.message),
  });
}

/** Bascule favori avec mise à jour optimiste des listes et de la fiche. */
export function useToggleFavorite() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ job, value }: { job: Job; value: boolean }) => api.post(`/jobs/${job.id}/favorite`, { value }),
    onSuccess: (_data, { value }) => {
      queryClient.invalidateQueries({ queryKey: ["jobs"] });
      queryClient.invalidateQueries({ queryKey: ["job"] });
      queryClient.invalidateQueries({ queryKey: ["home"] });
      toast.success(value ? "Ajoutée aux favoris" : "Retirée des favoris");
    },
    onError: (error: ApiError) => toast.error(error.message),
  });
}

/** Notifications et compteur de non lues, rafraîchis chaque minute (pastille de l'en-tête). */
export function useNotifications() {
  return useQuery({
    queryKey: ["notifications"],
    queryFn: () => api.get<{ items: Notification[]; unread: number }>("/notifications"),
    refetchInterval: 60_000,
  });
}

/**
 * Retourne `value` après `delay` ms sans changement. Évite une requête par frappe dans les
 * champs de recherche ; le minuteur est annulé à chaque nouvelle valeur et au démontage.
 */
export function useDebounced<T>(value: T, delay = 300): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}
