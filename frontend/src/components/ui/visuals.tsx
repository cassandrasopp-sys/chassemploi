/**
 * Éléments visuels partagés : logo d'entreprise (ou monogramme de remplacement), carte de
 * destination illustrée, crédits photo et illustrations d'états vides.
 */
import { MapPin } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { DESTINATION_PHOTOS, type PhotoCredit } from "@/lib/images";
import { cn } from "@/lib/utils";

/** Teintes de monogramme : paires fond/texte contrastées dans les deux thèmes (texte blanc ≥ 4.5:1). */
const MONOGRAM_COLORS = ["#6d31a2", "#4f46e5", "#0369a1", "#047857", "#9d174d", "#92400e", "#475569"];

/** Initiales stables d'un nom d'entreprise (2 lettres au plus). */
export function companyInitials(name: string | null | undefined): string {
  const words = (name ?? "")
    .replace(/[^\p{L}\p{N} ]/gu, " ")
    .split(/\s+/)
    .filter(Boolean);
  if (!words.length) return "?";
  return (words.length === 1 ? words[0].slice(0, 2) : words[0][0] + words[1][0]).toUpperCase();
}

/**
 * Logo d'entreprise. Aucune source de logos autorisée n'étant branchée, le composant affiche
 * un monogramme : initiales sur une teinte dérivée du nom (toujours la même pour une même
 * entreprise). Si une `src` est fournie un jour, le logo est posé sur un support neutre
 * (`--logo-plate`) pour garder ses couleurs d'origine dans les deux thèmes.
 */
export function CompanyLogo({ name, src, size = 44, className }: { name: string | null | undefined; src?: string | null; size?: number; className?: string }) {
  const style = { width: size, height: size };
  if (src) {
    return (
      <span
        className={cn("grid shrink-0 place-items-center overflow-hidden rounded-xl border border-line bg-[var(--logo-plate)] p-1.5", className)}
        style={style}
      >
        <img src={src} alt={`Logo ${name ?? ""}`} width={size} height={size} loading="lazy" decoding="async" className="h-full w-full object-contain" />
      </span>
    );
  }
  const text = name ?? "";
  let hash = 0;
  for (let i = 0; i < text.length; i += 1) hash = (hash * 31 + text.charCodeAt(i)) >>> 0;
  return (
    <span
      aria-hidden
      className={cn("grid shrink-0 place-items-center rounded-xl font-display font-semibold text-white", className)}
      style={{ ...style, background: MONOGRAM_COLORS[hash % MONOGRAM_COLORS.length], fontSize: size * 0.36 }}
    >
      {companyInitials(name)}
    </span>
  );
}

/** Mention de crédit discrète, toujours accompagnée d'un lien vers la source. */
export function PhotoCreditLine({ credit, className }: { credit: PhotoCredit; className?: string }) {
  return (
    <a
      href={credit.sourceUrl}
      target="_blank"
      rel="noopener noreferrer"
      className={cn("text-[10px] leading-tight underline-offset-2 hover:underline", className)}
    >
      Photo : {credit.author}, {credit.license}
    </a>
  );
}

/**
 * Carte de destination : photo réelle du pays lorsqu'elle existe dans le registre, sinon un
 * visuel graphique (jamais d'emplacement vide ni d'image cassée). Les dimensions sont
 * réservées par `aspect-[4/3]` : aucun décalage de mise en page au chargement.
 */
export function DestinationCard({ code, label, offers, cities, to }: { code: string; label: string; offers: number; cities: string[]; to: string }) {
  const photo = DESTINATION_PHOTOS[code];
  return (
    <article className="group relative isolate flex aspect-[4/3] flex-col justify-end overflow-hidden rounded-2xl border border-line shadow-soft">
      {photo ? (
        <img
          src={photo.card}
          alt={photo.alt}
          width={640}
          height={480}
          loading="lazy"
          decoding="async"
          className="absolute inset-0 -z-20 h-full w-full object-cover transition-transform duration-500 group-hover:scale-[1.04] motion-reduce:transition-none"
        />
      ) : (
        <div aria-hidden className="bg-brand absolute inset-0 -z-20 grid place-items-center">
          <span className="font-display text-7xl font-semibold text-white/25">{code}</span>
        </div>
      )}
      <div aria-hidden className="absolute inset-0 -z-10" style={{ background: "var(--scrim)" }} />
      <div className="p-4 text-white">
        <h3 className="font-display text-xl font-semibold">
          <Link
            to={to}
            className="after:absolute after:inset-0 after:rounded-2xl focus-visible:outline-none focus-visible:after:outline-2 focus-visible:after:outline-white"
          >
            {label}
          </Link>
        </h3>
        <p className="mt-0.5 text-sm font-medium">
          {offers} offre{offers > 1 ? "s" : ""} conforme{offers > 1 ? "s" : ""}
        </p>
        {cities.length > 0 && (
          <p className="mt-1 flex items-center gap-1 text-xs text-white/85">
            <MapPin className="h-3 w-3 shrink-0" aria-hidden />
            <span className="truncate">{cities.join(" · ")}</span>
          </p>
        )}
        {photo && <PhotoCreditLine credit={photo} className="relative z-10 mt-2 inline-block text-white/70" />}
      </div>
    </article>
  );
}

/** Titre de section avec lien « voir tout » optionnel : même rythme sur toutes les pages. */
export function SectionHeading({ id, title, description, action }: { id?: string; title: string; description?: string; action?: ReactNode }) {
  return (
    <div className="mb-4 flex flex-wrap items-end justify-between gap-x-4 gap-y-1">
      <div className="min-w-0">
        <h2 id={id} className="text-xl font-semibold">
          {title}
        </h2>
        {description && <p className="mt-0.5 text-sm text-muted">{description}</p>}
      </div>
      {action}
    </div>
  );
}

/**
 * Illustration vectorielle des états vides et des étapes : une trajectoire vers une cible,
 * reprise du logo. Dessinée avec les jetons du thème, donc correcte en Jour comme en Nuit.
 */
export function PathIllustration({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 240 140" className={className} aria-hidden>
      <defs>
        <linearGradient id="path-line" x1="0" y1="1" x2="1" y2="0">
          <stop offset="0" stopColor="var(--accent)" />
          <stop offset="1" stopColor="var(--primary)" />
        </linearGradient>
      </defs>
      <rect x="8" y="78" width="54" height="44" rx="10" fill="var(--surface-3)" />
      <rect x="18" y="90" width="26" height="5" rx="2.5" fill="var(--chart-muted)" />
      <rect x="18" y="101" width="34" height="5" rx="2.5" fill="var(--chart-muted)" />
      <rect x="92" y="48" width="54" height="44" rx="10" fill="var(--surface-3)" />
      <rect x="102" y="60" width="30" height="5" rx="2.5" fill="var(--chart-muted)" />
      <rect x="102" y="71" width="22" height="5" rx="2.5" fill="var(--chart-muted)" />
      <path
        d="M36 74 C 60 40, 84 70, 118 44 S 170 30, 196 34"
        fill="none"
        stroke="url(#path-line)"
        strokeWidth="4"
        strokeLinecap="round"
        strokeDasharray="1 10"
      />
      <circle cx="200" cy="34" r="26" fill="none" stroke="var(--primary)" strokeOpacity="0.25" strokeWidth="6" />
      <circle cx="200" cy="34" r="14" fill="none" stroke="var(--primary)" strokeOpacity="0.55" strokeWidth="5" />
      <circle cx="200" cy="34" r="5" fill="var(--primary)" />
    </svg>
  );
}
