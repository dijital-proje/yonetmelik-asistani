import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, DOC_TYPE_TR, LAYER_TR } from "../api";

export interface DocSummary {
  id: string;
  title: string;
  short_name: string;
  doc_type: string;
  layer: number;
  institution: string;
  rg_date: string | null;
  effective_date: string | null;
  articles: number;
  versions: number;
  has_pdf: boolean;
  published: boolean;
  source_url: string | null;
}

export default function BrowserPage() {
  const [docs, setDocs] = useState<DocSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [layer, setLayer] = useState<number | 0>(0);

  useEffect(() => {
    api<DocSummary[]>("/api/documents").then(setDocs).catch((e) => setError(e.message));
  }, []);

  const groups = useMemo(() => {
    const filtered = (docs ?? []).filter(
      (d) => (!layer || d.layer === layer) && d.title.toLocaleLowerCase("tr").includes(q.toLocaleLowerCase("tr")),
    );
    const byLayer = new Map<number, DocSummary[]>();
    filtered.forEach((d) => byLayer.set(d.layer, [...(byLayer.get(d.layer) ?? []), d]));
    return [...byLayer.entries()].sort((a, b) => a[0] - b[0]);
  }, [docs, q, layer]);

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">Mevzuat tarayıcı</h1>
      <div className="flex flex-wrap gap-3">
        <label className="flex flex-1 flex-col text-xs text-slate-600">
          Belge ara
          <input className="input mt-1" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Örn. lisansüstü" />
        </label>
        <label className="flex flex-col text-xs text-slate-600">
          Katman
          <select className="input mt-1" value={layer} onChange={(e) => setLayer(Number(e.target.value))}>
            <option value={0}>Tümü</option>
            {[1, 2, 3, 4].map((l) => (
              <option key={l} value={l}>{LAYER_TR[l]}</option>
            ))}
          </select>
        </label>
      </div>
      {error && <p className="text-red-700">{error}</p>}
      {!docs && !error && <p className="text-slate-500">Yükleniyor…</p>}
      {groups.map(([l, items]) => (
        <section key={l} className="card">
          <h2 className="mb-2 font-semibold">{LAYER_TR[l] ?? `Katman ${l}`}</h2>
          <ul className="divide-y">
            {items.map((d) => (
              <li key={d.id} className="flex flex-wrap items-center gap-2 py-2">
                <Link to={`/mevzuat/${encodeURIComponent(d.id)}`} className="font-medium text-indigo-800 hover:underline">
                  {d.title}
                </Link>
                <span className="text-xs text-slate-500">
                  {DOC_TYPE_TR[d.doc_type]} · {d.institution} · {d.articles} madde
                  {d.rg_date ? ` · RG ${d.rg_date}` : ""}
                  {d.versions > 1 ? ` · ${d.versions} sürüm` : ""}
                </span>
                {!d.published && <span className="rounded bg-slate-200 px-2 text-xs">yayında değil</span>}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
