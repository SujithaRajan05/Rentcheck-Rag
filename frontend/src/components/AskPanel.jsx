import { useState } from "react";
import { askQuestion } from "../api";
import { UI_STRINGS, pickUiLang } from "../i18n";
import SourceList from "./SourceList";
import { ChatBubbleIcon, InfoAlertIcon, ScaleIcon, SparklesIcon, SpinnerIcon } from "./Icons";

const SAMPLE_QUESTIONS_EN = [
  "Is a written tenancy agreement mandatory under the 2017 Act?",
  "Can a landlord withhold water or electricity when rent is delayed?",
  "How are security deposits and repairs handled under the Act?",
];

const SAMPLE_QUESTIONS_TA = [
  "தண்ணீர் அல்லது மின்சாரம் போன்ற அத்தியாவசிய சேவையை நிறுத்தலாமா?",
  "பாதுகாப்பு வைப்புத் தொகை வரம்பு என்ன?",
];

export default function AskPanel({ language, onDisclaimerUpdate }) {
  const t = UI_STRINGS[pickUiLang(language)];
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  const starterQuestions = language === "ta" ? SAMPLE_QUESTIONS_TA : SAMPLE_QUESTIONS_EN;

  async function submitQuestion(qText) {
    const clean = qText.trim();
    if (!clean) return;
    setError("");
    setLoading(true);
    try {
      const res = await askQuestion(clean, language);
      setResult(res);
      if (onDisclaimerUpdate && (res.disclaimer || res.disclaimer_ta)) {
        onDisclaimerUpdate(res.disclaimer, res.disclaimer_ta);
      }
    } catch (err) {
      setError(err.message || "Failed to fetch answer.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-slate-200/90 bg-white/95 p-6 shadow-sm backdrop-blur-xs">
        <div className="flex items-start gap-3.5">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 to-indigo-700 text-white shadow-xs">
            <ChatBubbleIcon className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-slate-900">{t.askTitle}</h2>
            <p className="mt-0.5 text-sm text-slate-600">
              Answers are retrieved strictly from Act 42 of 2017 sections &amp; amendments. Out-of-scope questions are refused safely.
            </p>
          </div>
        </div>

        <div className="mt-5 flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-500">
            <SparklesIcon className="h-3.5 w-3.5 text-indigo-600" />
            <span>Examples:</span>
          </span>
          {starterQuestions.map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => {
                setQuestion(q);
                submitQuestion(q);
              }}
              className="rounded-full border border-slate-200 bg-slate-50 px-3.5 py-1.5 text-xs font-medium text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-800"
            >
              {q}
            </button>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            submitQuestion(question);
          }}
          className="mt-5 flex flex-col gap-3 sm:flex-row"
        >
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder={t.askPlaceholder}
            aria-label={t.askTitle}
            className="flex-1 rounded-xl border border-slate-300 bg-slate-50/60 px-4 py-3 text-sm text-slate-900 transition focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-200"
          />
          <button
            type="submit"
            disabled={!question.trim() || loading}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-indigo-700 px-6 py-3 text-sm font-semibold text-white shadow-sm transition hover:from-indigo-700 hover:to-indigo-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading && <SpinnerIcon className="h-4 w-4 animate-spin" />}
            <span>{loading ? "Searching law..." : t.askButton}</span>
          </button>
        </form>

        {error && (
          <div role="alert" className="mt-4 flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900">
            <InfoAlertIcon className="h-4 w-4 shrink-0 text-rose-600" />
            <span>{error}</span>
          </div>
        )}
      </section>

      {result ? (
        <section className="space-y-5 rounded-2xl border border-slate-200/90 bg-white/95 p-6 shadow-sm" data-testid="ask-result">
          {result.mode === "retrieval_only" && result.notice && (
            <div className="flex items-start gap-2.5 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-3 text-xs text-indigo-950">
              <InfoAlertIcon className="mt-0.5 h-4 w-4 shrink-0 text-indigo-600" />
              <div>
                <span className="font-bold">Statutory Retrieval-Only Mode: </span>
                {result.notice}
              </div>
            </div>
          )}

          <div className="border-b border-slate-100 pb-3.5">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">Question</p>
            <p className="mt-1 text-base font-semibold text-slate-900">{result.question}</p>
          </div>

          {(result.refused || result.blocked) && (
            <div className="rounded-xl border border-amber-200 bg-amber-50/90 p-4 text-sm text-amber-950">
              <div className="flex items-start gap-2.5">
                <InfoAlertIcon className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
                <div className="space-y-1">
                  <p className="font-semibold">Outside V1 Scope</p>
                  <p className="text-xs leading-relaxed text-amber-900">
                    {result.refusal_reason || result.answer_en}
                  </p>
                  <p className="text-xs font-medium text-amber-800">
                    Next step: Consult a qualified lawyer or Legal Aid (15100 / 1800-4252-441).
                  </p>
                </div>
              </div>
            </div>
          )}

          {result.answer_en && !(result.refused || result.blocked) && language !== "ta" && (
            <div className="rounded-xl border border-indigo-100 bg-indigo-50/40 p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-indigo-700">Answer</h3>
              <p className="mt-1.5 whitespace-pre-wrap text-sm leading-relaxed text-slate-800">{result.answer_en}</p>
            </div>
          )}

          {result.answer_ta && !(result.refused || result.blocked) && (language === "ta" || language === "both") && (
            <div className="rounded-xl border border-teal-100 bg-teal-50/40 p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-teal-800">தமிழ் பதில்</h3>
              <p className="mt-1.5 whitespace-pre-wrap text-sm leading-relaxed text-slate-800">{result.answer_ta}</p>
            </div>
          )}

          {!(result.refused || result.blocked) && !result.answer_ta && language === "ta" && result.answer_en && (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-600">Answer (English fallback)</h3>
              <p className="mt-1.5 whitespace-pre-wrap text-sm leading-relaxed text-slate-800">{result.answer_en}</p>
            </div>
          )}

          {!(result.refused || result.blocked) && (
            <SourceList sources={result.sources} citations={result.citations} language={language} />
          )}
        </section>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {[
            {
              icon: ScaleIcon,
              title: "Grounded in Statutory Sections",
              desc: "Every answer cites sections of TN Act 42 of 2017 and attached 2018–2022 amendments.",
            },
            {
              icon: InfoAlertIcon,
              title: "Scope & Refusal Protection",
              desc: "Rent Court filing procedures, appeals, and non-residential topics are safely refused.",
            },
            {
              icon: ChatBubbleIcon,
              title: "English & Tamil Support",
              desc: "Switch languages at the top anytime to view answers in Tamil with consistent legal terms.",
            },
          ].map((card) => {
            const Icon = card.icon;
            return (
              <div
                key={card.title}
                className="rounded-2xl border border-slate-200/80 bg-white/90 p-5 shadow-2xs"
              >
                <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                  <Icon className="h-5 w-5" />
                </div>
                <h3 className="mt-3 text-sm font-bold text-slate-900">{card.title}</h3>
                <p className="mt-1 text-xs leading-relaxed text-slate-600">{card.desc}</p>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
