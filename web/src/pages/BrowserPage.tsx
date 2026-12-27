import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, DOC_TYPE_TR, FALLBACK_TONE, LAYER_TONE, LAYER_TR } from "../api";
import Icon from "../components/Icon";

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

const LAYERS = [1, 2, 3, 4];

function DocCard({ doc: d, order }: { doc: DocSummary; order: number }) {
  const tone = LAYER_TONE[d.layer] ?? FALLBACK_TONE;
  return (
    <Link
      to={`/mevzuat/${encodeURIComponent(d.id)}`}
      className="card group relative flex animate-fade-up flex-col overflow-hidden p-4 pl-5 transition duration-200 hover:-translate-y-0.5 hover:border-brand/40 hover:shadow-lift"
      style={{ animationDelay: `${Math.min(order, 12) * 35}ms` }}
    >
      <span aria-hidden className={`absolute inset-y-0 left-0 w-1.5 ${tone.stripe}`} />
      <div className="flex flex-wrap items-center gap-1.5">
        <span className={`badge ${tone.badge}`}>{DOC_TYPE_TR[d.doc_type] ?? d.doc_type}</span>
        {!d.published && <span className="badge tone-gray">yayında değil</span>}
        {d.versions > 1 && <span className="badge tone-gray">{d.versions} sürüm</span>}
      </div>
      <h3 className="mt-2.5 flex-1 font-medium leading-snug transition-colors duration-200 group-hover:text-brand">{d.title}</h3>
      <p className="mt-3 flex items-center gap-2 text-xs text-muted">
        <span className="truncate">{d.institution}</span>
        <span aria-hidden>·</span>
        <span className="whitespace-nowrap">{d.articles} madde</span>
        {d.rg_date && (
          <>
            <span aria-hidden>·</span>
            <span className="whitespace-nowrap">RG {d.rg_date}</span>
          </>
        )}
        <Icon name="arrowRight" className="ml-auto size-4 transition duration-200 group-hover:translate-x-0.5 group-hover:text-brand" />
      </p>
    </Link>
  );
}

export default function BrowserPage() {
  const [docs, setDocs] = useState<DocSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [layer, setLayer] = useState<number | 0>(0);

  useEffect(() => {
    api<DocSummary[]>("/api/documents").then(setDocs).catch((e) => setError(e.message));
  }, []);

  const matching = useMemo(() => {
    const needle = q.toLocaleLowerCase("tr");
    return (docs ?? []).filter((d) => d.title.toLocaleLowerCase("tr").includes(needle));
  }, [docs, q]);

  const groups = useMemo(() => {
    const byLayer = new Map<number, DocSummary[]>();
    matching.filter((d) => !layer || d.layer === layer).forEach((d) => byLayer.set(d.layer, [...(byLayer.get(d.layer) ?? []), d]));
    return [...byLayer.entries()].sort((a, b) => a[0] - b[0]);
  }, [matching, layer]);

  const countIn = (l: number) => matching.filter((d) => !l || d.layer === l).length;
  const chip = (active: boolean) =>
    `inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm font-medium transition duration-150 active:scale-[0.97] ${
      active ? "border-brand bg-brand text-brand-on shadow-sm" : "border-line bg-surface text-muted hover:border-brand/40 hover:text-ink"
    }`;

  return (
    <div className="space-y-6">
      <header>
        <p className="eyebrow">Belgeler</p>
        <h1 className="mt-1 font-display text-3xl font-semibold tracking-tight">Mevzuat tarayıcı</h1>
        <p className="mt-2 max-w-2xl text-muted">Sistemdeki kanun, yönetmelik ve yönergeleri madde madde okuyun; atıfları ve değişiklik geçmişini izleyin.</p>
      </header>

      <div className="card space-y-3 p-3">
        <label className="relative block">
          <span className="sr-only">Belge ara</span>
          <Icon name="search" className="pointer-events-none absolute left-3.5 top-1/2 size-5 -translate-y-1/2 text-muted" />
          <input
            className="input w-full border-transparent bg-sunken py-2.5 pl-11 text-base"
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Belge adında ara, örn. lisansüstü"
          />
        </label>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Katman">
          <button className={chip(layer === 0)} aria-pressed={layer === 0} onClick={() => setLayer(0)}>
            Tümü
            <span className="tabular-nums opacity-70">{countIn(0)}</span>
          </button>
          {LAYERS.map((l) => (
            <button key={l} className={chip(layer === l)} aria-pressed={layer === l} onClick={() => setLayer(l)} title={LAYER_TR[l]}>
              <span aria-hidden className={`size-2 rounded-full ${layer === l ? "bg-brand-on" : LAYER_TONE[l].stripe}`} />
              {LAYER_TR[l].split(" · ")[1]}
              <span className="tabular-nums opacity-70">{countIn(l)}</span>
            </button>
          ))}
        </div>
      </div>

      {error && (
        <p role="alert" className="card flex items-start gap-2 border-danger/30 bg-danger-soft p-4 text-danger">
          <Icon name="alert" className="mt-0.5 size-5" />
          {error}
        </p>
      )}

      {!docs && !error && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3" role="status" aria-label="Yükleniyor">
          {Array.from({ length: 6 }, (_, k) => (
            <div key={k} className="card space-y-3 p-4">
              <div className="skeleton h-5 w-24" />
              <div className="skeleton h-4 w-full" />
              <div className="skeleton h-4 w-3/4" />
              <div className="skeleton h-3 w-1/2" />
            </div>
          ))}
        </div>
      )}

      {docs && groups.length === 0 && (
        <div className="card animate-fade-in px-6 py-12 text-center">
          <span className="mx-auto grid size-12 place-items-center rounded-full bg-sunken text-muted">
            <Icon name="search" className="size-6" />
          </span>
          <p className="mt-3 font-medium">Eşleşen belge bulunamadı</p>
          <p className="mt-1 text-sm text-muted">Arama metnini kısaltmayı ya da katman filtresini kaldırmayı deneyin.</p>
          {(q || layer !== 0) && (
            <button
              className="btn mt-4"
              onClick={() => {
                setQ("");
                setLayer(0);
              }}
            >
              Filtreleri temizle
            </button>
          )}
        </div>
      )}

      {groups.map(([l, items]) => (
        <section key={l} aria-label={LAYER_TR[l] ?? `Katman ${l}`}>
          <h2 className="mb-3 flex items-center gap-2 font-display text-lg font-semibold">
            <span aria-hidden className={`size-2.5 rounded-full ${(LAYER_TONE[l] ?? FALLBACK_TONE).stripe}`} />
            {LAYER_TR[l] ?? `Katman ${l}`}
            <span className="badge tone-gray font-sans">{items.length}</span>
          </h2>
          {/* Keyed by layer so the cards animate in again when the filter changes (not on every keystroke). */}
          <div key={layer} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {items.map((d, k) => (
              <DocCard key={d.id} doc={d} order={k} />
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}
