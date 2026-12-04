import { UI_STRINGS, pickUiLang } from "../i18n";

export default function SourceList({ sources = [], citations = [], language = "en" }) {
  const t = UI_STRINGS[pickUiLang(language)];

  if ((!sources || sources.length === 0) && (!citations || citations.length === 0)) {
    return (
      <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
        {t.noCitations}
      </div>
    );
  }

  return (
    <div className="space-y-3" data-testid="sources-panel">
      <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-600">{t.sourcesTitle}</h4>

      {sources && sources.length > 0 ? (
        <ul className="space-y-2.5">
          {sources.map((src) => (
            <li
              key={src.id}
              className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-800"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <code className="rounded bg-slate-200 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-slate-900">
                    {src.id}
                  </code>
                  <span className="rounded bg-white px-1.5 py-0.5 text-[11px] text-slate-600 border border-slate-200">
                    {src.type || "section"}
                  </span>
                  {src.attached && (
                    <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[11px] text-indigo-700 border border-indigo-200">
                      attached amendment
                    </span>
                  )}
                  <span
                    className={`rounded px-1.5 py-0.5 text-[11px] border ${
                      src.human_verified
                        ? "bg-emerald-50 text-emerald-800 border-emerald-200"
                        : "bg-amber-50 text-amber-800 border-amber-200"
                    }`}
                  >
                    {src.human_verified ? t.verifiedBadge : t.unverifiedBadge}
                  </span>
                </div>

                {src.source_url && (
                  <a
                    href={src.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="font-medium text-indigo-700 underline hover:text-indigo-900"
                  >
                    Official PDF / Source
                  </a>
                )}
              </div>

              {src.text && (
                <p className="mt-2 whitespace-pre-wrap rounded bg-white p-2.5 text-xs leading-relaxed text-slate-700 border border-slate-200/80">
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
              className="rounded bg-slate-100 px-2 py-1 font-mono text-xs text-slate-800 border border-slate-200"
            >
              {cid}
            </code>
          ))}
        </div>
      )}
    </div>
  );
}
