import React from 'react';
import { ContradictionItem, HighlightSpan, VaguePhraseItem } from '../types/brief';

interface VagueAndContradictionsPanelProps {
  vaguePhrases: VaguePhraseItem[];
  contradictions: ContradictionItem[];
  onHighlightSpan: (span: HighlightSpan) => void;
}

export const VagueAndContradictionsPanel: React.FC<VagueAndContradictionsPanelProps> = ({
  vaguePhrases,
  contradictions,
  onHighlightSpan,
}) => {
  return (
    <div className="space-y-4">
      {/* Contradictions Card */}
      {contradictions.length > 0 && (
        <section className="rounded-2xl border border-red-200 bg-red-50/40 p-5 shadow-xs">
          <div className="flex items-center justify-between gap-2 mb-3">
            <div>
              <h3 className="text-sm font-bold text-red-950">
                Conflicting Requirements Detected ({contradictions.length})
              </h3>
              <p className="text-xs text-red-800/80">
                Both sides of each conflict are verified verbatim in the client’s messages.
              </p>
            </div>
            <span className="rounded-full bg-red-600 px-3 py-0.5 text-[11px] font-bold text-white">
              Conflict Alert
            </span>
          </div>

          <div className="space-y-3">
            {contradictions.map((c) => (
              <article
                key={c.id}
                className="rounded-xl border border-red-200 bg-white p-4 space-y-2.5"
              >
                <h4 className="text-sm font-bold text-[#181818]">{c.title}</h4>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-xs">
                  <button
                    type="button"
                    onClick={() => {
                      if (c.start_a !== null && c.end_a !== null) {
                        onHighlightSpan({
                          sourceId: `${c.id}-a`,
                          start: c.start_a,
                          end: c.end_a,
                          quote: c.quote_a,
                          source: c.source_a ?? 'original',
                        });
                      }
                    }}
                    className="text-left rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] p-3 hover:border-[#14A800] transition-colors cursor-pointer"
                  >
                    <span className="block font-bold text-slate-600 mb-1">
                      Side A ({c.source_a === 'reply' ? 'Reply' : 'Original'}) • Click to locate
                    </span>
                    <p className="font-mono text-[11px] text-[#181818]">"{c.quote_a}"</p>
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      if (c.start_b !== null && c.end_b !== null) {
                        onHighlightSpan({
                          sourceId: `${c.id}-b`,
                          start: c.start_b,
                          end: c.end_b,
                          quote: c.quote_b,
                          source: c.source_b ?? 'original',
                        });
                      }
                    }}
                    className="text-left rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] p-3 hover:border-[#14A800] transition-colors cursor-pointer"
                  >
                    <span className="block font-bold text-slate-600 mb-1">
                      Side B ({c.source_b === 'reply' ? 'Reply' : 'Original'}) • Click to locate
                    </span>
                    <p className="font-mono text-[11px] text-[#181818]">"{c.quote_b}"</p>
                  </button>
                </div>
                <p className="text-xs text-[#404145] leading-relaxed">{c.explanation}</p>
              </article>
            ))}
          </div>
        </section>
      )}

      {/* Vague Language Detection Card */}
      <section className="rounded-2xl border border-[#E4E5E7] bg-white p-5 shadow-xs">
        <div className="flex items-center justify-between gap-2 mb-3">
          <div>
            <h3 className="text-sm font-bold text-[#181818]">
              Vague Language Flagged ({vaguePhrases.length})
            </h3>
            <p className="text-xs text-[#62646A]">
              Subjective phrases that must be replaced with measurable acceptance criteria.
            </p>
          </div>
        </div>

        {vaguePhrases.length === 0 ? (
          <p className="text-xs text-slate-400 italic">No common vague terms detected.</p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            {vaguePhrases.map((vw) => (
              <button
                key={vw.id}
                type="button"
                onClick={() =>
                  onHighlightSpan({
                    sourceId: vw.id,
                    start: vw.start,
                    end: vw.end,
                    quote: vw.phrase,
                    source: vw.source ?? 'original',
                  })
                }
                className="text-left rounded-xl border border-amber-200 bg-amber-50/45 p-3.5 hover:border-[#14A800] transition-colors cursor-pointer"
              >
                <div className="flex items-center justify-between gap-2 mb-1.5">
                  <span className="rounded-full bg-amber-200/80 px-2.5 py-0.5 font-mono text-xs font-bold text-amber-950">
                    "{vw.phrase}"
                  </span>
                  <span className="text-[11px] font-semibold text-[#108A00]">
                    Locate {vw.source === 'reply' ? '(Reply)' : ''}
                  </span>
                </div>
                <p className="text-xs text-[#404145] leading-relaxed">{vw.reason}</p>
              </button>
            ))}
          </div>
        )}
      </section>
    </div>
  );
};
