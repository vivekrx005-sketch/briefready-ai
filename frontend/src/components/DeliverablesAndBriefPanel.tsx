import React, { useState } from 'react';
import { DeliverableItem, FinalBriefDraft, HighlightSpan } from '../types/brief';
import { ExportFormat } from '../utils/export';

interface DeliverablesAndBriefPanelProps {
  deliverables: DeliverableItem[];
  checkedMap: Record<string, boolean>;
  onToggleDeliverable: (id: string) => void;
  onAddDeliverable: (label: string) => Promise<void>;
  onEditDeliverable: (id: string, label: string) => Promise<void>;
  onRemoveDeliverable: (id: string) => void;
  onHighlightSpan: (span: HighlightSpan) => void;
  isEvaluatingDeliverable: boolean;
  deliverableError: string | null;
  finalBrief: FinalBriefDraft;
  onUpdateBriefSection: (key: keyof FinalBriefDraft, value: string | string[]) => void;
  exportFormat: ExportFormat;
  onFormatChange: (fmt: ExportFormat) => void;
  onCopyBrief: () => Promise<void>;
  onDownloadMarkdown: () => void;
  onExportPdf: () => void;
}

const BRIEF_LIST_SECTIONS: Array<{
  key: Exclude<keyof FinalBriefDraft, 'project_overview'>;
  title: string;
}> = [
  { key: 'objectives', title: 'Objectives' },
  { key: 'confirmed_scope', title: 'Confirmed Scope (Verified)' },
  { key: 'confirmed_exclusions', title: 'Confirmed Exclusions (Out of Scope)' },
  { key: 'unclear_requirements', title: 'Unclear Requirements' },
  { key: 'missing_information', title: 'Missing Information' },
  { key: 'technical_constraints', title: 'Technical Constraints' },
  { key: 'budget_and_timeline', title: 'Budget & Timeline' },
  { key: 'client_questions', title: 'Client Questions' },
  { key: 'assumptions_requiring_approval', title: 'Assumptions Requiring Approval' },
  { key: 'deliverables_checklist', title: 'Deliverables Checklist (Synced)' },
];

