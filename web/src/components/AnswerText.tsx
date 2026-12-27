import type { Source } from "../api";

/** Renders "[Kısa ad, md. X/f. Y]" citations as buttons that focus the matching source card. */
export default function AnswerText({ text, sources, onCite }: { text: string; sources: Source[]; onCite: (i: number) => void }) {
  const parts = text.split(/(\[[^\]]+\])/g);
  return (
    <p className="whitespace-pre-line text-[1.05rem] leading-8">
      {parts.map((p, i) => {
        if (!p.startsWith("[") || !p.endsWith("]")) return <span key={i}>{p}</span>;
        const label = p.slice(1, -1);
        const base = label.replace(/\/f\. .*$/, "");
        const idx = sources.findIndex((s) => s.label === base);
        if (idx < 0) return <span key={i}>{p}</span>;
        return (
          <button
            key={i}
            onClick={() => onCite(idx)}
            className="mx-0.5 inline rounded-md border border-accent/40 bg-accent-soft px-1.5 py-0.5 align-baseline text-sm font-medium leading-6 text-warn transition duration-150 hover:border-accent hover:shadow-sm active:scale-[0.97]"
            title="Kaynağı göster"
          >
            {label}
          </button>
        );
      })}
    </p>
  );
}
