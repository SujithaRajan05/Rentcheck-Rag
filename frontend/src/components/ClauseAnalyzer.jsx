import { useMemo, useState } from "react";
import { analyzeAgreementFile, analyzeAgreementText, extractAgreementText } from "../api";
import { CLAUSE_TYPE_LABELS, RISK_STYLES, UI_STRINGS, pickUiLang } from "../i18n";
import SourceList from "./SourceList";

const RISK_FILTERS = ["all", "red", "yellow", "green", "unknown"];

export default function ClauseAnalyzer({ language, onDisclaimerUpdate }) {
  const t = UI_STRINGS[pickUiLang(language)];

  const [selectedFile, setSelectedFile] = useState(null);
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
      {/* Upload & Privacy Review Card */}
      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex flex-col gap-1">
          <h2 className="text-base font-semibold text-slate-900">{t.uploadTitle}</h2>
          <p className="text-sm text-slate-600">{t.uploadHint}</p>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-slate-300 bg-slate-50 px-3.5 py-2 text-sm font-medium text-slate-800 hover:bg-slate-100">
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
            <span className="rounded-md bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-800 border border-indigo-200">
              {selectedFile.name}
            </span>
          )}

          <button
            type="button"
            disabled={!selectedFile || Boolean(loadingMode)}
            onClick={handleExtractForReview}
            className="rounded-lg border border-indigo-600 bg-white px-3.5 py-2 text-sm font-medium text-indigo-700 hover:bg-indigo-50 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loadingMode === "extract" ? "Extracting..." : t.extractReviewBtn}
          </button>

          <button
            type="button"
            disabled={!selectedFile || Boolean(loadingMode)}
            onClick={handleAnalyzeDirectFile}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loadingMode === "analyze" && !draftText.trim() ? "Analyzing..." : t.analyzeDirectBtn}
          </button>
        </div>

        {redactionCounts && (
          <div
            data-testid="redaction-summary"
            className="mt-3 flex flex-wrap items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-900"
          >
            <span className="font-semibold">{t.redactionSummary}:</span>
            <span>Phones: {redactionCounts.phone ?? 0}</span>
            <span>Emails: {redactionCounts.email ?? 0}</span>
            <span>12-digit IDs: {redactionCounts.id_12 ?? 0}</span>
          </div>
        )}

        <form onSubmit={handleAnalyzeReviewedText} className="mt-4 space-y-3">
          <label htmlFor="reviewed-agreement-text" className="block text-xs font-medium text-slate-700">
            {t.orPasteLabel}
          </label>
          <textarea
            id="reviewed-agreement-text"
            rows={5}
            value={draftText}
            onChange={(e) => setDraftText(e.target.value)}
            placeholder="1. The Tenant shall pay monthly rent of Rs. 15,000...\n2. Security deposit of Rs. 45,000..."
            className="w-full rounded-lg border border-slate-300 p-3 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200"
          />
          <div className="flex items-center justify-between gap-3">
            <button
              type="submit"
              disabled={!draftText.trim() || Boolean(loadingMode)}
              className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {loadingMode === "analyze" && draftText.trim() ? "Analyzing..." : t.analyzeReviewedBtn}
            </button>
          </div>
        </form>

        {error && (
          <div role="alert" className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-sm text-rose-800">
            {error}
          </div>
        )}
      </section>

      {/* Results Split View */}
      {!analysis ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white/70 p-8 text-center text-sm text-slate-500">
          {t.emptyAnalysisHint}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12" data-testid="analysis-results">
          {/* Left: Colour-coded Clause List */}
          <section className="space-y-3 lg:col-span-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-slate-900">
                {t.clausesTitle} ({analysis.clause_count})
              </h3>
              <div className="flex flex-wrap gap-1">
                {RISK_FILTERS.map((rk) => (
                  <button
                    key={rk}
                    type="button"
                    onClick={() => setRiskFilter(rk)}
                    className={`rounded-full px-2.5 py-1 text-xs font-medium capitalize border ${
                      riskFilter === rk
                        ? "border-slate-900 bg-slate-900 text-white"
                        : "border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
                    }`}
                  >
                    {rk === "all" ? t.allFilter : rk} ({riskCounts[rk]})
                  </button>
                ))}
              </div>
            </div>

            <div className="space-y-2.5">
              {filteredClauses.map(({ clause, index }) => {
                const style = RISK_STYLES[clause.risk] || RISK_STYLES.unknown;
                const isSelected = index === selectedClauseIdx;
                return (
                  <button
                    key={index}
                    type="button"
                    data-testid={`clause-item-${index}`}
                    onClick={() => setSelectedClauseIdx(index)}
                    className={`w-full rounded-lg border border-l-4 bg-white p-3.5 text-left transition ${
                      style.border
                    } ${
                      isSelected
                        ? "border-indigo-500 ring-2 ring-indigo-200"
                        : "border-slate-200 hover:border-slate-300"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-slate-700">
                        #{index + 1} · {formatClauseType(clause.clause_type)}
                      </span>
                      <span
                        data-testid={`risk-badge-${clause.risk}`}
                        className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${style.badge}`}
                      >
                        <span className={`h-1.5 w-1.5 rounded-full ${style.dot}`} />
                        {formatRiskLabel(clause.risk)}
                      </span>
                    </div>
                    <p className="mt-1.5 line-clamp-2 text-xs text-slate-700">{clause.clause_text}</p>
                    {clause.citations && clause.citations.length > 0 && (
                      <p className="mt-1.5 font-mono text-[11px] text-indigo-700">
                        {clause.citations.join(", ")}
                      </p>
                    )}
                  </button>
                );
              })}
            </div>
          </section>

          {/* Right: Clause Detail + Cited Sources */}
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-7">
            <h3 className="text-sm font-semibold text-slate-900">{t.detailTitle}</h3>
            {!activeClause ? (
              <p className="mt-3 text-sm text-slate-500">{t.selectClausePrompt}</p>
            ) : (
              <div className="mt-4 space-y-4" data-testid="clause-detail-panel">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="rounded-md bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-800">
                    {formatClauseType(activeClause.clause_type)}
                  </span>
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-semibold ${
                      (RISK_STYLES[activeClause.risk] || RISK_STYLES.unknown).badge
                    }`}
                  >
                    {formatRiskLabel(activeClause.risk)}
                  </span>
                </div>

                <div>
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Agreement Clause</h4>
                  <p className="mt-1 whitespace-pre-wrap rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm text-slate-800">
                    {activeClause.clause_text}
                  </p>
                </div>

                {(activeClause.refused || activeClause.blocked) && activeClause.refusal_reason && (
                  <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950">
                    {activeClause.refusal_reason}
                  </div>
                )}

                {activeClause.explanation_en && language !== "ta" && (
                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Plain-Language Explanation</h4>
                    <p className="mt-1 text-sm leading-relaxed text-slate-800">{activeClause.explanation_en}</p>
                  </div>
                )}

                {activeClause.explanation_ta && (language === "ta" || language === "both") && (
                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">தமிழ் விளக்கம்</h4>
                    <p className="mt-1 text-sm leading-relaxed text-slate-800">{activeClause.explanation_ta}</p>
                  </div>
                )}

                {!activeClause.explanation_ta && language === "ta" && activeClause.explanation_en && (
                  <div>
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">Explanation (EN fallback)</h4>
                    <p className="mt-1 text-sm leading-relaxed text-slate-800">{activeClause.explanation_en}</p>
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
      )}
    </div>
  );
}
