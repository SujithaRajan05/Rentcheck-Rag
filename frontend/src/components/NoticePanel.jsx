import { useState } from "react";
import { draftNotice } from "../api";
import { NOTICE_TEMPLATES, UI_STRINGS, pickUiLang } from "../i18n";

export default function NoticePanel({ language, onDisclaimerUpdate }) {
  const t = UI_STRINGS[pickUiLang(language)];
  const templateKeys = Object.keys(NOTICE_TEMPLATES);

  const [templateType, setTemplateType] = useState(templateKeys[0]);
  const [facts, setFacts] = useState({});
  const [polish, setPolish] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [draftResult, setDraftResult] = useState(null);
  const [copied, setCopied] = useState(false);

  const activeTemplate = NOTICE_TEMPLATES[templateType];

  function updateFact(key, value) {
    setFacts((prev) => ({ ...prev, [key]: value }));
  }

  async function handleGenerate(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    setCopied(false);
    try {
      const res = await draftNotice({ templateType, facts, language, polish });
      setDraftResult(res);
      if (onDisclaimerUpdate && (res.disclaimer || res.disclaimer_ta)) {
        onDisclaimerUpdate(res.disclaimer, res.disclaimer_ta);
      }
    } catch (err) {
      setError(err.message || "Failed to generate notice draft.");
    } finally {
      setLoading(false);
    }
  }

  async function handleCopy() {
    if (!draftResult) return;
    const text = [draftResult.subject, "", draftResult.draft_en, draftResult.draft_ta]
      .filter(Boolean)
      .join("\n\n");
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-6">
        <h2 className="text-base font-semibold text-slate-900">{t.noticeTitle}</h2>
        <p className="mt-1 text-sm text-slate-600">{t.noticeSubtitle}</p>

        <form onSubmit={handleGenerate} className="mt-4 space-y-4">
          <div>
            <label htmlFor="notice-template-select" className="block text-xs font-medium text-slate-700">
              Notice Template
            </label>
            <select
              id="notice-template-select"
              value={templateType}
              onChange={(e) => {
                setTemplateType(e.target.value);
                setDraftResult(null);
              }}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
            >
              {templateKeys.map((key) => {
                const item = NOTICE_TEMPLATES[key];
                return (
                  <option key={key} value={key}>
                    {language === "ta" ? item.labelTa : item.labelEn}
                  </option>
                );
              })}
            </select>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {activeTemplate.fields.map((field) => (
              <div key={field.key} className={field.key.includes("details") || field.key === "notes" || field.key === "premises_address" ? "sm:col-span-2" : ""}>
                <label htmlFor={`fact-${field.key}`} className="block text-xs font-medium text-slate-700">
                  {language === "ta" ? field.labelTa : field.labelEn}
                </label>
                <input
                  id={`fact-${field.key}`}
                  type="text"
                  value={facts[field.key] || ""}
                  placeholder={field.placeholder}
                  onChange={(e) => updateFact(field.key, e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
                />
              </div>
            ))}
          </div>

          <label className="flex items-center gap-2 text-xs text-slate-700">
            <input
              type="checkbox"
              checked={polish}
              onChange={(e) => setPolish(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
            />
            <span>{t.polishCheckbox}</span>
          </label>

          <button
            type="submit"
            disabled={loading}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loading ? "Generating..." : t.generateNoticeBtn}
          </button>

          {error && (
            <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-800">
              {error}
            </div>
          )}
        </form>
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-6">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-900">Draft Preview</h3>
          {draftResult && (
            <button
              type="button"
              onClick={handleCopy}
              className="rounded-md border border-slate-300 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              {copied ? t.copiedBtn : t.copyBtn}
            </button>
          )}
        </div>

        {!draftResult ? (
          <p className="mt-4 text-sm text-slate-500">
            Select a fixed template, enter your factual details, and click &ldquo;{t.generateNoticeBtn}&rdquo;.
          </p>
        ) : (
          <div className="mt-4 space-y-4" data-testid="notice-preview">
            <div>
              <p className="text-xs font-semibold text-slate-500">Subject</p>
              <p className="text-sm font-medium text-slate-900">{draftResult.subject}</p>
              {draftResult.subject_ta && (
                <p className="mt-0.5 text-sm font-medium text-slate-700">{draftResult.subject_ta}</p>
              )}
            </div>

            {language !== "ta" && (
              <pre className="whitespace-pre-wrap rounded-lg border border-slate-200 bg-slate-50 p-3.5 font-sans text-sm leading-relaxed text-slate-800">
                {draftResult.draft_en}
              </pre>
            )}

            {draftResult.draft_ta && (
              <div>
                <p className="text-xs font-semibold text-slate-500">தமிழ் வரைவு</p>
                <pre className="mt-1 whitespace-pre-wrap rounded-lg border border-slate-200 bg-slate-50 p-3.5 font-sans text-sm leading-relaxed text-slate-800">
                  {draftResult.draft_ta}
                </pre>
              </div>
            )}

            {language === "ta" && !draftResult.draft_ta && draftResult.draft_en && (
              <pre className="whitespace-pre-wrap rounded-lg border border-slate-200 bg-slate-50 p-3.5 font-sans text-sm leading-relaxed text-slate-800">
                {draftResult.draft_en}
              </pre>
            )}

            {draftResult.citations && draftResult.citations.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5 text-xs text-slate-600">
                <span className="font-semibold">Statutory references:</span>
                {draftResult.citations.map((cid) => (
                  <code key={cid} className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-slate-800">
                    {cid}
                  </code>
                ))}
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
