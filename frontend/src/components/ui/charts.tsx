/**
 * Cadre et briques de graphiques (Recharts).
 *
 * Règles de présentation communes à tous les graphiques de l'application :
 * - le titre est la question à laquelle le graphique répond, la description dit ce qui est mesuré ;
 * - période, périmètre et taille d'échantillon sont toujours visibles (`meta`) ;
 * - chaque graphique a une alternative tabulaire (« Voir les données ») et un résumé textuel
 *   lu par les lecteurs d'écran : la couleur n'est jamais le seul vecteur d'information ;
 * - cinq états distincts : chargement, erreur, aucune donnée, données insuffisantes, données ;
 * - couleurs tirées des jetons `--chart-*` du thème, animations coupées en mouvement réduit.
 */
import { ChevronDown, Table2 } from "lucide-react";
import { useReducedMotion } from "motion/react";
import { useId, useState, type ReactNode } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { KpiDefinition } from "@/lib/types-kpi";
import { cn, formatNumber } from "@/lib/utils";
import { Skeleton } from "./primitives";

export const CHART_COLORS = ["var(--chart-1)", "var(--chart-2)", "var(--chart-3)", "var(--chart-4)", "var(--chart-5)", "var(--chart-6)", "var(--chart-7)"];

const AXIS = { stroke: "var(--muted)", fontSize: 12, tickLine: false, axisLine: false } as const;
const TOOLTIP = {
  contentStyle: {
    background: "var(--surface)",
    border: "1px solid var(--line-strong)",
    borderRadius: 12,
    fontSize: 13,
    color: "var(--fg)",
    boxShadow: "var(--shadow)",
  },
  itemStyle: { color: "var(--fg)" },
  labelStyle: { color: "var(--muted)", marginBottom: 2 },
} as const;

export type ChartState = "loading" | "error" | "empty" | "insufficient" | "ready";

export interface ChartTable {
  caption: string;
  columns: string[];
  rows: (string | number)[][];
}

interface ChartFrameProps {
  /** La question à laquelle le graphique répond. */
  title: string;
  /** Ce qui est mesuré, en une phrase. */
  description: string;
  /** Période, périmètre, taille d'échantillon. */
  meta?: ReactNode;
  state: ChartState;
  /** Message des états « empty », « insufficient » et « error ». */
  message?: ReactNode;
  /** Résumé textuel du graphique pour les lecteurs d'écran. */
  summary?: string;
  table?: ChartTable;
  definition?: KpiDefinition;
  /** Information utile ou action associée, sous le graphique. */
  footer?: ReactNode;
  /** Contrôles propres au graphique (ex. choix du pays). */
  controls?: ReactNode;
  height?: number;
  className?: string;
  children: ReactNode;
}

