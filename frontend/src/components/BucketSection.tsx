import React, { useState } from 'react';
import { HighlightSpan, RequirementItem, RequirementStatus } from '../types/brief';

interface BucketSectionProps {
  status: RequirementStatus;
  items: RequirementItem[];
  activeHighlight: HighlightSpan | null;
  onSelectItem: (item: RequirementItem) => void;
  onEditItem: (id: string, newText: string) => void;
  onMoveItem: (id: string, nextStatus: RequirementStatus) => void;
  moveWarning?: string | null;
}

const BUCKET_META: Record<
  RequirementStatus,
  {
    title: string;
    subtitle: string;
    border: string;
    headerBg: string;
    badge: string;
    dot: string;
    emptyText: string;
  }
> = {
  confirmed: {
    title: 'Confirmed Scope',
    subtitle: 'Explicitly supported by word-for-word quotes from client request or reply',
    border: 'border-[#E4E5E7]',
    headerBg: 'bg-emerald-50/60',
    badge: 'bg-[#14A800] text-white',
    dot: 'bg-[#14A800]',
    emptyText: 'No verified facts confirmed yet.',
  },
  unclear: {
    title: 'Unclear & Ambiguous',
    subtitle: 'Mentioned by client, but vague, unfinalized, or conflicting',
    border: 'border-[#E4E5E7]',
    headerBg: 'bg-amber-50/70',
    badge: 'bg-amber-500 text-slate-950',
    dot: 'bg-amber-500',
    emptyText: 'No unclear wording detected.',
  },
  missing: {
    title: 'Missing Information',
    subtitle: 'Important decisions not yet stated by the client',
    border: 'border-[#E4E5E7]',
    headerBg: 'bg-red-50/60',
    badge: 'bg-red-600 text-white',
    dot: 'bg-red-600',
    emptyText: 'All 10 core brief areas were addressed.',
  },
};

