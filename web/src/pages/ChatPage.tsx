import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { api, askStream, type AnswerResult, type Source } from "../api";
import AnswerText from "../components/AnswerText";
import Icon from "../components/Icon";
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

const STOPPED = "Yanıt durduruldu.";

function Confidence({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  const level = value >= 0.7 ? { bar: "bg-ok", text: "Yüksek güven" } : value >= 0.4 ? { bar: "bg-warn", text: "Orta güven" } : { bar: "bg-danger", text: "Düşük güven" };
  return (
    <div className="flex items-center gap-2 text-xs text-muted" aria-label={`Güven skoru yüzde ${pct}`}>
      <span className="font-medium text-ink">{level.text}</span>
      <div className="h-1.5 w-24 overflow-hidden rounded-full bg-sunken" aria-hidden>
        <div className={`h-full origin-left animate-grow rounded-full ${level.bar}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="tabular-nums">%{pct}</span>
    </div>
  );
}

/** Small pill-shaped select used for the optional question filters. */
function FilterSelect({ label, value, onChange, children }: { label: string; value: string; onChange: (v: string) => void; children: React.ReactNode }) {
  return (
    <label className="flex shrink-0 items-center gap-1.5 rounded-full border border-line bg-paper py-1 pl-3 pr-1 text-xs text-muted transition duration-150 focus-within:border-brand hover:border-brand/40">
      {label}
      <select
        className="max-w-[11rem] cursor-pointer truncate rounded-full bg-transparent py-0.5 pr-1 text-sm font-medium text-ink focus:outline-none"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        {children}
      </select>
    </label>
  );
}

/** Progress shown between submitting a question and the verified answer. */
function Pending({ searching, draft }: { searching: boolean; draft: string }) {
  const steps = [
    { label: "Kaynaklar aranıyor", done: !searching, active: searching },
    { label: "Cevap yazılıyor ve doğrulanıyor", done: false, active: !searching },
  ];
  return (
    <div>
      <ol className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
        {steps.map((s) => (
          <li key={s.label} className={`flex items-center gap-2 transition-colors duration-300 ${s.active ? "font-medium text-ink" : "text-muted"}`}>
            {s.done ? (
              <span className="grid size-4 place-items-center rounded-full bg-ok text-surface">
                <Icon name="check" className="size-3" />
              </span>
            ) : (
              <span className={`size-4 rounded-full border-2 ${s.active ? "animate-spin border-brand border-t-transparent" : "border-line"}`} aria-hidden />
            )}
            {s.label}
          </li>
        ))}
      </ol>
      {draft ? (
        <p className="mt-4 whitespace-pre-line leading-7 text-muted">
          {draft}
          <span aria-hidden className="ml-0.5 inline-block h-4 w-0.5 animate-blink bg-brand align-middle" />
        </p>
      ) : (
        <div className="mt-4 space-y-2.5" aria-hidden>
          <div className="skeleton h-4 w-11/12" />
          <div className="skeleton h-4 w-full" />
          <div className="skeleton h-4 w-3/5" />
        </div>
      )}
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
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const lastTurnRef = useRef<HTMLElement>(null);
  const empty = turns.length === 0;

  // Grow the question box with its content, up to a limit.
  useEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
  }, [question, empty]);

  // Bring each new question to the top of the viewport.
  useEffect(() => {
    if (turns.length > 0) lastTurnRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [turns.length]);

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
      const stopped = e instanceof DOMException && e.name === "AbortError";
      update(i, { error: stopped ? STOPPED : e instanceof Error ? e.message : "Bilinmeyen hata" });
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

  const feedbackClass = (active: boolean) => `btn ${active ? "border-brand bg-brand-soft text-brand disabled:opacity-100" : ""}`;

  return (
    <div className="flex flex-col gap-8">
      {empty && (
        <header className="mx-auto max-w-2xl pt-6 text-center sm:pt-12">
          <p className="eyebrow animate-fade-up">Kaynak gösteren mevzuat asistanı</p>
          <h1 className="mt-3 animate-fade-up text-balance font-display text-4xl font-semibold leading-tight tracking-tight sm:text-5xl" style={{ animationDelay: "60ms" }}>
            Yükseköğretim mevzuatına soru sorun
          </h1>
          <p className="mx-auto mt-4 max-w-xl animate-fade-up text-pretty text-muted" style={{ animationDelay: "120ms" }}>
            Cevaplar yalnızca 2547 sayılı Kanun, YÖK yönetmelikleri ve seçtiğiniz üniversitenin yönetmeliğine dayanır; her cümle madde düzeyinde kaynak gösterir.
          </p>
        </header>
      )}

      {turns.map((t, i) => (
        <section
          key={i}
          ref={i === turns.length - 1 ? lastTurnRef : undefined}
          className="grid scroll-mt-28 gap-5 sm:scroll-mt-20 lg:grid-cols-5"
          aria-label={`Soru ${i + 1}`}
        >
          <div className="space-y-3 lg:col-span-3">
            <div className="flex justify-end">
              <p className="max-w-[85%] animate-fade-up whitespace-pre-line rounded-2xl rounded-br-md bg-brand px-4 py-2.5 text-brand-on shadow-sm">
                <span className="sr-only">Soru: </span>
                {t.question}
              </p>
            </div>
            <div className="card animate-fade-up p-5" style={{ animationDelay: "80ms" }} aria-live="polite" aria-busy={!t.result && !t.error}>
              {t.error && (
                <p className={`flex items-start gap-2 ${t.error === STOPPED ? "text-muted" : "text-danger"}`}>
                  <Icon name={t.error === STOPPED ? "info" : "alert"} className="mt-0.5 size-5" />
                  {t.error === STOPPED ? t.error : `Hata: ${t.error}`}
                </p>
              )}
              {!t.result && !t.error && <Pending searching={t.sources.length === 0 && !t.draft} draft={t.draft} />}
              {t.result && (
                <div className="animate-fade-in space-y-4">
                  {t.result.not_found ? (
                    <div className="flex items-start gap-3">
                      <span className="grid size-9 shrink-0 place-items-center rounded-full bg-sunken text-muted">
                        <Icon name="search" className="size-5" />
                      </span>
                      <AnswerText text={t.result.answer} sources={t.sources} onCite={(idx) => focusSource(i, idx)} />
                    </div>
                  ) : (
                    <AnswerText text={t.result.answer} sources={t.sources} onCite={(idx) => focusSource(i, idx)} />
                  )}
                  {t.result.warnings.length > 0 && (
                    <ul className="space-y-1.5 rounded-xl bg-warn-soft p-3 text-sm text-warn">
                      {t.result.warnings.map((w) => (
                        <li key={w} className="flex items-start gap-2">
                          <Icon name="alert" className="mt-0.5 size-4" />
                          {w}
                        </li>
                      ))}
                    </ul>
                  )}
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-line pt-3">
                    {!t.result.not_found && <Confidence value={t.result.confidence} />}
                    <div className="ml-auto flex flex-wrap gap-1.5" role="group" aria-label="Geri bildirim">
                      <button className={feedbackClass(t.feedback === "up")} aria-pressed={t.feedback === "up"} disabled={!!t.feedback} onClick={() => sendFeedback(i, "up")}>
                        <Icon name="thumbUp" />
                        Faydalı
                      </button>
                      <button className={feedbackClass(t.feedback === "down")} aria-pressed={t.feedback === "down"} disabled={!!t.feedback} onClick={() => sendFeedback(i, "down")}>
                        <Icon name="thumbDown" />
                        Faydalı değil
                      </button>
                      <button className={feedbackClass(t.feedback === "wrong")} aria-pressed={t.feedback === "wrong"} disabled={!!t.feedback} onClick={() => sendFeedback(i, "wrong")}>
                        <Icon name="flag" />
                        Yanlış kaynak
                      </button>
                    </div>
                  </div>
                  {t.feedback && (
                    <p className="flex animate-fade-up items-center gap-1.5 text-sm text-ok">
                      <Icon name="check" />
                      Teşekkürler, geri bildiriminiz kaydedildi.
                    </p>
                  )}
                  <p className="text-xs text-muted">{t.result.disclaimer}</p>
                </div>
              )}
            </div>
          </div>
          <aside className="space-y-3 lg:col-span-2" aria-label="Kaynak maddeler">
            <h2 className="eyebrow flex items-center gap-2 pt-1">
              Kaynak maddeler
              {t.sources.length > 0 && <span className="badge tone-gray animate-fade-in normal-case tracking-normal">{t.sources.length}</span>}
            </h2>
            {t.sources.length === 0 && !t.result && !t.error && (
              <div className="space-y-3" aria-hidden>
                {[0, 1, 2].map((k) => (
                  <div key={k} className="card space-y-2.5 p-4">
                    <div className="skeleton h-4 w-24" />
                    <div className="skeleton h-4 w-4/5" />
                    <div className="skeleton h-3 w-full" />
                    <div className="skeleton h-3 w-2/3" />
                  </div>
                ))}
              </div>
            )}
            {t.sources.length === 0 && (t.result || t.error) && <p className="text-sm text-muted">Kaynak madde yok.</p>}
            {[...t.sources]
              .map((s, idx) => ({ s, idx }))
              .sort((a, b) => Number(b.s.cited) - Number(a.s.cited))
              .map(({ s, idx }, order) => (
                <div key={s.article_id} id={`t${i}-kaynak-${idx}`} className="animate-slide-in" style={{ animationDelay: `${Math.min(order, 8) * 60}ms` }}>
                  <SourceCard source={s} index={idx} highlighted={focused?.turn === i && focused.idx === idx} onOpenPdf={setPdf} />
                </div>
              ))}
          </aside>
        </section>
      ))}

      <div className={empty ? "mx-auto w-full max-w-2xl animate-fade-up" : "sticky bottom-4 z-20 mx-auto w-full max-w-3xl"} style={empty ? { animationDelay: "180ms" } : undefined}>
        <form
          className="card p-2 shadow-lift transition duration-200 focus-within:border-brand/60 focus-within:ring-4 focus-within:ring-brand/10"
          onSubmit={(e) => {
            e.preventDefault();
            submit(question);
          }}
        >
          <label htmlFor="soru" className="sr-only">Sorunuz</label>
          <div className="flex items-end gap-2">
            <textarea
              id="soru"
              ref={inputRef}
              className="min-h-[2.75rem] flex-1 resize-none bg-transparent px-3 py-2.5 text-base placeholder:text-muted/70 focus:outline-none"
              rows={empty ? 2 : 1}
              maxLength={1000}
              placeholder={empty ? "Örn. Azami öğrenim süremi aşarsam kaydım silinir mi?" : "Yeni bir soru sorun…"}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  submit(question);
                }
              }}
            />
            {busy ? (
              <button type="button" className="btn mb-1 mr-1" onClick={() => abortRef.current?.abort()}>
                <Icon name="stop" />
                Durdur
              </button>
            ) : (
              <button type="submit" className="btn-primary mb-1 mr-1" disabled={question.trim().length < 3}>
                Sor
                <Icon name="arrowUp" />
              </button>
            )}
          </div>
          {/* One scrollable row on phones so the docked composer stays short. */}
          <div className="flex items-center gap-2 overflow-x-auto border-t border-line px-2 pb-1 pt-2 sm:flex-wrap sm:overflow-visible">
            {universities.length > 0 && (
              <FilterSelect label="Üniversite" value={university} onChange={setUniversity}>
                <option value="">Başka bir üniversite</option>
                {universities.map((u) => (
                  <option key={u} value={u}>{u}</option>
                ))}
              </FilterSelect>
            )}
            <FilterSelect label="Giriş yılı" value={entryYear} onChange={setEntryYear}>
              <option value="">Belirtilmedi</option>
              {YEARS.map((y) => (
                <option key={y} value={y}>{y}</option>
              ))}
            </FilterSelect>
            <FilterSelect label="Program" value={level} onChange={setLevel}>
              <option value="">Tümü</option>
              <option value="onlisans">Önlisans</option>
              <option value="lisans">Lisans</option>
              <option value="lisansustu">Lisansüstü</option>
            </FilterSelect>
            {empty && <span className="ml-auto hidden text-xs text-muted md:block">Enter ile gönder · Shift+Enter yeni satır</span>}
          </div>
        </form>
      </div>

      {empty && (
        <section className="mx-auto w-full max-w-2xl" aria-label="Örnek sorular">
          <h2 className="eyebrow animate-fade-up" style={{ animationDelay: "240ms" }}>Örnek sorular</h2>
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            {EXAMPLES.map((e, k) => (
              <button
                key={e}
                className="card group flex animate-fade-up items-start gap-3 p-4 text-left text-sm transition duration-200 hover:-translate-y-0.5 hover:border-brand/40 hover:shadow-lift"
                style={{ animationDelay: `${280 + k * 60}ms` }}
                onClick={() => submit(e)}
              >
                <span className="flex-1 leading-relaxed">{e}</span>
                <Icon name="arrowRight" className="mt-0.5 size-4 text-muted transition duration-200 group-hover:translate-x-0.5 group-hover:text-brand" />
              </button>
            ))}
          </div>
        </section>
      )}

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
