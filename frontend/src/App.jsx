import { useEffect, useState } from "react";
import { checkHealth } from "./api";
import { DEFAULT_DISCLAIMER_EN, DEFAULT_DISCLAIMER_TA, UI_STRINGS, pickUiLang } from "./i18n";
import DisclaimerBanner from "./components/DisclaimerBanner";
import ClauseAnalyzer from "./components/ClauseAnalyzer";
import AskPanel from "./components/AskPanel";
import NoticePanel from "./components/NoticePanel";

const LANGUAGES = [
  { id: "en", label: "English" },
  { id: "ta", label: "தமிழ்" },
  { id: "both", label: "English + தமிழ்" },
];

export default function App() {
  const [language, setLanguage] = useState("en");
  const [activeTab, setActiveTab] = useState("analyze"); // "analyze" | "ask" | "notice"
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

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex flex-col">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto max-w-6xl px-4 py-4 sm:px-6">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <div className="flex flex-wrap items-center gap-2.5">
                <h1 className="text-xl font-bold tracking-tight text-slate-900">RentCheck</h1>
                <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-medium text-emerald-800 border border-emerald-200">
                  {t.privacyBadge}
                </span>
                {health && (
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium border ${
                      health.status === "ok"
                        ? "bg-indigo-50 text-indigo-800 border-indigo-200"
                        : "bg-slate-100 text-slate-600 border-slate-300"
                    }`}
                  >
                    {health.status === "ok"
                      ? health.index_ready
                        ? "API & Law Index Ready"
                        : "API Connected (Index missing)"
                      : "API Disconnected"}
                  </span>
                )}
              </div>
              <p className="mt-1 text-xs text-slate-600">{t.tagline}</p>
            </div>

            <div className="inline-flex rounded-lg border border-slate-300 bg-slate-50 p-1" role="group" aria-label="Language switch">
              {LANGUAGES.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setLanguage(item.id)}
                  className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                    language === item.id
                      ? "bg-slate-900 text-white shadow-xs"
                      : "text-slate-700 hover:bg-white"
                  }`}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>

          <nav className="mt-4 flex flex-wrap gap-2 border-t border-slate-100 pt-3" aria-label="Primary sections">
            {[
              { id: "analyze", label: t.tabAnalyze },
              { id: "ask", label: t.tabAsk },
              { id: "notice", label: t.tabNotice },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`rounded-lg px-3.5 py-1.5 text-sm font-medium transition ${
                  activeTab === tab.id
                    ? "bg-indigo-600 text-white"
                    : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                }`}
              >
                {tab.label}
              </button>
            ))}
          </nav>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 space-y-5 px-4 py-6 sm:px-6">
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

      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto max-w-6xl px-4 py-4 sm:px-6">
          <DisclaimerBanner
            compact
            language={language}
            apiDisclaimerEn={apiDisclaimerEn}
            apiDisclaimerTa={apiDisclaimerTa}
          />
        </div>
      </footer>
    </div>
  );
}
