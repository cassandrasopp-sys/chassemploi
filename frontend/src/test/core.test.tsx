import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AiNotice, TagInput } from "@/components/ui/feedback";
import { ScoreGauge } from "@/components/ui/score";
import { ApiError, buildQuery, errorMessage } from "@/lib/api";
import { formatSalary, scoreTone } from "@/lib/utils";

describe("client API", () => {
  it("sérialise les filtres en ignorant les valeurs vides", () => {
    expect(buildQuery({ q: "data", country: ["FR", "BE"], favorites: false, page: 2, source: undefined, empty: "" })).toBe(
      "?q=data&country=FR&country=BE&page=2",
    );
    expect(buildQuery({})).toBe("");
  });

  it("extrait un message lisible des erreurs de l'API", () => {
    expect(errorMessage({ detail: "Offre introuvable." }, 404)).toBe("Offre introuvable.");
    expect(errorMessage({ detail: [{ loc: ["body", "email"], msg: "value is not a valid email address: x" }, { msg: "Champ requis" }] }, 422)).toBe(
      "Adresse email invalide. · Champ requis",
    );
    expect(errorMessage(null, 0)).toMatch(/injoignable/);
    expect(new ApiError(503, "x").aiUnavailable).toBe(true);
  });
});

describe("affichage des scores et salaires", () => {
  it("classe les scores par seuils", () => {
    expect([95, 80, 79, 65, 64, 45, 44].map(scoreTone)).toEqual(["high", "high", "good", "good", "medium", "medium", "low"]);
  });

  it("n'invente jamais de salaire absent", () => {
    expect(formatSalary(null)).toBeNull();
    expect(formatSalary({ annual_eur_min: null, annual_eur_max: null, raw: "Selon profil" })).toBe("Selon profil");
    expect(formatSalary({ annual_eur_min: 40000, annual_eur_max: 45000 })).toMatch(/40.000.€ – 45.000.€ \/ an/);
  });

  it("expose le score aux lecteurs d'écran avec sa provenance", () => {
    render(<ScoreGauge score={82} source="heuristic" />);
    expect(screen.getByRole("img")).toHaveAccessibleName(/82 sur 100.*Excellente compatibilité.*heuristique/);
  });
});

describe("composants", () => {
  it("ajoute et retire des mots-clés au clavier", () => {
    const onChange = vi.fn();
    render(<TagInput value={["SQL"]} onChange={onChange} ariaLabel="Compétences" />);
    const input = screen.getByLabelText("Compétences");
    fireEvent.change(input, { target: { value: "Power BI, SQL" } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onChange).toHaveBeenLastCalledWith(["SQL", "Power BI"]);
    fireEvent.click(screen.getByLabelText("Retirer SQL"));
    expect(onChange).toHaveBeenLastCalledWith([]);
  });

  it("distingue IA non configurée et échec d'appel", () => {
    const { rerender } = render(<AiNotice error={new ApiError(503, "non configurée")} />);
    expect(screen.getByText("Fonction IA non configurée")).toBeInTheDocument();
    rerender(<AiNotice error={new ApiError(502, "Limite de débit atteinte.")} />);
    expect(screen.getByText("L'appel IA a échoué")).toBeInTheDocument();
    expect(screen.getByText("Limite de débit atteinte.")).toBeInTheDocument();
  });
});
