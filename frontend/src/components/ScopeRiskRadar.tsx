import React from 'react';
import { HighlightSpan, RiskLevel, RiskRadarItem } from '../types/brief';

interface ScopeRiskRadarProps {
  risks: RiskRadarItem[];
  onHighlightSpan: (span: HighlightSpan) => void;
}

const LEVEL_STYLES: Record<RiskLevel, { border: string; badge: string; bg: string }> = {
  High: {
    border: 'border-red-200',
    badge: 'bg-red-600 text-white',
    bg: 'bg-red-50/35',
  },
  Medium: {
    border: 'border-amber-200',
    badge: 'bg-amber-500 text-slate-950',
    bg: 'bg-amber-50/35',
  },
  Low: {
    border: 'border-emerald-200',
    badge: 'bg-[#14A800] text-white',
    bg: 'bg-emerald-50/30',
  },
};

export const ScopeRiskRadar: React.FC<ScopeRiskRadarProps> = ({
  risks,
  onHighlightSpan,
}) => {
  const highCount = risks.filter((r) => r.risk_level === 'High').length;
  const medCount = risks.filter((r) => r.risk_level === 'Medium').length;
  const lowCount = risks.filter((r) => r.risk_level === 'Low').length;

  return (
    <div className="space-y-4">
      <section className="rounded-2xl border border-[#E4E5E7] bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <span className="inline-block text-[11px] font-bold uppercase tracking-wider text-[#14A800]">
              Pre-Contract Audit
            </span>
            <h2 className="text-base font-bold text-[#181818]">Scope Risk Radar</h2>
            <p className="mt-0.5 text-xs text-[#62646A]">
              Evidence-grounded delivery risks showing what can go wrong if unclear or missing decisions are ignored.
            </p>
          </div>
          <div className="flex items-center gap-1.5 text-xs font-bold">
            <span className="rounded-full bg-red-600 px-3 py-0.5 text-white">
              {highCount} High
            </span>
            <span className="rounded-full bg-amber-500 px-3 py-0.5 text-slate-950">
              {medCount} Medium
            </span>
            <span className="rounded-full bg-[#14A800] px-3 py-0.5 text-white">
              {lowCount} Low
            </span>
          </div>
        </div>
      </section>

      {risks.length === 0 ? (
        <section className="rounded-2xl border border-[#E4E5E7] bg-white p-6 text-center text-xs text-slate-500">
          No delivery risks flagged from this request.
        </section>
      ) : (
        <div className="space-y-3">
          {risks.map((risk) => {
            const style = LEVEL_STYLES[risk.risk_level];
            const canHighlight =
              risk.source_quote !== null && risk.start !== null && risk.end !== null;

            return (
              <article
                key={risk.id}
                className={`rounded-2xl border ${style.border} ${style.bg} bg-white p-5 shadow-xs space-y-3`}
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-bold uppercase ${style.badge}`}>
                      {risk.risk_level} Risk
                    </span>
                    <h3 className="text-sm font-bold text-[#181818]">{risk.title}</h3>
                  </div>

                  {canHighlight && (
                    <button
                      type="button"
                      onClick={() =>
                        onHighlightSpan({
                          sourceId: risk.id,
                          start: risk.start!,
                          end: risk.end!,
                          quote: risk.source_quote!,
                          source: risk.source ?? 'original',
                        })
                      }
                      className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-[#108A00] hover:bg-emerald-100 cursor-pointer"
                    >
                      Highlight evidence
                    </button>
                  )}
                </div>

                <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5 text-xs">
                  <div className="rounded-xl border border-[#E4E5E7] bg-white p-3">
                    <p className="font-bold text-slate-500 uppercase text-[10px] tracking-wide mb-1">
                      Evidence / Missing Gap
                    </p>
                    <p className="text-[#181818] leading-relaxed">{risk.evidence_or_gap}</p>
                  </div>
                  <div className="rounded-xl border border-[#E4E5E7] bg-white p-3">
                    <p className="font-bold text-slate-500 uppercase text-[10px] tracking-wide mb-1">
                      Development Impact
                    </p>
                    <p className="text-[#404145] leading-relaxed">{risk.impact}</p>
                  </div>
                  <div className="rounded-xl border border-emerald-200 bg-emerald-50/50 p-3">
                    <p className="font-bold text-[#108A00] uppercase text-[10px] tracking-wide mb-1">
                      Recommended Action
                    </p>
                    <p className="text-[#181818] font-medium leading-relaxed">
                      {risk.recommended_action}
                    </p>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
};
