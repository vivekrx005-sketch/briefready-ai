import React, { useState } from 'react';
import { ClientReplyResponse, HighlightSpan } from '../types/brief';

const MAX_REPLY_CHARS = 15000;

interface ClientReplyPanelProps {
  replyDraft: string;
  onReplyDraftChange: (value: string) => void;
  replyResult: ClientReplyResponse | null;
  lastSingleReply?: string | null;
  suggestedSampleReply?: string;
  isSubmitting: boolean;
  error: string | null;
  onSubmitReply: (replyText: string) => Promise<void>;
  onHighlightSpan: (span: HighlightSpan) => void;
}

export const ClientReplyPanel: React.FC<ClientReplyPanelProps> = ({
  replyDraft,
  onReplyDraftChange,
  replyResult,
  lastSingleReply,
  suggestedSampleReply,
  isSubmitting,
  error,
  onSubmitReply,
  onHighlightSpan,
}) => {
  const [localValidationError, setLocalValidationError] = useState<string | null>(null);
  const trimmed = replyDraft.trim();
  const isOverLimit = replyDraft.length > MAX_REPLY_CHARS;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isSubmitting) return;
    if (!trimmed) {
      setLocalValidationError('Please paste the client’s reply before submitting.');
      return;
    }
    if (isOverLimit) {
      setLocalValidationError(`Client reply exceeds ${MAX_REPLY_CHARS.toLocaleString()} characters.`);
      return;
    }
    if (
      (replyResult && replyResult.client_reply.trim() === trimmed) ||
      (lastSingleReply && lastSingleReply.trim() === trimmed)
    ) {
      setLocalValidationError(
        'This exact client reply has already been processed. Add new client answers to re-analyze.'
      );
      return;
    }
    setLocalValidationError(null);
    await onSubmitReply(replyDraft);
  };

  return (
    <section
      id="client-reply-loop"
      className="scroll-mt-24 rounded-2xl border border-[#E4E5E7] bg-white p-5 shadow-xs space-y-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <span className="inline-block text-[11px] font-bold uppercase tracking-wider text-[#14A800]">
            Feature 1 • Client Reply Loop
          </span>
          <h3 className="text-base font-bold text-[#181818]">
            Recheck Brief with Client’s Answers
          </h3>
          <p className="text-xs text-[#62646A]">
            Paste the client’s response to your missing-information questions. BriefReady preserves
            the original request separately, verifies new quotes word-for-word, and shows what moved
            from Missing/Unclear to Confirmed.
          </p>
        </div>
        {suggestedSampleReply && (
          <button
            type="button"
            disabled={isSubmitting}
            onClick={() => {
              setLocalValidationError(null);
              onReplyDraftChange(suggestedSampleReply);
            }}
            className="haptic-btn rounded-full border border-[#14A800]/30 bg-emerald-50 px-3 py-1 text-xs font-semibold text-[#108A00] hover:bg-emerald-100 disabled:opacity-50 cursor-pointer"
          >
            Fill Sample Reply
          </button>
        )}
      </div>

      <form onSubmit={handleSubmit} className="space-y-2.5">
        <label htmlFor="client-reply-input" className="sr-only">
          Client reply text
        </label>
        <textarea
          id="client-reply-input"
          rows={3}
          value={replyDraft}
          onChange={(e) => {
            setLocalValidationError(null);
            onReplyDraftChange(e.target.value);
          }}
          disabled={isSubmitting}
          placeholder='Paste client answers here — e.g. "The website should have five pages and must be completed by 20 January 2027."'
          className="w-full rounded-xl border border-[#D5D8DC] px-3.5 py-2.5 text-sm leading-relaxed text-[#181818] placeholder:text-slate-400 focus:border-[#14A800] focus:outline-none focus:ring-2 focus:ring-[#14A800]/20 disabled:bg-slate-50"
        />

        <div className="flex flex-wrap items-center justify-between gap-2">
          <span
            className={`text-xs font-mono ${
              isOverLimit ? 'text-red-600 font-semibold' : 'text-slate-500'
            }`}
          >
            {replyDraft.length.toLocaleString()} / {MAX_REPLY_CHARS.toLocaleString()} chars
          </span>

          <button
            type="submit"
            disabled={isSubmitting || !trimmed || isOverLimit}
            className="haptic-btn inline-flex items-center gap-2 rounded-full bg-[#181818] px-5 py-2 text-xs font-semibold text-white hover:bg-[#303030] disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
          >
            {isSubmitting ? (
              <>
                <svg className="h-3.5 w-3.5 animate-spin" viewBox="0 0 24 24" fill="none">
                  <circle
                    className="opacity-25"
                    cx="12"
                    cy="12"
                    r="10"
                    stroke="currentColor"
                    strokeWidth="4"
                  />
                  <path
                    className="opacity-75"
                    fill="currentColor"
                    d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z"
                  />
                </svg>
                Verifying Client Reply...
              </>
            ) : (
              'Recheck Brief with Reply'
            )}
          </button>
        </div>
      </form>

      {(localValidationError || error) && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-800"
        >
          {localValidationError || error}
        </div>
      )}

      {replyResult && (
        <div className="space-y-3 pt-3 border-t border-[#F0F1F3]">
          {/* Before & After Score Comparison */}
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50/60 px-4 py-3">
            <div className="space-y-1">
              <span className="text-[10px] font-bold uppercase tracking-wider text-[#108A00]">
                Change Summary
              </span>
              <p className="text-xs font-medium text-[#181818]">{replyResult.change_summary}</p>
              <div className="flex flex-wrap items-center gap-2 pt-0.5 text-[11px] font-mono">
                {replyResult.confirmed_before !== undefined &&
                  replyResult.confirmed_after !== undefined && (
                    <span className="rounded-full border border-emerald-200 bg-white px-2.5 py-0.5 text-emerald-900">
                      Confirmed: {replyResult.confirmed_before} → {replyResult.confirmed_after}
                    </span>
                  )}
                {replyResult.resolved_questions && replyResult.resolved_questions.length > 0 && (
                  <span className="rounded-full border border-emerald-200 bg-white px-2.5 py-0.5 text-emerald-900">
                    Questions resolved: {replyResult.resolved_questions.length}
                  </span>
                )}
                {replyResult.resolved_risks_count !== undefined &&
                  replyResult.resolved_risks_count > 0 && (
                    <span className="rounded-full border border-emerald-200 bg-white px-2.5 py-0.5 text-emerald-900">
                      Risks resolved: {replyResult.resolved_risks_count}
                    </span>
                  )}
                {replyResult.superseded_requirements &&
                  replyResult.superseded_requirements.length > 0 && (
                    <span className="rounded-full border border-amber-200 bg-white px-2.5 py-0.5 text-amber-900">
                      Superseded: {replyResult.superseded_requirements.length}
                    </span>
                  )}
              </div>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              <div className="rounded-lg border border-[#E4E5E7] bg-white px-2.5 py-1 text-center">
                <span className="block text-[9px] font-bold uppercase text-slate-500">Before</span>
                <span className="text-sm font-extrabold font-mono text-[#404145]">
                  {replyResult.before_score}%
                </span>
              </div>
              <span className="text-sm font-bold text-[#108A00]">→</span>
              <div className="rounded-lg border border-[#14A800]/40 bg-white px-2.5 py-1 text-center">
                <span className="block text-[9px] font-bold uppercase text-[#108A00]">After</span>
                <span className="text-sm font-extrabold font-mono text-[#14A800]">
                  {replyResult.after_score}%
                </span>
              </div>
              <span
                className={`rounded-full px-2.5 py-0.5 text-xs font-bold font-mono ${
                  replyResult.score_delta > 0
                    ? 'bg-[#14A800] text-white'
                    : replyResult.score_delta < 0
                    ? 'bg-red-600 text-white'
                    : 'bg-slate-200 text-slate-700'
                }`}
              >
                {replyResult.score_delta >= 0 ? `+${replyResult.score_delta}%` : `${replyResult.score_delta}%`}
              </span>
            </div>
          </div>

          {/* Chronological Reply History & Superseded Corrections */}
          {replyResult.reply_history && replyResult.reply_history.length > 0 && (
            <div className="rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] p-3 space-y-1.5 text-xs">
              <p className="font-bold text-[#181818]">
                Chronological Reply History ({replyResult.reply_history.length} round
                {replyResult.reply_history.length > 1 ? 's' : ''})
              </p>
              <ul className="space-y-1">
                {replyResult.reply_history.map((round) => (
                  <li key={round.reply_id} className="text-[#404145]">
                    <span className="font-mono font-bold text-[#108A00]">
                      #{round.round_number} ({round.reply_id}):
                    </span>{' '}
                    "{round.text}"
                  </li>
                ))}
              </ul>
            </div>
          )}

          {replyResult.superseded_requirements &&
            replyResult.superseded_requirements.length > 0 && (
              <div className="rounded-xl border border-amber-200 bg-amber-50/40 p-3 space-y-1 text-xs">
                <p className="font-bold text-amber-900">
                  Explicit Corrections Applied ({replyResult.superseded_requirements.length})
                </p>
                <ul className="list-disc pl-4 space-y-0.5 text-[#404145]">
                  {replyResult.superseded_requirements.map((sup, i) => (
                    <li key={i}>
                      Superseded "{sup.previous_quote}" → Active confirmed: "{sup.new_quote}"
                    </li>
                  ))}
                </ul>
              </div>
            )}

          {/* Moved to Confirmed */}
          <div>
            <h4 className="text-xs font-bold uppercase tracking-wide text-[#108A00] mb-2">
              Moved to Confirmed ({replyResult.moved_to_confirmed.length})
            </h4>
            {replyResult.moved_to_confirmed.length === 0 ? (
              <p className="text-xs text-slate-500 italic">
                No missing or unclear items received verifiable confirmation quotes in this reply.
              </p>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                {replyResult.moved_to_confirmed.map((t, idx) => {
                  const canHighlight =
                    t.quote !== null && t.start !== null && t.end !== null;
                  return (
                    <div
                      key={`${t.category}-${idx}`}
                      className="rounded-xl border border-emerald-200 bg-emerald-50/35 p-3 space-y-1.5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-[#181818]">{t.label}</span>
                        <span className="rounded-full bg-[#14A800] px-2 py-0.5 text-[10px] font-bold uppercase text-white">
                          {t.from_status} → {t.to_status}
                        </span>
                      </div>
                      {t.quote && (
                        <button
                          type="button"
                          onClick={() => {
                            if (canHighlight) {
                              onHighlightSpan({
                                sourceId: `reply-trans-${idx}`,
                                start: t.start!,
                                end: t.end!,
                                quote: t.quote!,
                                source: t.source ?? 'reply',
                              });
                            }
                          }}
                          className={`inline-flex items-center gap-1 rounded-lg border border-[#E4E5E7] bg-white px-2.5 py-0.5 font-mono text-[10px] ${
                            canHighlight
                              ? 'hover:border-[#14A800] text-[#181818] cursor-pointer'
                              : 'text-slate-600'
                          }`}
                        >
                          <span className="font-sans font-bold text-[#108A00]">
                            {t.source === 'reply' ? 'Reply Quote:' : 'Quote:'}
                          </span>
                          "{t.quote}"
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* Remaining Missing & Unclear Summary */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            <div className="rounded-xl border border-red-200/80 bg-red-50/30 p-3">
              <p className="font-bold text-red-800 mb-1">
                Still Missing ({replyResult.still_missing.length})
              </p>
              {replyResult.still_missing.length === 0 ? (
                <p className="text-slate-500 italic">No missing categories remain.</p>
              ) : (
                <ul className="list-disc pl-4 space-y-0.5 text-[#404145]">
                  {replyResult.still_missing.slice(0, 5).map((item) => (
                    <li key={item.id}>{item.text}</li>
                  ))}
                </ul>
              )}
            </div>

            <div className="rounded-xl border border-amber-200/80 bg-amber-50/30 p-3">
              <p className="font-bold text-amber-900 mb-1">
                Still Unclear ({replyResult.still_unclear.length})
              </p>
              {replyResult.still_unclear.length === 0 ? (
                <p className="text-slate-500 italic">No unclear items remain.</p>
              ) : (
                <ul className="list-disc pl-4 space-y-0.5 text-[#404145]">
                  {replyResult.still_unclear.slice(0, 5).map((item) => (
                    <li key={item.id}>{item.text}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          {replyResult.new_contradictions.length > 0 && (
            <div className="rounded-xl border border-red-300 bg-red-50 p-3.5 text-xs text-red-900 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="font-extrabold">
                  CONFLICT DETECTED ({replyResult.new_contradictions.length}) — Clarification Required
                </p>
                <a
                  href="#conflict-resolution"
                  className="rounded-full bg-red-600 px-3 py-1 text-[10px] font-bold uppercase text-white hover:brightness-110"
                >
                  Open Conflict Resolution ↑
                </a>
              </div>
              <p className="text-[11px] text-red-800">
                Both previous and new answers are preserved below. Conflicting values are NOT marked Confirmed until resolved.
              </p>
              <ul className="mt-1 list-disc pl-4 space-y-1">
                {replyResult.new_contradictions.map((c) => (
                  <li key={c.id}>
                    <strong>{c.title}:</strong> Previous: "{c.previous_answer || c.quote_a}" vs. New: "{c.new_answer || c.quote_b}" — {c.clarifying_question}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
};
