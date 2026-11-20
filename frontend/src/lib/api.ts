/**
 * Client HTTP de l'API ChassEmploi.
 * - La session vit dans un cookie httpOnly : aucun jeton n'est manipulé en JavaScript.
 * - Chaque requête modifiante porte l'en-tête X-Requested-With exigé par l'API (anti-CSRF).
 */

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
  /** 503 = fonction IA non configurée côté serveur (état normal sans clé API). */
  get aiUnavailable() {
    return this.status === 503;
  }
}

type Params = Record<string, string | number | boolean | string[] | null | undefined>;

export function buildQuery(params?: Params): string {
  if (!params) return "";
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "" || value === false) continue;
    if (Array.isArray(value)) value.forEach((v) => search.append(key, v));
    else search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

/** Messages de validation les plus fréquents du serveur, rendus en français. */
function translate(message: string): string {
  if (message.includes("not a valid email address")) return "Adresse email invalide.";
  if (message.includes("Field required")) return "Champ obligatoire manquant.";
  if (message.includes("should have at least")) return "Valeur trop courte.";
  if (message.includes("should have at most")) return "Valeur trop longue.";
  return message;
}

export function errorMessage(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    // Erreurs de validation FastAPI : liste d'objets { loc, msg }.
    if (Array.isArray(detail) && detail.length) {
      return detail
        .map((item) => (item && typeof item === "object" && "msg" in item ? translate(String(item.msg)) : ""))
        .filter(Boolean)
        .join(" · ");
    }
  }
  if (status === 0) return "Serveur injoignable. Vérifiez votre connexion.";
  return `Erreur inattendue (${status}).`;
}

const HEADERS = { "X-Requested-With": "ChassEmploi" };

async function request<T>(method: string, path: string, options: { params?: Params; body?: unknown; form?: FormData } = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}${buildQuery(options.params)}`, {
      method,
      credentials: "include",
      headers: options.body !== undefined ? { ...HEADERS, "Content-Type": "application/json" } : HEADERS,
      body: options.form ?? (options.body !== undefined ? JSON.stringify(options.body) : undefined),
    });
  } catch {
    throw new ApiError(0, errorMessage(null, 0));
  }
  if (response.status === 204) return undefined as T;
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith("/auth/")) window.dispatchEvent(new Event("ce:unauthorized"));
    throw new ApiError(response.status, errorMessage(body, response.status));
  }
  return body as T;
}

export const api = {
  get: <T>(path: string, params?: Params) => request<T>("GET", path, { params }),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, { body: body ?? {} }),
  put: <T>(path: string, body: unknown) => request<T>("PUT", path, { body }),
  patch: <T>(path: string, body: unknown) => request<T>("PATCH", path, { body }),
  delete: <T = void>(path: string, body?: unknown) => request<T>("DELETE", path, { body }),
  upload: <T>(path: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<T>("POST", path, { form });
  },
};

/** Récupère un fichier protégé par la session (aperçu PDF, export). */
export async function fetchFile(path: string): Promise<{ blob: Blob; name: string | null }> {
  const response = await fetch(`/api${path}`, { credentials: "include" });
  if (!response.ok) throw new ApiError(response.status, errorMessage(await response.json().catch(() => null), response.status));
  const name = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") ?? "")?.[1] ?? null;
  return { blob: await response.blob(), name };
}

/** Télécharge un fichier protégé par la session (export PDF/DOCX). */
export async function download(path: string, fallbackName: string) {
  const { blob, name: served } = await fetchFile(path);
  const name = served ?? fallbackName;
  const url = URL.createObjectURL(blob);
  const link = Object.assign(document.createElement("a"), { href: url, download: name });
  link.click();
  URL.revokeObjectURL(url);
}

export type CoachEvent =
  { type: "delta"; text: string } | { type: "tool"; name: string } | { type: "done"; model: string | null } | { type: "error"; message: string };

/** Lit le flux SSE du Coach IA et appelle `onEvent` pour chaque événement. */
export async function streamCoach(conversationId: number, text: string, onEvent: (event: CoachEvent) => void, signal?: AbortSignal) {
  const response = await fetch(`/api/coach/conversations/${conversationId}/messages`, {
    method: "POST",
    credentials: "include",
    headers: { ...HEADERS, "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
    signal,
  });
  if (!response.ok || !response.body) {
    throw new ApiError(response.status, errorMessage(await response.json().catch(() => null), response.status));
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      if (frame.startsWith("data: ")) onEvent(JSON.parse(frame.slice(6)) as CoachEvent);
    }
  }
}
