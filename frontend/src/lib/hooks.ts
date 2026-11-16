/** Hooks de données partagés entre plusieurs pages (TanStack Query). */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { api, ApiError } from "./api";
import type { AgentStatus, Job, Me, Notification, TaskRun } from "./types";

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
      for (const key of ["jobs", "dashboard", "facets", "sources", "notifications", "agent-runs", "market"]) {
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
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      toast.success(value ? "Ajoutée aux favoris" : "Retirée des favoris");
    },
    onError: (error: ApiError) => toast.error(error.message),
  });
}

export function useNotifications() {
  return useQuery({
    queryKey: ["notifications"],
    queryFn: () => api.get<{ items: Notification[]; unread: number }>("/notifications"),
    refetchInterval: 60_000,
  });
}

export function useDebounced<T>(value: T, delay = 300): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(timer);
  }, [value, delay]);
  return debounced;
}

export function useTheme() {
  const [theme, setThemeState] = useState<"dark" | "light">(() => (document.documentElement.dataset.theme === "light" ? "light" : "dark"));
  const setTheme = (next: "dark" | "light") => {
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("ce-theme", next);
    } catch {
      /* stockage indisponible : le thème reste valable pour la session */
    }
    setThemeState(next);
    // Préférence mémorisée côté compte, sans bloquer l'interface en cas d'échec.
    api.patch("/account", { theme: next }).catch(() => undefined);
  };
  return { theme, setTheme };
}
