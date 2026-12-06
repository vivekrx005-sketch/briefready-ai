import React, { useState } from 'react';
import { ClientQuestionItem } from '../types/brief';
import { ExportFormat } from '../utils/export';

interface QuestionsListProps {
  questions: ClientQuestionItem[];
  answeredMap: Record<string, boolean>;
  onToggle: (id: string) => void;
  exportFormat: ExportFormat;
  onFormatChange: (fmt: ExportFormat) => void;
  onCopyQuestions: () => Promise<void>;
}

export const QuestionsList: React.FC<QuestionsListProps> = ({
  questions,
  answeredMap,
  onToggle,
  exportFormat,
  onFormatChange,
  onCopyQuestions,
}) => {
  const [copied, setCopied] = useState(false);

  const blocking = questions.filter((q) => q.priority === 'blocking');
  const canWait = questions.filter((q) => q.priority === 'can_wait');

  const handleCopy = async () => {
    await onCopyQuestions();
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  };

  const renderGroup = (
    title: string,
    subtitle: string,
    list: ClientQuestionItem[],
    isBlocking: boolean
  ) => (
    <section className="rounded-2xl border border-[#E4E5E7] bg-white p-5 shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3.5">
        <div>
          <h3 className="text-sm font-bold text-[#181818]">{title}</h3>
          <p className="text-xs text-[#62646A]">{subtitle}</p>
        </div>
        <span
          className={`rounded-full px-3 py-0.5 text-xs font-bold ${
            isBlocking ? 'bg-red-600 text-white' : 'bg-[#F2F4F7] text-[#404145]'
          }`}
        >
          {list.length}
        </span>
      </div>

      {list.length === 0 ? (
        <p className="text-xs text-slate-400 italic">None in this category.</p>
      ) : (
        <ul className="space-y-2.5">
          {list.map((q) => {
            const checked = Boolean(answeredMap[q.id]);
            return (
              <li key={q.id}>
                <label className="flex items-start gap-3 rounded-xl border border-[#E4E5E7] bg-[#F9FAFB] p-3.5 hover:border-[#14A800]/50 hover:bg-white transition-all cursor-pointer">
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => onToggle(q.id)}
                    className="mt-1 h-4 w-4 rounded border-slate-300 accent-[#14A800] cursor-pointer"
                  />
                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5 mb-1.5">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                          isBlocking ? 'bg-red-600 text-white' : 'bg-slate-200 text-[#404145]'
                        }`}
                      >
                        {isBlocking ? 'Blocking' : 'Can wait'}
                      </span>
                      <span className="rounded-full bg-white border border-[#E4E5E7] px-2 py-0.5 text-[10px] font-semibold uppercase text-slate-600">
                        {q.category.replace(/_/g, ' ')}
                      </span>
                    </div>
                    <p
                      className={`text-sm font-semibold leading-snug ${
                        checked ? 'line-through text-slate-400' : 'text-[#181818]'
                      }`}
                    >
                      {q.question}
                    </p>
                    <p className="mt-1.5 text-xs text-[#404145]">
                      <span className="font-bold text-[#108A00]">Why it matters:</span>{' '}
                      {q.why_it_matters}
                    </p>
                    {q.suggested_default && (
                      <p className="mt-1 text-xs italic text-[#62646A]">
                        <span className="not-italic font-semibold text-[#404145]">
                          Suggested Assumption (not confirmed):
                        </span>{' '}
                        {q.suggested_default}
                      </p>
                    )}
                  </div>
                </label>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-[#E4E5E7] bg-white px-5 py-3.5 shadow-xs flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold text-[#62646A]">Export format:</span>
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
        </div>

        <button
          type="button"
          onClick={handleCopy}
          className="rounded-full bg-[#14A800] px-4 py-1.5 text-xs font-semibold text-white hover:bg-[#108A00] transition-colors cursor-pointer"
        >
          {copied ? 'Copied questions!' : 'Copy questions'}
        </button>
      </div>

      {renderGroup(
        'Blocking Questions (Answer Before Kickoff)',
        'Must be clarified by the client before architecture, timeline, or budget can be committed.',
        blocking,
        true
      )}
      {renderGroup(
        'Can Wait (Follow-up Clarifications)',
        'Important details that can be confirmed alongside initial setup.',
        canWait,
        false
      )}
    </div>
  );
};
