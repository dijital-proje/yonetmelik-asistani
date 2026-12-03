import { useEffect, useState } from "react";

export default function App() {
  const [status, setStatus] = useState<string>("kontrol ediliyor…");

  useEffect(() => {
    fetch("/api/health")
      .then((r) => r.json())
      .then((d) => setStatus(`API çalışıyor (sürüm ${d.version})`))
      .catch(() => setStatus("API'ye ulaşılamadı"));
  }, []);

  return (
    <main className="mx-auto max-w-2xl p-6">
      <h1 className="text-2xl font-semibold">MevzuatAI</h1>
      <p className="mt-2 text-slate-600">{status}</p>
    </main>
  );
}
