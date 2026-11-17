import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ThemeSwitcher } from "@/components/layout/ThemeSwitcher";
import { ChartFrame, Donut } from "@/components/ui/charts";
import { CompanyLogo, companyInitials, DestinationCard } from "@/components/ui/visuals";
import { adoptAccountPreference, readStoredPreference, resetThemeStoreForTests, resolveTheme, setThemePreference, THEME_STORAGE_KEY } from "@/lib/theme";

/** Simule la préférence du système d'exploitation. */
function mockSystem(dark: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn().mockImplementation((query: string) => ({
      matches: dark && query.includes("dark"),
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })),
  );
}

describe("préférence de thème", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, status: 204, json: async () => null }));
    mockSystem(false);
    resetThemeStoreForTests();
  });
  afterEach(() => vi.unstubAllGlobals());

  it("ne suit le système que lorsque « Système » est choisi", () => {
    expect(resolveTheme("system", true)).toBe("dark");
    expect(resolveTheme("system", false)).toBe("light");
    expect(resolveTheme("light", true)).toBe("light");
    expect(resolveTheme("dark", false)).toBe("dark");
  });

  it("vaut « Système » par défaut et applique le thème du système", () => {
    expect(readStoredPreference()).toBeNull();
    expect(document.documentElement.dataset.themePref).toBe("system");
    expect(document.documentElement.dataset.theme).toBe("light");
    mockSystem(true);
    resetThemeStoreForTests();
    expect(document.documentElement.dataset.theme).toBe("dark");
  });

  it("mémorise le choix, l'applique et l'envoie au compte", () => {
    mockSystem(true);
    setThemePreference("light");
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe("light");
    expect(document.documentElement.dataset.theme).toBe("light"); // le système sombre est ignoré
    expect(fetch).toHaveBeenCalledWith("/api/account", expect.objectContaining({ method: "PATCH", body: JSON.stringify({ theme: "light" }) }));
    resetThemeStoreForTests(); // équivalent d'un rechargement de page
    expect(document.documentElement.dataset.theme).toBe("light");
  });

  it("n'adopte la préférence du compte que si l'appareil n'en a pas", () => {
    adoptAccountPreference("dark");
    expect(readStoredPreference()).toBe("dark");
    expect(fetch).not.toHaveBeenCalled(); // la valeur vient du serveur : rien à lui renvoyer
    adoptAccountPreference("light");
    expect(readStoredPreference()).toBe("dark"); // le choix local fait foi
    localStorage.clear();
    adoptAccountPreference("violet");
    expect(readStoredPreference()).toBeNull(); // valeur inconnue ignorée
  });

  it("expose trois options au clavier et aux lecteurs d'écran", () => {
    render(<ThemeSwitcher showLabels />);
    const radios = screen.getAllByRole("radio");
    expect(radios.map((radio) => radio.textContent)).toEqual(["Jour", "Nuit", "Système"]);
    expect(screen.getByRole("radio", { name: "Système" })).toHaveAttribute("aria-checked", "true");
    fireEvent.click(screen.getByRole("radio", { name: "Nuit" }));
    expect(screen.getByRole("radio", { name: "Nuit" })).toHaveAttribute("aria-checked", "true");
    expect(document.documentElement.dataset.theme).toBe("dark");
    fireEvent.keyDown(screen.getByRole("radiogroup"), { key: "ArrowRight" });
    expect(screen.getByRole("radio", { name: "Système" })).toHaveAttribute("aria-checked", "true");
    fireEvent.keyDown(screen.getByRole("radiogroup"), { key: "ArrowLeft" });
    fireEvent.keyDown(screen.getByRole("radiogroup"), { key: "ArrowLeft" });
    expect(readStoredPreference()).toBe("light");
  });
});