export function ChartFrame({
  title,
  description,
  meta,
  state,
  message,
  summary,
  table,
  definition,
  footer,
  controls,
  height = 280,
  className,
  children,
}: ChartFrameProps) {
  const [showTable, setShowTable] = useState(false);
  const titleId = useId();
  return (
    <section aria-labelledby={titleId} className={cn("flex min-w-0 flex-col rounded-2xl border border-line bg-surface p-5 shadow-soft sm:p-6", className)}>
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 max-w-2xl">
          <h3 id={titleId} className="text-lg leading-snug font-semibold">
            {title}
          </h3>
          <p className="mt-1 text-sm text-muted">{description}</p>
          {meta && <p className="mt-1 text-xs text-muted">{meta}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {controls}
          {table && state === "ready" && (
            <button
              onClick={() => setShowTable((value) => !value)}
              aria-pressed={showTable}
              className={cn(
                "inline-flex h-9 items-center gap-1.5 rounded-lg border px-3 text-xs font-medium transition-colors",
                showTable ? "border-primary/50 bg-primary-soft text-primary-text" : "border-line text-muted hover:text-fg",
              )}
            >
              <Table2 className="h-3.5 w-3.5" aria-hidden /> {showTable ? "Voir le graphique" : "Voir les données"}
            </button>
          )}
        </div>
      </header>

      <div className="mt-5 flex-1" style={{ minHeight: state === "ready" && showTable ? undefined : height }}>
        {state === "loading" && <Skeleton className="h-full min-h-[inherit] w-full rounded-xl" />}
        {(state === "empty" || state === "insufficient" || state === "error") && (
          <div
            role={state === "error" ? "alert" : "status"}
            className="grid h-full min-h-[inherit] place-items-center rounded-xl border border-dashed border-line-strong px-6 py-8 text-center"
          >
            <div className="max-w-sm">
              <p className="text-sm font-medium">
                {state === "empty" ? "Aucune donnée pour l'instant" : state === "insufficient" ? "Données insuffisantes" : "Chargement impossible"}
              </p>
              {message && <p className="mt-1 text-sm text-muted">{message}</p>}
            </div>
          </div>
        )}
        {state === "ready" && !showTable && (
          <figure className="h-full" style={{ height }}>
            {summary && <figcaption className="sr-only">{summary}</figcaption>}
            {children}
          </figure>
        )}
        {state === "ready" && showTable && table && <DataTable table={table} />}
      </div>

      {footer && state === "ready" && <div className="mt-4 text-sm text-muted">{footer}</div>}
      {definition && <Definition definition={definition} />}
    </section>
  );
}

export function DataTable({ table }: { table: ChartTable }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <caption className="sr-only">{table.caption}</caption>
        <thead>
          <tr className="border-b border-line text-left text-xs text-muted">
            {table.columns.map((column, index) => (
              <th key={column} scope="col" className={cn("py-2 font-medium", index > 0 && "text-right")}>
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {table.rows.map((row, r) => (
            <tr key={r} className="border-b border-line last:border-0">
              {row.map((cell, c) =>
                c === 0 ? (
                  <th key={c} scope="row" className="py-2 text-left font-normal">
                    {cell}
                  </th>
                ) : (
                  <td key={c} className="py-2 text-right tabular-nums">
                    {typeof cell === "number" ? formatNumber(cell) : cell}
                  </td>
                ),
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** « Comment c'est calculé » : la définition métier renvoyée par le serveur, telle quelle. */
export function Definition({ definition }: { definition: KpiDefinition }) {
  return (
    <details className="group mt-4 border-t border-line pt-3 text-sm">
      <summary className="flex w-fit items-center gap-1 text-xs font-medium text-muted hover:text-fg">
        Comment c'est calculé <ChevronDown className="h-3.5 w-3.5 transition-transform group-open:rotate-180" aria-hidden />
      </summary>
      <dl className="mt-2 grid gap-x-4 gap-y-1.5 text-xs sm:grid-cols-[7rem_1fr]">
        {(
          [
            ["Formule", definition.formula],
            ["Population", definition.population],
            ["Période", definition.period],
            ["Exclusions", definition.exclusions],
            ["Source", definition.source],
            ["Sans données", definition.empty],
          ] as const
        ).map(([term, text]) => (
          <div key={term} className="contents">
            <dt className="font-medium text-muted">{term}</dt>
            <dd>{text}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}

/* ------------------------------------------------------------------ Anneau */

export interface DonutSlice {
  key: string;
  label: string;
  value: number;
  /** Lien de la légende vers la liste correspondante. */
  href?: string;
}

/**
 * Anneau avec total au centre et légende détaillée (libellé, effectif, part). La légende est
 * une liste de liens : c'est elle qui porte l'information et la navigation, l'anneau l'illustre.
 *
 * L'anneau est dessiné en SVG natif (arcs par `stroke-dasharray`) plutôt qu'avec Recharts, dont
 * le secteur unique de 360° ne se rend pas : une seule catégorie non nulle donne ici un anneau
 * plein. Les tranches à zéro sont absentes de l'anneau mais restent dans la légende. Un écart
 * sépare les segments pour qu'ils se distinguent sans dépendre de la couleur seule.
 */
export function Donut({
  slices,
  centerLabel,
  renderLink,
}: {
  slices: DonutSlice[];
  centerLabel: string;
  renderLink: (slice: DonutSlice, children: ReactNode) => ReactNode;
}) {
  const total = slices.reduce((sum, slice) => sum + slice.value, 0);
  const radius = 42;
  const circumference = 2 * Math.PI * radius;
  const visible = slices.filter((slice) => slice.value > 0);
  const gap = visible.length > 1 ? 2.5 : 0;
  let offset = 0;
  return (
    <div className="grid h-full grid-cols-1 items-center gap-6 sm:grid-cols-2">
      <div className="relative mx-auto aspect-square w-full max-w-60">
        <svg viewBox="0 0 100 100" className="h-full w-full -rotate-90" aria-hidden>
          <circle cx="50" cy="50" r={radius} fill="none" stroke="var(--surface-3)" strokeWidth="11" />
          {visible.map((slice) => {
            const length = (slice.value / total) * circumference;
            const segment = (
              <circle
                key={slice.key}
                cx="50"
                cy="50"
                r={radius}
                fill="none"
                stroke={CHART_COLORS[slices.indexOf(slice) % CHART_COLORS.length]}
                strokeWidth="11"
                strokeDasharray={`${Math.max(length - gap, 0.5)} ${circumference}`}
                strokeDashoffset={-offset}
              >
                <title>{`${slice.label} : ${slice.value}`}</title>
              </circle>
            );
            offset += length;
            return segment;
          })}
        </svg>
        <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">
          <div>
            <p className="font-display text-4xl leading-none font-semibold tabular-nums">{formatNumber(total)}</p>
            <p className="mt-1 text-xs text-muted">{centerLabel}</p>
          </div>
        </div>
      </div>
      <ul className="space-y-1">
        {slices.map((slice, index) => {
          const share = total ? Math.round((slice.value / total) * 100) : 0;
          const row = (
            <span className="flex items-center gap-3 rounded-lg px-2 py-1.5 text-sm">
              <span
                aria-hidden
                className="h-3 w-3 shrink-0 rounded-[4px]"
                style={{ background: CHART_COLORS[index % CHART_COLORS.length], opacity: slice.value ? 1 : 0.35 }}
              />
              <span className={cn("min-w-0 flex-1 truncate", !slice.value && "text-muted")}>{slice.label}</span>
              <span className="font-semibold tabular-nums">{slice.value}</span>
              <span className="w-10 text-right text-xs text-muted tabular-nums">{share} %</span>
            </span>
          );
          return <li key={slice.key}>{slice.href ? renderLink(slice, row) : row}</li>;
        })}
      </ul>
    </div>
  );
}

/* ------------------------------------------------------------------ Barres */

export interface BarDatum {
  label: string;
  value: number;
  /** Barre en cours ou incomplète : rendue atténuée et hachurée. */
  partial?: boolean;
  color?: string;
}

/** Hachures pour distinguer une période incomplète autrement que par la couleur. */
function HatchPattern({ id }: { id: string }) {
  return (
    <defs>
      <pattern id={id} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
        <rect width="6" height="6" fill="var(--chart-1)" opacity="0.35" />
        <rect width="2.5" height="6" fill="var(--chart-1)" />
      </pattern>
    </defs>
  );
}

/** Histogramme vertical à valeurs entières, avec ligne de seuil optionnelle. */
export function Columns({ data, unit, threshold }: { data: BarDatum[]; unit: string; threshold?: { index: number; label: string } }) {
  const reduce = useReducedMotion();
  const patternId = useId();
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={data} margin={{ top: 18, right: 8, left: -18, bottom: 0 }} barCategoryGap="22%">
        <HatchPattern id={patternId} />
        <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
        <XAxis dataKey="label" {...AXIS} interval="preserveStartEnd" minTickGap={18} tick={{ fill: "var(--muted)" }} />
        <YAxis {...AXIS} allowDecimals={false} width={44} tick={{ fill: "var(--muted)" }} />
        <Tooltip {...TOOLTIP} cursor={{ fill: "var(--primary-soft)" }} formatter={(value) => [`${value} ${unit}`, ""]} separator="" />
        {threshold && (
          <ReferenceLine
            x={data[threshold.index]?.label}
            position="start"
            stroke="var(--fg)"
            strokeDasharray="5 4"
            strokeWidth={1.5}
            label={{ value: threshold.label, position: "insideTopLeft", fill: "var(--fg)", fontSize: 12, fontWeight: 600 }}
          />
        )}
        <Bar dataKey="value" radius={[6, 6, 0, 0]} maxBarSize={44} isAnimationActive={!reduce} animationDuration={450}>
          {data.map((datum, index) => (
            <Cell key={index} fill={datum.partial ? `url(#${patternId})` : (datum.color ?? "var(--chart-1)")} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

/**
 * Barres horizontales en HTML (pas de SVG) : valeurs toujours écrites, libellés longs gérés,
 * vignette optionnelle. Utilisé quand la comparaison porte sur peu de catégories nommées.
 */
export function HorizontalBars({
  rows,
  max,
  unit,
}: {
  rows: { key: string; label: ReactNode; value: number; note?: string; thumb?: ReactNode; color?: string }[];
  max?: number;
  unit?: string;
}) {
  const scale = Math.max(max ?? 0, ...rows.map((row) => row.value), 1);
  return (
    <ul className="flex h-full flex-col justify-center gap-4">
      {rows.map((row, index) => (
        <li key={row.key} className="flex items-center gap-3">
          {row.thumb}
          <div className="min-w-0 flex-1">
            <div className="flex items-baseline justify-between gap-3 text-sm">
              <span className="min-w-0 truncate font-medium">{row.label}</span>
              <span className="shrink-0 font-semibold tabular-nums">
                {formatNumber(row.value)}
                {unit && <span className="ml-1 text-xs font-normal text-muted">{unit}</span>}
              </span>
            </div>
            <div className="mt-1.5 h-2.5 overflow-hidden rounded-full bg-surface-3" aria-hidden>
              <div
                className="h-full rounded-full transition-[width] duration-500 motion-reduce:transition-none"
                style={{
                  width: `${(row.value / scale) * 100}%`,
                  minWidth: row.value ? 6 : 0,
                  background: row.color ?? CHART_COLORS[index % CHART_COLORS.length],
                }}
              />
            </div>
            {row.note && <p className="mt-1 text-xs text-muted">{row.note}</p>}
          </div>
        </li>
      ))}
    </ul>
  );
}
