import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import type { DocSummary } from "./BrowserPage";

const JOB_STATUS_TR: Record<string, string> = { queued: "sırada", running: "çalışıyor", done: "tamamlandı", failed: "başarısız" };

interface Dashboard {
  window_days: number;
  totals: {
    questions: number;
    not_found: number;
    conflicts: number;
    avg_confidence: number | null;
    avg_latency_ms: number | null;
    feedback_positive: number;
    feedback_negative: number;
  };
  per_day: [string, number][];
  top_topics: { topic: string; count: number }[];
  top_articles: { article_id: string; title: string; count: number }[];
  unanswered: { query_id: number; question: string; at: string }[];
  low_rated: { query_id: number; question: string; answer: string; confidence: number }[];
  confusing_articles: { article_id: string; title: string; problems: number; cited: number; ratio: number }[];
  conflicts: { query_id: number; question: string }[];
  changed_documents: { id: string; title: string; version: number; downloaded_at: string }[];
}

interface FeedbackItem {
  id: number;
  rating: number;
  wrong_source: boolean;
  comment: string | null;
  status: string;
  question: string;
  answer: string;
  cited: string[];
  created_at: string;
}

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="card">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="text-2xl font-semibold">{value}</p>
    </div>
  );
}

function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="card">
      <h2 className="mb-2 font-semibold">{title}</h2>
      {children}
    </section>
  );
}

function Empty() {
  return <p className="text-sm text-slate-500">Henüz veri yok.</p>;
}

function Login({ onLogin }: { onLogin: () => void }) {
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  return (
    <form
      className="card mx-auto max-w-sm space-y-3"
      onSubmit={async (e) => {
        e.preventDefault();
        setError(null);
        try {
          await api("/api/admin/login", { method: "POST", body: JSON.stringify({ username, password }) });
          onLogin();
        } catch (err) {
          setError(err instanceof Error ? err.message : "Giriş başarısız");
        }
      }}
    >
      <h1 className="text-lg font-semibold">Yönetici girişi</h1>
      <label className="flex flex-col text-sm">
        Kullanıcı adı
        <input className="input mt-1" autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} />
      </label>
      <label className="flex flex-col text-sm">
        Parola
        <input className="input mt-1" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
      </label>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      <button className="btn-primary w-full justify-center" type="submit">Giriş</button>
    </form>
  );
}

function FeedbackReview() {
  const [items, setItems] = useState<FeedbackItem[]>([]);
  const [draft, setDraft] = useState<Record<number, { answer: string; sources: string }>>({});
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const load = useCallback(() => api<FeedbackItem[]>("/api/admin/feedback?status=open").then(setItems), []);
  useEffect(() => {
    load();
  }, [load]);
  const act = async (id: number, body: object, okText: string) => {
    try {
      await api(`/api/admin/feedback/${id}`, { method: "POST", body: JSON.stringify(body) });
      setNotice({ ok: true, text: okText });
    } catch (e) {
      setNotice({ ok: false, text: `İşlem başarısız: ${e instanceof Error ? e.message : String(e)}` });
    }
    load();
  };
  const banner = notice && (
    <p role="status" className={`mb-3 rounded px-3 py-2 text-sm ${notice.ok ? "bg-emerald-50 text-emerald-800" : "bg-rose-50 text-rose-800"}`}>
      {notice.text}
    </p>
  );
  if (!items.length)
    return (
      <>
        {banner}
        <Empty />
      </>
    );
  return (
    <>
    {banner}
    <ul className="space-y-3">
      {items.map((f) => {
        const d = draft[f.id] ?? { answer: f.answer, sources: f.cited.join(", ") };
        return (
          <li key={f.id} className="rounded border p-3 text-sm">
            <p>
              <span className="font-medium">{f.rating > 0 ? "👍" : "👎"}</span>
              {f.wrong_source && <span className="ml-2 rounded bg-rose-100 px-1 text-xs">yanlış kaynak</span>} {f.question}
            </p>
            {f.comment && <p className="mt-1 text-slate-600">Yorum: {f.comment}</p>}
            <label className="mt-2 flex flex-col text-xs">
              Düzeltilmiş cevap
              <textarea className="input mt-1" rows={3} value={d.answer} onChange={(e) => setDraft({ ...draft, [f.id]: { ...d, answer: e.target.value } })} />
            </label>
            <label className="mt-2 flex flex-col text-xs">
              Doğru kaynak madde kimlikleri (virgülle)
              <input className="input mt-1" value={d.sources} onChange={(e) => setDraft({ ...draft, [f.id]: { ...d, sources: e.target.value } })} />
            </label>
            <div className="mt-2 flex gap-2">
              <button
                className="btn-primary"
                onClick={() =>
                  act(
                    f.id,
                    { corrected_answer: d.answer, corrected_sources: d.sources.split(",").map((s) => s.trim()).filter(Boolean) },
                    `“${f.question}” aday veri setine eklendi (doğrulanmamış olarak).`,
                  )
                }
              >
                Düzelt ve aday veri setine ekle
              </button>
              <button
                className="btn"
                onClick={() => act(f.id, { corrected_answer: "", dismiss: true }, `“${f.question}” yok sayıldı.`)}
              >
                Yok say
              </button>
            </div>
          </li>
        );
      })}
    </ul>
    </>
  );
}

