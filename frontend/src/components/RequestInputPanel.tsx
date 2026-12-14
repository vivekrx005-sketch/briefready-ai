import React, { useEffect, useMemo, useRef, useState } from 'react';
import { EvidenceSource, HighlightSpan, VaguePhraseItem } from '../types/brief';
import { SAMPLE_REQUESTS, SamplePreset } from '../data/sampleRequests';

const MAX_CHARS = 8000;

interface RequestInputPanelProps {
  inputText: string;
  onInputChange: (value: string) => void;
  analysedText: string | null;
  clientReplyText?: string | null;
  vaguePhrases: VaguePhraseItem[];
  activeHighlight: HighlightSpan | null;
  spotlightEvidence?: boolean;
  onClearHighlight: () => void;
  onLoadSample: (sample: SamplePreset) => void;
  onAnalyse: () => void;
  isLoading: boolean;
  error: string | null;
}

interface TextSegment {
  start: number;
  end: number;
  text: string;
  isActiveQuote: boolean;
  isVague: boolean;
}

const ANALYSIS_STAGES = [
  'Detecting project type & checklist...',
  'Extracting concrete & ambiguous scope...',
  'Verifying quotes word-for-word...',
  'Computing Risk Radar & Readiness score...',
];

function buildTextSegments(
  text: string,
  vaguePhrases: VaguePhraseItem[],
  activeHighlight: HighlightSpan | null,
  source: EvidenceSource
): TextSegment[] {
  const points = new Set<number>([0, text.length]);
  const relevantVague = vaguePhrases.filter((vw) => (vw.source ?? 'original') === source);

  for (const vw of relevantVague) {
    if (vw.start >= 0 && vw.end <= text.length && vw.start < vw.end) {
      points.add(vw.start);
      points.add(vw.end);
    }
  }

  const highlightMatchesSource =
    activeHighlight && (activeHighlight.source ?? 'original') === source;

  if (
    highlightMatchesSource &&
    activeHighlight.start >= 0 &&
    activeHighlight.end <= text.length &&
    activeHighlight.start < activeHighlight.end
  ) {
    points.add(activeHighlight.start);
    points.add(activeHighlight.end);
  }

  const sorted = Array.from(points).sort((a, b) => a - b);
  const segments: TextSegment[] = [];

  for (let i = 0; i < sorted.length - 1; i++) {
    const start = sorted[i];
    const end = sorted[i + 1];
    if (start >= end) continue;

    const isActiveQuote = Boolean(
      highlightMatchesSource &&
        activeHighlight &&
        start >= activeHighlight.start &&
        end <= activeHighlight.end
    );
    const isVague = relevantVague.some((vw) => start >= vw.start && end <= vw.end);

    segments.push({
      start,
      end,
      text: text.slice(start, end),
      isActiveQuote,
      isVague,
    });
  }

  return segments;
}

