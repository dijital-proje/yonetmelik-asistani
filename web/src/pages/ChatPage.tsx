import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, askStream, FALLBACK_TONE, LAYER_TONE, LAYER_TR, type AnswerResult, type Source } from "../api";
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

interface DocCount {
  layer: number;
  articles: number;
}

const TOPICS: { title: string; questions: string[] }[] = [
  {
    title: "Öğrenim süresi ve kayıt",
    questions: [
      "Dört yıllık lisans programını en fazla kaç yılda bitirmem gerekiyor?",
      "Azami öğrenim süremi aşarsam kaydım silinir mi?",
    ],
  },
  {
    title: "Çift anadal ve yandal",
    questions: ["Çift anadal programına başvurmanın şartları nelerdir?", "Yandal sertifikası diploma yerine geçer mi?"],
  },
  {
    title: "Lisansüstü",
    questions: ["Tezli yüksek lisans en çok kaç dönem sürebilir?", "Tez izleme komitesi kaç öğretim üyesinden oluşur?"],
  },
  {
    title: "Sınavlar ve notlar",
    questions: ["Vize notu dersin başarı notunu yüzde kaç etkiler?", "Bütünleme sınavına kimler girebilir?"],
  },
  {
    title: "Yatay geçiş ve yaz okulu",
    questions: ["Kurumlar arası yatay geçiş için hangi şartlar aranır?", "Yaz okulunda en fazla kaç ders alabilirim?"],
  },
  {
    title: "Disiplin",
    questions: ["Kınama cezası hangi durumlarda verilir?", "Disiplin cezasına nasıl itiraz edilir?"],
  },
];

const HOW_IT_WORKS = [
  "Sorunuzu günlük dille yazın; isterseniz giriş yılı ve program türü seçin.",
  "Sistem, mevzuat içinden soruyla ilgili maddeleri bulur.",
  "Cevap, dayandığı maddelerle birlikte gösterilir. Uygun madde yoksa “bulunamadı” denir.",
];

const YEARS = Array.from({ length: 12 }, (_, i) => new Date().getFullYear() - i);

const STOPPED = "Yanıt durduruldu.";

