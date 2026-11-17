import { useId } from "react";
import { cn } from "@/lib/utils";

/**
 * Logo ChassEmploi : anneau de visée ouvert en « C » et trajectoire ascendante vers la cible.
 *
 * L'identifiant du dégradé est unique par instance (`useId`) : le logo existe à la fois dans
 * la barre latérale et dans l'en-tête mobile, et un dégradé référencé depuis un SVG masqué
 * (`display: none`) ne se dessine pas — le logo visible perdait alors son fond.
 */
export function LogoMark({ size = 36, className }: { size?: number; className?: string }) {
  const gradientId = useId();
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" className={className} aria-hidden>
      <defs>
        <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#6D31A2" />
          <stop offset="0.55" stopColor="#8B5CF6" />
          <stop offset="1" stopColor="#6366F1" />
        </linearGradient>
      </defs>
      <rect width="64" height="64" rx="16" fill={`url(#${gradientId})`} />
      <path d="M45.5 21.5A17 17 0 1 0 45.5 42.5" fill="none" stroke="#fff" strokeWidth="5.5" strokeLinecap="round" />
      <path d="M27 37l7.5-7.5 4.5 4.5L49 24" fill="none" stroke="#EDE9FE" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="49" cy="24" r="4" fill="#fff" />
    </svg>
  );
}

export function Logo({ collapsed, className }: { collapsed?: boolean; className?: string }) {
  return (
    <span className={cn("flex items-center gap-2.5", className)}>
      <LogoMark />
      {!collapsed && (
        <span className="font-display text-lg font-semibold tracking-tight">
          Chass<span className="text-brand">Emploi</span>
        </span>
      )}
    </span>
  );
}
