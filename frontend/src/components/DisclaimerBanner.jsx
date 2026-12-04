import { DEFAULT_DISCLAIMER_EN, DEFAULT_DISCLAIMER_TA } from "../i18n";
import { InfoAlertIcon } from "./Icons";

export default function DisclaimerBanner({ language, apiDisclaimerEn, apiDisclaimerTa, compact = false }) {
  const enText = apiDisclaimerEn || DEFAULT_DISCLAIMER_EN;
  const taText = apiDisclaimerTa || DEFAULT_DISCLAIMER_TA;

  return (
    <aside
      role="note"
      aria-label="Legal information disclaimer"
      data-testid={compact ? "disclaimer-footer" : "disclaimer-banner"}
      className={`rounded-xl border border-amber-300/80 bg-gradient-to-r from-amber-50 via-amber-50/90 to-orange-50/70 text-amber-950 shadow-2xs ${
        compact ? "px-4 py-2.5 text-xs" : "px-4 py-3 text-sm"
      }`}
    >
      <div className="flex items-start gap-2.5">
        <span className="mt-0.5 shrink-0 rounded-md bg-amber-200/70 p-1 text-amber-900">
          <InfoAlertIcon className="h-4 w-4" />
        </span>
        <div className="flex flex-col gap-1">
          {language !== "ta" && <p className="font-medium leading-snug">{enText}</p>}
          {(language === "ta" || language === "both") && (
            <p className="font-medium leading-snug text-amber-900">{taText}</p>
          )}
        </div>
      </div>
    </aside>
  );
}
