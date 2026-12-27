import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { api, DOC_TYPE_TR, FALLBACK_TONE, LAYER_TONE, LAYER_TR } from "../api";
import Icon from "../components/Icon";

const PdfViewer = lazy(() => import("../components/PdfViewer"));

interface Edge {
  target?: string | null;
  source?: string;
  type: string;
  hint?: string | null;
}

interface ArticleView {
  id: string;
  number: string;
  display_number: string;
  title: string | null;
  section: string | null;
  text: string;
  repealed: boolean;
  valid_from: string | null;
  page_start: number | null;
  bbox: number[] | null;
  cites: Edge[];
  cited_by: Edge[];
  changes: { by: string; type: string; date: string | null }[];
}

interface DocView {
  document: {
    id: string;
    title: string;
    short_name: string;
    doc_type: string;
    layer: number;
    institution: string;
    source_url: string | null;
    rg_date: string | null;
    rg_number: string | null;
    effective_date: string | null;
    versions: { version: number; downloaded_at: string; raw_path: string }[];
    parse_warnings: string[];
  };
  articles: ArticleView[];
}

interface Diff {
  changes: { number: string; status: string; diff: string[] }[];
}

const docOf = (aid: string) => aid.split(":")[0];
const articleLink = (aid: string) => `/mevzuat/${encodeURIComponent(docOf(aid))}#${encodeURIComponent(aid)}`;

function changeLabel(c: { by: string; type: string; date: string | null }) {
  const m = c.by.match(/^ext:kanun:(\d+):md(\d+)$/);
  const what = m ? `${m[1]} s. Kanun md. ${m[2]}` : c.by.replace(/^ext:rg:/, "RG ").replace(/:(\d+)$/, " sayı $1");
  return `${c.type === "yururlukten_kaldirir" ? "Kaldıran" : "Değiştiren"}: ${what}${c.date ? ` (${c.date})` : ""}`;
}

function Meta({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-0.5 text-sm font-medium">{children}</dd>
    </div>
  );
}

function Loading() {
  return (
    <div className="space-y-4" role="status" aria-label="Yükleniyor">
      <div className="card space-y-3 p-6">
        <div className="skeleton h-5 w-28" />
        <div className="skeleton h-8 w-3/4" />
        <div className="skeleton h-4 w-1/2" />
      </div>
      {[0, 1, 2].map((k) => (
        <div key={k} className="card space-y-2.5 p-5">
          <div className="skeleton h-5 w-40" />
          <div className="skeleton h-4 w-full" />
          <div className="skeleton h-4 w-11/12" />
          <div className="skeleton h-4 w-2/3" />
        </div>
      ))}
    </div>
  );
}

