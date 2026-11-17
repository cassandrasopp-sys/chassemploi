import { Monitor, Moon, Sun } from "lucide-react";
import { useThemePreference, type ThemePreference } from "@/lib/theme";
import { cn } from "@/lib/utils";

const OPTIONS: { value: ThemePreference; label: string; icon: typeof Sun }[] = [
  { value: "light", label: "Jour", icon: Sun },
  { value: "dark", label: "Nuit", icon: Moon },
  { value: "system", label: "Système", icon: Monitor },
];

/**
 * Sélecteur de thème à trois positions, présent dans l'en-tête et dans le menu mobile.
 *
 * Groupe de boutons radio (flèches gauche/droite pour changer, une seule tabulation pour le
 * groupe). L'option active est signalée par `aria-checked` et par une pastille, pas seulement
 * par la couleur. Sous 1024 px les libellés sont masqués visuellement (ils restent lus) pour tenir dans
 * l'en-tête ; `showLabels` les force, dans le menu mobile.
 */
export function ThemeSwitcher({ showLabels = false, className }: { showLabels?: boolean; className?: string }) {
  const { preference, setPreference } = useThemePreference();
  const move = (direction: 1 | -1) => {
    const index = OPTIONS.findIndex((option) => option.value === preference);
    setPreference(OPTIONS[(index + direction + OPTIONS.length) % OPTIONS.length].value);
  };
  return (
    <div
      role="radiogroup"
      aria-label="Thème d'affichage"
      className={cn("inline-flex h-10 items-center gap-0.5 rounded-xl border border-line bg-surface-2 p-1", className)}
      onKeyDown={(event) => {
        if (event.key === "ArrowRight" || event.key === "ArrowDown") {
          event.preventDefault();
          move(1);
        } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
          event.preventDefault();
          move(-1);
        }
      }}
    >
      {OPTIONS.map(({ value, label, icon: Icon }) => {
        const active = preference === value;
        return (
          <button
            key={value}
            type="button"
            role="radio"
            aria-checked={active}
            tabIndex={active ? 0 : -1}
            title={label}
            onClick={() => setPreference(value)}
            className={cn(
              "inline-flex h-8 min-w-8 items-center justify-center gap-1.5 rounded-lg px-2 text-xs font-medium transition-colors",
              active ? "bg-surface text-primary-text shadow-soft ring-1 ring-line-strong" : "text-muted hover:text-fg",
            )}
          >
            <Icon className="h-4 w-4" aria-hidden />
            <span className={showLabels ? undefined : "max-lg:sr-only"}>{label}</span>
          </button>
        );
      })}
    </div>
  );
}
