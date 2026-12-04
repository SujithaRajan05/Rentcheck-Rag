import { useState } from "react";
import { askQuestion } from "../api";
import { UI_STRINGS, pickUiLang } from "../i18n";
import SourceList from "./SourceList";

const SAMPLE_QUESTIONS = [
  "Is a written tenancy agreement mandatory under the 2017 Act?",
  "Can a landlord withhold water or electricity when rent is delayed?",
  "How are security deposits and repairs handled under the Act?",
];

export default function AskPanel({ language, onDisclaimerUpdate }) {
  const t = UI_STRINGS[pickUiLang(language)];
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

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
    <div className="space-y-5">
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <h2 className="text-base font-semibold text-slate-900">{t.askTitle}</h2>

        <div className="mt-3 flex flex-wrap gap-2">
          {SAMPLE_QUESTIONS.map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => {
                setQuestion(q);
                submitQuestion(q);
              }}
              className="rounded-full border border-slate-300 bg-slate-50 px-3 py-1 text-xs text-slate-700 hover:bg-slate-100"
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
          className="mt-4 flex flex-col gap-3 sm:flex-row"
        >
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder={t.askPlaceholder}
            aria-label={t.askTitle}
            className="flex-1 rounded-lg border border-slate-300 px-3.5 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
          />
          <button
            type="submit"
            disabled={!question.trim() || loading}
            className="rounded-lg bg-indigo-600 px-5 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading ? "Searching law..." : t.askButton}
          </button>
        </form>

        {error && (
          <div role="alert" className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-800">
            {error}
          </div>
        )}
      </section>

      {result && (
        <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-xs" data-testid="ask-result">
          {(result.refused || result.blocked) && (
            <div className="rounded-lg border border-amber-300 bg-amber-50 p-3.5 text-sm text-amber-950">
              <p className="font-semibold">Out of Scope / Refused Safely</p>
              <p className="mt-1">{result.refusal_reason || result.answer_en}</p>
            </div>
          )}

          {result.answer_en && !(result.refused || result.blocked) && language !== "ta" && (
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Answer</h3>
              <p className="mt-1 whitespace-pre-wrap text-sm leading-relaxed text-slate-800">{result.answer_en}</p>
            </div>
          )}

          {result.answer_ta && !(result.refused || result.blocked) && (language === "ta" || language === "both") && (
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">தமிழ் பதில்</h3>
              <p className="mt-1 whitespace-pre-wrap text-sm leading-relaxed text-slate-800">{result.answer_ta}</p>
            </div>
          )}

          {!(result.refused || result.blocked) && !result.answer_ta && language === "ta" && result.answer_en && (
            <div>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Answer (EN fallback)</h3>
              <p className="mt-1 whitespace-pre-wrap text-sm leading-relaxed text-slate-800">{result.answer_en}</p>
            </div>
          )}

          <SourceList sources={result.sources} citations={result.citations} language={language} />
        </section>
      )}
    </div>
  );
}
