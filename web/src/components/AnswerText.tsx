import type { Source } from "../api";

/** Renders "[Kısa ad, md. X/f. Y]" citations as buttons that focus the matching source card. */
export default function AnswerText({ text, sources, onCite }: { text: string; sources: Source[]; onCite: (i: number) => void }) {
  const parts = text.split(/(\[[^\]]+\])/g);
  return (
    <p className="leading-relaxed">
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
            className="mx-0.5 rounded bg-indigo-50 px-1 text-sm font-medium text-indigo-800 underline decoration-dotted hover:bg-indigo-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
            title="Kaynağı göster"
          >
            {p}
          </button>
        );
      })}
    </p>
  );
}
