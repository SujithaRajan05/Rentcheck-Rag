import { DEFAULT_DISCLAIMER_EN, DEFAULT_DISCLAIMER_TA } from "../i18n";
import { InfoAlertIcon } from "./Icons";

export default function DisclaimerBanner({ language, apiDisclaimerEn, apiDisclaimerTa }) {
  const enText = apiDisclaimerEn || DEFAULT_DISCLAIMER_EN;
  const taText = apiDisclaimerTa || DEFAULT_DISCLAIMER_TA;

  return (
    <aside
      role="note"
      aria-label="Legal information disclaimer"
      data-testid="disclaimer-footer"
      className="rounded-xl border border-slate-200/80 bg-slate-50/90 px-4 py-2.5 text-xs text-slate-600 backdrop-blur-xs"
    >
      <div className="flex items-start gap-2.5">
        <span className="mt-0.5 shrink-0 text-amber-600">
          <InfoAlertIcon className="h-4 w-4" />
        </span>
        <div className="flex flex-col gap-0.5">
          {language !== "ta" && <p className="leading-relaxed">{enText}</p>}
          {(language === "ta" || language === "both") && (
            <p className="leading-relaxed text-slate-700">{taText}</p>
          )}
        </div>
      </div>
    </aside>
  );
}
