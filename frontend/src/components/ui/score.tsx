import { motion, useReducedMotion } from "motion/react";
import { cn, SCORE_COLORS, SCORE_LABELS, scoreTone } from "@/lib/utils";

/**
 * Jauge circulaire du score de compatibilité.
 * La couleur n'est jamais le seul signal : la valeur chiffrée est toujours affichée.
 */
export function ScoreGauge({ score, size = 64, source, className }: { score: number; size?: number; source?: "ai" | "heuristic"; className?: string }) {
  const reduce = useReducedMotion();
  const stroke = Math.max(4, size / 11);
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const tone = scoreTone(score);
  const offset = circumference * (1 - Math.max(0, Math.min(100, score)) / 100);
  return (
    <div
      className={cn("relative shrink-0", className)}
      style={{ width: size, height: size }}
      role="img"
      aria-label={`Score de compatibilité : ${score} sur 100. ${SCORE_LABELS[tone]}${source === "ai" ? " (analyse IA)" : source ? " (score heuristique)" : ""}`}
    >
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke="var(--surface-3)" strokeWidth={stroke} />
        <motion.circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={SCORE_COLORS[tone]}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={circumference}
          initial={{ strokeDashoffset: reduce ? offset : circumference }}
          animate={{ strokeDashoffset: offset }}
          transition={{ duration: 0.9, ease: "easeOut" }}
          style={{ filter: `drop-shadow(0 0 5px ${SCORE_COLORS[tone]})` }}
        />
      </svg>
      <div className="absolute inset-0 grid place-items-center">
        <span className="font-display font-semibold tabular-nums" style={{ fontSize: size * 0.32 }}>
          {score}
        </span>
      </div>
    </div>
  );
}
