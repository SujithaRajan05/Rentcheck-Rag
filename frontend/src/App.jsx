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
  LockClosedIcon,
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

  return (
    <div className="min-h-screen flex flex-col bg-[#f6f7fb] text-slate-900 legal-grid-bg">
      {/* Dark Legal-Tech Hero Header */}
      <header className="bg-gradient-to-br from-slate-950 via-indigo-950 to-slate-900 text-white shadow-md">
        <div className="mx-auto max-w-7xl px-4 pt-5 pb-7 sm:px-6 lg:px-8">
          <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
            <div className="flex items-start gap-3.5">
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-teal-400 text-white shadow-lg shadow-indigo-950/50">
                <ScaleIcon className="h-6 w-6" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="text-2xl font-bold tracking-tight text-white">RentCheck</h1>
                  <span className="inline-flex items-center gap-1 rounded-full border border-emerald-400/30 bg-emerald-400/15 px-2.5 py-0.5 text-[11px] font-medium text-emerald-200">
                    <LockClosedIcon className="h-3 w-3" />
                    {t.privacyBadge}
                  </span>
                  {health && (
                    <span
                      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${
                        health.status === "ok"
                          ? "border-indigo-300/30 bg-indigo-400/20 text-indigo-100"
                          : "border-rose-300/30 bg-rose-500/20 text-rose-100"
                      }`}
                    >
                      <span
                        className={`h-1.5 w-1.5 rounded-full ${
                          health.status === "ok" ? "bg-emerald-400" : "bg-rose-400"
                        }`}
                      />
                      {health.status === "ok"
                        ? health.index_ready
                          ? health.llm_configured === false
                            ? "Law Index Ready · Retrieval Mode"
                            : "API & Law Index Ready"
                          : "API Connected (Index missing)"
                        : "API Disconnected"}
                    </span>
                  )}
                </div>
                <p className="mt-1 text-sm text-indigo-100/85">{t.tagline}</p>
              </div>
            </div>

            {/* Bilingual Toggle */}
            <div
              className="inline-flex self-start rounded-xl border border-white/15 bg-white/10 p-1 backdrop-blur-xs md:self-auto"
              role="group"
              aria-label="Language switch"
            >
              {LANGUAGES.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setLanguage(item.id)}
                  className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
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
      </header>

      {/* Overlapping Pill Navigation */}
      <div className="mx-auto -mt-4 w-full max-w-7xl px-4 sm:px-6 lg:px-8">
        <nav
          className="inline-flex flex-wrap gap-1.5 rounded-2xl border border-slate-200/90 bg-white p-1.5 shadow-sm"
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
                className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition ${
                  active
                    ? "bg-indigo-600 text-white shadow-xs"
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

      {/* Main Content */}
      <main className="mx-auto w-full max-w-7xl flex-1 space-y-5 px-4 py-5 sm:px-6 lg:px-8">
        <DisclaimerBanner
          language={language}
          apiDisclaimerEn={apiDisclaimerEn}
          apiDisclaimerTa={apiDisclaimerTa}
        />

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

      {/* Footer */}
      <footer className="mt-8 border-t border-slate-200 bg-white/95">
        <div className="mx-auto max-w-7xl space-y-3 px-4 py-4 sm:px-6 lg:px-8">
          <DisclaimerBanner
            compact
            language={language}
            apiDisclaimerEn={apiDisclaimerEn}
            apiDisclaimerTa={apiDisclaimerTa}
          />
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
            <span className="inline-flex items-center gap-1.5">
              <ShieldCheckIcon className="h-4 w-4 text-emerald-600" />
              Statutory source verification enforced in code · TN Act 42 of 2017 (as amended)
            </span>
            <span>Helplines: NALSA 15100 · TNSLSA 1800-4252-441</span>
          </div>
        </div>
      </footer>
    </div>
  );
}