function alertLike(e: unknown) {
  // Avoid blocking browser dialogs; surface the error in the console and the page title.
  console.error(e);
  document.title = `Hata: ${e instanceof Error ? e.message : e}`;
}

function Documents() {
  const [docs, setDocs] = useState<DocSummary[]>([]);
  const [job, setJob] = useState<{ id: string; status: string; step: string; error?: string } | null>(null);
  const load = useCallback(() => api<DocSummary[]>("/api/documents").then(setDocs), []);
  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    if (!job || job.status !== "running") return;
    const t = setInterval(() => api<typeof job>(`/api/admin/jobs/${job.id}`).then((j) => j && setJob(j)), 3000);
    return () => clearInterval(t);
  }, [job]);

  return (
    <div className="space-y-4">
      <form
        className="grid gap-2 rounded border p-3 sm:grid-cols-2"
        onSubmit={async (e) => {
          e.preventDefault();
          const fd = new FormData(e.currentTarget);
          const j = await api<NonNullable<typeof job>>("/api/admin/documents/upload", { method: "POST", body: fd }).catch((err) => {
            alertLike(err);
            return null;
          });
          if (j) setJob(j);
        }}
      >
        <h3 className="font-medium sm:col-span-2">Belge yükle (Katman 3-4)</h3>
        <input className="input" name="title" required placeholder="Belge adı" aria-label="Belge adı" />
        <input className="input" name="institution" placeholder="Kurum (üniversite/fakülte)" aria-label="Kurum" />
        <select className="input" name="doc_type" aria-label="Belge türü" defaultValue="yonerge">
          <option value="yonetmelik">Yönetmelik</option>
          <option value="yonerge">Yönerge</option>
          <option value="usul_esas">Usul ve esaslar</option>
          <option value="sss">SSS</option>
          <option value="duyuru">Duyuru</option>
        </select>
        <select className="input" name="layer" aria-label="Katman" defaultValue="3">
          <option value="3">Katman 3 (üniversite)</option>
          <option value="4">Katman 4 (fakülte)</option>
        </select>
        <input className="input sm:col-span-2" name="url" placeholder="Kaynak URL (isteğe bağlı)" aria-label="Kaynak URL" />
        <input className="input" name="file" type="file" accept=".pdf,.docx,.html,.htm" required aria-label="Dosya" />
        <button className="btn-primary" type="submit">Yükle ve işle</button>
      </form>
      {job && (
        <p role="status" className="text-sm">
          İş {job.id}: {JOB_STATUS_TR[job.status] ?? job.status}{job.status === "running" ? ` – ${job.step}` : ""} {job.error && <span className="text-red-700">({job.error})</span>}
        </p>
      )}
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b text-xs text-slate-500">
            <th className="py-1">Belge</th>
            <th className="px-2 text-center">Katman</th>
            <th className="px-2 text-right">Madde</th>
            <th className="px-2">Durum</th>
            <th><span className="sr-only">İşlemler</span></th>
          </tr>
        </thead>
        <tbody>
          {docs.map((d) => (
            <tr key={d.id} className="border-b">
              <td className="py-1 pr-2">{d.title}</td>
              <td className="px-2 text-center">{d.layer}</td>
              <td className="px-2 text-right tabular-nums">{d.articles}</td>
              <td className="whitespace-nowrap px-2">
                <span className={`rounded px-1.5 py-0.5 text-xs ${d.published ? "bg-emerald-100 text-emerald-800" : "bg-slate-200 text-slate-700"}`}>
                  {d.published ? "yayında" : "kaldırıldı"}
                </span>
              </td>
              <td className="space-x-1 whitespace-nowrap py-1">
                <button
                  className="btn"
                  onClick={async () => {
                    await api(`/api/admin/documents/${encodeURIComponent(d.id)}/publish`, { method: "POST", body: JSON.stringify({ published: !d.published }) });
                    load();
                  }}
                >
                  {d.published ? "Yayından kaldır" : "Yayınla"}
                </button>
                <button
                  className="btn"
                  onClick={async () => setJob(await api(`/api/admin/documents/${encodeURIComponent(d.id)}/reprocess`, { method: "POST" }))}
                >
                  Yeniden işle
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function AdminPage() {
  const [authed, setAuthed] = useState<boolean | null>(null);
  const [tab, setTab] = useState<"pano" | "geri" | "belge">("pano");
  const [dash, setDash] = useState<Dashboard | null>(null);

  useEffect(() => {
    api("/api/admin/me").then(() => setAuthed(true)).catch(() => setAuthed(false));
  }, []);
  useEffect(() => {
    if (authed) api<Dashboard>("/api/admin/dashboard").then(setDash);
  }, [authed]);

  if (authed === null) return <p className="text-slate-500">Yükleniyor…</p>;
  if (!authed) return <Login onLogin={() => setAuthed(true)} />;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h1 className="mr-auto text-xl font-semibold">Yönetici paneli</h1>
        <div role="tablist" className="flex gap-1">
          {([["pano", "Panolar"], ["geri", "Geri bildirimler"], ["belge", "Belgeler"]] as const).map(([k, l]) => (
            <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "btn-primary" : "btn"} onClick={() => setTab(k)}>{l}</button>
          ))}
        </div>
        <button className="btn" onClick={() => api("/api/admin/logout", { method: "POST" }).then(() => setAuthed(false))}>Çıkış</button>
      </div>

      {tab === "pano" && dash && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label={`Soru (son ${dash.window_days} gün)`} value={dash.totals.questions} />
            <Stat label="Cevaplanamayan" value={dash.totals.not_found} />
            <Stat label="Ort. güven" value={dash.totals.avg_confidence != null ? `%${Math.round(dash.totals.avg_confidence * 100)}` : "–"} />
            <Stat label="👍 / 👎" value={`${dash.totals.feedback_positive} / ${dash.totals.feedback_negative}`} />
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            <Panel title="En çok sorulan konular">
              {dash.top_topics.length ? (
                <ol className="list-decimal space-y-1 pl-5 text-sm">
                  {dash.top_topics.map((t) => (
                    <li key={t.topic}>{t.topic} <span className="text-slate-500">({t.count})</span></li>
                  ))}
                </ol>
              ) : <Empty />}
            </Panel>
            <Panel title="Cevaplanamayan sorular">
              {dash.unanswered.length ? (
                <ul className="space-y-1 text-sm">{dash.unanswered.map((u) => <li key={u.query_id}>• {u.question}</li>)}</ul>
              ) : <Empty />}
            </Panel>
            <Panel title="Düşük puanlı cevaplar">
              {dash.low_rated.length ? (
                <ul className="space-y-1 text-sm">{dash.low_rated.map((u) => <li key={u.query_id}>• {u.question}</li>)}</ul>
              ) : <Empty />}
            </Panel>
            <Panel title="Kafa karıştıran maddeler">
              {dash.confusing_articles.length ? (
                <ul className="space-y-1 text-sm">
                  {dash.confusing_articles.map((a) => (
                    <li key={a.article_id}>• {a.title} <span className="text-slate-500">({a.problems} sorunlu / {a.cited} atıf)</span></li>
                  ))}
                </ul>
              ) : <Empty />}
            </Panel>
            <Panel title="Çelişki raporu">
              {dash.conflicts.length ? (
                <ul className="space-y-1 text-sm">{dash.conflicts.map((c) => <li key={c.query_id}>• {c.question}</li>)}</ul>
              ) : <Empty />}
            </Panel>
            <Panel title="Değişen belgeler">
              {dash.changed_documents.length ? (
                <ul className="space-y-1 text-sm">{dash.changed_documents.map((c) => <li key={c.id}>• {c.title} (sürüm {c.version})</li>)}</ul>
              ) : <Empty />}
            </Panel>
          </div>
        </div>
      )}
      {tab === "geri" && <Panel title="Açık geri bildirimler"><FeedbackReview /></Panel>}
      {tab === "belge" && <Panel title="Belge yönetimi"><Documents /></Panel>}
    </div>
  );
}