export const BucketSection: React.FC<BucketSectionProps> = ({
  status,
  items,
  activeHighlight,
  onSelectItem,
  onEditItem,
  onMoveItem,
  moveWarning,
}) => {
  const meta = BUCKET_META[status];
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftText, setDraftText] = useState('');

  const startEdit = (item: RequirementItem) => {
    setEditingId(item.id);
    setDraftText(item.text);
  };

  const commitEdit = (id: string) => {
    const trimmed = draftText.trim();
    if (trimmed) {
      onEditItem(id, trimmed);
    }
    setEditingId(null);
  };

  return (
    <section className={`rounded-2xl border ${meta.border} bg-white shadow-xs overflow-hidden`}>
      <div
        className={`flex items-center justify-between gap-2 px-5 py-3.5 ${meta.headerBg} border-b border-[#E4E5E7]`}
      >
        <div className="flex items-center gap-2.5 min-w-0">
          <span className={`h-2.5 w-2.5 rounded-full shrink-0 ${meta.dot}`} />
          <div className="min-w-0">
            <h3 className="text-sm font-bold text-[#181818]">{meta.title}</h3>
            <p className="text-[11px] text-[#62646A] truncate">{meta.subtitle}</p>
          </div>
        </div>
        <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold shrink-0 ${meta.badge}`}>
          {items.length}
        </span>
      </div>

      {moveWarning && (
        <div
          role="alert"
          className="border-b border-amber-200 bg-amber-50 px-5 py-2.5 text-xs font-medium text-amber-900"
        >
          {moveWarning}
        </div>
      )}

      <div className="divide-y divide-[#F0F1F3]">
        {items.length === 0 ? (
          <p className="px-5 py-4 text-xs text-slate-400 italic">{meta.emptyText}</p>
        ) : (
          items.map((item) => {
            const hasOffsets = item.quote !== null && item.start !== null && item.end !== null;
            const isSelected = activeHighlight?.sourceId === item.id;
            const isEditing = editingId === item.id;
            const canConfirm = Boolean(item.quote && item.quote.trim().length > 0);

            return (
              <div
                key={item.id}
                onClick={() => {
                  if (!isEditing && hasOffsets) {
                    onSelectItem(item);
                  }
                }}
                className={`px-5 py-3.5 transition-colors ${
                  hasOffsets ? 'cursor-pointer hover:bg-[#F9FAFB]' : ''
                } ${isSelected ? 'bg-emerald-50/70 ring-1 ring-inset ring-[#14A800]/40' : ''}`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5 mb-1.5">
                      <span className="rounded-full bg-[#F2F4F7] px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-[#404145]">
                        {item.category.replace(/_/g, ' ')}
                      </span>
                      {item.polarity === 'excluded' && (
                        <span className="rounded-full bg-slate-800 px-2 py-0.5 text-[10px] font-extrabold uppercase tracking-wide text-amber-300">
                          EXCLUDED / OUT OF SCOPE
                        </span>
                      )}
                      {item.polarity === 'optional_future' && (
                        <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-bold uppercase text-amber-900">
                          OPTIONAL FUTURE
                        </span>
                      )}
                      {item.verification_state === 'rejected' && (
                        <span className="rounded-full bg-red-600 px-2 py-0.5 text-[10px] font-extrabold uppercase tracking-wide text-white">
                          REJECTED UNSUPPORTED EDIT
                        </span>
                      )}
                      {item.verification_state === 'superseded' && (
                        <span className="rounded-full bg-slate-500 px-2 py-0.5 text-[10px] font-bold uppercase text-white">
                          SUPERSEDED
                        </span>
                      )}
                      {item.verification_state === 'user_approved' && (
                        <span className="rounded-full bg-amber-500 px-2 py-0.5 text-[10px] font-bold uppercase text-slate-950">
                          USER APPROVED (NOT CLIENT VERIFIED)
                        </span>
                      )}
                      {item.conflict_status === 'conflict_detected' && (
                        <span className="rounded-full bg-red-600 px-2 py-0.5 text-[10px] font-extrabold uppercase tracking-wide text-white">
                          CONFLICT DETECTED
                        </span>
                      )}
                      {item.conflict_status === 'resolved' && (
                        <span className="rounded-full bg-emerald-50 border border-emerald-200 px-2 py-0.5 text-[10px] font-bold uppercase text-[#108A00]">
                          Conflict Resolved
                        </span>
                      )}
                      {item.source === 'reply' && (
                        <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold uppercase text-emerald-800">
                          From Client Reply{item.reply_id ? ` (${item.reply_id})` : ''}
                        </span>
                      )}
                      {hasOffsets && (
                        <span className="text-[11px] font-semibold text-[#108A00]">
                          Click to locate quote
                        </span>
                      )}
                    </div>

                    {isEditing ? (
                      <div
                        className="mt-1 flex flex-col sm:flex-row gap-2"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <input
                          type="text"
                          value={draftText}
                          onChange={(e) => setDraftText(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') commitEdit(item.id);
                            if (e.key === 'Escape') setEditingId(null);
                          }}
                          autoFocus
                          className="flex-1 rounded-lg border border-[#14A800] px-3 py-1.5 text-sm text-[#181818] focus:outline-none focus:ring-2 focus:ring-[#14A800]/20"
                        />
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => commitEdit(item.id)}
                            className="rounded-full bg-[#14A800] px-3 py-1 text-xs font-semibold text-white hover:bg-[#108A00] cursor-pointer"
                          >
                            Save
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingId(null)}
                            className="rounded-full border border-slate-300 px-3 py-1 text-xs font-medium text-slate-600 hover:bg-slate-100 cursor-pointer"
                          >
                            Cancel
                          </button>
                        </div>
                      </div>
                    ) : (
                      <p className="text-sm font-medium text-[#181818] leading-snug">
                        {item.text}
                      </p>
                    )}

                    {item.quote && (
                      <div className="mt-2 inline-flex items-start gap-1.5 rounded-lg border border-[#E4E5E7] bg-[#F7F8FA] px-2.5 py-1 text-xs text-[#404145]">
                        <span className="font-bold text-[#108A00] shrink-0">Quote:</span>
                        <span className="font-mono text-[11px] break-words">"{item.quote}"</span>
                      </div>
                    )}

                    {item.rejection_reason && (
                      <p className="mt-1.5 text-xs text-red-700 font-medium">
                        Validation failed: {item.rejection_reason}
                        {item.original_text ? ` (Original claim: "${item.original_text}")` : ''}
                      </p>
                    )}

                    {status === 'unclear' && item.question && (
                      <p className="mt-1.5 text-xs text-[#404145]">
                        <span className="font-semibold text-amber-800">Clarify:</span>{' '}
                        {item.question}
                      </p>
                    )}

                    {item.suggested_default && (
                      <div className="mt-2 rounded-xl border border-dashed border-[#D5D8DC] bg-[#F9FAFB] px-3 py-2">
                        <span className="block text-[10px] font-bold uppercase tracking-wider text-slate-500">
                          Suggested Assumption (Not Confirmed)
                        </span>
                        <p className="mt-0.5 text-xs italic text-[#404145]">
                          {item.suggested_default}
                        </p>
                      </div>
                    )}
                  </div>

                  {!isEditing && (
                    <div
                      className="flex items-center gap-1.5 shrink-0"
                      onClick={(e) => e.stopPropagation()}
                    >
                      <button
                        type="button"
                        onClick={() => startEdit(item)}
                        className="rounded-full border border-[#E4E5E7] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#404145] hover:bg-[#F7F8FA] cursor-pointer"
                      >
                        Edit
                      </button>

                      <select
                        aria-label={`Move "${item.text}" to bucket`}
                        value={item.status}
                        onChange={(e) => onMoveItem(item.id, e.target.value as RequirementStatus)}
                        className="rounded-full border border-[#E4E5E7] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#181818] focus:border-[#14A800] focus:outline-none cursor-pointer"
                      >
                        <option value="confirmed" disabled={!canConfirm}>
                          Confirmed{!canConfirm ? ' (Needs Quote)' : ''}
                        </option>
                        <option value="unclear">Unclear</option>
                        <option value="missing">Missing</option>
                      </select>
                    </div>
                  )}
                </div>
              </div>
            );
          })
        )}
      </div>
    </section>
  );
};