export const DeliverablesAndBriefPanel: React.FC<DeliverablesAndBriefPanelProps> = ({
  deliverables,
  checkedMap,
  onToggleDeliverable,
  onAddDeliverable,
  onEditDeliverable,
  onRemoveDeliverable,
  onHighlightSpan,
  isEvaluatingDeliverable,
  deliverableError,
  finalBrief,
  onUpdateBriefSection,
  exportFormat,
  onFormatChange,
  onCopyBrief,
  onDownloadMarkdown,
  onExportPdf,
}) => {
  const [newItemLabel, setNewItemLabel] = useState('');
  const [editingDelivId, setEditingDelivId] = useState<string | null>(null);
  const [draftDelivLabel, setDraftDelivLabel] = useState('');
  const [copied, setCopied] = useState(false);

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = newItemLabel.trim();
    if (!trimmed || isEvaluatingDeliverable) return;
    await onAddDeliverable(trimmed);
    setNewItemLabel('');
  };

  const handleSaveEdit = async (id: string) => {
    const trimmed = draftDelivLabel.trim();
    if (!trimmed || isEvaluatingDeliverable) {
      setEditingDelivId(null);
      return;
    }
    await onEditDeliverable(id, trimmed);
    setEditingDelivId(null);
  };

  const handleCopy = async () => {
    await onCopyBrief();
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  };

  const checkedCount = deliverables.filter((d) => checkedMap[d.id]).length;

  return (
    <div className="space-y-4">
      {/* Editable Deliverables Checklist */}
      <section className="rounded-2xl border border-[#E4E5E7] bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3.5">
          <div>
            <span className="inline-block text-[11px] font-bold uppercase tracking-wider text-[#14A800]">
              Milestones & Scope
            </span>
            <h3 className="text-sm font-bold text-[#181818]">
              Editable Deliverables Checklist
            </h3>
            <p className="text-xs text-[#62646A]">
              Added or edited items are verified against the client request by the ML/AI backend and synced to your Final Brief.
            </p>
          </div>
          <span className="rounded-full bg-[#F2F4F7] px-3 py-1 text-xs font-mono font-bold text-[#181818]">
            {checkedCount} / {deliverables.length} done
          </span>
        </div>

        <form onSubmit={handleAdd} className="flex flex-col sm:flex-row gap-2 mb-4">
          <input
            type="text"
            value={newItemLabel}
            onChange={(e) => setNewItemLabel(e.target.value)}
            disabled={isEvaluatingDeliverable}
            placeholder="Add a milestone or deliverable (e.g. Resident leakage reporting, SMS alerts)..."
            className="flex-1 rounded-full border border-[#D5D8DC] px-4 py-2 text-xs text-[#181818] focus:border-[#14A800] focus:outline-none disabled:opacity-60"
          />
          <button
            type="submit"
            disabled={isEvaluatingDeliverable || !newItemLabel.trim()}
            className="rounded-full bg-[#14A800] px-5 py-2 text-xs font-semibold text-white hover:bg-[#108A00] disabled:opacity-50 cursor-pointer"
          >
            {isEvaluatingDeliverable ? 'Verifying...' : '+ Add Milestone'}
          </button>
        </form>

        {deliverableError && (
          <p className="mb-3 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2 text-xs text-red-800">
            {deliverableError}
          </p>
        )}

        <ul className="space-y-2.5">
          {deliverables.map((d) => {
            const isChecked = Boolean(checkedMap[d.id]);
            const isEditing = editingDelivId === d.id;
            const canHighlight =
              d.source_quote !== null && d.start !== null && d.end !== null;

            return (
              <li
                key={d.id}
                className="rounded-xl border border-[#E4E5E7] bg-[#F9FAFB] px-4 py-3 space-y-2 hover:border-[#14A800]/40 transition-colors"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-start gap-2.5 flex-1 min-w-0">
                    <input
                      type="checkbox"
                      checked={isChecked}
                      onChange={() => onToggleDeliverable(d.id)}
                      className="mt-1 h-4 w-4 rounded border-slate-300 accent-[#14A800] cursor-pointer"
                    />
                    {isEditing ? (
                      <div className="flex-1 flex flex-wrap gap-1.5">
                        <input
                          type="text"
                          value={draftDelivLabel}
                          onChange={(e) => setDraftDelivLabel(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') void handleSaveEdit(d.id);
                            if (e.key === 'Escape') setEditingDelivId(null);
                          }}
                          autoFocus
                          className="flex-1 min-w-[180px] rounded-lg border border-[#14A800] bg-white px-3 py-1 text-xs"
                        />
                        <button
                          type="button"
                          disabled={isEvaluatingDeliverable}
                          onClick={() => void handleSaveEdit(d.id)}
                          className="rounded-full bg-[#14A800] px-3 py-1 text-[11px] font-semibold text-white cursor-pointer disabled:opacity-50"
                        >
                          {isEvaluatingDeliverable ? 'Checking...' : 'Save'}
                        </button>
                        <button
                          type="button"
                          onClick={() => setEditingDelivId(null)}
                          className="rounded-full border border-slate-300 bg-white px-3 py-1 text-[11px] text-slate-600 cursor-pointer"
                        >
                          Cancel
                        </button>
                      </div>
                    ) : (
                      <span
                        className={`text-sm font-medium leading-snug block ${
                          isChecked ? 'line-through text-slate-400' : 'text-[#181818]'
                        }`}
                      >
                        {d.label}
                      </span>
                    )}
                  </div>

                  {!isEditing && (
                    <div className="flex items-center gap-1.5 shrink-0">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                          d.status === 'confirmed'
                            ? 'bg-emerald-100 text-emerald-800'
                            : d.status === 'needs_clarification'
                            ? 'bg-amber-100 text-amber-800'
                            : 'bg-slate-200 text-[#404145]'
                        }`}
                      >
                        {d.status === 'assumed' ? 'Assumption' : d.status.replace('_', ' ')}
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          setEditingDelivId(d.id);
                          setDraftDelivLabel(d.label);
                        }}
                        className="rounded-full border border-[#E4E5E7] bg-white px-2.5 py-0.5 text-[11px] font-semibold text-[#404145] hover:bg-slate-100 cursor-pointer"
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        onClick={() => onRemoveDeliverable(d.id)}
                        className="rounded-full border border-red-200 bg-white px-2.5 py-0.5 text-[11px] font-semibold text-red-600 hover:bg-red-50 cursor-pointer"
                      >
                        Remove
                      </button>
                    </div>
                  )}
                </div>

                {!isEditing && (d.source_quote || d.verification_note) && (
                  <div className="pl-6 flex flex-wrap items-center gap-2 text-[11px] text-[#62646A]">
                    {d.source_quote && (
                      <button
                        type="button"
                        onClick={() => {
                          if (canHighlight) {
                            onHighlightSpan({
                              sourceId: d.id,
                              start: d.start!,
                              end: d.end!,
                              quote: d.source_quote!,
                              source: d.source ?? 'original',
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
                          {d.source === 'reply' ? 'Reply Evidence:' : 'Evidence:'}
                        </span>
                        "{d.source_quote.length > 75
                          ? `${d.source_quote.slice(0, 72)}...`
                          : d.source_quote}"
                      </button>
                    )}
                    {d.verification_note && (
                      <span className="text-slate-500 italic">
                        {d.verification_note}
                        {d.confidence !== null && d.confidence > 0
                          ? ` (${Math.round(d.confidence * 100)}% match)`
                          : ''}
                      </span>
                    )}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      </section>

      {/* Contract Brief Document & Export Controls */}
      <section className="rounded-2xl border border-[#E4E5E7] bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#F0F1F3] pb-3.5">
          <div>
            <span className="inline-block text-[11px] font-bold uppercase tracking-wider text-slate-400">
              Client-Ready Output
            </span>
            <h3 className="text-sm font-bold text-[#181818]">Editable Final Brief</h3>
            <p className="text-xs text-[#62646A]">
              Live-synced with your milestones and client reply updates. Copy or export as Markdown (.md) or PDF (.pdf).
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-full border border-[#E4E5E7] bg-[#F7F8FA] p-0.5">
              <button
                type="button"
                onClick={() => onFormatChange('text')}
                className={`rounded-full px-3 py-1 text-xs font-semibold cursor-pointer ${
                  exportFormat === 'text' ? 'bg-white text-[#181818] shadow-2xs' : 'text-[#62646A]'
                }`}
              >
                Plain text
              </button>
              <button
                type="button"
                onClick={() => onFormatChange('markdown')}
                className={`rounded-full px-3 py-1 text-xs font-semibold cursor-pointer ${
                  exportFormat === 'markdown'
                    ? 'bg-white text-[#181818] shadow-2xs'
                    : 'text-[#62646A]'
                }`}
              >
                Markdown
              </button>
            </div>
            <button
              type="button"
              onClick={handleCopy}
              className="rounded-full bg-[#181818] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#303030] transition-colors cursor-pointer"
            >
              {copied ? 'Copied brief!' : 'Copy'}
            </button>
            <button
              type="button"
              onClick={onDownloadMarkdown}
              className="rounded-full border border-[#D5D8DC] bg-white px-3.5 py-1.5 text-xs font-semibold text-[#181818] hover:border-[#14A800] transition-colors cursor-pointer"
            >
              Download .md
            </button>
            <button
              type="button"
              onClick={onExportPdf}
              className="rounded-full bg-[#14A800] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#108A00] transition-colors cursor-pointer"
            >
              Export PDF
            </button>
          </div>
        </div>

        <div>
          <label className="block text-xs font-bold uppercase tracking-wide text-[#404145] mb-1">
            Project Overview
          </label>
          <textarea
            rows={2}
            value={finalBrief.project_overview}
            onChange={(e) => onUpdateBriefSection('project_overview', e.target.value)}
            className="w-full rounded-xl border border-[#D5D8DC] px-3.5 py-2 text-xs leading-relaxed text-[#181818] focus:border-[#14A800] focus:outline-none"
          />
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
          {BRIEF_LIST_SECTIONS.map(({ key, title }) => (
            <div key={key}>
              <label className="block text-xs font-bold uppercase tracking-wide text-[#404145] mb-1">
                {title} (one item per line)
              </label>
              <textarea
                rows={4}
                value={(finalBrief[key] ?? []).join('\n')}
                onChange={(e) =>
                  onUpdateBriefSection(
                    key,
                    e.target.value.split('\n').filter((line) => line.trim().length > 0)
                  )
                }
                className="w-full rounded-xl border border-[#D5D8DC] px-3.5 py-2 text-xs leading-relaxed text-[#181818] focus:border-[#14A800] focus:outline-none"
              />
            </div>
          ))}
        </div>
      </section>
    </div>
  );
};
