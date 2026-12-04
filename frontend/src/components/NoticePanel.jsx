import { useState } from "react";
import { draftNotice } from "../api";
import { NOTICE_TEMPLATES, UI_STRINGS, pickUiLang } from "../i18n";
import {
  BanknoteIcon,
  BoltIcon,
  CheckIcon,
  CopyIcon,
  DocumentTextIcon,
  KeyIcon,
  ReceiptIcon,
  ScaleIcon,
  SpinnerIcon,
  WrenchIcon,
} from "./Icons";

const TEMPLATE_ICONS = {
  repair_request: WrenchIcon,
  deposit_refund: BanknoteIcon,
  vacate_notice: KeyIcon,
  rent_receipt_request: ReceiptIcon,
  essential_service_restoration: BoltIcon,
};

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
    const text = [
      draftResult.subject,
      draftResult.subject_ta,
      "",
      draftResult.draft_en,
      draftResult.draft_ta,
    ]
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
    <div className="space-y-5">
      {/* Interactive Visual Template Strip */}
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
        {templateKeys.map((key) => {
          const item = NOTICE_TEMPLATES[key];
          const Icon = TEMPLATE_ICONS[key] || DocumentTextIcon;
          const active = templateType === key;
          return (
            <button
              key={key}
              type="button"
              onClick={() => {
                setTemplateType(key);
                setDraftResult(null);
              }}
              className={`flex items-start gap-3 rounded-2xl border p-3.5 text-left transition ${
                active
                  ? "border-indigo-500 bg-indigo-50/90 text-indigo-950 shadow-sm ring-2 ring-indigo-200"
                  : "border-slate-200/90 bg-white/95 text-slate-700 hover:border-indigo-300 hover:bg-white"
              }`}
            >
              <span
                className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${
                  active ? "bg-indigo-600 text-white" : "bg-slate-100 text-slate-600"
                }`}
              >
                <Icon className="h-4 w-4" />
              </span>
              <span className="text-xs font-semibold leading-snug">
                {language === "ta" ? item.labelTa : item.labelEn}
              </span>
            </button>
          );
        })}
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* Left: Fact Inputs */}
        <section className="rounded-2xl border border-slate-200/90 bg-white/95 p-6 shadow-sm lg:col-span-6">
          <div className="flex items-start gap-3.5">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 to-indigo-700 text-white">
              <ScaleIcon className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-slate-900">{t.noticeTitle}</h2>
              <p className="mt-0.5 text-sm text-slate-600">{t.noticeSubtitle}</p>
            </div>
          </div>

          <form onSubmit={handleGenerate} className="mt-5 space-y-4">
            <div>
              <label htmlFor="notice-template-select" className="block text-xs font-semibold uppercase tracking-wide text-slate-600">
                Notice Template
              </label>
              <select
                id="notice-template-select"
                value={templateType}
                onChange={(e) => {
                  setTemplateType(e.target.value);
                  setDraftResult(null);
                }}
                className="mt-1.5 w-full rounded-xl border border-slate-300 bg-slate-50/70 px-3.5 py-2.5 text-sm font-medium text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-200"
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

            <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
              {activeTemplate.fields.map((field) => (
                <div
                  key={field.key}
                  className={
                    field.key.includes("details") || field.key === "notes" || field.key === "premises_address"
                      ? "sm:col-span-2"
                      : ""
                  }
                >
                  <label htmlFor={`fact-${field.key}`} className="block text-xs font-semibold text-slate-700">
                    {language === "ta" ? field.labelTa : field.labelEn}
                  </label>
                  <input
                    id={`fact-${field.key}`}
                    type="text"
                    value={facts[field.key] || ""}
                    placeholder={field.placeholder}
                    onChange={(e) => updateFact(field.key, e.target.value)}
                    className="mt-1 w-full rounded-xl border border-slate-300 bg-slate-50/40 px-3.5 py-2 text-sm text-slate-900 transition focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-200"
                  />
                </div>
              ))}
            </div>

            <label className="flex items-center gap-2.5 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs font-medium text-slate-700">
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
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-indigo-700 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:from-indigo-700 hover:to-indigo-800 disabled:cursor-not-allowed disabled:opacity-50 sm:w-auto"
            >
              {loading && <SpinnerIcon className="h-4 w-4 animate-spin" />}
              <span>{loading ? "Generating draft..." : t.generateNoticeBtn}</span>
            </button>

            {error && (
              <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900">
                {error}
              </div>
            )}
          </form>
        </section>

        {/* Right: Formal Notice Letterhead Preview */}
        <section className="rounded-2xl border border-slate-200/90 bg-white/95 p-6 shadow-sm lg:col-span-6">
          <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-3.5">
            <div className="flex items-center gap-2">
              <DocumentTextIcon className="h-4 w-4 text-indigo-600" />
              <h3 className="text-sm font-bold text-slate-900">Draft Preview</h3>
            </div>
            {draftResult && (
              <button
                type="button"
                onClick={handleCopy}
                className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-semibold transition ${
                  copied
                    ? "border-emerald-300 bg-emerald-50 text-emerald-800"
                    : "border-slate-300 bg-slate-50 text-slate-700 hover:bg-slate-100"
                }`}
              >
                {copied ? <CheckIcon className="h-3.5 w-3.5" /> : <CopyIcon className="h-3.5 w-3.5" />}
                <span>{copied ? t.copiedBtn : t.copyBtn}</span>
              </button>
            )}
          </div>

          {!draftResult ? (
            <div className="mt-8 rounded-xl border border-dashed border-slate-300 bg-slate-50/70 p-8 text-center">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600">
                <DocumentTextIcon className="h-6 w-6" />
              </div>
              <p className="mt-3 text-sm font-medium text-slate-700">
                Select a template above, fill in your facts, and click &ldquo;{t.generateNoticeBtn}&rdquo;.
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Fixed statutory wording renders immediately in English and தமிழ் without external LLM calls.
              </p>
            </div>
          ) : (
            <div className="mt-4 space-y-4" data-testid="notice-preview">
              <div className="rounded-xl border border-indigo-100 bg-indigo-50/50 p-3.5">
                <p className="text-[11px] font-bold uppercase tracking-wide text-indigo-700">Subject</p>
                <p className="mt-0.5 text-sm font-bold text-slate-900">{draftResult.subject}</p>
                {draftResult.subject_ta && (
                  <p className="mt-1 text-sm font-semibold text-teal-900">{draftResult.subject_ta}</p>
                )}
              </div>

              {language !== "ta" && (
                <pre className="whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-50 p-4 font-sans text-sm leading-relaxed text-slate-800">
                  {draftResult.draft_en}
                </pre>
              )}

              {draftResult.draft_ta && (
                <div>
                  <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-teal-800">தமிழ் வரைவு</p>
                  <pre className="whitespace-pre-wrap rounded-xl border border-teal-200 bg-teal-50/30 p-4 font-sans text-sm leading-relaxed text-slate-800">
                    {draftResult.draft_ta}
                  </pre>
                </div>
              )}

              {language === "ta" && !draftResult.draft_ta && draftResult.draft_en && (
                <pre className="whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-50 p-4 font-sans text-sm leading-relaxed text-slate-800">
                  {draftResult.draft_en}
                </pre>
              )}

              {draftResult.citations && draftResult.citations.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5 pt-1 text-xs text-slate-600">
                  <span className="font-semibold">Statutory references:</span>
                  {draftResult.citations.map((cid) => (
                    <code
                      key={cid}
                      className="rounded-md border border-slate-200 bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-medium text-slate-800"
                    >
                      {cid}
                    </code>
                  ))}
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
