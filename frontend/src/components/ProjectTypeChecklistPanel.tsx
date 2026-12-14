import React from 'react';
import { ChecklistItem, HighlightSpan, ProjectType } from '../types/brief';

interface ProjectTypeChecklistPanelProps {
  projectType: ProjectType;
  detectedProjectType: ProjectType;
  confidence: number;
  reason: string;
  checklist: ChecklistItem[];
  isUpdatingType: boolean;
  onChangeProjectType: (nextType: ProjectType) => void;
  onHighlightSpan: (span: HighlightSpan) => void;
}

const PROJECT_TYPE_OPTIONS: Array<{ value: ProjectType; label: string }> = [
  { value: 'website', label: 'Website' },
  { value: 'app', label: 'Mobile App' },
  { value: 'design', label: 'Design' },
  { value: 'other', label: 'Other / General' },
];

export const ProjectTypeChecklistPanel: React.FC<ProjectTypeChecklistPanelProps> = ({
  projectType,
  detectedProjectType,
  confidence,
  reason,
  checklist,
  isUpdatingType,
  onChangeProjectType,
  onHighlightSpan,
}) => {
  const confirmedCount = checklist.filter((c) => c.status === 'confirmed').length;
  const unclearCount = checklist.filter((c) => c.status === 'unclear').length;
  const missingCount = checklist.filter((c) => c.status === 'missing').length;

  return (
    <section className="rounded-2xl border border-[#E4E5E7] bg-white p-5 shadow-xs space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <span className="inline-block text-[11px] font-bold uppercase tracking-wider text-[#14A800]">
            Feature 2 • Project-Type Intelligence
          </span>
          <div className="mt-0.5 flex flex-wrap items-center gap-2">
            <h3 className="text-base font-bold text-[#181818]">
              {PROJECT_TYPE_OPTIONS.find((o) => o.value === projectType)?.label ?? projectType}{' '}
              Checklist
            </h3>
            <span className="rounded-full bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 text-[11px] font-bold text-[#108A00]">
              Detected: {detectedProjectType} ({Math.round(confidence * 100)}%)
            </span>
          </div>
          <p className="mt-1 text-xs text-[#62646A]">{reason}</p>
        </div>

        {/* Manual Project-Type Correction Selector */}
        <div className="flex flex-col items-start sm:items-end gap-1">
          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-500">
            Correct Project Type
          </span>
          <div className="inline-flex flex-wrap rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] p-1 gap-1">
            {PROJECT_TYPE_OPTIONS.map((opt) => {
              const active = projectType === opt.value;
              return (
                <button
                  key={opt.value}
                  type="button"
                  disabled={isUpdatingType}
                  onClick={() => {
                    if (!active) onChangeProjectType(opt.value);
                  }}
                  className={`haptic-btn rounded-lg px-2.5 py-1 text-[11px] font-bold cursor-pointer disabled:opacity-50 ${
                    active
                      ? 'bg-[#181818] text-white shadow-2xs'
                      : 'text-[#62646A] hover:bg-white hover:text-[#181818]'
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* Checklist summary stats */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#F0F1F3] bg-[#F9FAFB] px-3.5 py-2 text-xs">
        <div className="flex flex-wrap items-center gap-3">
          <span className="font-semibold text-emerald-800">
            Confirmed: <span className="font-mono">{confirmedCount}</span>
          </span>
          <span className="font-semibold text-amber-800">
            Unclear: <span className="font-mono">{unclearCount}</span>
          </span>
          <span className="font-semibold text-red-700">
            Missing: <span className="font-mono">{missingCount}</span>
          </span>
        </div>
        {isUpdatingType && (
          <span className="text-[11px] font-semibold text-[#108A00]">
            Updating checklist & questions...
          </span>
        )}
      </div>

      {/* 10-item Type-Specific Checklist Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
        {checklist.map((item) => {
          const canHighlight =
            item.quote !== null && item.start !== null && item.end !== null;
          const badgeStyle =
            item.status === 'confirmed'
              ? 'bg-emerald-100 text-emerald-800'
              : item.status === 'unclear'
              ? 'bg-amber-100 text-amber-900'
              : 'bg-red-100 text-red-800';
          const borderStyle =
            item.status === 'confirmed'
              ? 'border-emerald-200/80 bg-emerald-50/25'
              : item.status === 'unclear'
              ? 'border-amber-200/80 bg-amber-50/25'
              : 'border-[#E4E5E7] bg-[#F9FAFB]';

          return (
            <div
              key={item.key}
              className={`rounded-xl border ${borderStyle} p-3 flex flex-col justify-between gap-2`}
            >
              <div>
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="text-xs font-bold text-[#181818]">{item.label}</span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${badgeStyle}`}
                  >
                    {item.status}
                  </span>
                </div>
                <p className="text-[11px] text-[#404145] leading-relaxed">{item.summary}</p>
                {item.status !== 'confirmed' && item.question && (
                  <p className="mt-1 text-[11px] text-[#62646A]">
                    <span className="font-semibold text-[#181818]">Ask:</span> {item.question}
                  </p>
                )}
              </div>

              {canHighlight && item.quote && (
                <button
                  type="button"
                  onClick={() =>
                    onHighlightSpan({
                      sourceId: `chk-${item.key}`,
                      start: item.start!,
                      end: item.end!,
                      quote: item.quote!,
                      source: item.source ?? 'original',
                    })
                  }
                  className="self-start inline-flex items-center gap-1 rounded-lg border border-[#E4E5E7] bg-white px-2 py-0.5 font-mono text-[10px] text-[#181818] hover:border-[#14A800] cursor-pointer"
                >
                  <span className="font-sans font-bold text-[#108A00]">
                    {item.source === 'reply' ? 'Reply Quote:' : 'Quote:'}
                  </span>
                  "{item.quote.length > 42 ? `${item.quote.slice(0, 39)}...` : item.quote}"
                </button>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
};
