import { useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import { api } from "./api";
import ChatPage from "./pages/ChatPage";
import BrowserPage from "./pages/BrowserPage";
import DocumentPage from "./pages/DocumentPage";
import AdminPage from "./pages/AdminPage";

const DEFAULT_DISCLAIMER =
  "Bu yanıt bilgilendirme amaçlıdır, resmî görüş değildir. Kesin bilgi için öğrenci işleri ile iletişime geçin.";

const NO_UNIVERSITIES: string[] = [];

interface AppConfig {
  disclaimer: string;
  llm_provider: string;
  llm_model: string;
  external_llm: boolean;
  universities?: string[];
}

function NavItem({ to, children }: { to: string; children: React.ReactNode }) {
  return (
    <NavLink
      to={to}
      end={to === "/"}
      className={({ isActive }) =>
        `rounded-md px-3 py-2 text-sm font-medium focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 ${
          isActive ? "bg-indigo-700 text-white" : "text-indigo-100 hover:bg-indigo-600"
        }`
      }
    >
      {children}
    </NavLink>
  );
}

export default function App() {
  const [cfg, setCfg] = useState<AppConfig | null>(null);
  useEffect(() => {
    api<AppConfig>("/api/config").then(setCfg).catch(() => setCfg(null));
  }, []);

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-slate-900">
      <a href="#icerik" className="sr-only focus:not-sr-only focus:absolute focus:m-2 focus:rounded focus:bg-white focus:p-2">
        İçeriğe geç
      </a>
      <header className="bg-indigo-800">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-2 px-4 py-3">
          <span className="mr-4 text-lg font-semibold text-white">MevzuatAI</span>
          <nav aria-label="Ana menü" className="flex flex-wrap gap-1">
            <NavItem to="/">Soru sor</NavItem>
            <NavItem to="/mevzuat">Mevzuat</NavItem>
            <NavItem to="/yonetici">Yönetici</NavItem>
          </nav>
          {cfg && (
            <span className="ml-auto text-xs text-indigo-200" title="Cevapları üreten dil modeli">
              Model: {cfg.llm_model}
              {cfg.external_llm ? " (harici API)" : " (yerel)"}
            </span>
          )}
        </div>
      </header>
      <main id="icerik" className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">
        <Routes>
          <Route path="/" element={<ChatPage universities={cfg?.universities ?? NO_UNIVERSITIES} />} />
          <Route path="/mevzuat" element={<BrowserPage />} />
          <Route path="/mevzuat/:docId" element={<DocumentPage />} />
          <Route path="/yonetici" element={<AdminPage />} />
        </Routes>
      </main>
      <footer role="note" className="border-t border-amber-200 bg-amber-50 px-4 py-3 text-center text-sm text-amber-900">
        ⚠️ {cfg?.disclaimer ?? DEFAULT_DISCLAIMER}
      </footer>
    </div>
  );
}
