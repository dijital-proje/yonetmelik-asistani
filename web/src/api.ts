export interface Source {
  article_id: string;
  document_id: string;
  document_title: string;
  short_name: string;
  number: string;
  display_number: string;
  title: string | null;
  text: string;
  /** Paragraphs the answer cites, verbatim. */
  cited_text?: string | null;
  layer: number;
  doc_type: string;
  institution: string;
  source_url: string | null;
  page: number | null;
  page_end: number | null;
  bbox: number[] | null;
  valid_from: string | null;
  repealed: boolean;
  score: number;
  via: "search" | "citation";
  cited_from: string | null;
  warnings: string[];
  cited: boolean;
  label: string;
}

export interface AnswerResult {
  question: string;
  answer: string;
  sources: Source[];
  cited: string[];
  confidence: number;
  not_found: boolean;
  warnings: string[];
  conflict: string | null;
  disclaimer: string;
  llm: string;
  query_id: number | null;
}

export interface AskParams {
  question: string;
  entry_year?: number;
  level?: string;
  university?: string;
}

export const DOC_TYPE_TR: Record<string, string> = {
  kanun: "Kanun",
  cb_karari: "Cumhurbaşkanı Kararı",
  yonetmelik: "Yönetmelik",
  usul_esas: "Usul ve Esaslar",
  yonerge: "Yönerge",
  sss: "SSS",
  duyuru: "Duyuru",
};

export const LAYER_TR: Record<number, string> = {
  1: "Katman 1 · Kanun / CB kararı",
  2: "Katman 2 · YÖK",
  3: "Katman 3 · Üniversite",
  4: "Katman 4 · Fakülte",
};

/** Badge tone and stripe colour per norm layer (1 = law … 4 = faculty). */
export const LAYER_TONE: Record<number, { badge: string; stripe: string }> = {
  1: { badge: "tone-gold", stripe: "bg-accent" },
  2: { badge: "tone-blue", stripe: "bg-brand" },
  3: { badge: "tone-green", stripe: "bg-ok" },
  4: { badge: "tone-plum", stripe: "bg-plum" },
};

export const FALLBACK_TONE = { badge: "tone-gray", stripe: "bg-line" };

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(path, {
    credentials: "same-origin",
    headers: init?.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : undefined,
    ...init,
  });
  if (!r.ok) {
    let detail = r.statusText;
    try {
      detail = (await r.json()).detail ?? detail;
    } catch {
      /* not json */
    }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return r.json() as Promise<T>;
}

/** POST /api/ask/stream (server-sent events). */
export async function askStream(
  params: AskParams,
  handlers: {
    onSources: (s: Source[]) => void;
    onToken: (t: string) => void;
    onFinal: (a: AnswerResult) => void;
  },
  signal?: AbortSignal,
): Promise<void> {
  const r = await fetch("/api/ask/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
    signal,
  });
  if (!r.ok || !r.body) throw new Error(`Sunucu hatası (${r.status})`);
  const reader = r.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let idx;
    while ((idx = buf.indexOf("\n\n")) >= 0) {
      const raw = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      const data = raw
        .split("\n")
        .filter((l) => l.startsWith("data: "))
        .map((l) => l.slice(6))
        .join("\n");
      if (!data) continue;
      const ev = JSON.parse(data);
      if (ev.type === "sources") handlers.onSources(ev.sources);
      else if (ev.type === "token") handlers.onToken(ev.text);
      else if (ev.type === "final") handlers.onFinal(ev.answer);
    }
  }
}
