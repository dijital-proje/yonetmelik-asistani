import { useState } from "react";
import { Link } from "react-router-dom";
import { DOC_TYPE_TR, type Source } from "../api";

interface Props {
  source: Source;
  index: number;
  highlighted?: boolean;
  onOpenPdf: (s: Source) => void;
}

const LAYER_COLOR: Record<number, string> = {
  1: "bg-rose-100 text-rose-900",
  2: "bg-sky-100 text-sky-900",
  3: "bg-emerald-100 text-emerald-900",
  4: "bg-violet-100 text-violet-900",
};

export default function SourceCard({ source: s, index, highlighted, onOpenPdf }: Props) {
  const [open, setOpen] = useState(false);
  const excerpt = s.text.length > 320 && !open ? s.text.slice(0, 320) + " …" : s.text;
  return (
    <article
      id={`kaynak-${index}`}
      className={`rounded-lg border bg-white p-3 shadow-sm transition ${highlighted ? "border-indigo-500 ring-2 ring-indigo-300" : "border-slate-200"}`}
    >
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className={`rounded px-2 py-0.5 font-medium ${LAYER_COLOR[s.layer] ?? "bg-slate-100"}`}>
          {DOC_TYPE_TR[s.doc_type] ?? s.doc_type}
        </span>
        {s.cited && <span className="rounded bg-indigo-100 px-2 py-0.5 text-indigo-900">Cevapta kullanıldı</span>}
        {s.via === "citation" && <span className="rounded bg-slate-100 px-2 py-0.5">Atıf yoluyla eklendi</span>}
        {s.warnings.includes("referans_tarihinden_sonra_degismis") && (
          <span className="rounded bg-amber-100 px-2 py-0.5 text-amber-900">Giriş yılınızdan sonra değişmiş</span>
        )}
      </div>
      <h3 className="mt-2 text-sm font-semibold">
        {s.short_name}, md. {s.display_number}
        {s.title ? ` – ${s.title}` : ""}
      </h3>
      {s.cited && s.cited_text && s.cited_text.length <= 900 && !open ? (
        <blockquote className="mt-2 whitespace-pre-line border-l-4 border-indigo-400 bg-indigo-50 px-3 py-2 text-sm text-slate-800">
          <span className="block text-xs font-medium text-indigo-900">Cevabın dayandığı hüküm</span>
          {s.cited_text}
        </blockquote>
      ) : (
        <p className="mt-1 whitespace-pre-line text-sm text-slate-700">{excerpt}</p>
      )}
      <div className="mt-2 flex flex-wrap gap-2">
        {s.text.length > 320 && (
          <button className="btn" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
            {open ? "Kısalt" : "Tamamını göster"}
          </button>
        )}
        {s.page ? (
          <button className="btn" onClick={() => onOpenPdf(s)}>
            PDF'te aç (s. {s.page})
          </button>
        ) : (
          <a className="btn" href={`/api/documents/${encodeURIComponent(s.document_id)}/html`} target="_blank" rel="noreferrer">
            Resmî metni aç
          </a>
        )}
        <Link className="btn" to={`/mevzuat/${encodeURIComponent(s.document_id)}#${encodeURIComponent(s.article_id)}`}>
          Mevzuat tarayıcıda gör
        </Link>
      </div>
    </article>
  );
}