export const RequestInputPanel: React.FC<RequestInputPanelProps> = ({
  inputText,
  onInputChange,
  analysedText,
  clientReplyText,
  vaguePhrases,
  activeHighlight,
  spotlightEvidence = false,
  onClearHighlight,
  onLoadSample,
  onAnalyse,
  isLoading,
  error,
}) => {
  const activeQuoteRef = useRef<HTMLElement | null>(null);
  const [loadingStageIdx, setLoadingStageIdx] = useState(0);
  const charCount = inputText.length;
  const isOverLimit = charCount > MAX_CHARS;
  const isEmpty = inputText.trim().length === 0;

  useEffect(() => {
    if (!isLoading) {
      setLoadingStageIdx(0);
      return;
    }
    const timer = window.setInterval(() => {
      setLoadingStageIdx((prev) => (prev + 1) % ANALYSIS_STAGES.length);
    }, 1600);
    return () => window.clearInterval(timer);
  }, [isLoading]);

  useEffect(() => {
    if (activeHighlight && activeQuoteRef.current) {
      activeQuoteRef.current.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }, [activeHighlight]);

  const originalSegments = useMemo(() => {
    if (!analysedText) return [];
    return buildTextSegments(analysedText, vaguePhrases, activeHighlight, 'original');
  }, [analysedText, vaguePhrases, activeHighlight]);

  const replySegments = useMemo(() => {
    if (!clientReplyText) return [];
    return buildTextSegments(clientReplyText, vaguePhrases, activeHighlight, 'reply');
  }, [clientReplyText, vaguePhrases, activeHighlight]);

  let attachedRef = false;

  const renderSegments = (segments: TextSegment[]) =>
    segments.map((seg) => {
      if (seg.isActiveQuote) {
        const shouldAttachRef = !attachedRef;
        attachedRef = true;
        return (
          <mark
            key={`${seg.start}-${seg.end}`}
            ref={shouldAttachRef ? activeQuoteRef : undefined}
            className="rounded bg-[#14A800]/20 px-1 py-0.5 font-semibold text-[#181818] ring-2 ring-[#14A800] quote-highlight-active"
          >
            {seg.text}
          </mark>
        );
      }
      if (seg.isVague) {
        return (
          <mark
            key={`${seg.start}-${seg.end}`}
            title="Vague phrase — needs clarification"
            className="rounded-xs bg-amber-200/75 px-0.5 text-amber-950 border-b-2 border-amber-500"
          >
            {seg.text}
          </mark>
        );
      }
      return <React.Fragment key={`${seg.start}-${seg.end}`}>{seg.text}</React.Fragment>;
    });

  return (
    <div className="space-y-4">
      {/* Job Brief Composer Card */}
      <section className="rounded-2xl border border-[#E4E5E7] bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <span className="inline-block text-[11px] font-bold uppercase tracking-wider text-[#14A800]">
              Step 1 • Client Input
            </span>
            <h2 className="text-base font-bold text-[#181818]">Paste Client Project Brief</h2>
          </div>
          <button
            type="button"
            onClick={() => onLoadSample(SAMPLE_REQUESTS[0])}
            disabled={isLoading}
            className="haptic-btn rounded-full border border-[#14A800]/30 bg-[#14A800]/8 px-3.5 py-1.5 text-xs font-semibold text-[#108A00] hover:bg-[#14A800]/15 disabled:opacity-50 cursor-pointer"
          >
            Load AquaShare Demo
          </button>
        </div>

        {/* Quick Preset Chips */}
        <div className="flex flex-wrap items-center gap-1.5 mb-3">
          {SAMPLE_REQUESTS.map((preset) => (
            <button
              key={preset.id}
              type="button"
              onClick={() => onLoadSample(preset)}
              disabled={isLoading}
              className="haptic-btn rounded-full border border-[#E4E5E7] bg-[#F7F8FA] hover:border-[#14A800]/50 hover:bg-emerald-50/40 px-2.5 py-1 text-[11px] font-medium text-[#404145] disabled:opacity-50 cursor-pointer"
            >
              {preset.label}
            </button>
          ))}
        </div>

        <label htmlFor="client-request-input" className="sr-only">
          Client project request text
        </label>
        <textarea
          id="client-request-input"
          rows={9}
          value={inputText}
          onChange={(e) => onInputChange(e.target.value)}
          disabled={isLoading}
          placeholder='Paste the client’s email, WhatsApp message, or RFP note here — e.g. "Build a website for my bakery..."'
          className={`w-full rounded-xl border px-3.5 py-3 text-sm leading-relaxed text-[#181818] placeholder:text-slate-400 focus:outline-none focus:ring-2 transition-all disabled:bg-slate-50 ${
            isOverLimit
              ? 'border-red-500 focus:ring-red-200'
              : 'border-[#D5D8DC] focus:border-[#14A800] focus:ring-[#14A800]/20'
          }`}
        />

        {isOverLimit && (
          <p className="mt-1.5 text-xs font-medium text-red-600">
            Input exceeds {MAX_CHARS.toLocaleString()} characters. Please trim{' '}
            {(charCount - MAX_CHARS).toLocaleString()} characters before analyzing.
          </p>
        )}

        <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <span
              className={`text-xs font-mono ${
                isOverLimit ? 'text-red-600 font-semibold' : 'text-slate-500'
              }`}
            >
              {charCount.toLocaleString()} / {MAX_CHARS.toLocaleString()} chars
            </span>
            {inputText.length > 0 && (
              <button
                type="button"
                onClick={() => onInputChange('')}
                disabled={isLoading}
                className="text-xs font-medium text-slate-400 hover:text-slate-700 disabled:opacity-50 cursor-pointer"
              >
                Clear
              </button>
            )}
          </div>

          <button
            type="button"
            onClick={onAnalyse}
            disabled={isLoading || isEmpty || isOverLimit}
            className="haptic-btn inline-flex items-center gap-2 rounded-full bg-[#14A800] px-5 py-2.5 text-sm font-semibold text-white shadow-xs hover:bg-[#108A00] hover:shadow-md active:bg-[#0C6E00] disabled:cursor-not-allowed disabled:opacity-50 cursor-pointer"
          >
            {isLoading ? (
              <>
                <svg className="h-4 w-4 animate-spin" viewBox="0 0 24 24" fill="none">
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
                Analyzing Brief...
              </>
            ) : (
              <>
                Analyze Brief
                <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M13 7l5 5m0 0l-5 5m5-5H6" />
                </svg>
              </>
            )}
          </button>
        </div>

        {/* Multi-stage loading feedback for 5–10s AI/analysis calls */}
        {isLoading && (
          <div
            role="status"
            aria-live="polite"
            className="mt-3 rounded-xl border border-emerald-200 bg-emerald-50/70 px-3.5 py-2.5 text-xs"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold text-[#108A00]">
                {ANALYSIS_STAGES[loadingStageIdx]}
              </span>
              <span className="text-[11px] font-mono text-emerald-700">
                Step {loadingStageIdx + 1}/4
              </span>
            </div>
            <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
              <div
                className="theme-progress-fill h-full rounded-full transition-all duration-500"
                style={{ width: `${((loadingStageIdx + 1) / ANALYSIS_STAGES.length) * 100}%` }}
              />
            </div>
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="mt-3 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-800"
          >
            <p className="font-semibold">Unable to analyze request</p>
            <p className="mt-0.5 leading-relaxed">{error}</p>
          </div>
        )}
      </section>

      {/* Interactive Source Evidence Inspector */}
      {analysedText !== null && (
        <section
          id="evidence-viewer"
          className={`scroll-mt-24 rounded-2xl border border-[#E4E5E7] bg-white p-5 shadow-xs transition-all ${
            spotlightEvidence ? 'section-spotlight-active ring-2 ring-[#14A800]/60' : ''
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
            <div>
              <span className="inline-block text-[11px] font-bold uppercase tracking-wider text-slate-400">
                Source Verification
              </span>
              <h3 className="text-sm font-bold text-[#181818]">Evidence Viewer</h3>
            </div>
            {activeHighlight && (
              <button
                type="button"
                onClick={onClearHighlight}
                className="rounded-full bg-emerald-50 px-2.5 py-1 text-[11px] font-semibold text-[#108A00] hover:bg-emerald-100 cursor-pointer"
              >
                Clear highlight
              </button>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-3 mb-3 text-[11px] text-slate-600">
            <span className="inline-flex items-center gap-1.5">
              <span className="inline-block h-2.5 w-2.5 rounded-xs bg-amber-300/70 border border-amber-500" />
              Vague wording ({vaguePhrases.length})
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="inline-block h-2.5 w-2.5 rounded-xs bg-[#14A800]/25 border border-[#14A800]" />
              Selected quote
            </span>
            {activeHighlight && (
              <span className="font-mono text-[10px] font-semibold text-[#108A00]">
                {activeHighlight.source === 'reply' ? 'Reply' : 'Original'} chars{' '}
                {activeHighlight.start}–{activeHighlight.end}
              </span>
            )}
          </div>

          <div className="space-y-3">
            <div>
              <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-1">
                Original Client Request (Preserved)
              </p>
              <div className="rounded-xl border border-[#E4E5E7] bg-[#F9FAFB] p-4 text-sm leading-7 text-[#181818] whitespace-pre-wrap break-words max-h-72 overflow-y-auto">
                {renderSegments(originalSegments)}
              </div>
            </div>

            {clientReplyText && (
              <div>
                <p className="text-[10px] font-bold uppercase tracking-wider text-[#108A00] mb-1">
                  Client Reply Evidence
                </p>
                <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-4 text-sm leading-7 text-[#181818] whitespace-pre-wrap break-words max-h-56 overflow-y-auto">
                  {renderSegments(replySegments)}
                </div>
              </div>
            )}
          </div>
        </section>
      )}
    </div>
  );
};
