import { useMemo, useState } from "react";
import { analyzeAgreementFile, analyzeAgreementText, extractAgreementText } from "../api";
import { CLAUSE_TYPE_LABELS, RISK_STYLES, UI_STRINGS, pickUiLang } from "../i18n";
import SourceList from "./SourceList";
import {
  AlertTriangleIcon,
  BookOpenIcon,
  CheckCircleIcon,
  CheckIcon,
  DocumentTextIcon,
  ExclamationCircleIcon,
  InfoAlertIcon,
  LockClosedIcon,
  QuestionMarkIcon,
  ScaleIcon,
  ShieldCheckIcon,
  SparklesIcon,
  SpinnerIcon,
  UploadCloudIcon,
  XMarkIcon,
} from "./Icons";

const SAMPLE_AGREEMENT = [
  "1. Monthly Rent: The Tenant (Arun, phone 9876543210) shall pay monthly rent of Rs. 16,000 on or before the 5th of every month (email: arun.sample@example.com).",
  "2. Security Deposit: The Tenant shall pay an interest-free refundable security deposit of Rs. 1,60,000 (10 months rent) at the time of signing (ID: 1234 5678 9012).",
  "3. Lock-in & Notice: Neither party may vacate during a 12-month lock-in period, and two months prior written notice is required thereafter.",
  "4. Essential Services & Repairs: Landlord shall carry out structural repairs; water and electricity supply shall not be disconnected arbitrarily.",
].join("\n\n");

function RiskStatusIcon({ risk, className = "h-3.5 w-3.5" }) {
  if (risk === "green") return <CheckCircleIcon className={className} />;
  if (risk === "yellow") return <AlertTriangleIcon className={className} />;
  if (risk === "red") return <ExclamationCircleIcon className={className} />;
  return <QuestionMarkIcon className={className} />;
}

