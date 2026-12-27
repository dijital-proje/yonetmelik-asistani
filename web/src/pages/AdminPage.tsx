import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import Icon, { type IconName } from "../components/Icon";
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

function Stat({ label, value, icon, tone, order }: { label: string; value: string | number; icon: IconName; tone: string; order: number }) {
  return (
    <div className="card flex animate-fade-up items-center gap-3 p-4 transition duration-200 hover:-translate-y-0.5 hover:shadow-lift" style={{ animationDelay: `${order * 60}ms` }}>
      <span className={`grid size-11 shrink-0 place-items-center rounded-xl ${tone}`}>
        <Icon name={icon} className="size-5" />
      </span>
      <div className="min-w-0">
        <p className="truncate text-xs text-muted">{label}</p>
        <p className="font-display text-2xl font-semibold tabular-nums">{value}</p>
      </div>
    </div>
  );
}

function Panel({ title, count, children }: { title: string; count?: number; children: React.ReactNode }) {
  return (
    <section className="card animate-fade-up p-5">
      <h2 className="mb-3 flex items-center gap-2 font-display text-lg font-semibold">
        {title}
        {count ? <span className="badge tone-gray font-sans">{count}</span> : null}
      </h2>
      {children}
    </section>
  );
}

function Empty() {
  return <p className="rounded-xl bg-sunken px-3 py-4 text-center text-sm text-muted">Henüz veri yok.</p>;
}

/** Plain list used by the dashboard panels. */
function Rows({ children }: { children: React.ReactNode }) {
  return <ul className="divide-y divide-line text-sm [&>li]:py-2 first:[&>li]:pt-0 last:[&>li]:pb-0">{children}</ul>;
}

