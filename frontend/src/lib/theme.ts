/**
 * Préférence de thème : Jour, Nuit ou Système.
 *
 * Priorité et persistance :
 * 1. la préférence enregistrée **sur cet appareil** (`localStorage`, clé `ce-theme`) fait foi ;
 * 2. à défaut (premier passage sur l'appareil), la préférence du **compte** est appliquée
 *    à la connexion, puis copiée localement — voir `adoptAccountPreference` ;
 * 3. à défaut des deux, « Système ».
 *
 * Chaque changement est écrit localement (effet immédiat, même hors ligne) puis envoyé au
 * compte en arrière-plan : un nouvel appareil démarre ainsi avec le dernier choix connu,
 * sans qu'un autre appareil déjà réglé soit modifié à distance.
 *
 * « Système » suit `prefers-color-scheme` en direct ; Jour et Nuit l'ignorent totalement.
 *
 * Le thème effectif est écrit dans `data-theme` sur <html>, la préférence dans
 * `data-theme-pref`. Le même calcul est fait avant le premier rendu par le script en ligne
 * de index.html (évite le flash du mauvais thème) : toute évolution ici doit y être reportée.
 */
import { useCallback, useEffect, useSyncExternalStore } from "react";
import { api } from "./api";

export type ThemePreference = "light" | "dark" | "system";
export type ResolvedTheme = "light" | "dark";

export const THEME_STORAGE_KEY = "ce-theme";
const DARK_QUERY = "(prefers-color-scheme: dark)";

export function isThemePreference(value: unknown): value is ThemePreference {
  return value === "light" || value === "dark" || value === "system";
}

/** Thème réellement affiché pour une préférence donnée. */
export function resolveTheme(preference: ThemePreference, systemPrefersDark: boolean): ResolvedTheme {
  if (preference === "system") return systemPrefersDark ? "dark" : "light";
  return preference;
}

/** Préférence enregistrée sur cet appareil, ou `null` si aucune (ou stockage indisponible). */
export function readStoredPreference(): ThemePreference | null {
  try {
    const stored = localStorage.getItem(THEME_STORAGE_KEY);
    return isThemePreference(stored) ? stored : null;
  } catch {
    return null;
  }
}

function systemPrefersDark(): boolean {
  return typeof window.matchMedia === "function" && window.matchMedia(DARK_QUERY).matches;
}

/** Applique une préférence au document (sans la persister). */
export function applyPreference(preference: ThemePreference): ResolvedTheme {
  const resolved = resolveTheme(preference, systemPrefersDark());
  const root = document.documentElement;
  root.dataset.theme = resolved;
  root.dataset.themePref = preference;
  // Couleur de la barre du navigateur mobile, alignée sur le fond du thème.
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", resolved === "dark" ? "#0b1020" : "#f7f5fc");
  return resolved;
}

// --- Petit magasin partagé : tous les composants abonnés voient le même état. ---------------

const listeners = new Set<() => void>();
let current: ThemePreference = readStoredPreference() ?? "system";

function emit() {
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Enregistre et applique une préférence. `sync` l'envoie aussi au compte (échec silencieux). */
export function setThemePreference(preference: ThemePreference, { sync = true } = {}) {
  current = preference;
  try {
    localStorage.setItem(THEME_STORAGE_KEY, preference);
  } catch {
    /* stockage indisponible : la préférence vaut pour la session en cours */
  }
  applyPreference(preference);
  emit();
  if (sync) api.patch("/account", { theme: preference }).catch(() => undefined);
}

/**
 * À la connexion : adopte la préférence du compte **uniquement** si cet appareil n'en a pas.
 * Ne renvoie rien au serveur (la valeur en vient).
 */
export function adoptAccountPreference(accountPreference: unknown) {
  if (readStoredPreference() === null && isThemePreference(accountPreference)) {
    setThemePreference(accountPreference, { sync: false });
  }
}

/**
 * Hook du sélecteur de thème.
 * @returns la préférence choisie, le thème effectivement affiché et le mutateur.
 * Effet : tant que la préférence est « Système », écoute les changements du système
 * d'exploitation et réapplique le thème ; l'écouteur est retiré sinon.
 */
export function useThemePreference() {
  const preference = useSyncExternalStore(subscribe, () => current);
  const resolved = useSyncExternalStore(subscribe, () => (document.documentElement.dataset.theme === "light" ? "light" : "dark") as ResolvedTheme);

  useEffect(() => {
    if (preference !== "system" || typeof window.matchMedia !== "function") return;
    const media = window.matchMedia(DARK_QUERY);
    const onChange = () => {
      applyPreference("system");
      emit();
    };
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, [preference]);

  const setPreference = useCallback((next: ThemePreference) => setThemePreference(next), []);
  return { preference, resolved, setPreference };
}

/** Réservé aux tests : remet le magasin dans l'état d'un premier chargement. */
export function resetThemeStoreForTests() {
  current = readStoredPreference() ?? "system";
  applyPreference(current);
  emit();
}
