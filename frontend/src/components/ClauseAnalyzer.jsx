import { useMemo, useState } from "react";
import { analyzeAgreementFile, analyzeAgreementText, extractAgreementText } from "../api";
import { CLAUSE_TYPE_LABELS, RISK_STYLES, UI_STRINGS, pickUiLang } from "../i18n";
import SourceList from "./SourceList";
import { DocumentTextIcon, LockClosedIcon, ShieldCheckIcon, SparklesIcon, UploadCloudIcon } from "./Icons";

const SAMPLE_AGREEMENT = [
  "1. Monthly Rent: The Tenant (Arun, phone 9876543210) shall pay monthly rent of Rs. 16,000 on or before the 5th of every month (email: arun.sample@example.com).",
  "2. Security Deposit: The Tenant shall pay an interest-free refundable security deposit of Rs. 1,60,000 (10 months rent) at the time of signing (ID: 1234 5678 9012).",
  "3. Lock-in & Notice: Neither party may vacate during a 12-month lock-in period, and two months prior written notice is required thereafter.",
  "4. Essential Services & Repairs: Landlord shall carry out structural repairs; water and electricity supply shall not be disconnected arbitrarily.",
].join("\n\n");

export default function ClauseAnalyzer({ language, onDisclaimerUpdate }) {
  const t = UI_STRINGS[pickUiLang(language)];

  const [selectedFile, setSelectedFile] = useState(null);
  const [isDragging, setIsDragging] = useState(false);
  const [draftText, setDraftText] = useState("");
  const [redactionCounts, setRedactionCounts] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [selectedClauseIdx, setSelectedClauseIdx] = useState(0);
  const [riskFilter, setRiskFilter] = useState("all");
  const [loadingMode, setLoadingMode] = useState(""); // "" | "extract" | "analyze"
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
      {/* Workflow Stepper */}
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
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
              className={`flex items-center gap-2.5 rounded-xl border px-3.5 py-2.5 text-xs font-semibold transition ${
                current
                  ? "border-indigo-300 bg-indigo-50 text-indigo-900 shadow-2xs"
                  : done
                  ? "border-emerald-200 bg-emerald-50/70 text-emerald-900"
                  : "border-slate-200 bg-white text-slate-500"
              }`}
            >
              <span
                className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${
                  current
                    ? "bg-indigo-600 text-white"
                    : done
                    ? "bg-emerald-600 text-white"
                    : "bg-slate-200 text-slate-600"
                }`}
              >
                {done ? "✓" : item.step}
              </span>
              <span>{item.title}</span>
            </div>
          );
        })}
      </div>

      {/* Upload & Privacy Review Card */}
      <section className="rounded-2xl border border-slate-200/90 bg-white p-6 shadow-sm">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <h2 className="text-lg font-bold text-slate-900">{t.uploadTitle}</h2>
            <p className="mt-1 text-sm text-slate-600">{t.uploadHint}</p>
          </div>
          <button
            type="button"
            onClick={handleLoadSample}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-xl border border-indigo-200 bg-indigo-50/80 px-3.5 py-2 text-xs font-semibold text-indigo-700 transition hover:bg-indigo-100"
          >
            <SparklesIcon className="h-4 w-4" />
            <span>Load Sample Agreement</span>
          </button>
        </div>

        {/* Drag & Drop Zone */}
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          className={`mt-5 rounded-2xl border-2 border-dashed p-6 text-center transition ${
            isDragging
              ? "border-indigo-500 bg-indigo-50/70"
              : "border-slate-300 bg-slate-50/70 hover:border-indigo-300 hover:bg-slate-50"
          }`}
        >
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-100 text-indigo-700">
            <UploadCloudIcon className="h-6 w-6" />
          </div>
          <p className="mt-3 text-sm font-semibold text-slate-800">
            Drag &amp; drop a PDF or TXT rent agreement here, or browse files
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Max 10 MB · Processed in memory only · Image OCR (.png/.jpg) requires Tesseract on server
          </p>

          <div className="mt-4 flex flex-wrap items-center justify-center gap-3">
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-800 shadow-2xs transition hover:bg-slate-100">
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
              <div className="inline-flex items-center gap-2 rounded-xl border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-900">
                <span>{selectedFile.name}</span>
                <button
                  type="button"
                  aria-label="Clear file"
                  onClick={() => setSelectedFile(null)}
                  className="rounded-md px-1 text-indigo-600 hover:bg-indigo-100 hover:text-indigo-950"
                >
                  ×
                </button>
              </div>
            )}
          </div>

          {selectedFile && (
            <div className="mt-4 flex flex-wrap items-center justify-center gap-3 border-t border-slate-200/80 pt-4">
              <button
                type="button"
                disabled={Boolean(loadingMode)}
                onClick={handleExtractForReview}
                className="inline-flex items-center gap-2 rounded-xl border border-indigo-600 bg-white px-4 py-2 text-sm font-semibold text-indigo-700 shadow-2xs transition hover:bg-indigo-50 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <LockClosedIcon className="h-4 w-4" />
                <span>{loadingMode === "extract" ? "Extracting..." : t.extractReviewBtn}</span>
              </button>

              <button
                type="button"
                disabled={Boolean(loadingMode)}
                onClick={handleAnalyzeDirectFile}
                className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2 text-sm font-semibold text-white shadow-xs transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <span>{loadingMode === "analyze" && !draftText.trim() ? "Analyzing..." : t.analyzeDirectBtn}</span>
              </button>
            </div>
          )}
        </div>

        {redactionCounts && (
          <div
            data-testid="redaction-summary"
            className="mt-4 flex flex-wrap items-center gap-2.5 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-950"
          >
            <ShieldCheckIcon className="h-4 w-4 text-emerald-600 shrink-0" />
            <span className="font-semibold">{t.redactionSummary}:</span>
            <span className="rounded-full bg-white px-2.5 py-0.5 font-medium border border-emerald-200">
              Phones: {redactionCounts.phone ?? 0}
            </span>
            <span className="rounded-full bg-white px-2.5 py-0.5 font-medium border border-emerald-200">
              Emails: {redactionCounts.email ?? 0}
            </span>
            <span className="rounded-full bg-white px-2.5 py-0.5 font-medium border border-emerald-200">
              12-digit IDs: {redactionCounts.id_12 ?? 0}
            </span>
          </div>
        )}

        {/* Text Review & Paste Form */}
        <form onSubmit={handleAnalyzeReviewedText} className="mt-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label htmlFor="reviewed-agreement-text" className="block text-xs font-semibold uppercase tracking-wide text-slate-600">
              {t.orPasteLabel}
            </label>
            {draftText.trim() && (
              <button
                type="button"
                onClick={() => {
                  setDraftText("");
                  setRedactionCounts(null);
                }}
                className="text-xs font-medium text-slate-500 hover:text-slate-800"
              >
                Clear text
              </button>
            )}
          </div>
          <textarea
            id="reviewed-agreement-text"
            rows={6}
            value={draftText}
            onChange={(e) => setDraftText(e.target.value)}
            placeholder={"1. The Tenant shall pay monthly rent of Rs. 15,000...\n2. Security deposit of Rs. 45,000..."}
            className="w-full rounded-xl border border-slate-300 bg-slate-50/50 p-3.5 text-sm text-slate-900 transition focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-200"
          />
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-xs text-slate-500">
              Tip: Replace landlord/tenant names and street addresses before running AI analysis.
            </p>
            <button
              type="submit"
              disabled={!draftText.trim() || Boolean(loadingMode)}
              className="rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white shadow-xs transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {loadingMode === "analyze" && draftText.trim() ? "Analyzing clauses..." : t.analyzeReviewedBtn}
            </button>
          </div>
        </form>

        {error && (
          <div role="alert" className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900">
            <p className="font-semibold">{error}</p>
            {error.toLowerCase().includes("ocr") && (
              <p className="mt-1 text-xs text-rose-800">
                Hint: Upload a selectable PDF or `.txt` file, or paste your agreement clauses directly into the box above.
              </p>
            )}
          </div>
        )}
      </section>

      {/* Results Split View */}
      {!analysis ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white/80 p-10 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-slate-100 text-slate-500">
            <DocumentTextIcon className="h-6 w-6" />
          </div>
          <p className="mt-3 text-sm font-medium text-slate-700">{t.emptyAnalysisHint}</p>
          <p className="mt-1 text-xs text-slate-500">
            Each clause receives a green / yellow / red indicator grounded in Tamil Nadu Act 42 of 2017 sections.
          </p>
        </div>
      ) : (
        <div className="space-y-4" data-testid="analysis-results">
          {analysis.mode === "retrieval_only" && analysis.notice && (
            <div className="rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-3 text-xs text-indigo-950">
              <span className="font-bold">Statutory Retrieval-Only Mode: </span>
              {analysis.notice}
            </div>
          )}

          {/* Risk Summary Strip */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            {[
              { id: "all", label: t.allFilter, count: riskCounts.all, card: "border-slate-200 bg-white text-slate-900" },
              { id: "red", label: "High Concern", count: riskCounts.red, card: "border-rose-200 bg-rose-50/70 text-rose-900" },
              { id: "yellow", label: "Review", count: riskCounts.yellow, card: "border-amber-200 bg-amber-50/70 text-amber-950" },
              { id: "green", label: "Aligned", count: riskCounts.green, card: "border-emerald-200 bg-emerald-50/70 text-emerald-900" },
              { id: "unknown", label: "Unverified / Refused", count: riskCounts.unknown, card: "border-slate-200 bg-slate-100/80 text-slate-800" },
            ].map((stat) => (
              <button
                key={stat.id}
                type="button"
                onClick={() => setRiskFilter(stat.id)}
                className={`rounded-2xl border p-3.5 text-left transition ${stat.card} ${
                  riskFilter === stat.id ? "ring-2 ring-indigo-500 shadow-xs" : "hover:shadow-2xs"
                }`}
              >
                <p className="text-[11px] font-semibold uppercase tracking-wide opacity-80">{stat.label}</p>
                <p className="mt-1 text-2xl font-bold">{stat.count}</p>
              </button>
            ))}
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
                      className={`w-full rounded-2xl border border-l-4 bg-white p-4 text-left shadow-2xs transition ${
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
                          className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${style.badge}`}
                        >
                          <span className={`h-1.5 w-1.5 rounded-full ${style.dot}`} />
                          {formatRiskLabel(clause.risk)}
                        </span>
                      </div>
                      <p className="mt-2 line-clamp-2 text-xs leading-relaxed text-slate-600">{clause.clause_text}</p>
                      {clause.citations && clause.citations.length > 0 && (
                        <div className="mt-2.5 flex flex-wrap gap-1">
                          {clause.citations.map((cid) => (
                            <code
                              key={cid}
                              className="rounded-md bg-indigo-50 px-1.5 py-0.5 font-mono text-[11px] font-medium text-indigo-700 border border-indigo-100"
                            >
                              {cid}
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
            <section className="rounded-2xl border border-slate-200/90 bg-white p-6 shadow-sm lg:col-span-7">
              <h3 className="text-sm font-bold uppercase tracking-wide text-slate-500">{t.detailTitle}</h3>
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
                        <span
                          className={`h-2 w-2 rounded-full ${
                            (RISK_STYLES[activeClause.risk] || RISK_STYLES.unknown).dot
                          }`}
                        />
                        {formatRiskLabel(activeClause.risk)}
                      </span>
                    </div>

                    {typeof activeClause.confidence === "number" && activeClause.confidence > 0 && (
                      <div className="text-xs text-slate-500">
                        Confidence: <span className="font-semibold text-slate-800">{Math.round(activeClause.confidence * 100)}%</span>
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
                    <div className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950">
                      <p className="font-semibold">Safe Verification Notice</p>
                      <p className="mt-1">{activeClause.refusal_reason}</p>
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
