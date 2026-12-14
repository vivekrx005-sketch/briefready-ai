import React from 'react';
import { ContradictionItem, HighlightSpan } from '../types/brief';

interface ConflictResolutionPanelProps {
  contradictions: ContradictionItem[];
  resolvingId: string | null;
  error: string | null;
  onResolveConflict: (conflictId: string, chosenSide: 'previous' | 'new') => Promise<void>;
  onHighlightSpan: (span: HighlightSpan) => void;
}

export const ConflictResolutionPanel: React.FC<ConflictResolutionPanelProps> = ({
  contradictions,
  resolvingId,
  error,
  onResolveConflict,
  onHighlightSpan,
}) => {
  if (contradictions.length === 0) return null;

  const activeCount = contradictions.filter((c) => c.status !== 'resolved').length;
  const resolvedCount = contradictions.length - activeCount;

  return (
    <section
      id="conflict-resolution"
      className="scroll-mt-24 rounded-2xl border border-[#E4E5E7] bg-white p-5 shadow-xs space-y-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <span className="inline-block text-[11px] font-bold uppercase tracking-wider text-red-700">
            Conflict Resolution Gate
          </span>
          <h3 className="text-base font-bold text-[#181818]">
            Conflicting Requirements Requiring Client Confirmation
          </h3>
          <p className="text-xs text-[#62646A]">
            Conflicting answers are preserved separately and never silently overwritten or marked
            Confirmed until explicitly resolved.
          </p>
        </div>

        <div className="flex items-center gap-1.5 text-[11px] font-bold">
          {activeCount > 0 && (
            <span className="rounded-full bg-red-600 px-3 py-1 text-white">
              {activeCount} CONFLICT DETECTED
            </span>
          )}
          {resolvedCount > 0 && (
            <span className="rounded-full bg-emerald-50 border border-emerald-200 px-3 py-1 text-[#108A00]">
              {resolvedCount} RESOLVED
            </span>
          )}
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-800"
        >
          {error}
        </div>
      )}

      <div className="space-y-3">
        {contradictions.map((c) => {
          const isResolved = c.status === 'resolved';
          const isResolving = resolvingId === c.id;
          const previousText = c.previous_answer || c.quote_a;
          const newText = c.new_answer || c.quote_b;

          return (
            <article
              key={c.id}
              className={`rounded-xl border p-4 space-y-3 transition-all ${
                isResolved
                  ? 'border-emerald-200 bg-emerald-50/30'
                  : 'border-red-300 bg-red-50/40'
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2 min-w-0">
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[10px] font-extrabold uppercase tracking-wide ${
                      isResolved
                        ? 'bg-[#14A800] text-white'
                        : 'bg-red-600 text-white'
                    }`}
                  >
                    {isResolved ? 'RESOLVED' : 'CONFLICT DETECTED'}
                  </span>
                  <h4 className="text-xs sm:text-sm font-bold text-[#181818] break-words">
                    {c.title}
                  </h4>
                </div>
                <span className="text-[11px] font-mono text-slate-500">
                  {isResolved && c.resolved_value
                    ? `Confirmed: "${c.resolved_value}"`
                    : 'Awaiting decision'}
                </span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-xs">
                <div
                  className={`rounded-xl border bg-white p-3 space-y-1.5 ${
                    isResolved && c.resolved_choice === 'previous'
                      ? 'border-[#14A800] ring-1 ring-[#14A800]/30'
                      : 'border-[#E4E5E7]'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-bold uppercase tracking-wide text-slate-500">
                      Previous Answer ({c.source_a === 'reply' ? 'Prior Reply' : 'Original'})
                    </span>
                    {isResolved && c.resolved_choice === 'previous' && (
                      <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-[#108A00]">
                        Confirmed Choice
                      </span>
                    )}
                  </div>
                  <p className="font-semibold text-[#181818]">"{previousText}"</p>
                  {c.start_a !== null && c.end_a !== null && (
                    <button
                      type="button"
                      onClick={() =>
                        onHighlightSpan({
                          sourceId: `${c.id}-prev`,
                          start: c.start_a!,
                          end: c.end_a!,
                          quote: c.quote_a,
                          source: c.source_a ?? 'original',
                        })
                      }
                      className="text-[11px] font-semibold text-[#108A00] hover:underline cursor-pointer"
                    >
                      Locate in {c.source_a === 'reply' ? 'Reply' : 'Original'} →
                    </button>
                  )}
                </div>

                <div
                  className={`rounded-xl border bg-white p-3 space-y-1.5 ${
                    isResolved && c.resolved_choice === 'new'
                      ? 'border-[#14A800] ring-1 ring-[#14A800]/30'
                      : 'border-[#E4E5E7]'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-bold uppercase tracking-wide text-slate-500">
                      New Answer ({c.source_b === 'reply' ? 'Client Reply' : 'Original'})
                    </span>
                    {isResolved && c.resolved_choice === 'new' && (
                      <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-[#108A00]">
                        Confirmed Choice
                      </span>
                    )}
                  </div>
                  <p className="font-semibold text-[#181818]">"{newText}"</p>
                  {c.start_b !== null && c.end_b !== null && (
                    <button
                      type="button"
                      onClick={() =>
                        onHighlightSpan({
                          sourceId: `${c.id}-new`,
                          start: c.start_b!,
                          end: c.end_b!,
                          quote: c.quote_b,
                          source: c.source_b ?? 'reply',
                        })
                      }
                      className="text-[11px] font-semibold text-[#108A00] hover:underline cursor-pointer"
                    >
                      Locate in {c.source_b === 'reply' ? 'Reply' : 'Original'} →
                    </button>
                  )}
                </div>
              </div>

              <div className="rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] p-3 text-xs space-y-1">
                <p className="text-[#404145]">
                  <strong className="text-[#181818]">Conflict explanation:</strong> {c.explanation}
                </p>
                <p className="text-[#108A00] font-medium">
                  <strong>Question for client:</strong> {c.clarifying_question}
                </p>
              </div>

              {!isResolved && (
                <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                  <span className="text-[11px] font-semibold text-amber-800">
                    Resolve conflict explicitly once client confirms:
                  </span>
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      disabled={isResolving || resolvingId !== null}
                      onClick={() => void onResolveConflict(c.id, 'previous')}
                      className="haptic-btn rounded-full border border-[#E4E5E7] bg-white px-3.5 py-1.5 text-xs font-bold text-[#181818] hover:border-[#14A800] disabled:opacity-50 cursor-pointer"
                    >
                      {isResolving ? 'Resolving...' : `Confirm Previous ("${previousText}")`}
                    </button>
                    <button
                      type="button"
                      disabled={isResolving || resolvingId !== null}
                      onClick={() => void onResolveConflict(c.id, 'new')}
                      className="haptic-btn rounded-full bg-[#14A800] px-3.5 py-1.5 text-xs font-bold text-white disabled:opacity-50 cursor-pointer"
                    >
                      {isResolving ? 'Resolving...' : `Accept New ("${newText}")`}
                    </button>
                  </div>
                </div>
              )}
            </article>
          );
        })}
      </div>
    </section>
  );
};
