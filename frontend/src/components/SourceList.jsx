import { UI_STRINGS, pickUiLang } from "../i18n";
import { BookOpenIcon, CheckCircleIcon, ExclamationCircleIcon, ExternalLinkIcon } from "./Icons";

export default function SourceList({ sources = [], citations = [], language = "en" }) {
  const t = UI_STRINGS[pickUiLang(language)];

  if ((!sources || sources.length === 0) && (!citations || citations.length === 0)) {
    return (
      <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs text-slate-600">
        {t.noCitations}
      </div>
    );
  }

  return (
    <div className="space-y-3" data-testid="sources-panel">
      <div className="flex items-center gap-2">
        <BookOpenIcon className="h-4 w-4 text-indigo-600" />
        <h4 className="text-xs font-bold uppercase tracking-wide text-slate-700">{t.sourcesTitle}</h4>
      </div>

      {sources && sources.length > 0 ? (
        <ul className="space-y-3">
          {sources.map((src) => (
            <li
              key={src.id}
              className="rounded-xl border border-slate-200/90 bg-slate-50/90 p-4 text-xs text-slate-800 shadow-2xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <code className="rounded-md bg-slate-900 px-2 py-0.5 font-mono text-[11px] font-semibold text-white">
                    {src.id}
                  </code>
                  <span className="rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-700">
                    {src.type || "section"}
                  </span>
                  {src.attached && (
                    <span className="rounded-md border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-[11px] font-medium text-indigo-800">
                      attached amendment
                    </span>
                  )}
                  <span
                    className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium ${
                      src.human_verified
                        ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                        : "border-amber-200 bg-amber-50 text-amber-800"
                    }`}
                  >
                    {src.human_verified ? (
                      <CheckCircleIcon className="h-3 w-3" />
                    ) : (
                      <ExclamationCircleIcon className="h-3 w-3" />
                    )}
                    <span>{src.human_verified ? t.verifiedBadge : t.unverifiedBadge}</span>
                  </span>
                </div>

                {src.source_url && (
                  <a
                    href={src.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 rounded-lg border border-indigo-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-indigo-700 transition hover:bg-indigo-50"
                  >
                    <span>Official PDF / Source</span>
                    <ExternalLinkIcon className="h-3 w-3" />
                  </a>
                )}
              </div>

              {src.text && (
                <p className="mt-3 whitespace-pre-wrap rounded-lg border border-slate-200/90 bg-white p-3 text-xs leading-relaxed text-slate-700">
                  {src.text}
                </p>
              )}
            </li>
          ))}
        </ul>
      ) : (
        <div className="flex flex-wrap gap-1.5">
          {citations.map((cid) => (
            <code
              key={cid}
              className="rounded-md border border-slate-200 bg-slate-100 px-2.5 py-1 font-mono text-xs font-medium text-slate-800"
            >
              {cid}
            </code>
          ))}
        </div>
      )}
    </div>
  );
}
