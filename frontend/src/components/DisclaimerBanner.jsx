import { DEFAULT_DISCLAIMER_EN, DEFAULT_DISCLAIMER_TA } from "../i18n";

export default function DisclaimerBanner({ language, apiDisclaimerEn, apiDisclaimerTa, compact = false }) {
  const enText = apiDisclaimerEn || DEFAULT_DISCLAIMER_EN;
  const taText = apiDisclaimerTa || DEFAULT_DISCLAIMER_TA;

  return (
    <aside
      role="note"
      aria-label="Legal information disclaimer"
      data-testid={compact ? "disclaimer-footer" : "disclaimer-banner"}
      className={`rounded-lg border border-amber-300 bg-amber-50/90 text-amber-950 ${
        compact ? "px-4 py-2.5 text-xs" : "px-4 py-3 text-sm"
      }`}
    >
      <div className="flex flex-col gap-1">
        {language !== "ta" && <p className="font-medium leading-snug">{enText}</p>}
        {(language === "ta" || language === "both") && (
          <p className="font-medium leading-snug text-amber-900">{taText}</p>
        )}
      </div>
    </aside>
  );
}
