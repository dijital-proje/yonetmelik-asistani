import { useEffect, useState } from "react";
import { Link, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { api } from "./api";
import Icon, { type IconName } from "./components/Icon";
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

function NavItem({ to, icon, children }: { to: string; icon: IconName; children: React.ReactNode }) {
  return (
    <NavLink
      to={to}
      end={to === "/"}
      className={({ isActive }) =>
        `inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm font-medium transition duration-200 ${
          isActive ? "bg-brand text-brand-on shadow-sm" : "text-muted hover:bg-sunken hover:text-ink"
        }`
      }
    >
      <Icon name={icon} />
      {children}
    </NavLink>
  );
}

export default function App() {
  const [cfg, setCfg] = useState<AppConfig | null>(null);
  const location = useLocation();
  useEffect(() => {
    api<AppConfig>("/api/config").then(setCfg).catch(() => setCfg(null));
  }, []);

  return (
    <div className="relative flex min-h-screen flex-col">
      {/* Soft tint behind the header and hero. */}
      <div aria-hidden className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-[26rem] bg-gradient-to-b from-brand/[0.06] to-transparent" />
      <a href="#icerik" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:m-2 focus:rounded-lg focus:bg-surface focus:p-2">
        İçeriğe geç
      </a>
      <header className="sticky top-0 z-30 border-b border-line/70 bg-paper/80 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5">
          <Link to="/" className="flex items-center gap-2.5 rounded-lg" aria-label="MevzuatAI ana sayfa">
            <span aria-hidden className="grid size-9 place-items-center rounded-xl bg-brand font-display text-xl font-semibold text-brand-on shadow-sm">
              §
            </span>
            <span className="font-display text-xl font-semibold tracking-tight">MevzuatAI</span>
          </Link>
          <nav aria-label="Ana menü" className="flex flex-wrap gap-1">
            <NavItem to="/" icon="chat">Soru sor</NavItem>
            <NavItem to="/mevzuat" icon="book">Mevzuat</NavItem>
            <NavItem to="/yonetici" icon="shield">Yönetici</NavItem>
          </nav>
          {cfg && (
            <span className="badge tone-gray ml-auto hidden animate-fade-in sm:inline-flex" title="Cevapları üreten dil modeli">
              <span aria-hidden className={`size-1.5 rounded-full ${cfg.external_llm ? "bg-warn" : "bg-ok"}`} />
              {cfg.llm_model}
              {cfg.external_llm ? " · harici API" : " · yerel"}
            </span>
          )}
        </div>
      </header>
      <main id="icerik" className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">
        {/* Re-keyed per page so each navigation plays the enter animation. */}
        <div key={location.pathname} className="animate-page">
          <Routes location={location}>
            <Route path="/" element={<ChatPage universities={cfg?.universities ?? NO_UNIVERSITIES} />} />
            <Route path="/mevzuat" element={<BrowserPage />} />
            <Route path="/mevzuat/:docId" element={<DocumentPage />} />
            <Route path="/yonetici" element={<AdminPage />} />
          </Routes>
        </div>
      </main>
      <footer role="note" className="border-t border-line bg-warn-soft/60 px-4 py-3 text-sm text-warn">
        <p className="mx-auto flex max-w-6xl items-start justify-center gap-2 text-center">
          <Icon name="alert" className="mt-0.5 size-4" />
          <span>{cfg?.disclaimer ?? DEFAULT_DISCLAIMER}</span>
        </p>
      </footer>
    </div>
  );
}
