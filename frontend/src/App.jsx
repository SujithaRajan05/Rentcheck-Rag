import { useEffect, useState } from "react";
import { checkHealth } from "./api";
import { DEFAULT_DISCLAIMER_EN, DEFAULT_DISCLAIMER_TA, UI_STRINGS, pickUiLang } from "./i18n";
import DisclaimerBanner from "./components/DisclaimerBanner";
import ClauseAnalyzer from "./components/ClauseAnalyzer";
import AskPanel from "./components/AskPanel";
import NoticePanel from "./components/NoticePanel";
import {
  ChatBubbleIcon,
  DocumentTextIcon,
  GlobeIcon,
  PhoneIcon,
  ScaleIcon,
  ShieldCheckIcon,
} from "./components/Icons";

const LANGUAGES = [
  { id: "en", label: "English" },
  { id: "ta", label: "தமிழ்" },
  { id: "both", label: "English + தமிழ்" },
];

export default function App() {
  const [language, setLanguage] = useState("en");
  const [activeTab, setActiveTab] = useState("analyze");
  const [health, setHealth] = useState(null);
  const [apiDisclaimerEn, setApiDisclaimerEn] = useState(DEFAULT_DISCLAIMER_EN);
  const [apiDisclaimerTa, setApiDisclaimerTa] = useState(DEFAULT_DISCLAIMER_TA);

  const t = UI_STRINGS[pickUiLang(language)];

  useEffect(() => {
    let active = true;
    checkHealth()
      .then((res) => {
        if (!active) return;
        setHealth(res);
        if (res?.disclaimer) setApiDisclaimerEn(res.disclaimer);
      })
      .catch(() => {
        if (!active) return;
        setHealth({ status: "offline", index_ready: false });
      });
    return () => {
      active = false;
    };
  }, []);

  function handleDisclaimerUpdate(enText, taText) {
    if (enText) setApiDisclaimerEn(enText);
    if (taText) setApiDisclaimerTa(taText);
  }

  const tabs = [
    { id: "analyze", label: t.tabAnalyze, icon: DocumentTextIcon },
    { id: "ask", label: t.tabAsk, icon: ChatBubbleIcon },
    { id: "notice", label: t.tabNotice, icon: ScaleIcon },
  ];

  const statusText =
    health?.status === "ok"
      ? health.index_ready
        ? health.llm_configured === false
          ? "Retrieval Mode"
          : "API & Law Index Ready"
        : "Index Missing"
      : health
      ? "Offline"
      : null;

  return (
    <div className="min-h-screen flex flex-col page-canvas-bg text-slate-900">
      {/* Architectural Twilight Hero Header */}
      <header className="hero-banner-bg text-white shadow-lg">
        <div className="mx-auto max-w-7xl px-4 pt-6 pb-10 sm:px-6 lg:px-8">
          <div className="flex flex-col gap-5 md:flex-row md:items-center md:justify-between">
            <div className="flex items-center gap-4">
              <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl border border-white/20 bg-gradient-to-br from-indigo-500/90 to-teal-400/90 text-white shadow-lg backdrop-blur-xs">
                <ScaleIcon className="h-6 w-6" />
              </div>
              <div>
                <div className="flex items-center gap-3">
                  <h1 className="text-2xl font-bold tracking-tight text-white sm:text-3xl">RentCheck</h1>
                  {statusText && (
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-white/20 bg-white/10 px-2.5 py-0.5 text-[11px] font-medium text-indigo-100 backdrop-blur-xs">
                      <span
                        className={`h-1.5 w-1.5 rounded-full ${
                          health?.status === "ok" ? "bg-emerald-400" : "bg-rose-400"
                        }`}
                      />
                      <span>{statusText}</span>
                    </span>
                  )}
                </div>
                <p className="mt-1 text-sm text-indigo-100/90">{t.tagline}</p>
              </div>
            </div>

            {/* Glassmorphic Language Switch */}
            <div className="flex items-center gap-2 self-start rounded-xl border border-white/15 bg-white/10 p-1 backdrop-blur-md md:self-auto">
              <span className="pl-2 text-indigo-200">
                <GlobeIcon className="h-4 w-4" />
              </span>
              <div className="inline-flex" role="group" aria-label="Language switch">
                {LANGUAGES.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setLanguage(item.id)}
                    className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                      language === item.id
                        ? "bg-white text-slate-950 shadow-xs"
                        : "text-indigo-100 hover:bg-white/10 hover:text-white"
                    }`}
                  >
                    {item.label}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>
      </header>

      {/* Overlapping Pill Navigation */}
      <div className="mx-auto -mt-6 w-full max-w-7xl px-4 sm:px-6 lg:px-8">
        <nav
          className="inline-flex flex-wrap gap-1.5 rounded-2xl border border-slate-200/90 bg-white/95 p-1.5 shadow-md backdrop-blur-md"
          aria-label="Primary sections"
        >
          {tabs.map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition ${
                  active
                    ? "bg-gradient-to-r from-indigo-600 to-indigo-700 text-white shadow-xs"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <Icon className="h-4 w-4" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      {/* Main Workspace */}
      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8">
        {activeTab === "analyze" && (
          <ClauseAnalyzer language={language} onDisclaimerUpdate={handleDisclaimerUpdate} />
        )}
        {activeTab === "ask" && (
          <AskPanel language={language} onDisclaimerUpdate={handleDisclaimerUpdate} />
        )}
        {activeTab === "notice" && (
          <NoticePanel language={language} onDisclaimerUpdate={handleDisclaimerUpdate} />
        )}
      </main>

      {/* Single Clean Footer Disclaimer */}
      <footer className="mt-10 border-t border-slate-200/80 bg-white/90 backdrop-blur-xs">
        <div className="mx-auto max-w-7xl space-y-3 px-4 py-4 sm:px-6 lg:px-8">
          <DisclaimerBanner
            language={language}
            apiDisclaimerEn={apiDisclaimerEn}
            apiDisclaimerTa={apiDisclaimerTa}
          />
          <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-slate-500">
            <span className="inline-flex items-center gap-1.5">
              <ShieldCheckIcon className="h-4 w-4 text-emerald-600" />
              In-memory only · Code-verified statutory citations · TN Act 42 of 2017
            </span>
            <span className="inline-flex items-center gap-1.5">
              <PhoneIcon className="h-3.5 w-3.5 text-indigo-600" />
              Legal Aid: NALSA 15100 · TNSLSA 1800-4252-441
            </span>
          </div>
        </div>
      </footer>
    </div>
  );
}
