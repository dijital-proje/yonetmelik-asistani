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
const THEME_KEY = "mevzuatai-tema";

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
        `flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors duration-150 ${
          isActive ? "bg-brand-soft text-brand" : "text-muted hover:bg-sunken hover:text-ink"
        }`
      }
    >
      <Icon name={icon} className="size-[1.125rem]" />
      {children}
    </NavLink>
  );
}

export default function App() {
  const [cfg, setCfg] = useState<AppConfig | null>(null);
  const [dark, setDark] = useState(() => localStorage.getItem(THEME_KEY) === "dark");
  const location = useLocation();
  useEffect(() => {
    api<AppConfig>("/api/config").then(setCfg).catch(() => setCfg(null));
  }, []);
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.setItem(THEME_KEY, dark ? "dark" : "light");
  }, [dark]);

  return (
    <div className="min-h-screen lg:flex">
      <a href="#icerik" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:m-2 focus:rounded-md focus:bg-surface focus:p-2">
        İçeriğe geç
      </a>
      {/* Side bar on wide screens, top bar on narrow ones. */}
      <header className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-2 border-b border-line bg-surface px-4 py-3 lg:sticky lg:top-0 lg:h-screen lg:w-60 lg:flex-col lg:flex-nowrap lg:items-stretch lg:gap-0 lg:border-b-0 lg:border-r lg:px-3 lg:py-4">
        <Link to="/" className="flex items-center gap-2.5 rounded-md lg:px-2" aria-label="MevzuatAI ana sayfa">
          <span aria-hidden className="grid size-8 place-items-center rounded-md bg-brand text-lg font-bold text-brand-on">§</span>
          <span className="leading-tight">
            <span className="block font-semibold">MevzuatAI</span>
            <span className="hidden text-xs text-muted lg:block">Yönetmelik asistanı</span>
          </span>
        </Link>
        <nav aria-label="Ana menü" className="flex flex-wrap gap-1 lg:mt-6 lg:flex-col">
          <NavItem to="/" icon="chat">Soru sor</NavItem>
          <NavItem to="/mevzuat" icon="book">Mevzuat</NavItem>
          <NavItem to="/yonetici" icon="shield">Yönetici</NavItem>
        </nav>
        <div className="ml-auto flex items-center gap-2 lg:ml-0 lg:mt-auto lg:flex-col lg:items-stretch lg:gap-3">
          {cfg && (
            <p className="hidden rounded-md bg-sunken px-3 py-2 text-xs text-muted lg:block" title="Cevapları üreten dil modeli">
              <span className="block font-medium text-ink">Dil modeli</span>
              {cfg.llm_model} · {cfg.external_llm ? "harici API" : "yerel"}
            </p>
          )}
          <button className="btn-ghost justify-start" onClick={() => setDark((d) => !d)} aria-pressed={dark}>
            <Icon name={dark ? "sun" : "moon"} />
            <span className="hidden sm:inline">{dark ? "Açık tema" : "Koyu tema"}</span>
          </button>
        </div>
      </header>
      <div className="flex min-h-screen min-w-0 flex-1 flex-col">
        <main id="icerik" className="mx-auto w-full max-w-[1500px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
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
        <footer role="note" className="border-t border-line px-4 py-3 text-xs text-muted sm:px-6 lg:px-8">
          <p className="flex items-start gap-2">
            <Icon name="info" className="mt-px size-3.5" />
            <span>{cfg?.disclaimer ?? DEFAULT_DISCLAIMER}</span>
          </p>
        </footer>
      </div>
    </div>
  );
}