export default function DocumentPage() {
  const { docId = "" } = useParams();
  const { hash } = useLocation();
  const [data, setData] = useState<DocView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pdf, setPdf] = useState<ArticleView | null>(null);
  const [diff, setDiff] = useState<Diff | null>(null);
  const [tocQuery, setTocQuery] = useState("");
  const target = hash ? decodeURIComponent(hash.slice(1)) : "";

  useEffect(() => {
    setData(null);
    api<DocView>(`/api/documents/${encodeURIComponent(docId)}`).then(setData).catch((e) => setError(e.message));
  }, [docId]);

  useEffect(() => {
    if (data && target) document.getElementById(target)?.scrollIntoView({ block: "start" });
  }, [data, target]);

  const toc = useMemo(() => {
    const needle = tocQuery.toLocaleLowerCase("tr");
    return (data?.articles ?? []).filter((a) => `${a.display_number} ${a.title ?? ""}`.toLocaleLowerCase("tr").includes(needle));
  }, [data, tocQuery]);

  if (error)
    return (
      <p role="alert" className="card flex items-start gap-2 border-danger/30 bg-danger-soft p-4 text-danger">
        <Icon name="alert" className="mt-0.5 size-5" />
        {error}
      </p>
    );
  if (!data) return <Loading />;
  const d = data.document;
  const tone = LAYER_TONE[d.layer] ?? FALLBACK_TONE;
  const versions = [...d.versions].sort((a, b) => a.version - b.version);
  const hasPdf = versions.some((v) => v.raw_path.endsWith(".pdf"));

  return (
    <div className="space-y-5">
      <Link to="/mevzuat" className="btn-ghost -ml-3">
        <Icon name="arrowLeft" />
        Belge listesi
      </Link>

      <header className="card relative overflow-hidden p-6 pl-7">
        <span aria-hidden className={`absolute inset-y-0 left-0 w-1.5 ${tone.stripe}`} />
        <div className="flex flex-wrap items-center gap-1.5">
          <span className={`badge ${tone.badge}`}>{DOC_TYPE_TR[d.doc_type] ?? d.doc_type}</span>
          <span className="badge tone-gray">{LAYER_TR[d.layer] ?? `Katman ${d.layer}`}</span>
        </div>
        <h1 className="mt-3 text-balance font-display text-2xl font-semibold leading-tight tracking-tight sm:text-3xl">{d.title}</h1>
        <dl className="mt-4 flex flex-wrap gap-x-8 gap-y-3">
          <Meta label="Kurum">{d.institution}</Meta>
          {d.rg_date && (
            <Meta label="Resmî Gazete">
              {d.rg_date}
              {d.rg_number ? ` / ${d.rg_number}` : ""}
            </Meta>
          )}
          {d.effective_date && <Meta label="Yürürlük">{d.effective_date}</Meta>}
          <Meta label="Madde">{data.articles.length}</Meta>
          <Meta label="İndirilmiş sürüm">{versions.length}</Meta>
        </dl>
        <div className="mt-4 flex flex-wrap gap-2">
          {d.source_url && (
            <a className="btn" href={d.source_url} target="_blank" rel="noreferrer">
              <Icon name="external" />
              Resmî kaynak
            </a>
          )}
          {versions.length > 1 && (
            <button
              className="btn"
              onClick={() =>
                api<Diff>(`/api/documents/${encodeURIComponent(d.id)}/diff?a=${versions.at(-2)!.version}&b=${versions.at(-1)!.version}`).then(setDiff)
              }
            >
              <Icon name="layers" />
              Son iki sürümü karşılaştır
            </button>
          )}
        </div>
        {d.parse_warnings.length > 0 && (
          <p className="mt-4 flex items-start gap-2 rounded-xl bg-warn-soft p-3 text-sm text-warn">
            <Icon name="alert" className="mt-0.5" />
            <span>Ayrıştırma notları: {d.parse_warnings.join("; ")}</span>
          </p>
        )}
      </header>

      {diff && (
        <section className="card animate-fade-up p-5" aria-label="Sürüm farkı">
          <div className="flex items-center gap-2">
            <h2 className="mr-auto font-display text-lg font-semibold">Sürüm farkı</h2>
            <button className="btn-ghost" onClick={() => setDiff(null)}>
              <Icon name="close" />
              Kapat
            </button>
          </div>
          {diff.changes.length === 0 && <p className="mt-2 text-sm text-muted">Madde metinlerinde fark yok.</p>}
          {diff.changes.map((c) => (
            <div key={c.number} className="mt-3">
              <p className="text-sm font-medium">md. {c.number} – {c.status}</p>
              <pre className="mt-1 overflow-x-auto rounded-xl bg-slate-900 p-3 text-xs leading-relaxed text-slate-100">
                {c.diff.map((l, i) => (
                  <div key={i} className={l.startsWith("+") ? "text-emerald-300" : l.startsWith("-") ? "text-rose-300" : ""}>{l}</div>
                ))}
              </pre>
            </div>
          ))}
        </section>
      )}

      <div className="grid gap-6 lg:grid-cols-[17rem_minmax(0,1fr)]">
        <nav aria-label="Maddeler" className="hidden lg:block">
          <div className="card sticky top-20 flex max-h-[calc(100vh-6.5rem)] flex-col p-3">
            <label className="relative block">
              <span className="sr-only">Madde ara</span>
              <Icon name="search" className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
              <input
                className="input w-full border-transparent bg-sunken pl-9"
                type="search"
                value={tocQuery}
                onChange={(e) => setTocQuery(e.target.value)}
                placeholder="Madde ara"
              />
            </label>
            <ul className="-mr-1 mt-2 flex-1 space-y-0.5 overflow-y-auto pr-1 text-sm">
              {toc.map((a) => (
                <li key={a.id}>
                  <Link
                    to={`#${encodeURIComponent(a.id)}`}
                    className={`flex gap-2 rounded-lg px-2 py-1.5 transition duration-150 ${
                      target === a.id ? "bg-brand-soft font-medium text-brand" : "text-muted hover:bg-sunken hover:text-ink"
                    } ${a.repealed ? "line-through decoration-muted/50" : ""}`}
                  >
                    <span className="w-9 shrink-0 tabular-nums">{a.display_number}</span>
                    <span className="truncate">{a.title ?? "—"}</span>
                  </Link>
                </li>
              ))}
              {toc.length === 0 && <li className="px-2 py-1.5 text-muted">Eşleşen madde yok.</li>}
            </ul>
          </div>
        </nav>

        <div className="space-y-4">
          {data.articles.map((a, i) => {
            const showSection = a.section && a.section !== data.articles[i - 1]?.section;
            const hasRelations = a.cites.length > 0 || a.cited_by.length > 0 || a.changes.length > 0;
            return (
              <div key={a.id}>
                {showSection && <h2 className={`eyebrow mb-3 ${i === 0 ? "" : "mt-8"}`}>{a.section}</h2>}
                <article
                  id={a.id}
                  className={`card scroll-mt-20 p-5 transition-shadow duration-200 hover:shadow-lift ${
                    target === a.id ? "animate-highlight border-accent" : ""
                  } ${a.repealed ? "bg-sunken/60" : ""}`}
                >
                  <div className="flex flex-wrap items-start gap-2">
                    <h3 className="mr-auto font-display text-lg font-semibold leading-snug">
                      Madde {a.display_number}
                      {a.title ? <span className="font-sans text-base font-medium text-muted"> – {a.title}</span> : null}
                    </h3>
                    {a.repealed && <span className="badge tone-gray">mülga</span>}
                    {a.page_start && hasPdf && (
                      <button className="btn" onClick={() => setPdf(a)}>
                        <Icon name="file" />
                        PDF s. {a.page_start}
                      </button>
                    )}
                  </div>
                  <p className="mt-3 whitespace-pre-line leading-7">{a.text}</p>
                  {a.valid_from && <p className="mt-3 text-xs text-muted">Bu metin {a.valid_from} tarihinden beri geçerli</p>}
                  {hasRelations && (
                    <dl className="mt-4 space-y-2.5 border-t border-line pt-3 text-sm">
                      {a.cites.length > 0 && (
                        <div>
                          <dt className="text-xs font-medium text-muted">Atıf yaptığı</dt>
                          <dd className="mt-1 flex flex-wrap gap-1.5">
                            {a.cites.map((e, k) =>
                              e.target ? (
                                <Link key={k} className="badge tone-blue transition duration-150 hover:shadow-sm" to={articleLink(e.target)}>
                                  {e.hint ?? e.target}
                                </Link>
                              ) : (
                                <span key={k} className="badge tone-gray" title="Korpusta yok">{e.hint}</span>
                              ),
                            )}
                          </dd>
                        </div>
                      )}
                      {a.cited_by.length > 0 && (
                        <div>
                          <dt className="text-xs font-medium text-muted">Bu maddeye atıf yapanlar</dt>
                          <dd className="mt-1 flex flex-wrap gap-1.5">
                            {a.cited_by.map((e, k) => (
                              <Link key={k} className="badge tone-blue transition duration-150 hover:shadow-sm" to={articleLink(e.source!)}>
                                {e.hint ?? e.source}
                              </Link>
                            ))}
                          </dd>
                        </div>
                      )}
                      {a.changes.length > 0 && (
                        <div>
                          <dt className="text-xs font-medium text-muted">Değişiklik geçmişi</dt>
                          <dd className="mt-1 text-muted">{a.changes.map(changeLabel).join(" · ")}</dd>
                        </div>
                      )}
                    </dl>
                  )}
                </article>
              </div>
            );
          })}
        </div>
      </div>

      {pdf && pdf.page_start && (
        <Suspense fallback={null}>
          <PdfViewer documentId={d.id} title={`${d.short_name}, md. ${pdf.display_number}`} page={pdf.page_start} bbox={pdf.bbox} onClose={() => setPdf(null)} />
        </Suspense>
      )}
    </div>
  );
}
