import { useState } from "react";
import { Link } from "react-router-dom";
import { DOC_TYPE_TR, FALLBACK_TONE, LAYER_TONE, type Source } from "../api";
import Icon from "./Icon";

interface Props {
  source: Source;
  index: number;
  highlighted?: boolean;
  onOpenPdf: (s: Source) => void;
}

export default function SourceCard({ source: s, index, highlighted, onOpenPdf }: Props) {
  const [open, setOpen] = useState(false);
  const tone = LAYER_TONE[s.layer] ?? FALLBACK_TONE;
  const excerpt = s.text.length > 320 && !open ? s.text.slice(0, 320) + " …" : s.text;
  return (
    <article
      id={`kaynak-${index}`}
      className={`card relative overflow-hidden p-4 pl-5 transition duration-200 hover:shadow-lift ${
        highlighted ? "animate-highlight border-accent" : ""
      }`}
    >
      <span aria-hidden className={`absolute inset-y-0 left-0 w-1.5 ${tone.stripe}`} />
      <div className="flex flex-wrap items-center gap-1.5">
        <span className={`badge ${tone.badge}`}>{DOC_TYPE_TR[s.doc_type] ?? s.doc_type}</span>
        {s.cited && (
          <span className="badge tone-brand">
            <Icon name="check" className="size-3" />
            Cevapta kullanıldı
          </span>
        )}
        {s.via === "citation" && <span className="badge tone-gray">Atıf yoluyla eklendi</span>}
        {s.warnings.includes("referans_tarihinden_sonra_degismis") && (
          <span className="badge tone-gold">
            <Icon name="alert" className="size-3" />
            Giriş yılınızdan sonra değişmiş
          </span>
        )}
      </div>
      <h3 className="mt-2.5 text-sm font-semibold leading-snug">
        {s.short_name}, md. {s.display_number}
        {s.title ? <span className="font-normal text-muted"> – {s.title}</span> : null}
      </h3>
      {s.cited && s.cited_text && s.cited_text.length <= 900 && !open ? (
        <blockquote className="mt-2.5 whitespace-pre-line rounded-r-lg border-l-4 border-accent bg-accent-soft/60 px-3 py-2 text-sm leading-relaxed">
          <span className="mb-1 block text-xs font-semibold text-warn">Cevabın dayandığı hüküm</span>
          {s.cited_text}
        </blockquote>
      ) : (
        <p className="mt-1.5 whitespace-pre-line text-sm leading-relaxed text-muted">{excerpt}</p>
      )}
      <div className="-ml-2 mt-2.5 flex flex-wrap gap-x-1 gap-y-1">
        {s.text.length > 320 && (
          <button className="btn-ghost" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
            <Icon name="chevronDown" className={`size-4 transition-transform duration-200 ${open ? "rotate-180" : ""}`} />
            {open ? "Kısalt" : "Tamamını göster"}
          </button>
        )}
        {s.page ? (
          <button className="btn-ghost" onClick={() => onOpenPdf(s)}>
            <Icon name="file" />
            PDF'te aç (s. {s.page})
          </button>
        ) : (
          <a className="btn-ghost" href={`/api/documents/${encodeURIComponent(s.document_id)}/html`} target="_blank" rel="noreferrer">
            <Icon name="external" />
            Resmî metni aç
          </a>
        )}
        <Link className="btn-ghost" to={`/mevzuat/${encodeURIComponent(s.document_id)}#${encodeURIComponent(s.article_id)}`}>
          <Icon name="book" />
          Mevzuatta gör
        </Link>
      </div>
    </article>
  );
}
