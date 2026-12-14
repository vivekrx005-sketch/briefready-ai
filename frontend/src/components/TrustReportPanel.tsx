import React, { useMemo, useState } from 'react';
import { HighlightSpan, TrustBenchmarkResponse, TrustReportSummary } from '../types/brief';

interface TrustReportPanelProps {
  trustReport: TrustReportSummary | null;
  benchmark: TrustBenchmarkResponse | null;
  isRunningBenchmark: boolean;
  benchmarkError: string | null;
  onRunBenchmark: () => Promise<void>;
  onHighlightSpan?: (span: HighlightSpan) => void;
}

type BenchmarkFilter = 'all' | 'passed' | 'failed' | 'website' | 'app' | 'design' | 'reply';

export const TrustReportPanel: React.FC<TrustReportPanelProps> = ({
  trustReport,
  benchmark,
  isRunningBenchmark,
  benchmarkError,
  onRunBenchmark,
  onHighlightSpan,
}) => {
  const [filter, setFilter] = useState<BenchmarkFilter>('all');

  const filteredResults = useMemo(() => {
    if (!benchmark) return [];
    return benchmark.results.filter((r) => {
      if (filter === 'passed') return r.passed;
      if (filter === 'failed') return !r.passed;
      if (filter === 'website') return r.expected_project_type === 'website';
      if (filter === 'app') return r.expected_project_type === 'app';
      if (filter === 'design') return r.expected_project_type === 'design';
      if (filter === 'reply') return r.has_reply;
      return true;
    });
  }, [benchmark, filter]);

  return (
    <div className="space-y-4">
      {/* Current Brief Claim Verification Audit */}
      <section className="rounded-2xl border border-[#E4E5E7] bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <span className="inline-block text-[11px] font-bold uppercase tracking-wider text-[#14A800]">
              Feature 3 • Evidence Trust Report
            </span>
            <h2 className="text-base font-bold text-[#181818]">
              Claim Verification & Rejection Audit
            </h2>
            <p className="text-xs text-[#62646A]">
              Shows every extracted claim checked by the Evidence Validator, verbatim proof for
              verified claims, and exact reasons unsupported/vague claims were rejected from
              Confirmed.
            </p>
          </div>
          {trustReport && (
            <span className="rounded-full bg-[#181818] px-3 py-1 text-xs font-mono font-bold text-white">
              {trustReport.total_claims_checked === 0
                ? trustReport.status_message || 'No claims to verify'
                : `${trustReport.verification_rate}% verified`}
            </span>
          )}
        </div>

        {!trustReport ? (
          <div className="rounded-xl border border-dashed border-[#D5D8DC] bg-[#F9FAFB] p-4 text-xs text-slate-500">
            Analyze a client brief to inspect its claim-by-claim verification and rejection audit, or
            run the 20-request pipeline benchmark below.
          </div>
        ) : trustReport.total_claims_checked === 0 ? (
          <div className="rounded-xl border border-dashed border-[#D5D8DC] bg-[#F9FAFB] p-4 text-xs text-slate-500">
            {trustReport.status_message || 'No claims to verify in this brief yet.'}
          </div>
        ) : (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
              <div className="rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] p-3">
                <p className="text-[10px] font-bold uppercase tracking-wide text-slate-500">
                  Total Claims Checked
                </p>
                <p className="text-xl font-extrabold font-mono text-[#181818]">
                  {trustReport.total_claims_checked}
                </p>
              </div>
              <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-3">
                <p className="text-[10px] font-bold uppercase tracking-wide text-emerald-800">
                  Verified Claims
                </p>
                <p className="text-xl font-extrabold font-mono text-emerald-950">
                  {trustReport.verified_claims_count}
                </p>
              </div>
              <div className="rounded-xl border border-red-200 bg-red-50/70 p-3">
                <p className="text-[10px] font-bold uppercase tracking-wide text-red-800">
                  Rejected / Held Claims
                </p>
                <p className="text-xl font-extrabold font-mono text-red-950">
                  {trustReport.rejected_claims_count}
                </p>
              </div>
              <div className="rounded-xl border border-amber-200 bg-amber-50/70 p-3">
                <p className="text-[10px] font-bold uppercase tracking-wide text-amber-800">
                  Contradictions
                </p>
                <p className="text-xl font-extrabold font-mono text-amber-950">
                  {trustReport.contradictions_count ?? 0}
                </p>
              </div>
              <div className="rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] p-3 col-span-2 sm:col-span-1">
                <p className="text-[10px] font-bold uppercase tracking-wide text-slate-500">
                  Verification Rate
                </p>
                <p className="text-xl font-extrabold font-mono text-[#108A00]">
                  {trustReport.verification_rate}%
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono text-[#404145]">
              <span className="rounded-full border border-[#E4E5E7] bg-[#F7F8FA] px-2.5 py-0.5">
                Original Evidence: {trustReport.original_evidence_count ?? 0}
              </span>
              <span className="rounded-full border border-[#E4E5E7] bg-[#F7F8FA] px-2.5 py-0.5">
                Reply Evidence: {trustReport.reply_evidence_count ?? 0}
              </span>
              <span className="rounded-full border border-[#E4E5E7] bg-[#F7F8FA] px-2.5 py-0.5">
                Held in Unclear: {trustReport.held_claims_count ?? 0}
              </span>
              {(trustReport.unsupported_edits_count ?? 0) > 0 && (
                <span className="rounded-full border border-red-200 bg-red-50 px-2.5 py-0.5 text-red-800 font-bold">
                  Unsupported Edits Rejected: {trustReport.unsupported_edits_count}
                </span>
              )}
              {(trustReport.superseded_claims_count ?? 0) > 0 && (
                <span className="rounded-full border border-[#E4E5E7] bg-[#F7F8FA] px-2.5 py-0.5">
                  Superseded Corrections: {trustReport.superseded_claims_count}
                </span>
              )}
            </div>

            <div className="space-y-1">
              <div className="flex items-center justify-between text-[11px] font-semibold">
                <span className="text-[#404145]">Evidence Verification Coverage</span>
                <span className="font-mono text-[#108A00]">
                  {trustReport.verified_claims_count} / {trustReport.total_claims_checked} claims
                </span>
              </div>
              <div
                className="h-2 w-full overflow-hidden rounded-full bg-slate-100"
                role="progressbar"
                aria-valuenow={trustReport.verification_rate}
                aria-valuemin={0}
                aria-valuemax={100}
              >
                <div
                  className="theme-progress-fill h-full rounded-full transition-all duration-300"
                  style={{ width: `${Math.max(0, Math.min(100, trustReport.verification_rate))}%` }}
                />
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {/* Verified Claims with Evidence */}
              <div className="rounded-xl border border-emerald-200/80 bg-emerald-50/20 p-4 space-y-2.5">
                <h3 className="text-xs font-bold uppercase tracking-wide text-emerald-900">
                  Verified Claims ({trustReport.verified_claims.length})
                </h3>
                {trustReport.verified_claims.length === 0 ? (
                  <p className="text-xs text-slate-500 italic">
                    No claims met verbatim confirmation rules.
                  </p>
                ) : (
                  <ul className="space-y-2 max-h-72 overflow-y-auto pr-1">
                    {trustReport.verified_claims.map((vc, idx) => (
                      <li
                        key={idx}
                        className="rounded-lg border border-emerald-200 bg-white p-2.5 text-xs space-y-1"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[#181818]">{vc.claim_text}</span>
                          <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-800 shrink-0">
                            {vc.source === 'reply' ? 'Reply' : 'Original'}
                          </span>
                        </div>
                        <button
                          type="button"
                          onClick={() =>
                            onHighlightSpan?.({
                              sourceId: `trust-v-${idx}`,
                              start: vc.start,
                              end: vc.end,
                              quote: vc.quote,
                              source: vc.source,
                            })
                          }
                          className="text-left font-mono text-[11px] text-[#108A00] hover:underline cursor-pointer"
                        >
                          Evidence: "{vc.quote}"
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {/* Rejected Claims with Reasons */}
              <div className="rounded-xl border border-red-200/80 bg-red-50/20 p-4 space-y-2.5">
                <h3 className="text-xs font-bold uppercase tracking-wide text-red-900">
                  Rejected / Blocked Claims ({trustReport.rejected_claims.length})
                </h3>
                {trustReport.rejected_claims.length === 0 ? (
                  <p className="text-xs text-slate-500 italic">
                    All extracted claims had concrete verbatim evidence.
                  </p>
                ) : (
                  <ul className="space-y-2 max-h-72 overflow-y-auto pr-1">
                    {trustReport.rejected_claims.map((rc, idx) => (
                      <li
                        key={idx}
                        className="rounded-lg border border-red-200 bg-white p-2.5 text-xs space-y-1"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-[#181818]">{rc.claim_text}</span>
                          <span className="rounded-full bg-red-100 px-2 py-0.5 text-[10px] font-bold text-red-800 shrink-0">
                            {rc.action_taken}
                          </span>
                        </div>
                        <p className="text-[11px] text-red-800">
                          <span className="font-semibold">Reason:</span> {rc.reason}
                        </p>
                        {rc.attempted_quote && (
                          <p className="font-mono text-[10px] text-slate-500">
                            Quote checked: "{rc.attempted_quote}"
                          </p>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </>
        )}
      </section>

      {/* 20-Request Real Pipeline Test Suite */}
      <section className="rounded-2xl border border-[#E4E5E7] bg-white p-5 shadow-xs space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <span className="inline-block text-[11px] font-bold uppercase tracking-wider text-slate-400">
              Live Pipeline Verification
            </span>
            <h3 className="text-base font-bold text-[#181818]">
              {benchmark ? `${benchmark.total_tests}-Request` : '52-Request'} Automated Trust Benchmark
            </h3>
            <p className="text-xs text-[#62646A]">
              Executes {benchmark ? benchmark.total_tests : 52} diverse website, mobile app, design,
              superseded-correction, negation, contradiction, and client-reply requests through the
              real backend analyzer and evidence validator.
            </p>
          </div>

          <button
            type="button"
            disabled={isRunningBenchmark}
            onClick={() => void onRunBenchmark()}
            className="haptic-btn inline-flex items-center gap-2 rounded-full bg-[#14A800] px-5 py-2 text-xs font-semibold text-white hover:bg-[#108A00] disabled:opacity-50 cursor-pointer"
          >
            {isRunningBenchmark ? (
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
                Running Benchmark...
              </>
            ) : benchmark ? (
              `Rerun ${benchmark.total_tests}-Request Benchmark`
            ) : (
              'Run 52-Request Benchmark'
            )}
          </button>
        </div>

        {benchmarkError && (
          <div
            role="alert"
            className="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-800"
          >
            <p className="font-semibold">Benchmark execution failed</p>
            <p className="mt-0.5">{benchmarkError}</p>
          </div>
        )}

        {!benchmark && !isRunningBenchmark && !benchmarkError && (
          <div className="rounded-xl border border-dashed border-[#D5D8DC] bg-[#F9FAFB] p-5 text-center text-xs text-slate-500">
            Click <strong>Run 52-Request Benchmark</strong> to execute all 52 sample and regression
            requests live on the FastAPI backend and inspect real verification rates and readiness scores.
          </div>
        )}

        {benchmark && (
          <div className="space-y-4">
            {/* Overall Test Summary Metrics */}
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
              <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-3">
                <p className="text-[10px] font-bold uppercase tracking-wide text-emerald-800">
                  Tests Passed
                </p>
                <p className="text-lg font-extrabold font-mono text-emerald-950">
                  {benchmark.passed_tests} / {benchmark.total_tests}
                </p>
              </div>
              <div className="rounded-xl border border-red-200 bg-red-50/70 p-3">
                <p className="text-[10px] font-bold uppercase tracking-wide text-red-800">
                  Tests Failed
                </p>
                <p className="text-lg font-extrabold font-mono text-red-950">
                  {benchmark.failed_tests}
                </p>
              </div>
              <div className="rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] p-3">
                <p className="text-[10px] font-bold uppercase tracking-wide text-slate-600">
                  Claims Verified
                </p>
                <p className="text-lg font-extrabold font-mono text-[#181818]">
                  {benchmark.total_verified_claims} / {benchmark.total_claims_checked}
                </p>
              </div>
              <div className="rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] p-3">
                <p className="text-[10px] font-bold uppercase tracking-wide text-slate-600">
                  Verification Rate
                </p>
                <p className="text-lg font-extrabold font-mono text-[#108A00]">
                  {benchmark.overall_verification_rate}%
                </p>
              </div>
              <div className="rounded-xl border border-[#E4E5E7] bg-[#F7F8FA] p-3 col-span-2 sm:col-span-1">
                <p className="text-[10px] font-bold uppercase tracking-wide text-slate-600">
                  Avg Readiness
                </p>
                <p className="text-lg font-extrabold font-mono text-[#181818]">
                  {benchmark.average_readiness_score}%{' '}
                  <span className="text-[10px] font-normal text-slate-500">
                    ({benchmark.execution_ms}ms)
                  </span>
                </p>
              </div>
            </div>

            {/* Filter Pills */}
            <div className="flex flex-wrap items-center gap-1.5">
              {(
                [
                  { id: 'all', label: `All (${benchmark.results.length})` },
                  { id: 'passed', label: `Passed (${benchmark.passed_tests})` },
                  { id: 'failed', label: `Failed (${benchmark.failed_tests})` },
                  { id: 'website', label: 'Website' },
                  { id: 'app', label: 'Mobile App' },
                  { id: 'design', label: 'Design' },
                  { id: 'reply', label: 'Reply Loop' },
                ] as const
              ).map((f) => (
                <button
                  key={f.id}
                  type="button"
                  onClick={() => setFilter(f.id)}
                  className={`rounded-full px-3 py-1 text-[11px] font-semibold cursor-pointer ${
                    filter === f.id
                      ? 'bg-[#181818] text-white'
                      : 'bg-[#F7F8FA] text-[#62646A] hover:bg-slate-200'
                  }`}
                >
                  {f.label}
                </button>
              ))}
            </div>

            {/* Individual 20 Test Results */}
            <div className="space-y-2 max-h-[520px] overflow-y-auto pr-1">
              {filteredResults.map((row) => (
                <div
                  key={row.id}
                  className={`rounded-xl border p-3.5 text-xs space-y-1.5 ${
                    row.passed
                      ? 'border-[#E4E5E7] bg-[#F9FAFB]'
                      : 'border-red-300 bg-red-50/40'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono font-bold text-[#181818]">{row.id}</span>
                      <span className="font-bold text-[#181818]">{row.title}</span>
                      <span className="rounded-full bg-white border border-[#E4E5E7] px-2 py-0.5 text-[10px] font-semibold uppercase text-slate-600">
                        {row.category}
                      </span>
                    </div>

                    <div className="flex items-center gap-2">
                      <span className="rounded-full bg-white border border-[#E4E5E7] px-2.5 py-0.5 font-mono text-[11px] font-bold text-[#181818]">
                        Score: {row.readiness_score}%
                      </span>
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase ${
                          row.passed
                            ? 'bg-[#14A800] text-white'
                            : 'bg-red-600 text-white'
                        }`}
                      >
                        {row.passed ? 'Passed' : 'Failed'}
                      </span>
                    </div>
                  </div>

                  <p className="text-[11px] text-[#62646A] truncate">"{row.request_preview}"</p>
                  <p className="text-[11px] font-medium text-[#404145]">{row.checks_summary}</p>

                  {row.failure_reasons.length > 0 && (
                    <ul className="mt-1 list-disc pl-4 text-[11px] text-red-700">
                      {row.failure_reasons.map((reason, idx) => (
                        <li key={idx}>{reason}</li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}
      </section>
    </div>
  );
};
