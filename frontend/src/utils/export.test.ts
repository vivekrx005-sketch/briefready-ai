import { describe, expect, it } from 'vitest';
import {
  buildBriefPdfDocument,
  formatClientQuestions,
  formatFullBrief,
  sanitizePdfText,
} from './export';
import { DEFAULT_THEME_ID, isValidThemeId, THEMES } from './vibes';
import {
  ClientQuestionItem,
  ClientReplyResponse,
  ContradictionItem,
  DeliverableItem,
  FinalBriefDraft,
  ReadinessBreakdown,
  SupersededItem,
} from '../types/brief';

describe('BriefReady export and theme utilities', () => {
  it('formats Markdown export with original request, contradictions, checked deliverables, and client reply diff', () => {
    const draft: FinalBriefDraft = {
      project_overview: 'Bakery marketing website',
      objectives: ['Showcase bakery menu'],
      confirmed_scope: ['Five pages ("five pages")'],
      unclear_requirements: ['Exact page count conflict'],
      missing_information: ['Hosting provider'],
      technical_constraints: ['Blue colour preference'],
      budget_and_timeline: ['Target launch 20 January 2027'],
      client_questions: ['Which page count is correct?'],
      assumptions_requiring_approval: ['Standard mobile layout'],
      deliverables_checklist: ['[ ] Home & menu pages'],
    };

    const readiness: ReadinessBreakdown = {
      score: 68,
      confirmed_count: 2,
      unclear_count: 1,
      missing_count: 3,
      blocking_question_count: 2,
      risk_count: 2,
      missing_critical: ['Hosting requirements'],
      unresolved_ambiguities: ['Page count'],
      explanation: 'Ready once page count conflict and hosting are confirmed.',
      disclaimer: 'Drafted from verified client evidence.',
    };

    const deliverables: DeliverableItem[] = [
      {
        id: 'deliv-1',
        label: 'Bakery website pages',
        status: 'confirmed',
        source_quote: 'five pages',
        start: 10,
        end: 20,
        source: 'reply',
        confidence: 1,
        verification_note: 'Verified in reply',
      },
    ];

    const contradictions: ContradictionItem[] = [
      {
        id: 'c-1',
        title: 'Conflicting Page Count',
        statement_a: 'Original says five pages.',
        quote_a: 'five pages',
        start_a: null,
        end_a: null,
        source_a: 'original',
        statement_b: 'Reply says ten pages.',
        quote_b: 'ten pages',
        start_b: null,
        end_b: null,
        source_b: 'reply',
        explanation: 'Client gave two different page counts.',
        clarifying_question: 'Please confirm whether five or ten pages are needed.',
      },
    ];

    const replyResult = {
      original_request: 'Build a website for my bakery.',
      client_reply: 'The website should have ten pages instead of five.',
      before_score: 42,
      after_score: 68,
      score_delta: 26,
      moved_to_confirmed: [
        {
          label: 'Deadline',
          category: 'timeline',
          from_status: 'missing',
          to_status: 'confirmed',
          quote: '20 January 2027',
          source: 'reply',
          start: 0,
          end: 15,
        },
      ],
      still_missing: [],
      still_unclear: [],
      new_contradictions: contradictions,
      change_summary: '1 item moved to Confirmed.',
      notices: [],
    } as unknown as ClientReplyResponse;

    const md = formatFullBrief(
      draft,
      readiness,
      deliverables,
      { 'deliv-1': true },
      'markdown',
      {
        projectType: 'website',
        originalRequest: 'Build a website for my bakery.',
        contradictions,
        replyResult,
      }
    );

    expect(md).toContain('# BriefReady Project Brief (Readiness: 68/100)');
    expect(md).toContain('Build a website for my bakery.');
    expect(md).toContain('Conflicting Page Count');
    expect(md).toContain('[x] Bakery website pages (confirmed)');
    expect(md).toContain('Readiness Change: 42% -> 68% (+26%)');
  });

  it('formats client questions cleanly in markdown', () => {
    const questions: ClientQuestionItem[] = [
      {
        id: 'q-1',
        question: 'Which page count should we scope (5 or 10)?',
        priority: 'blocking',
        category: 'page_count',
        why_it_matters: 'Two conflicting counts stated.',
        related_requirement_id: null,
        suggested_default: 'Confirm final page list before kickoff.',
      },
    ];
    const formatted = formatClientQuestions(questions, { 'q-1': true }, 'markdown');
    expect(formatted).toContain('- [x]');
    expect(formatted).toContain('BLOCKING');
    expect(formatted).toContain('Which page count should we scope');
  });

  it('defines Neon Galaxy, Cyber Mint, and Solar Flare themes cleanly', () => {
    expect(DEFAULT_THEME_ID).toBe('neon-galaxy');
    expect(Object.keys(THEMES)).toEqual(['neon-galaxy', 'cyber-mint', 'solar-flare']);
    expect(THEMES['neon-galaxy'].swatches.bg).toBe('#100B2D');
    expect(THEMES['cyber-mint'].swatches.bg).toBe('#031B25');
    expect(THEMES['solar-flare'].swatches.bg).toBe('#210D19');
    expect(isValidThemeId('cyber-mint')).toBe(true);
    expect(isValidThemeId('invalid')).toBe(false);
  });

  it('includes confirmed_exclusions and supersededItems in markdown export and sanitizes Unicode for PDF', async () => {
    const draft: FinalBriefDraft = {
      project_overview: 'Bakery marketing website',
      objectives: ['Showcase bakery menu'],
      confirmed_scope: ['Five pages ("five pages")'],
      confirmed_exclusions: ['Online payments excluded ("We do not want online payments")'],
      unclear_requirements: [],
      missing_information: [],
      technical_constraints: [],
      budget_and_timeline: ['Approved budget: ₹75,000 ("budget is ₹75,000")'],
      client_questions: [],
      assumptions_requiring_approval: [],
      deliverables_checklist: ['[ ] Five-page website'],
    };

    const readiness: ReadinessBreakdown = {
      score: 78,
      confirmed_count: 3,
      unclear_count: 0,
      missing_count: 1,
      blocking_question_count: 1,
      risk_count: 1,
      missing_critical: ['Target audience'],
      unresolved_ambiguities: [],
      explanation: 'Clear exclusions recorded.',
      disclaimer: 'Verified evidence only.',
    };

    const supersededItems: SupersededItem[] = [
      {
        category: 'budget',
        previous_text: 'Budget: ₹30,000',
        previous_quote: 'The budget is ₹30,000.',
        previous_source: 'original',
        new_value: 'Budget: ₹75,000',
        new_quote: 'Correction: our final approved budget is ₹75,000.',
        new_source: 'reply',
        reason: 'Explicit client correction',
      },
    ];

    const md = formatFullBrief(draft, readiness, [], {}, 'markdown', {
      projectType: 'website',
      originalRequest: 'Build a website for my bakery.',
      supersededItems,
    });

    expect(md).toContain('## Confirmed Exclusions (Out of Scope)');
    expect(md).toContain('Online payments excluded');
    expect(md).toContain('## Superseded Corrections');
    expect(md).toContain(
      '"The budget is ₹30,000." -> "Correction: our final approved budget is ₹75,000."'
    );

    const clipboardPlain = formatFullBrief(draft, readiness, [], {}, 'text', {
      projectType: 'website',
      originalRequest: 'Build a website for my bakery.',
      supersededItems,
    });
    expect(clipboardPlain).toContain('BRIEFREADY PROJECT BRIEF (READINESS: 78/100)');
    expect(clipboardPlain).toContain('CONFIRMED EXCLUSIONS (OUT OF SCOPE)');
    expect(clipboardPlain).toContain('SUPERSEDED CORRECTIONS');
    expect(clipboardPlain).toContain('Approved budget: ₹75,000');

    const clipboardQuestions = formatClientQuestions([], {}, 'text');
    expect(clipboardQuestions).toContain('CLIENT QUESTIONS');

    expect(sanitizePdfText('Budget: ₹75,000 — 42% → 78% “ok”')).toBe(
      'Budget: INR 75,000 -- 42% -> 78% "ok"'
    );

    const longRequirements = Array.from({ length: 24 }, (_, idx) =>
      `Requirement ${idx + 1}: Long verified scope detail for bakery ordering workflow with ₹75,000 budget and explicit quote reference #${idx + 1}.`
    );
    const pdfDoc = await buildBriefPdfDocument(
      { ...draft, confirmed_scope: longRequirements },
      readiness,
      [],
      {},
      {
        projectType: 'website',
        originalRequest: 'Build a website for my bakery.',
        supersededItems,
      }
    );

    const rawPdfString = pdfDoc.output('datauristring');
    const decodedPdfBytes = atob(rawPdfString.split(',')[1] ?? '');
    expect(decodedPdfBytes.startsWith('%PDF-')).toBe(true);
    expect(pdfDoc.getNumberOfPages()).toBeGreaterThanOrEqual(2);
    expect(decodedPdfBytes).toContain('INR 75,000');
  });
});
