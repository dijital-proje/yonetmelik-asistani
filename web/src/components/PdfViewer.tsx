import { useEffect, useRef, useState } from "react";
import * as pdfjs from "pdfjs-dist";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl;

interface Props {
  documentId: string;
  title: string;
  page: number;
  /** [x0, y0, x1, y1] in PDF points, top-left origin (PyMuPDF). */
  bbox?: number[] | null;
  onClose: () => void;
}

/** Modal PDF page viewer that jumps to an article's page and highlights its heading. */
export default function PdfViewer({ documentId, title, page, bbox, onClose }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const hlRef = useRef<HTMLDivElement>(null);
  const [doc, setDoc] = useState<pdfjs.PDFDocumentProxy | null>(null);
  const [current, setCurrent] = useState(page);
  const [error, setError] = useState<string | null>(null);
  const [hl, setHl] = useState<{ left: number; top: number; width: number; height: number } | null>(null);

  useEffect(() => {
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  useEffect(() => {
    // Ignore results of a task destroyed by cleanup (e.g. StrictMode double-mount):
    // its rejection is not a real load failure.
    let active = true;
    setError(null);
    const task = pdfjs.getDocument(`/api/documents/${encodeURIComponent(documentId)}/pdf`);
    task.promise
      .then((d) => active && setDoc(d))
      .catch(() => active && setError("PDF yüklenemedi."));
    return () => {
      active = false;
      task.destroy();
    };
  }, [documentId]);

  useEffect(() => {
    if (!doc || !canvasRef.current) return;
    let cancelled = false;
    let renderTask: ReturnType<pdfjs.PDFPageProxy["render"]> | null = null;
    doc.getPage(current).then((p) => {
      if (cancelled || !canvasRef.current) return;
      const width = Math.min(window.innerWidth - 48, 900);
      const base = p.getViewport({ scale: 1 });
      const scale = width / base.width;
      const vp = p.getViewport({ scale });
      const canvas = canvasRef.current;
      const ratio = window.devicePixelRatio || 1;
      canvas.width = vp.width * ratio;
      canvas.height = vp.height * ratio;
      canvas.style.width = `${vp.width}px`;
      canvas.style.height = `${vp.height}px`;
      const ctx = canvas.getContext("2d")!;
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      renderTask = p.render({ canvasContext: ctx, viewport: vp });
      renderTask.promise.catch(() => {
        /* cancelled by a newer render */
      });
      if (bbox && current === page) {
        // Highlight a band from the article heading to the right margin.
        setHl({ left: bbox[0] * scale - 4, top: bbox[1] * scale - 4, width: vp.width - bbox[0] * scale - 24, height: (bbox[3] - bbox[1]) * scale + 8 });
      } else {
        setHl(null);
      }
    });
    return () => {
      cancelled = true;
      renderTask?.cancel();
    };
  }, [doc, current, page, bbox]);

  // The heading is often in the lower half of the page: bring it into view.
  useEffect(() => {
    hlRef.current?.scrollIntoView({ block: "center" });
  }, [hl]);

  return (
    <div role="dialog" aria-modal="true" aria-label={`${title} – sayfa ${current}`} className="fixed inset-0 z-50 flex flex-col bg-black/60 p-2 sm:p-6" onClick={onClose}>
      <div className="mx-auto flex max-h-full w-full max-w-4xl flex-col rounded-lg bg-white shadow-xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex flex-wrap items-center gap-2 border-b px-4 py-2">
          <h2 className="mr-auto text-sm font-semibold">{title}</h2>
          <button className="btn" disabled={current <= 1} onClick={() => setCurrent((c) => c - 1)} aria-label="Önceki sayfa">‹</button>
          <span className="text-sm" aria-live="polite">
            Sayfa {current}
            {doc ? ` / ${doc.numPages}` : ""}
          </span>
          <button className="btn" disabled={!doc || current >= doc.numPages} onClick={() => setCurrent((c) => c + 1)} aria-label="Sonraki sayfa">›</button>
          <a className="btn" href={`/api/documents/${encodeURIComponent(documentId)}/pdf#page=${current}`} target="_blank" rel="noreferrer">Yeni sekmede aç</a>
          <button ref={closeRef} className="btn" onClick={onClose}>Kapat</button>
        </div>
        <div className="overflow-auto p-3">
          {error ? (
            <p className="text-red-700">{error}</p>
          ) : (
            <div className="relative mx-auto w-fit">
              <canvas ref={canvasRef} aria-label={`PDF sayfa ${current}`} />
              {hl && (
                <div
                  ref={hlRef}
                  aria-hidden
                  className="pointer-events-none absolute rounded border-2 border-amber-500 bg-amber-300/30"
                  style={{ left: hl.left, top: hl.top, width: hl.width, height: hl.height }}
                />
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