describe("visuels", () => {
  it("remplace un logo absent par un monogramme stable", () => {
    expect(companyInitials("Sopra Steria")).toBe("SS");
    expect(companyInitials("ALTEN")).toBe("AL");
    expect(companyInitials("L'Oréal — Groupe")).toBe("LO");
    expect(companyInitials(null)).toBe("?");
    const { container, rerender } = render(<CompanyLogo name="Wavestone" />);
    const first = (container.firstChild as HTMLElement).style.background;
    rerender(<CompanyLogo name="Wavestone" />);
    expect((container.firstChild as HTMLElement).style.background).toBe(first);
    expect(container.querySelector("img")).toBeNull(); // aucun emplacement d'image cassé
  });

  it("illustre un pays connu et dessine un visuel pour un pays sans photo", () => {
    const { rerender } = render(
      <MemoryRouter>
        <DestinationCard code="BE" label="Belgique" offers={24} cities={["Bruxelles", "Namur"]} to="/offres?country=BE" />
      </MemoryRouter>,
    );
    const image = screen.getByRole("img");
    expect(image).toHaveAttribute("alt", expect.stringContaining("Grand-Place"));
    expect(image).toHaveAttribute("loading", "lazy");
    expect(image).toHaveAttribute("width", "640");
    expect(screen.getByText("24 offres conformes")).toBeInTheDocument();
    expect(screen.getByText(/Julian Lupyan, CC0/)).toBeInTheDocument();
    rerender(
      <MemoryRouter>
        <DestinationCard code="ES" label="Espagne" offers={1} cities={[]} to="/offres?country=ES" />
      </MemoryRouter>,
    );
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.getByText("1 offre conforme")).toBeInTheDocument();
  });
});

describe("graphiques", () => {
  const frame = { title: "Où en sont mes candidatures ?", description: "Répartition par étape." };

  it("distingue aucune donnée, données insuffisantes et erreur", () => {
    const { rerender } = render(
      <ChartFrame {...frame} state="empty" message="Aucune candidature enregistrée.">
        <div />
      </ChartFrame>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Aucune donnée pour l'instant");
    rerender(
      <ChartFrame {...frame} state="insufficient" message="3 annonces seulement.">
        <div />
      </ChartFrame>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Données insuffisantes");
    expect(screen.getByRole("status")).toHaveTextContent("3 annonces seulement.");
    rerender(
      <ChartFrame {...frame} state="error" message="Serveur injoignable.">
        <div />
      </ChartFrame>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Chargement impossible");
  });

  it("offre une alternative tabulaire et un résumé textuel", () => {
    render(
      <ChartFrame
        {...frame}
        state="ready"
        summary="12 candidatures : Envoyées 9, Refusées 3."
        table={{
          caption: "Candidatures par étape",
          columns: ["Étape", "Candidatures"],
          rows: [
            ["Envoyées", 9],
            ["Refusées", 3],
          ],
        }}
      >
        <div data-testid="chart" />
      </ChartFrame>,
    );
    expect(screen.getByText("12 candidatures : Envoyées 9, Refusées 3.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Voir les données/ }));
    expect(screen.getByRole("table", { name: "Candidatures par étape" })).toBeInTheDocument();
    expect(screen.getByRole("rowheader", { name: "Refusées" })).toBeInTheDocument();
    expect(screen.queryByTestId("chart")).toBeNull();
  });

  it("écrit effectifs et parts dans la légende de l'anneau, y compris pour une catégorie vide", () => {
    render(
      <Donut
        centerLabel="candidatures"
        slices={[
          { key: "sent", label: "Envoyées, en attente", value: 3, href: "/candidatures?statut=sent" },
          { key: "rejected", label: "Refusées", value: 1, href: "/candidatures?statut=rejected" },
          { key: "offer", label: "Proposition ou acceptée", value: 0 },
        ]}
        renderLink={(slice, children) => <a href={slice.href}>{children}</a>}
      />,
    );
    expect(screen.getByText("4")).toBeInTheDocument(); // total au centre
    expect(screen.getByRole("link", { name: /Envoyées, en attente.*3.*75 %/ })).toHaveAttribute("href", "/candidatures?statut=sent");
    expect(screen.getByText("Proposition ou acceptée").closest("li")).toHaveTextContent("0 %");
  });
});
