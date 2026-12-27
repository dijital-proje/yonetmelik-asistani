import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { api, askStream, type AnswerResult, type Source } from "../api";
import AnswerText from "../components/AnswerText";
import SourceCard from "../components/SourceCard";

const PdfViewer = lazy(() => import("../components/PdfViewer"));

interface Turn {
  question: string;
  draft: string;
  sources: Source[];
  result: AnswerResult | null;
  error: string | null;
  feedback: "up" | "down" | "wrong" | null;
}

const EXAMPLES = [
  "Dört yıllık lisans programını en fazla kaç yılda bitirmem gerekiyor?",
  "Çift anadal programına başvurmanın şartları nelerdir?",
  "Tezli yüksek lisans en çok kaç dönem sürebilir?",
  "Yandal sertifikası diploma yerine geçer mi?",
];

const YEARS = Array.from({ length: 12 }, (_, i) => new Date().getFullYear() - i);

function Confidence({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  const color = value >= 0.7 ? "bg-emerald-500" : value >= 0.4 ? "bg-amber-500" : "bg-rose-500";
  return (
    <div className="flex items-center gap-2 text-xs text-slate-600" aria-label={`Güven skoru yüzde ${pct}`}>
      <span>Güven</span>
      <div className="h-2 w-24 rounded bg-slate-200" aria-hidden>
        <div className={`h-2 rounded ${color}`} style={{ width: `${pct}%` }} />
      </div>
      <span>%{pct}</span>
    </div>
  );
}

export default function ChatPage({ universities }: { universities: string[] }) {
  const [question, setQuestion] = useState("");
  const [entryYear, setEntryYear] = useState<string>("");
  const [level, setLevel] = useState<string>("");
  const [university, setUniversity] = useState<string>("");
  // With a single university loaded, start with it; the student can still switch it off.
  useEffect(() => {
    if (universities.length === 1) setUniversity(universities[0]);
  }, [universities]);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [pdf, setPdf] = useState<Source | null>(null);
  const [focused, setFocused] = useState<{ turn: number; idx: number } | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const update = (i: number, patch: Partial<Turn>) =>
    setTurns((ts) => ts.map((t, k) => (k === i ? { ...t, ...patch } : t)));

  async function submit(q: string) {
    const text = q.trim();
    if (text.length < 3 || busy) return;
    const i = turns.length;
    setTurns((ts) => [...ts, { question: text, draft: "", sources: [], result: null, error: null, feedback: null }]);
    setQuestion("");
    setBusy(true);
    abortRef.current = new AbortController();
    let draft = "";
    try {
      await askStream(
        { question: text, entry_year: entryYear ? Number(entryYear) : undefined, level: level || undefined, university: university || undefined },
        {
          onSources: (sources) => update(i, { sources }),
          onToken: (t) => {
            draft += t;
            update(i, { draft });
          },
          onFinal: (result) => update(i, { result, sources: result.sources }),
        },
        abortRef.current.signal,
      );
    } catch (e) {
      update(i, { error: e instanceof Error ? e.message : "Bilinmeyen hata" });
    } finally {
      setBusy(false);
    }
  }

  async function sendFeedback(i: number, kind: "up" | "down" | "wrong") {
    const t = turns[i];
    if (!t.result?.query_id) return;
    await api("/api/feedback", {
      method: "POST",
      body: JSON.stringify({ query_id: t.result.query_id, rating: kind === "up" ? 1 : -1, wrong_source: kind === "wrong" }),
    }).catch(() => undefined);
    update(i, { feedback: kind });
  }

  function focusSource(turn: number, idx: number) {
    setFocused({ turn, idx });
    document.getElementById(`t${turn}-kaynak-${idx}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  return (
    <div className="space-y-6">
      <section className="card">
        <h1 className="text-xl font-semibold">Yükseköğretim mevzuatına soru sorun</h1>
        <p className="mt-1 text-sm text-slate-600">
          Cevaplar yalnızca 2547 sayılı Kanun, YÖK yönetmelikleri ve seçtiğiniz üniversitenin yönetmeliğine dayanır; her cümle madde düzeyinde kaynak gösterir.
        </p>
        <form
          className="mt-4 space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            submit(question);
          }}
        >
          <label htmlFor="soru" className="sr-only">Sorunuz</label>
          <textarea
            id="soru"
            className="input w-full"
            rows={3}
            maxLength={1000}
            placeholder="Örn. Azami öğrenim süremi aşarsam kaydım silinir mi?"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                submit(question);
              }
            }}
          />
          <div className="flex flex-wrap items-end gap-3">
            {universities.length > 0 && (
              <label className="flex flex-col text-xs text-slate-600">
                Üniversite
                <select className="input mt-1" value={university} onChange={(e) => setUniversity(e.target.value)}>
                  <option value="">Başka bir üniversite</option>
                  {universities.map((u) => (
                    <option key={u} value={u}>{u}</option>
                  ))}
                </select>
              </label>
            )}
            <label className="flex flex-col text-xs text-slate-600">
              Giriş yılı (isteğe bağlı)
              <select className="input mt-1" value={entryYear} onChange={(e) => setEntryYear(e.target.value)}>
                <option value="">Belirtmek istemiyorum</option>
                {YEARS.map((y) => (
                  <option key={y} value={y}>{y}</option>
                ))}
              </select>
            </label>
            <label className="flex flex-col text-xs text-slate-600">
              Program türü (isteğe bağlı)
              <select className="input mt-1" value={level} onChange={(e) => setLevel(e.target.value)}>
                <option value="">Tümü</option>
                <option value="onlisans">Önlisans</option>
                <option value="lisans">Lisans</option>
                <option value="lisansustu">Lisansüstü</option>
              </select>
            </label>
            <button type="submit" className="btn-primary ml-auto" disabled={busy || question.trim().length < 3}>
              {busy ? "Yanıtlanıyor…" : "Sor"}
            </button>
          </div>
        </form>
        {turns.length === 0 && (
          <div className="mt-4 flex flex-wrap gap-2" aria-label="Örnek sorular">
            {EXAMPLES.map((e) => (
              <button key={e} className="btn text-left" onClick={() => submit(e)}>{e}</button>
            ))}
          </div>
        )}
      </section>

      {turns.map((t, i) => (
        <section key={i} className="grid gap-4 lg:grid-cols-5" aria-label={`Soru ${i + 1}`}>
          <div className="space-y-3 lg:col-span-3">
            <div className="rounded-lg bg-indigo-50 p-3 text-sm"><span className="font-medium">Soru:</span> {t.question}</div>
            <div className="card" aria-live="polite" aria-busy={!t.result && !t.error}>
              {t.error && <p className="text-red-700">Hata: {t.error}</p>}
              {!t.result && !t.error && (
                <>
                  <p className="text-xs text-slate-500">{t.draft ? "Taslak (doğrulanıyor)…" : "Kaynaklar aranıyor…"}</p>
                  <p className="mt-1 whitespace-pre-line text-slate-500">{t.draft}</p>
                </>
              )}
              {t.result && (
                <div className="space-y-3">
                  <AnswerText text={t.result.answer} sources={t.sources} onCite={(idx) => focusSource(i, idx)} />
                  {t.result.warnings.length > 0 && (
                    <ul className="space-y-1 rounded-md bg-amber-50 p-2 text-sm text-amber-900">
                      {t.result.warnings.map((w) => (
                        <li key={w}>⚠️ {w}</li>
                      ))}
                    </ul>
                  )}
                  <div className="flex flex-wrap items-center gap-3 border-t pt-2">
                    {!t.result.not_found && <Confidence value={t.result.confidence} />}
                    <div className="ml-auto flex gap-2" role="group" aria-label="Geri bildirim">
                      <button className="btn" aria-pressed={t.feedback === "up"} disabled={!!t.feedback} onClick={() => sendFeedback(i, "up")}>👍 Faydalı</button>
                      <button className="btn" aria-pressed={t.feedback === "down"} disabled={!!t.feedback} onClick={() => sendFeedback(i, "down")}>👎 Faydalı değil</button>
                      <button className="btn" aria-pressed={t.feedback === "wrong"} disabled={!!t.feedback} onClick={() => sendFeedback(i, "wrong")}>Yanlış kaynak</button>
                    </div>
                    {t.feedback && <span className="text-xs text-emerald-700">Teşekkürler, geri bildiriminiz kaydedildi.</span>}
                  </div>
                  <p className="text-xs text-slate-500">{t.result.disclaimer}</p>
                </div>
              )}
            </div>
          </div>
          <aside className="space-y-2 lg:col-span-2" aria-label="Kaynak maddeler">
            <h2 className="text-sm font-semibold text-slate-700">Kaynak maddeler</h2>
            {t.sources.length === 0 && <p className="text-sm text-slate-500">—</p>}
            {[...t.sources]
              .map((s, idx) => ({ s, idx }))
              .sort((a, b) => Number(b.s.cited) - Number(a.s.cited))
              .map(({ s, idx }) => (
                <div key={s.article_id} id={`t${i}-kaynak-${idx}`}>
                  <SourceCard source={s} index={idx} highlighted={focused?.turn === i && focused.idx === idx} onOpenPdf={setPdf} />
                </div>
              ))}
          </aside>
        </section>
      ))}

      {pdf && pdf.page && (
        <Suspense fallback={null}>
          <PdfViewer
          documentId={pdf.document_id}
          title={`${pdf.short_name}, md. ${pdf.display_number}`}
          page={pdf.page}
          bbox={pdf.bbox}
          onClose={() => setPdf(null)}
          />
        </Suspense>
      )}
    </div>
  );
}