export default function ClauseAnalyzer({ language, onDisclaimerUpdate }) {
  const t = UI_STRINGS[pickUiLang(language)];

  const [selectedFile, setSelectedFile] = useState(null);
  const [isDragging, setIsDragging] = useState(false);
  const [draftText, setDraftText] = useState("");
  const [redactionCounts, setRedactionCounts] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [selectedClauseIdx, setSelectedClauseIdx] = useState(0);
  const [riskFilter, setRiskFilter] = useState("all");
  const [loadingMode, setLoadingMode] = useState("");
  const [error, setError] = useState("");

  const clauses = analysis?.clauses || [];

  const riskCounts = useMemo(() => {
    const counts = { all: clauses.length, red: 0, yellow: 0, green: 0, unknown: 0 };
    for (const c of clauses) {
      if (c.risk in counts) counts[c.risk] += 1;
      else counts.unknown += 1;
    }
    return counts;
  }, [clauses]);

  const filteredClauses = useMemo(() => {
    return clauses
      .map((clause, index) => ({ clause, index }))
      .filter(({ clause }) => riskFilter === "all" || clause.risk === riskFilter);
  }, [clauses, riskFilter]);

  const activeClause = clauses[selectedClauseIdx] || null;
  const activeStep = analysis ? 3 : draftText.trim() || redactionCounts ? 2 : 1;

  function applyAnalysisResult(res) {
    setAnalysis(res);
    setRedactionCounts(res.redaction_counts || null);
    setSelectedClauseIdx(0);
    setRiskFilter("all");
    if (onDisclaimerUpdate && (res.disclaimer || res.disclaimer_ta)) {
      onDisclaimerUpdate(res.disclaimer, res.disclaimer_ta);
    }
  }

  async function handleExtractForReview() {
    if (!selectedFile) return;
    setError("");
    setLoadingMode("extract");
    try {
      const res = await extractAgreementText(selectedFile);
      setDraftText(res.redacted_text || "");
      setRedactionCounts(res.redaction_counts || null);
      if (onDisclaimerUpdate && (res.disclaimer || res.disclaimer_ta)) {
        onDisclaimerUpdate(res.disclaimer, res.disclaimer_ta);
      }
    } catch (err) {
      setError(err.message || "Failed to extract text from file.");
    } finally {
      setLoadingMode("");
    }
  }

  async function handleAnalyzeDirectFile() {
    if (!selectedFile) return;
    setError("");
    setLoadingMode("analyze");
    try {
      const res = await analyzeAgreementFile(selectedFile, language);
      applyAnalysisResult(res);
    } catch (err) {
      setError(err.message || "Failed to analyze uploaded agreement.");
    } finally {
      setLoadingMode("");
    }
  }

  async function handleAnalyzeReviewedText(e) {
    e.preventDefault();
    if (!draftText.trim()) return;
    setError("");
    setLoadingMode("analyze");
    try {
      const res = await analyzeAgreementText(draftText, language);
      applyAnalysisResult(res);
    } catch (err) {
      setError(err.message || "Failed to analyze agreement text.");
    } finally {
      setLoadingMode("");
    }
  }

  function handleLoadSample() {
    setSelectedFile(null);
    setDraftText(SAMPLE_AGREEMENT);
    setRedactionCounts(null);
    setError("");
  }

  function handleDrop(e) {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer?.files?.[0];
    if (file) {
      setSelectedFile(file);
      setError("");
    }
  }

  function formatClauseType(ctype) {
    const entry = CLAUSE_TYPE_LABELS[ctype] || CLAUSE_TYPE_LABELS.other;
    if (language === "ta") return entry.ta;
    if (language === "both") return `${entry.en} / ${entry.ta}`;
    return entry.en;
  }

  function formatRiskLabel(risk) {
    const style = RISK_STYLES[risk] || RISK_STYLES.unknown;
    if (language === "ta") return style.labelTa;
    if (language === "both") return `${style.labelEn} / ${style.labelTa}`;
    return style.labelEn;
  }

  return (
    <div className="space-y-6">
      {/* Workflow Stepper with Crisp SVG Icons */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        {[
          { step: 1, title: language === "ta" ? "1. பதிவேற்றுக" : "1. Upload or Paste" },
          { step: 2, title: language === "ta" ? "2. தனியுரிமை சரிபார்ப்பு" : "2. Privacy Review" },
          { step: 3, title: language === "ta" ? "3. பிரிவுகள் & ஆதாரங்கள்" : "3. Clause Flags & Law" },
        ].map((item) => {
          const done = activeStep > item.step;
          const current = activeStep === item.step;
          return (
            <div
              key={item.step}
              className={`flex items-center gap-3 rounded-2xl border px-4 py-3 text-xs font-semibold backdrop-blur-xs transition ${
                current
                  ? "border-indigo-300 bg-white/95 text-indigo-950 shadow-sm ring-1 ring-indigo-100"
                  : done
                  ? "border-emerald-200 bg-emerald-50/90 text-emerald-900"
                  : "border-slate-200/80 bg-white/75 text-slate-500"
              }`}
            >
              <span
                className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${
                  current
                    ? "bg-indigo-600 text-white"
                    : done
                    ? "bg-emerald-600 text-white"
                    : "bg-slate-200 text-slate-600"
                }`}
              >
                {done ? <CheckIcon className="h-3.5 w-3.5" /> : item.step}
              </span>
              <span>{item.title}</span>
            </div>
          );
        })}
      </div>

      {/* Upload & Privacy Review Split Card */}
      <section className="rounded-2xl border border-slate-200/90 bg-white/95 p-6 shadow-sm backdrop-blur-xs">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex items-start gap-3.5">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 to-indigo-700 text-white shadow-xs">
              <DocumentTextIcon className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-slate-900">{t.uploadTitle}</h2>
              <p className="mt-0.5 text-sm text-slate-600">{t.uploadHint}</p>
            </div>
          </div>

          <button
            type="button"
            onClick={handleLoadSample}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-xl border border-indigo-200 bg-indigo-50/90 px-3.5 py-2 text-xs font-semibold text-indigo-700 transition hover:bg-indigo-100"
          >
            <SparklesIcon className="h-4 w-4" />
            <span>Load Sample Agreement</span>
          </button>
        </div>

        <div className="mt-5 grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Drag & Drop + Editorial Visual Card */}
          <div className="space-y-4 lg:col-span-5">
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setIsDragging(true);
              }}
              onDragLeave={() => setIsDragging(false)}
              onDrop={handleDrop}
              className={`rounded-2xl border-2 border-dashed p-5 text-center transition ${
                isDragging
                  ? "border-indigo-500 bg-indigo-50/80"
                  : "border-slate-300 bg-slate-50/80 hover:border-indigo-300 hover:bg-slate-50"
              }`}
            >
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-100 text-indigo-700">
                <UploadCloudIcon className="h-6 w-6" />
              </div>
              <p className="mt-3 text-sm font-semibold text-slate-800">
                Drag &amp; drop a PDF or TXT agreement
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Max 10 MB · Processed in memory only
              </p>

              <div className="mt-4 flex flex-wrap items-center justify-center gap-2.5">
                <label className="inline-flex cursor-pointer items-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-800 shadow-2xs transition hover:bg-slate-100">
                  <DocumentTextIcon className="h-4 w-4 text-indigo-600" />
                  <span>{t.chooseFile}</span>
                  <input
                    type="file"
                    accept=".pdf,.txt,.png,.jpg,.jpeg"
                    data-testid="agreement-file-input"
                    className="sr-only"
                    onChange={(e) => {
                      const f = e.target.files?.[0] || null;
                      setSelectedFile(f);
                      setError("");
                    }}
                  />
                </label>

                {selectedFile && (
                  <div className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-900">
                    <span>{selectedFile.name}</span>
                    <button
                      type="button"
                      aria-label="Clear file"
                      onClick={() => setSelectedFile(null)}
                      className="rounded-md p-0.5 text-indigo-600 hover:bg-indigo-100 hover:text-indigo-950"
                    >
                      <XMarkIcon className="h-3.5 w-3.5" />
                    </button>
                  </div>
                )}
              </div>

              {selectedFile && (
                <div className="mt-4 flex flex-wrap items-center justify-center gap-2.5 border-t border-slate-200/80 pt-4">
                  <button
                    type="button"
                    disabled={Boolean(loadingMode)}
                    onClick={handleExtractForReview}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-600 bg-white px-3.5 py-2 text-xs font-semibold text-indigo-700 shadow-2xs transition hover:bg-indigo-50 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {loadingMode === "extract" ? (
                      <SpinnerIcon className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <LockClosedIcon className="h-3.5 w-3.5" />
                    )}
                    <span>{loadingMode === "extract" ? "Extracting..." : t.extractReviewBtn}</span>
                  </button>

                  <button
                    type="button"
                    disabled={Boolean(loadingMode)}
                    onClick={handleAnalyzeDirectFile}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {loadingMode === "analyze" && !draftText.trim() && (
                      <SpinnerIcon className="h-3.5 w-3.5 animate-spin" />
                    )}
                    <span>
                      {loadingMode === "analyze" && !draftText.trim()
                        ? "Analyzing..."
                        : t.analyzeDirectBtn}
                    </span>
                  </button>
                </div>
              )}
            </div>

            {/* Illustrated Security & Law Card */}
            <div className="overflow-hidden rounded-2xl border border-slate-200/90 bg-slate-50/70">
              <img
                src="/images/agreement-card.jpg"
                alt="Residential tenancy agreement review illustration"
                className="h-36 w-full object-cover"
              />
              <div className="grid grid-cols-3 divide-x divide-slate-200 bg-white px-2 py-3 text-center">
                <div className="px-1">
                  <ShieldCheckIcon className="mx-auto h-4 w-4 text-emerald-600" />
                  <p className="mt-1 text-[11px] font-semibold text-slate-800">PII Redacted</p>
                </div>
                <div className="px-1">
                  <ScaleIcon className="mx-auto h-4 w-4 text-indigo-600" />
                  <p className="mt-1 text-[11px] font-semibold text-slate-800">Act 42 of 2017</p>
                </div>
                <div className="px-1">
                  <BookOpenIcon className="mx-auto h-4 w-4 text-teal-600" />
                  <p className="mt-1 text-[11px] font-semibold text-slate-800">Verified IDs</p>
                </div>
              </div>
            </div>
          </div>

          {/* Privacy Review Textarea */}
          <form onSubmit={handleAnalyzeReviewedText} className="flex flex-col justify-between space-y-3 lg:col-span-7">
            <div className="space-y-3">
              {redactionCounts && (
                <div
                  data-testid="redaction-summary"
                  className="flex flex-wrap items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs text-emerald-950"
                >
                  <ShieldCheckIcon className="h-4 w-4 shrink-0 text-emerald-600" />
                  <span className="font-semibold">{t.redactionSummary}:</span>
                  <span className="rounded-full border border-emerald-200 bg-white px-2.5 py-0.5 font-medium">
                    Phones: {redactionCounts.phone ?? 0}
                  </span>
                  <span className="rounded-full border border-emerald-200 bg-white px-2.5 py-0.5 font-medium">
                    Emails: {redactionCounts.email ?? 0}
                  </span>
                  <span className="rounded-full border border-emerald-200 bg-white px-2.5 py-0.5 font-medium">
                    12-digit IDs: {redactionCounts.id_12 ?? 0}
                  </span>
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2">
                <label
                  htmlFor="reviewed-agreement-text"
                  className="block text-xs font-semibold uppercase tracking-wide text-slate-600"
                >
                  {t.orPasteLabel}
                </label>
                {draftText.trim() && (
                  <button
                    type="button"
                    onClick={() => {
                      setDraftText("");
                      setRedactionCounts(null);
                    }}
                    className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-800"
                  >
                    <XMarkIcon className="h-3.5 w-3.5" />
                    <span>Clear text</span>
                  </button>
                )}
              </div>

              <textarea
                id="reviewed-agreement-text"
                rows={11}
                value={draftText}
                onChange={(e) => setDraftText(e.target.value)}
                placeholder={"1. The Tenant shall pay monthly rent of Rs. 15,000...\n2. Security deposit of Rs. 45,000..."}
                className="w-full rounded-xl border border-slate-300 bg-slate-50/50 p-4 text-sm leading-relaxed text-slate-900 transition focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-200"
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
              <p className="inline-flex items-center gap-1.5 text-xs text-slate-500">
                <LockClosedIcon className="h-3.5 w-3.5 text-slate-400" />
                <span>Remove names &amp; street addresses manually before running analysis.</span>
              </p>
              <button
                type="submit"
                disabled={!draftText.trim() || Boolean(loadingMode)}
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-indigo-600 to-indigo-700 px-6 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:from-indigo-700 hover:to-indigo-800 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {loadingMode === "analyze" && draftText.trim() && (
                  <SpinnerIcon className="h-4 w-4 animate-spin" />
                )}
                <span>
                  {loadingMode === "analyze" && draftText.trim()
                    ? "Analyzing clauses..."
                    : t.analyzeReviewedBtn}
                </span>
              </button>
            </div>
          </form>
        </div>

        {error && (
          <div role="alert" className="mt-5 flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900">
            <ExclamationCircleIcon className="mt-0.5 h-5 w-5 shrink-0 text-rose-600" />
            <div>
              <p className="font-semibold">{error}</p>
              {error.toLowerCase().includes("ocr") && (
                <p className="mt-1 text-xs text-rose-800">
                  Tip: Upload a selectable PDF or `.txt` file, or paste your agreement text in the editor on the right.
                </p>
              )}
            </div>
          </div>
        )}
      </section>

      {/* Results Dashboard or Highlight Cards */}
      {!analysis ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {[
            {
              icon: ExclamationCircleIcon,
              tint: "bg-rose-50 text-rose-600",
              title: "Colour-Coded Risk Flags",
              desc: "Clauses are organized with green, yellow, and red risk indicators backed by retrieved statutory text.",
            },
            {
              icon: ScaleIcon,
              tint: "bg-indigo-50 text-indigo-600",
              title: "No Invented Citations",
              desc: "Every section ID is verified in code against TN Act 42 of 2017 and 2018–2022 amendments.",
            },
            {
              icon: ShieldCheckIcon,
              tint: "bg-emerald-50 text-emerald-600",
              title: "Privacy First Workflow",
              desc: "Uploads stay strictly in memory; phone numbers, emails, and 12-digit IDs are redacted automatically.",
            },
          ].map((card) => {
            const Icon = card.icon;
            return (
              <div
                key={card.title}
                className="rounded-2xl border border-slate-200/80 bg-white/90 p-5 shadow-2xs backdrop-blur-xs"
              >
                <div className={`flex h-10 w-10 items-center justify-center rounded-xl ${card.tint}`}>
                  <Icon className="h-5 w-5" />
                </div>
                <h3 className="mt-3 text-sm font-bold text-slate-900">{card.title}</h3>
                <p className="mt-1 text-xs leading-relaxed text-slate-600">{card.desc}</p>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="space-y-4" data-testid="analysis-results">
          {analysis.mode === "retrieval_only" && analysis.notice && (
            <div className="flex items-start gap-2.5 rounded-xl border border-indigo-200 bg-indigo-50/95 px-4 py-3 text-xs text-indigo-950 shadow-2xs">
              <InfoAlertIcon className="mt-0.5 h-4 w-4 shrink-0 text-indigo-600" />
              <div>
                <span className="font-bold">Statutory Retrieval-Only Mode: </span>
                {analysis.notice}
              </div>
            </div>
          )}

          {/* Risk Summary Strip */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            {[
              { id: "all", label: t.allFilter, count: riskCounts.all, card: "border-slate-200 bg-white/95 text-slate-900", icon: DocumentTextIcon },
              { id: "red", label: "High Concern", count: riskCounts.red, card: "border-rose-200 bg-rose-50/90 text-rose-900", icon: ExclamationCircleIcon },
              { id: "yellow", label: "Review", count: riskCounts.yellow, card: "border-amber-200 bg-amber-50/90 text-amber-950", icon: AlertTriangleIcon },
              { id: "green", label: "Aligned", count: riskCounts.green, card: "border-emerald-200 bg-emerald-50/90 text-emerald-900", icon: CheckCircleIcon },
              { id: "unknown", label: "Needs Check", count: riskCounts.unknown, card: "border-slate-200 bg-slate-100/90 text-slate-800", icon: QuestionMarkIcon },
            ].map((stat) => {
              const Icon = stat.icon;
              return (
                <button
                  key={stat.id}
                  type="button"
                  onClick={() => setRiskFilter(stat.id)}
                  className={`rounded-2xl border p-3.5 text-left transition ${stat.card} ${
                    riskFilter === stat.id ? "ring-2 ring-indigo-500 shadow-sm" : "hover:shadow-xs"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <p className="text-[11px] font-semibold uppercase tracking-wide opacity-80">{stat.label}</p>
                    <Icon className="h-4 w-4 opacity-70" />
                  </div>
                  <p className="mt-1 text-2xl font-bold">{stat.count}</p>
                </button>
              );
            })}
          </div>

          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            {/* Left: Colour-coded Clause List */}
            <section className="space-y-3 lg:col-span-5">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold text-slate-900">
                  {t.clausesTitle} ({filteredClauses.length})
                </h3>
              </div>

              <div className="max-h-[720px] space-y-2.5 overflow-y-auto pr-1">
                {filteredClauses.map(({ clause, index }) => {
                  const style = RISK_STYLES[clause.risk] || RISK_STYLES.unknown;
                  const isSelected = index === selectedClauseIdx;
                  return (
                    <button
                      key={index}
                      type="button"
                      data-testid={`clause-item-${index}`}
                      onClick={() => setSelectedClauseIdx(index)}
                      className={`w-full rounded-2xl border border-l-4 bg-white/95 p-4 text-left shadow-2xs transition ${
                        style.border
                      } ${
                        isSelected
                          ? "border-indigo-500 ring-2 ring-indigo-200 shadow-sm"
                          : "border-slate-200 hover:border-slate-300"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-800">
                          <span className="rounded-md bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-700">
                            #{index + 1}
                          </span>
                          <span>{formatClauseType(clause.clause_type)}</span>
                        </span>
                        <span
                          data-testid={`risk-badge-${clause.risk}`}
                          className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${style.badge}`}
                        >
                          <RiskStatusIcon risk={clause.risk} className="h-3 w-3" />
                          <span>{formatRiskLabel(clause.risk)}</span>
                        </span>
                      </div>
                      <p className="mt-2 line-clamp-2 text-xs leading-relaxed text-slate-600">{clause.clause_text}</p>
                      {clause.sources && clause.sources.length > 0 && (
                        <div className="mt-2.5 flex flex-wrap gap-1">
                          {clause.sources.slice(0, 3).map((src) => (
                            <code
                              key={src.id}
                              className="rounded-md border border-indigo-100 bg-indigo-50 px-1.5 py-0.5 font-mono text-[11px] font-medium text-indigo-700"
                            >
                              {src.id}
                            </code>
                          ))}
                        </div>
                      )}
                    </button>
                  );
                })}
              </div>
            </section>

            {/* Right: Clause Detail + Cited Sources */}
            <section className="rounded-2xl border border-slate-200/90 bg-white/95 p-6 shadow-sm lg:col-span-7">
              <h3 className="text-xs font-bold uppercase tracking-wide text-slate-500">{t.detailTitle}</h3>
              {!activeClause ? (
                <p className="mt-4 text-sm text-slate-500">{t.selectClausePrompt}</p>
              ) : (
                <div className="mt-4 space-y-5" data-testid="clause-detail-panel">
                  <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded-lg bg-slate-900 px-3 py-1 text-xs font-semibold text-white">
                        {formatClauseType(activeClause.clause_type)}
                      </span>
                      <span
                        className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold ${
                          (RISK_STYLES[activeClause.risk] || RISK_STYLES.unknown).badge
                        }`}
                      >
                        <RiskStatusIcon risk={activeClause.risk} className="h-3.5 w-3.5" />
                        <span>{formatRiskLabel(activeClause.risk)}</span>
                      </span>
                    </div>

                    {typeof activeClause.confidence === "number" && activeClause.confidence > 0 && (
                      <div className="text-xs text-slate-500">
                        Confidence:{" "}
                        <span className="font-semibold text-slate-800">
                          {Math.round(activeClause.confidence * 100)}%
                        </span>
                      </div>
                    )}
                  </div>

                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Agreement Clause</h4>
                    <blockquote className="mt-1.5 whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm leading-relaxed text-slate-800">
                      {activeClause.clause_text}
                    </blockquote>
                  </div>

                  {(activeClause.refused || activeClause.blocked) && activeClause.refusal_reason && (
                    <div className="flex items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950">
                      <InfoAlertIcon className="mt-0.5 h-5 w-5 shrink-0 text-amber-700" />
                      <div>
                        <p className="font-semibold">Safe Verification Notice</p>
                        <p className="mt-1">{activeClause.refusal_reason}</p>
                      </div>
                    </div>
                  )}

                  {activeClause.explanation_en && language !== "ta" && (
                    <div className="rounded-xl border border-indigo-100 bg-indigo-50/40 p-4">
                      <h4 className="text-xs font-semibold uppercase tracking-wide text-indigo-700">
                        Plain-Language Explanation
                      </h4>
                      <p className="mt-1.5 text-sm leading-relaxed text-slate-800">{activeClause.explanation_en}</p>
                    </div>
                  )}

                  {activeClause.explanation_ta && (language === "ta" || language === "both") && (
                    <div className="rounded-xl border border-teal-100 bg-teal-50/40 p-4">
                      <h4 className="text-xs font-semibold uppercase tracking-wide text-teal-800">தமிழ் விளக்கம்</h4>
                      <p className="mt-1.5 text-sm leading-relaxed text-slate-800">{activeClause.explanation_ta}</p>
                    </div>
                  )}

                  {!activeClause.explanation_ta && language === "ta" && activeClause.explanation_en && (
                    <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                      <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-600">
                        Explanation (English fallback)
                      </h4>
                      <p className="mt-1.5 text-sm leading-relaxed text-slate-800">{activeClause.explanation_en}</p>
                    </div>
                  )}

                  <SourceList
                    sources={activeClause.sources}
                    citations={activeClause.citations}
                    language={language}
                  />
                </div>
              )}
            </section>
          </div>
        </div>
      )}
    </div>
  );
}