function Login({ onLogin }: { onLogin: () => void }) {
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  return (
    <form
      className="card mx-auto mt-8 max-w-sm animate-scale-in space-y-4 p-6"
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
      <div className="text-center">
        <span className="mx-auto grid size-12 place-items-center rounded-2xl bg-brand-soft text-brand">
          <Icon name="lock" className="size-6" />
        </span>
        <h1 className="mt-3 font-display text-2xl font-semibold">Yönetici girişi</h1>
        <p className="mt-1 text-sm text-muted">Panolar, geri bildirimler ve belge yönetimi</p>
      </div>
      <label className="flex flex-col text-sm font-medium">
        Kullanıcı adı
        <input className="input mt-1" autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} />
      </label>
      <label className="flex flex-col text-sm font-medium">
        Parola
        <input className="input mt-1" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
      </label>
      {error && (
        <p role="alert" className="flex animate-fade-up items-start gap-2 rounded-xl bg-danger-soft p-3 text-sm text-danger">
          <Icon name="alert" className="mt-0.5" />
          {error}
        </p>
      )}
      <button className="btn-primary w-full justify-center py-2.5" type="submit">Giriş</button>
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
    <p role="status" className={`mb-3 flex animate-fade-up items-start gap-2 rounded-xl px-3 py-2 text-sm ${notice.ok ? "bg-ok-soft text-ok" : "bg-danger-soft text-danger"}`}>
      <Icon name={notice.ok ? "check" : "alert"} className="mt-0.5" />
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
          <li key={f.id} className="rounded-xl border border-line p-4 text-sm">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className={`badge ${f.rating > 0 ? "tone-green" : "tone-red"}`}>
                <Icon name={f.rating > 0 ? "thumbUp" : "thumbDown"} className="size-3" />
                {f.rating > 0 ? "Faydalı" : "Faydalı değil"}
              </span>
              {f.wrong_source && <span className="badge tone-red">yanlış kaynak</span>}
            </div>
            <p className="mt-2 font-medium">{f.question}</p>
            {f.comment && <p className="mt-1 text-muted">Yorum: {f.comment}</p>}
            <label className="mt-3 flex flex-col text-xs font-medium text-muted">
              Düzeltilmiş cevap
              <textarea className="input mt-1" rows={3} value={d.answer} onChange={(e) => setDraft({ ...draft, [f.id]: { ...d, answer: e.target.value } })} />
            </label>
            <label className="mt-3 flex flex-col text-xs font-medium text-muted">
              Doğru kaynak madde kimlikleri (virgülle)
              <input className="input mt-1" value={d.sources} onChange={(e) => setDraft({ ...draft, [f.id]: { ...d, sources: e.target.value } })} />
            </label>
            <div className="mt-3 flex flex-wrap gap-2">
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
        className="grid gap-3 rounded-xl border border-dashed border-line bg-sunken/50 p-4 sm:grid-cols-2"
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
        <h3 className="flex items-center gap-2 font-medium sm:col-span-2">
          <Icon name="upload" />
          Belge yükle (Katman 3-4)
        </h3>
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
        <input className="input file:mr-3 file:rounded-full file:border-0 file:bg-brand-soft file:px-3 file:py-1 file:text-sm file:font-medium file:text-brand" name="file" type="file" accept=".pdf,.docx,.html,.htm" required aria-label="Dosya" />
        <button className="btn-primary justify-center" type="submit">Yükle ve işle</button>
      </form>
      {job && (
        <p role="status" className="flex animate-fade-up items-center gap-2 rounded-xl bg-brand-soft px-3 py-2 text-sm">
          {job.status === "running" && <span aria-hidden className="size-3.5 animate-spin rounded-full border-2 border-brand border-t-transparent" />}
          <span>
            İş {job.id}: {JOB_STATUS_TR[job.status] ?? job.status}{job.status === "running" ? ` – ${job.step}` : ""} {job.error && <span className="text-danger">({job.error})</span>}
          </span>
        </p>
      )}
      <div className="overflow-x-auto rounded-xl border border-line">
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-line bg-sunken text-xs text-muted">
            <th className="px-3 py-2 font-medium">Belge</th>
            <th className="px-2 text-center font-medium">Katman</th>
            <th className="px-2 text-right font-medium">Madde</th>
            <th className="px-2 font-medium">Durum</th>
            <th><span className="sr-only">İşlemler</span></th>
          </tr>
        </thead>
        <tbody>
          {docs.map((d) => (
            <tr key={d.id} className="border-b border-line transition-colors duration-150 last:border-0 hover:bg-sunken/60">
              <td className="px-3 py-2">{d.title}</td>
              <td className="px-2 text-center">{d.layer}</td>
              <td className="px-2 text-right tabular-nums">{d.articles}</td>
              <td className="whitespace-nowrap px-2">
                <span className={`badge ${d.published ? "tone-green" : "tone-gray"}`}>
                  {d.published ? "yayında" : "kaldırıldı"}
                </span>
              </td>
              <td className="space-x-1 whitespace-nowrap px-2 py-2 text-right">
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

  if (authed === null) return <div className="skeleton mx-auto mt-8 h-72 max-w-sm rounded-2xl" role="status" aria-label="Yükleniyor" />;
  if (!authed) return <Login onLogin={() => setAuthed(true)} />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <div className="mr-auto">
          <p className="eyebrow">Yönetim</p>
          <h1 className="mt-1 font-display text-3xl font-semibold tracking-tight">Yönetici paneli</h1>
        </div>
        <div role="tablist" className="flex gap-1 rounded-full border border-line bg-surface p-1 shadow-card">
          {([["pano", "Panolar"], ["geri", "Geri bildirimler"], ["belge", "Belgeler"]] as const).map(([k, l]) => (
            <button
              key={k}
              role="tab"
              aria-selected={tab === k}
              className={`rounded-full px-3 py-1.5 text-sm font-medium transition duration-200 ${tab === k ? "bg-brand text-brand-on shadow-sm" : "text-muted hover:text-ink"}`}
              onClick={() => setTab(k)}
            >
              {l}
            </button>
          ))}
        </div>
        <button className="btn-ghost" onClick={() => api("/api/admin/logout", { method: "POST" }).then(() => setAuthed(false))}>
          <Icon name="logout" />
          Çıkış
        </button>
      </div>

      {tab === "pano" && !dash && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4" role="status" aria-label="Yükleniyor">
          {[0, 1, 2, 3].map((k) => (
            <div key={k} className="skeleton h-20 rounded-2xl" />
          ))}
        </div>
      )}
      {tab === "pano" && dash && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat order={0} icon="chat" tone="tone-blue" label={`Soru (son ${dash.window_days} gün)`} value={dash.totals.questions} />
            <Stat order={1} icon="search" tone="tone-gold" label="Cevaplanamayan" value={dash.totals.not_found} />
            <Stat order={2} icon="shield" tone="tone-green" label="Ort. güven" value={dash.totals.avg_confidence != null ? `%${Math.round(dash.totals.avg_confidence * 100)}` : "–"} />
            <Stat order={3} icon="thumbUp" tone="tone-plum" label="Olumlu / olumsuz" value={`${dash.totals.feedback_positive} / ${dash.totals.feedback_negative}`} />
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            <Panel title="En çok sorulan konular">
              {dash.top_topics.length ? (
                <ol className="space-y-2 text-sm">
                  {dash.top_topics.map((t, k) => (
                    <li key={t.topic} className="flex items-center gap-3">
                      <span className="grid size-6 shrink-0 place-items-center rounded-full bg-sunken text-xs font-medium tabular-nums text-muted">{k + 1}</span>
                      <span className="flex-1">{t.topic}</span>
                      <span className="badge tone-gray tabular-nums">{t.count}</span>
                    </li>
                  ))}
                </ol>
              ) : <Empty />}
            </Panel>
            <Panel title="Cevaplanamayan sorular" count={dash.unanswered.length}>
              {dash.unanswered.length ? (
                <Rows>{dash.unanswered.map((u) => <li key={u.query_id}>{u.question}</li>)}</Rows>
              ) : <Empty />}
            </Panel>
            <Panel title="Düşük puanlı cevaplar" count={dash.low_rated.length}>
              {dash.low_rated.length ? (
                <Rows>{dash.low_rated.map((u) => <li key={u.query_id}>{u.question}</li>)}</Rows>
              ) : <Empty />}
            </Panel>
            <Panel title="Kafa karıştıran maddeler">
              {dash.confusing_articles.length ? (
                <Rows>
                  {dash.confusing_articles.map((a) => (
                    <li key={a.article_id} className="flex items-center gap-3">
                      <span className="flex-1">{a.title}</span>
                      <span className="badge tone-red">{a.problems} sorunlu / {a.cited} atıf</span>
                    </li>
                  ))}
                </Rows>
              ) : <Empty />}
            </Panel>
            <Panel title="Çelişki raporu" count={dash.conflicts.length}>
              {dash.conflicts.length ? (
                <Rows>{dash.conflicts.map((c) => <li key={c.query_id}>{c.question}</li>)}</Rows>
              ) : <Empty />}
            </Panel>
            <Panel title="Değişen belgeler">
              {dash.changed_documents.length ? (
                <Rows>
                  {dash.changed_documents.map((c) => (
                    <li key={c.id} className="flex items-center gap-3">
                      <span className="flex-1">{c.title}</span>
                      <span className="badge tone-gray">sürüm {c.version}</span>
                    </li>
                  ))}
                </Rows>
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
