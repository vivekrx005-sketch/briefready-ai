import React from 'react';
import { ProjectType, ReadinessBreakdown } from '../types/brief';

interface ReadinessBarProps {
  readiness: ReadinessBreakdown;
  projectType: ProjectType;
  confirmedCount: number;
  unclearCount: number;
  missingCount: number;
}

export const ReadinessBar: React.FC<ReadinessBarProps> = ({
  readiness,
  projectType,
  confirmedCount,
  unclearCount,
  missingCount,
}) => {
  const score = readiness.score;
  const clampedScore = Math.max(0, Math.min(100, score));

  const radius = 26;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference - (clampedScore / 100) * circumference;

  return (
    <section className="rounded-2xl border border-[#E4E5E7] bg-white p-5 shadow-xs space-y-4">
      {/* Top Score Ring + KPI Tiles */}
      <div className="flex flex-col sm:flex-row sm:items-center gap-4">
        <div className="flex items-center gap-3.5 shrink-0">
          <div className="relative h-16 w-16 flex items-center justify-center">
            <svg className="h-16 w-16 -rotate-90" viewBox="0 0 64 64">
              <defs>
                <linearGradient id="readinessRingGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stopColor="var(--br-accent-secondary)" />
                  <stop offset="100%" stopColor="var(--br-accent-primary)" />
                </linearGradient>
              </defs>
              <circle
                cx="32"
                cy="32"
                r={radius}
                fill="none"
                className="theme-ring-track"
                strokeWidth="6"
              />
              <circle
                cx="32"
                cy="32"
                r={radius}
                fill="none"
                stroke="url(#readinessRingGrad)"
                strokeWidth="6"
                strokeLinecap="round"
                strokeDasharray={circumference}
                strokeDashoffset={dashOffset}
                className="transition-all duration-300"
              />
            </svg>
            <span className="absolute text-sm font-extrabold font-mono text-[#181818]">
              {score}%
            </span>
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-base font-bold text-[#181818]">Scope Readiness</h2>
              <span className="rounded-full bg-[#F2F4F7] px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wide text-[#404145]">
                {projectType}
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-500">
              Calculated live from verified facts, gaps & risks
            </p>
          </div>
        </div>

        {/* 5 Clean Marketplace Stat Pills */}
        <div className="flex-1 grid grid-cols-2 sm:grid-cols-5 gap-2">
          <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 px-3 py-2">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-emerald-800">
              Confirmed
            </p>
            <p className="text-lg font-extrabold font-mono text-emerald-950">{confirmedCount}</p>
          </div>
          <div className="rounded-xl border border-amber-200 bg-amber-50/70 px-3 py-2">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-amber-800">
              Unclear
            </p>
            <p className="text-lg font-extrabold font-mono text-amber-950">{unclearCount}</p>
          </div>
          <div className="rounded-xl border border-red-200 bg-red-50/70 px-3 py-2">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-red-800">
              Missing
            </p>
            <p className="text-lg font-extrabold font-mono text-red-950">{missingCount}</p>
          </div>
          <div className="rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] px-3 py-2">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-600">
              Blocking Qs
            </p>
            <p className="text-lg font-extrabold font-mono text-[#181818]">
              {readiness.blocking_question_count}
            </p>
          </div>
          <div className="rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] px-3 py-2 col-span-2 sm:col-span-1">
            <p className="text-[10px] font-semibold uppercase tracking-wide text-slate-600">
              Risks
            </p>
            <p className="text-lg font-extrabold font-mono text-[#181818]">
              {readiness.risk_count}
            </p>
          </div>
        </div>
      </div>

      {/* Progress bar + Transparent Formula */}
      <div>
        <div
          className="h-2.5 w-full overflow-hidden rounded-full bg-slate-100"
          role="progressbar"
          aria-valuenow={score}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          <div
            className="theme-progress-fill h-full rounded-full transition-all duration-300"
            style={{ width: `${clampedScore}%` }}
          />
        </div>
        <p className="mt-2 text-xs text-[#404145] leading-relaxed">{readiness.explanation}</p>
        <p className="mt-1 text-[11px] text-slate-400 italic">{readiness.disclaimer}</p>
      </div>

      {(readiness.missing_critical.length > 0 || readiness.unresolved_ambiguities.length > 0) && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-3 border-t border-slate-100">
          {readiness.missing_critical.length > 0 && (
            <div>
              <p className="text-[11px] font-bold uppercase tracking-wide text-red-700 mb-1.5">
                Missing Critical Decisions
              </p>
              <div className="flex flex-wrap gap-1.5">
                {readiness.missing_critical.map((m, idx) => (
                  <span
                    key={idx}
                    className="rounded-full border border-red-200 bg-red-50 px-2.5 py-0.5 text-[11px] font-medium text-red-800"
                  >
                    {m}
                  </span>
                ))}
              </div>
            </div>
          )}

          {readiness.unresolved_ambiguities.length > 0 && (
            <div>
              <p className="text-[11px] font-bold uppercase tracking-wide text-amber-800 mb-1.5">
                Top Unresolved Ambiguities
              </p>
              <ul className="space-y-0.5 text-[11px] text-[#404145] list-disc pl-4">
                {readiness.unresolved_ambiguities.slice(0, 3).map((amb, idx) => (
                  <li key={idx} className="truncate">
                    {amb}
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
