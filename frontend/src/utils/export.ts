import {
  ClientQuestionItem,
  DeliverableItem,
  FinalBriefDraft,
  ReadinessBreakdown,
} from '../types/brief';

export type ExportFormat = 'text' | 'markdown';

export function formatFullBrief(
  draft: FinalBriefDraft,
  readiness: ReadinessBreakdown,
  deliverables: DeliverableItem[],
  checkedDeliverables: Record<string, boolean>,
  format: ExportFormat
): string {
  const deliverablesLines = deliverables.map(
    (d) => `[${checkedDeliverables[d.id] ? 'x' : ' '}] ${d.label} (${d.status.replace('_', ' ')})`
  );

  const sections: Array<[string, string[]]> = [
    ['Project Overview', [draft.project_overview]],
    ['Objectives', draft.objectives],
    ['Confirmed Scope (Evidence-Backed)', draft.confirmed_scope],
    ['Unclear Requirements', draft.unclear_requirements],
    ['Missing Information', draft.missing_information],
    ['Technical Constraints', draft.technical_constraints],
    ['Budget & Timeline', draft.budget_and_timeline],
    ['Client Questions', draft.client_questions],
    ['Assumptions Requiring Approval', draft.assumptions_requiring_approval],
    ['Deliverables Checklist', deliverablesLines.length ? deliverablesLines : draft.deliverables_checklist],
  ];

  if (format === 'markdown') {
    const out = [
      `# BriefReady Project Brief (Readiness: ${readiness.score}/100)`,
      `> ${readiness.disclaimer}`,
      '',
    ];
    for (const [title, lines] of sections) {
      out.push(`## ${title}`);
      for (const line of lines) {
        out.push(title === 'Project Overview' ? line : `- ${line}`);
      }
      out.push('');
    }
    return out.join('\n').trim();
  }

  const out = [
    `BRIEFREADY PROJECT BRIEF (READINESS: ${readiness.score}/100)`,
    `Note: ${readiness.disclaimer}`,
    '='.repeat(60),
    '',
  ];
  for (const [title, lines] of sections) {
    out.push(title.toUpperCase());
    for (const line of lines) {
      out.push(title === 'Project Overview' ? line : `- ${line}`);
    }
    out.push('');
  }
  return out.join('\n').trim();
}

export function formatClientQuestions(
  questions: ClientQuestionItem[],
  answeredMap: Record<string, boolean>,
  format: ExportFormat
): string {
  if (questions.length === 0) {
    return format === 'markdown' ? '## Client Questions\n\n_None._' : 'CLIENT QUESTIONS\nNone.';
  }

  if (format === 'markdown') {
    const lines = ['## Prioritized Client Questions', ''];
    for (const q of questions) {
      const box = answeredMap[q.id] ? 'x' : ' ';
      const badge = q.priority === 'blocking' ? '**[BLOCKING]**' : '[Can wait]';
      lines.push(`- [${box}] ${badge} ${q.question}`);
      lines.push(`  - _Why it matters:_ ${q.why_it_matters}`);
    }
    return lines.join('\n');
  }

  const lines = ['PRIORITIZED CLIENT QUESTIONS', '='.repeat(36), ''];
  questions.forEach((q, idx) => {
    const mark = answeredMap[q.id] ? '[x]' : '[ ]';
    const badge = q.priority === 'blocking' ? '[BLOCKING]' : '[Can wait]';
    lines.push(`${idx + 1}. ${mark} ${badge} ${q.question}`);
    lines.push(`   Why it matters: ${q.why_it_matters}`);
  });
  return lines.join('\n');
}
