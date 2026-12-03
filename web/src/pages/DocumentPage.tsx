import { lazy, Suspense, useEffect, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { api, DOC_TYPE_TR } from "../api";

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

function changeLabel(c: { by: string; type: string; date: string | null }) {
  const m = c.by.match(/^ext:kanun:(\d+):md(\d+)$/);
  const what = m ? `${m[1]} s. Kanun md. ${m[2]}` : c.by.replace(/^ext:rg:/, "RG ").replace(/:(\d+)$/, " sayı $1");
  return `${c.type === "yururlukten_kaldirir" ? "Kaldıran" : "Değiştiren"}: ${what}${c.date ? ` (${c.date})` : ""}`;
}

export default function DocumentPage() {
  const { docId = "" } = useParams();
  const { hash } = useLocation();
  const [data, setData] = useState<DocView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pdf, setPdf] = useState<ArticleView | null>(null);
  const [diff, setDiff] = useState<Diff | null>(null);

  useEffect(() => {
    setData(null);
    api<DocView>(`/api/documents/${encodeURIComponent(docId)}`).then(setData).catch((e) => setError(e.message));
  }, [docId]);

  useEffect(() => {
    if (data && hash) document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView({ block: "start" });
  }, [data, hash]);

  if (error) return <p className="text-red-700">{error}</p>;
  if (!data) return <p className="text-slate-500">Yükleniyor…</p>;
  const d = data.document;
  const versions = [...d.versions].sort((a, b) => a.version - b.version);
  const hasPdf = versions.some((v) => v.raw_path.endsWith(".pdf"));

  return (
    <div className="space-y-4">
      <Link to="/mevzuat" className="text-sm text-indigo-800 hover:underline">← Belge listesi</Link>
      <header className="card">
        <h1 className="text-xl font-semibold">{d.title}</h1>
        <p className="mt-1 text-sm text-slate-600">
          {DOC_TYPE_TR[d.doc_type]} · Katman {d.layer} · {d.institution}
          {d.rg_date ? ` · Resmî Gazete ${d.rg_date}${d.rg_number ? ` / ${d.rg_number}` : ""}` : ""}
          {d.effective_date ? ` · Yürürlük ${d.effective_date}` : ""}
        </p>
        <div className="mt-2 flex flex-wrap gap-2">
          {d.source_url && <a className="btn" href={d.source_url} target="_blank" rel="noreferrer">Resmî kaynak</a>}
          {versions.length > 1 && (
            <button
              className="btn"
              onClick={() =>
                api<Diff>(`/api/documents/${encodeURIComponent(d.id)}/diff?a=${versions.at(-2)!.version}&b=${versions.at(-1)!.version}`).then(setDiff)
              }
            >
              Son iki sürümü karşılaştır
            </button>
          )}
          <span className="text-xs text-slate-500">{versions.length} indirilmiş sürüm</span>
        </div>
        {d.parse_warnings.length > 0 && (
          <p className="mt-2 text-xs text-amber-800">Ayrıştırma notları: {d.parse_warnings.join("; ")}</p>
        )}
      </header>

      {diff && (
        <section className="card" aria-label="Sürüm farkı">
          <h2 className="font-semibold">Sürüm farkı</h2>
          {diff.changes.length === 0 && <p className="text-sm">Madde metinlerinde fark yok.</p>}
          {diff.changes.map((c) => (
            <div key={c.number} className="mt-2">
              <p className="text-sm font-medium">md. {c.number} – {c.status}</p>
              <pre className="overflow-x-auto rounded bg-slate-900 p-2 text-xs text-slate-100">
                {c.diff.map((l, i) => (
                  <div key={i} className={l.startsWith("+") ? "text-emerald-300" : l.startsWith("-") ? "text-rose-300" : ""}>{l}</div>
                ))}
              </pre>
            </div>
          ))}
        </section>
      )}

      {data.articles.map((a, i) => {
        const showSection = a.section && a.section !== data.articles[i - 1]?.section;
        return (
          <div key={a.id}>
            {showSection && <h2 className="mt-6 text-sm font-semibold uppercase tracking-wide text-slate-500">{a.section}</h2>}
            <article id={a.id} className={`card scroll-mt-4 ${hash && decodeURIComponent(hash.slice(1)) === a.id ? "ring-2 ring-indigo-400" : ""}`}>
              <h3 className="font-semibold">
                Madde {a.display_number}
                {a.title ? ` – ${a.title}` : ""}
                {a.repealed && <span className="ml-2 rounded bg-slate-200 px-2 text-xs">mülga</span>}
              </h3>
              <p className="mt-2 whitespace-pre-line text-sm text-slate-800">{a.text}</p>
              <div className="mt-2 flex flex-wrap gap-2 text-xs">
                {a.page_start && hasPdf && (
                  <button className="btn" onClick={() => setPdf(a)}>PDF s. {a.page_start}</button>
                )}
                {a.valid_from && <span className="self-center text-slate-500">Bu metin {a.valid_from} tarihinden beri geçerli</span>}
              </div>
              {(a.cites.length > 0 || a.cited_by.length > 0 || a.changes.length > 0) && (
                <dl className="mt-3 space-y-1 text-xs">
                  {a.cites.length > 0 && (
                    <div>
                      <dt className="inline font-medium">Atıf yaptığı: </dt>
                      <dd className="inline">
                        {a.cites.map((e, k) =>
                          e.target ? (
                            <Link key={k} className="mr-2 text-indigo-800 underline" to={`/mevzuat/${encodeURIComponent(docOf(e.target))}#${encodeURIComponent(e.target)}`}>
                              {e.hint ?? e.target}
                            </Link>
                          ) : (
                            <span key={k} className="mr-2 text-slate-500" title="Korpusta yok">{e.hint}</span>
                          ),
                        )}
                      </dd>
                    </div>
                  )}
                  {a.cited_by.length > 0 && (
                    <div>
                      <dt className="inline font-medium">Bu maddeye atıf yapanlar: </dt>
                      <dd className="inline">
                        {a.cited_by.map((e, k) => (
                          <Link key={k} className="mr-2 text-indigo-800 underline" to={`/mevzuat/${encodeURIComponent(docOf(e.source!))}#${encodeURIComponent(e.source!)}`}>
                            {e.hint ?? e.source}
                          </Link>
                        ))}
                      </dd>
                    </div>
                  )}
                  {a.changes.length > 0 && (
                    <div>
                      <dt className="inline font-medium">Değişiklik geçmişi: </dt>
                      <dd className="inline text-slate-600">{a.changes.map(changeLabel).join(" · ")}</dd>
                    </div>
                  )}
                </dl>
              )}
            </article>
          </div>
        );
      })}

      {pdf && pdf.page_start && (
        <Suspense fallback={null}>
          <PdfViewer documentId={d.id} title={`${d.short_name}, md. ${pdf.display_number}`} page={pdf.page_start} bbox={pdf.bbox} onClose={() => setPdf(null)} />
        </Suspense>
      )}
    </div>
  );
}