function Confidence({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  const level = value >= 0.7 ? { bar: "bg-ok", text: "Yüksek güven" } : value >= 0.4 ? { bar: "bg-accent", text: "Orta güven" } : { bar: "bg-danger", text: "Düşük güven" };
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

/** Labelled select; label and value share one box so their left edges line up. */
function FilterSelect({ label, value, onChange, children }: { label: string; value: string; onChange: (v: string) => void; children: React.ReactNode }) {
  return (
    <label className="relative flex shrink-0 flex-col rounded-md border border-line bg-surface px-3 pb-1.5 pt-1 transition duration-150 focus-within:border-brand focus-within:ring-2 focus-within:ring-brand/20 hover:border-muted/50">
      <span className="text-xs text-muted">{label}</span>
      <select
        className="max-w-[13rem] cursor-pointer appearance-none truncate bg-transparent p-0 pr-6 text-sm font-medium text-ink focus:outline-none"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        {children}
      </select>
      <Icon name="chevronDown" className="pointer-events-none absolute bottom-2 right-2.5 size-3.5 text-muted" />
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

/** Home-page side panel: what the corpus covers, from the live document list. */
function Coverage() {
  const [docs, setDocs] = useState<DocCount[] | null>(null);
  useEffect(() => {
    api<DocCount[]>("/api/documents").then(setDocs).catch(() => setDocs([]));
  }, []);
  const rows = useMemo(() => {
    const byLayer = new Map<number, number>();
    (docs ?? []).forEach((d) => byLayer.set(d.layer, (byLayer.get(d.layer) ?? 0) + 1));
    return [...byLayer.entries()].sort((a, b) => a[0] - b[0]);
  }, [docs]);
  const articles = (docs ?? []).reduce((n, d) => n + d.articles, 0);
  const max = Math.max(1, ...rows.map(([, n]) => n));

  return (
    <section className="card p-5" aria-label="Kapsamdaki mevzuat">
      <h2 className="font-semibold">Kapsamdaki mevzuat</h2>
      {!docs ? (
        <div className="mt-4 space-y-3" role="status" aria-label="Yükleniyor">
          <div className="skeleton h-8 w-2/3" />
          <div className="skeleton h-4 w-full" />
          <div className="skeleton h-4 w-full" />
        </div>
      ) : docs.length === 0 ? (
        <p className="mt-2 text-sm text-muted">Belge listesi alınamadı.</p>
      ) : (
        <>
          <dl className="mt-3 grid grid-cols-2 gap-3">
            <div className="rounded-md bg-sunken px-3 py-2">
              <dt className="text-xs text-muted">Belge</dt>
              <dd className="text-2xl font-semibold tabular-nums">{docs.length}</dd>
            </div>
            <div className="rounded-md bg-sunken px-3 py-2">
              <dt className="text-xs text-muted">Madde</dt>
              <dd className="text-2xl font-semibold tabular-nums">{articles.toLocaleString("tr")}</dd>
            </div>
          </dl>
          <ul className="mt-4 space-y-3 text-sm">
            {rows.map(([layer, n]) => (
              <li key={layer}>
                <div className="flex justify-between gap-2">
                  <span>{(LAYER_TR[layer] ?? `Katman ${layer}`).split(" · ")[1] ?? `Katman ${layer}`}</span>
                  <span className="tabular-nums text-muted">{n}</span>
                </div>
                <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-sunken" aria-hidden>
                  <div className={`h-full origin-left animate-grow rounded-full ${(LAYER_TONE[layer] ?? FALLBACK_TONE).stripe}`} style={{ width: `${(n / max) * 100}%` }} />
                </div>
              </li>
            ))}
          </ul>
          <Link to="/mevzuat" className="link mt-4 inline-flex items-center gap-1 text-sm">
            Tüm belgelere göz at
            <Icon name="arrowRight" />
          </Link>
        </>
      )}
    </section>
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

  const composer = (
    <form
      className={`card p-3 transition duration-150 focus-within:border-brand focus-within:ring-2 focus-within:ring-brand/20 ${empty ? "" : "shadow-lift"}`}
      onSubmit={(e) => {
        e.preventDefault();
        submit(question);
      }}
    >
      <label htmlFor="soru" className="sr-only">Sorunuz</label>
      <textarea
        id="soru"
        ref={inputRef}
        className="block w-full resize-none bg-transparent px-0.5 py-1 text-base placeholder:text-muted/70 focus:outline-none"
        rows={empty ? 3 : 1}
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
      <div className="mt-2 flex flex-wrap items-end gap-3 border-t border-line pt-3">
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
        <FilterSelect label="Program türü" value={level} onChange={setLevel}>
          <option value="">Tümü</option>
          <option value="onlisans">Önlisans</option>
          <option value="lisans">Lisans</option>
          <option value="lisansustu">Lisansüstü</option>
        </FilterSelect>
        <div className="ml-auto flex shrink-0 items-center gap-3">
          {empty && <span className="hidden text-xs text-muted 2xl:block">Enter ile gönder · Shift+Enter yeni satır</span>}
          {busy ? (
            <button type="button" className="btn py-2" onClick={() => abortRef.current?.abort()}>
              <Icon name="stop" />
              Durdur
            </button>
          ) : (
            <button type="submit" className="btn-primary" disabled={question.trim().length < 3}>
              Sor
              <Icon name="arrowRight" />
            </button>
          )}
        </div>
      </div>
    </form>
  );

  return (
    <div className="flex flex-col gap-6">
      {empty && (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_22rem]">
          <div className="min-w-0 space-y-6">
            <header className="animate-fade-up">
              <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Yönetmelikle ilgili sorunuzu yazın</h1>
              <p className="mt-2 max-w-3xl text-muted">
                Cevaplar yalnızca 2547 sayılı Kanun, YÖK yönetmelikleri ve seçtiğiniz üniversitenin yönetmeliğine dayanır; her cümle madde düzeyinde kaynak gösterir.
              </p>
            </header>
            <div className="animate-fade-up" style={{ animationDelay: "60ms" }}>{composer}</div>
            <section aria-label="Örnek sorular">
              <h2 className="animate-fade-up font-semibold" style={{ animationDelay: "100ms" }}>Konulara göre örnek sorular</h2>
              <div className="mt-3 grid gap-3 sm:grid-cols-2 2xl:grid-cols-3">
                {TOPICS.map((topic, k) => (
                  <div key={topic.title} className="card animate-fade-up p-4" style={{ animationDelay: `${140 + k * 40}ms` }}>
                    <h3 className="text-sm font-semibold">{topic.title}</h3>
                    <ul className="-mx-2 mt-2">
                      {topic.questions.map((q) => (
                        <li key={q}>
                          <button
                            className="group flex w-full items-start gap-2 rounded-md px-2 py-1.5 text-left text-sm text-muted transition-colors duration-150 hover:bg-brand-soft hover:text-brand"
                            onClick={() => submit(q)}
                          >
                            <span className="flex-1 leading-relaxed">{q}</span>
                            <Icon name="arrowRight" className="mt-1 size-3.5 opacity-0 transition duration-150 group-hover:translate-x-0.5 group-hover:opacity-100" />
                          </button>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </section>
          </div>
          <aside className="animate-fade-up space-y-4" style={{ animationDelay: "120ms" }}>
            <Coverage />
            <section className="card p-5" aria-label="Nasıl çalışır">
              <h2 className="font-semibold">Nasıl çalışır?</h2>
              <ol className="mt-3 space-y-3 text-sm">
                {HOW_IT_WORKS.map((step, k) => (
                  <li key={step} className="flex gap-3">
                    <span className="grid size-6 shrink-0 place-items-center rounded-full bg-brand-soft text-xs font-semibold text-brand">{k + 1}</span>
                    <span className="leading-relaxed text-muted">{step}</span>
                  </li>
                ))}
              </ol>
            </section>
          </aside>
        </div>
      )}

      {turns.map((t, i) => (
        <section
          key={i}
          ref={i === turns.length - 1 ? lastTurnRef : undefined}
          className="grid scroll-mt-4 grid-cols-1 gap-5 lg:grid-cols-5"
          aria-label={`Soru ${i + 1}`}
        >
          <div className="min-w-0 space-y-3 lg:col-span-3">
            <p className="animate-fade-up whitespace-pre-line rounded-lg border border-brand/20 bg-brand-soft px-4 py-3 font-medium">
              <span className="mb-0.5 block text-xs font-semibold text-brand">Soru</span>
              {t.question}
            </p>
            <div className="card animate-fade-up p-5" style={{ animationDelay: "60ms" }} aria-live="polite" aria-busy={!t.result && !t.error}>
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
                    <ul className="space-y-1.5 rounded-md bg-warn-soft p-3 text-sm text-warn">
                      {t.result.warnings.map((w) => (
                        <li key={w} className="flex items-start gap-2">
                          <Icon name="alert" className="mt-0.5" />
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
          <aside className="min-w-0 space-y-3 lg:col-span-2" aria-label="Kaynak maddeler">
            <h2 className="flex items-center gap-2 font-semibold">
              Kaynak maddeler
              {t.sources.length > 0 && <span className="badge tone-gray animate-fade-in">{t.sources.length}</span>}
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
                <div key={s.article_id} id={`t${i}-kaynak-${idx}`} className="animate-slide-in" style={{ animationDelay: `${Math.min(order, 8) * 50}ms` }}>
                  <SourceCard source={s} index={idx} highlighted={focused?.turn === i && focused.idx === idx} onOpenPdf={setPdf} />
                </div>
              ))}
          </aside>
        </section>
      ))}

      {!empty && <div className="sticky bottom-4 z-20 lg:w-3/5 lg:pr-3">{composer}</div>}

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
