import {
  ClientQuestionItem,
  ClientReplyResponse,
  ContradictionItem,
  DeliverableItem,
  FinalBriefDraft,
  ProjectType,
  ReadinessBreakdown,
  SupersededItem,
} from '../types/brief';

export type ExportFormat = 'text' | 'markdown';

export interface BriefExportContext {
  projectType?: ProjectType;
  originalRequest?: string | null;
  contradictions?: ContradictionItem[];
  supersededItems?: SupersededItem[];
  replyResult?: ClientReplyResponse | null;
}

export function formatFullBrief(
  draft: FinalBriefDraft,
  readiness: ReadinessBreakdown,
  deliverables: DeliverableItem[],
  checkedDeliverables: Record<string, boolean>,
  format: ExportFormat,
  ctx?: BriefExportContext
): string {
  const deliverablesLines = deliverables.map(
    (d) => `[${checkedDeliverables[d.id] ? 'x' : ' '}] ${d.label} (${d.status.replace('_', ' ')})`
  );

  const contradictionLines =
    ctx?.contradictions && ctx.contradictions.length > 0
      ? ctx.contradictions.map(
          (c) => `${c.title}: "${c.quote_a}" vs. "${c.quote_b}" — ${c.explanation}`
        )
      : ['No contradictions detected.'];

  const replyUpdatesLines: string[] = [];
  if (ctx?.replyResult) {
    replyUpdatesLines.push(
      `Readiness Change: ${ctx.replyResult.before_score}% -> ${ctx.replyResult.after_score}% (${ctx.replyResult.score_delta >= 0 ? '+' : ''}${ctx.replyResult.score_delta}%)`
    );
    replyUpdatesLines.push(`Client Reply Text: "${ctx.replyResult.client_reply}"`);
    if (ctx.replyResult.moved_to_confirmed.length > 0) {
      for (const t of ctx.replyResult.moved_to_confirmed) {
        replyUpdatesLines.push(
          `Moved ${t.from_status} -> ${t.to_status}: ${t.label}` +
            (t.quote ? ` (Quote: "${t.quote}")` : '')
        );
      }
    } else {
      replyUpdatesLines.push('No items moved to Confirmed from this reply.');
    }
  }

  const exclusions =
    draft.confirmed_exclusions && draft.confirmed_exclusions.length > 0
      ? draft.confirmed_exclusions
      : ['No explicit exclusions recorded.'];

  const supersededLines =
    ctx?.supersededItems && ctx.supersededItems.length > 0
      ? ctx.supersededItems.map(
          (s) =>
            `[SUPERSEDED] "${s.previous_quote}" -> "${s.new_quote}" (${s.reason})`
        )
      : [];

  const sections: Array<[string, string[]]> = [
    ['Project Type', [ctx?.projectType ? ctx.projectType.toUpperCase() : 'UNSPECIFIED']],
    ...(ctx?.originalRequest ? [['Original Request', [ctx.originalRequest]] as [string, string[]]] : []),
    ['Project Overview', [draft.project_overview]],
    ['Objectives', draft.objectives],
    ['Confirmed Scope (Client-Verified Evidence)', draft.confirmed_scope],
    ['Confirmed Exclusions (Out of Scope)', exclusions],
    ['Unclear Requirements & Unsupported Items', draft.unclear_requirements],
    ['Missing Information', draft.missing_information],
    ['Contradictions', contradictionLines],
    ...(supersededLines.length ? [['Superseded Corrections', supersededLines] as [string, string[]]] : []),
    ['Technical Constraints', draft.technical_constraints],
    ['Budget & Timeline', draft.budget_and_timeline],
    ['Client Questions', draft.client_questions],
    ['Assumptions Requiring Approval (Not Client-Confirmed)', draft.assumptions_requiring_approval],
    ['Deliverables Checklist', deliverablesLines.length ? deliverablesLines : draft.deliverables_checklist],
    ...(replyUpdatesLines.length ? [['Client Reply Updates', replyUpdatesLines] as [string, string[]]] : []),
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
        out.push(
          title === 'Project Overview' || title === 'Original Request' || title === 'Project Type'
            ? line
            : `- ${line}`
        );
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
      out.push(
        title === 'Project Overview' || title === 'Original Request' || title === 'Project Type'
          ? line
          : `- ${line}`
      );
    }
    out.push('');
  }
  return out.join('\n').trim();
}

export function downloadMarkdownBrief(
  draft: FinalBriefDraft,
  readiness: ReadinessBreakdown,
  deliverables: DeliverableItem[],
  checkedDeliverables: Record<string, boolean>,
  ctx?: BriefExportContext
): void {
  const md = formatFullBrief(
    draft,
    readiness,
    deliverables,
    checkedDeliverables,
    'markdown',
    ctx
  );
  const blob = new Blob([md], { type: 'text/markdown;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `briefready-${ctx?.projectType ?? 'project'}-brief.md`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export function sanitizePdfText(text: string): string {
  return text
    .replace(/₹/g, 'INR ')
    .replace(/€/g, 'EUR ')
    .replace(/£/g, 'GBP ')
    .replace(/[—–]/g, '--')
    .replace(/→/g, '->')
    .replace(/•/g, '-')
    .replace(/[“”]/g, '"')
    .replace(/[‘’]/g, "'")
    .replace(/…/g, '...');
}

export async function buildBriefPdfDocument(
  draft: FinalBriefDraft,
  readiness: ReadinessBreakdown,
  deliverables: DeliverableItem[],
  checkedDeliverables: Record<string, boolean>,
  ctx?: BriefExportContext
) {
  const { jsPDF } = await import('jspdf');
  const doc = new jsPDF({ unit: 'pt', format: 'a4' });
  const pageWidth = doc.internal.pageSize.getWidth();
  const pageHeight = doc.internal.pageSize.getHeight();
  const margin = 44;
  const maxWidth = pageWidth - margin * 2;
  let y = 52;

  const ensureSpace = (needed: number) => {
    if (y + needed > pageHeight - 44) {
      doc.addPage();
      y = 48;
    }
  };

  const writeWrapped = (
    text: string,
    options?: { size?: number; bold?: boolean; color?: [number, number, number]; indent?: number; gapAfter?: number }
  ) => {
    const size = options?.size ?? 10;
    const indent = options?.indent ?? 0;
    doc.setFont('helvetica', options?.bold ? 'bold' : 'normal');
    doc.setFontSize(size);
    const [r, g, b] = options?.color ?? [24, 24, 24];
    doc.setTextColor(r, g, b);

    const safeText = sanitizePdfText(text);
    const lines = doc.splitTextToSize(safeText, maxWidth - indent) as string[];
    const lineHeight = size * 1.42;

    for (const line of lines) {
      ensureSpace(lineHeight + 4);
      doc.text(line, margin + indent, y);
      y += lineHeight;
    }
    y += options?.gapAfter ?? 3;
  };

  // Header
  writeWrapped('BriefReady AI -- Evidence-Backed Project Brief', {
    size: 16,
    bold: true,
    color: [16, 138, 0],
    gapAfter: 2,
  });
  writeWrapped(
    `Project Type: ${(ctx?.projectType ?? 'other').toUpperCase()}   |   Readiness Score: ${readiness.score}/100`,
    { size: 11, bold: true, gapAfter: 2 }
  );
  writeWrapped(readiness.disclaimer, {
    size: 8.5,
    color: [100, 110, 120],
    gapAfter: 10,
  });

  const addSection = (title: string, items: string[], asBullets = true) => {
    ensureSpace(28);
    writeWrapped(title, {
      size: 11.5,
      bold: true,
      color: [24, 24, 24],
      gapAfter: 3,
    });
    for (const item of items) {
      writeWrapped(asBullets ? `- ${item}` : item, {
        size: 9.5,
        color: [55, 60, 68],
        indent: asBullets ? 10 : 0,
        gapAfter: 2,
      });
    }
    y += 6;
  };

  if (ctx?.originalRequest) {
    addSection('Original Client Request', [ctx.originalRequest], false);
  }

  addSection('Project Overview', [draft.project_overview], false);
  addSection('Confirmed Requirements (Client-Verified)', draft.confirmed_scope);
  addSection(
    'Confirmed Exclusions (Out of Scope)',
    draft.confirmed_exclusions && draft.confirmed_exclusions.length > 0
      ? draft.confirmed_exclusions
      : ['No explicit exclusions recorded.']
  );
  addSection('Unclear & Unsupported Requirements', draft.unclear_requirements);
  addSection('Missing Requirements', draft.missing_information);

  const deliverablesLines = deliverables.map(
    (d) => `[${checkedDeliverables[d.id] ? 'x' : ' '}] ${d.label} (${d.status.replace('_', ' ')})`
  );
  addSection(
    'Deliverables',
    deliverablesLines.length ? deliverablesLines : draft.deliverables_checklist
  );
  addSection('Client Questions', draft.client_questions);
  addSection('Assumptions Requiring Approval (Not Client-Confirmed)', draft.assumptions_requiring_approval);

  const contradictionLines =
    ctx?.contradictions && ctx.contradictions.length > 0
      ? ctx.contradictions.map(
          (c) => `${c.title}: "${c.quote_a}" vs. "${c.quote_b}" -- ${c.explanation}`
        )
      : ['No contradictions detected.'];
  addSection('Contradictions', contradictionLines);

  if (ctx?.supersededItems && ctx.supersededItems.length > 0) {
    addSection(
      'Superseded Corrections',
      ctx.supersededItems.map(
        (s) => `[SUPERSEDED] "${s.previous_quote}" -> "${s.new_quote}" (${s.reason})`
      )
    );
  }

  if (ctx?.replyResult) {
    const replyLines = [
      `Score Update: ${ctx.replyResult.before_score}% -> ${ctx.replyResult.after_score}% (${ctx.replyResult.score_delta >= 0 ? '+' : ''}${ctx.replyResult.score_delta}%)`,
      `Client Reply: "${ctx.replyResult.client_reply}"`,
      ...ctx.replyResult.moved_to_confirmed.map(
        (t) =>
          `Moved ${t.from_status} -> ${t.to_status}: ${t.label}` +
          (t.quote ? ` (Quote: "${t.quote}")` : '')
      ),
    ];
    addSection('Client Reply Updates', replyLines);
  }

  return doc;
}

export async function exportBriefToPdf(
  draft: FinalBriefDraft,
  readiness: ReadinessBreakdown,
  deliverables: DeliverableItem[],
  checkedDeliverables: Record<string, boolean>,
  ctx?: BriefExportContext
): Promise<void> {
  const doc = await buildBriefPdfDocument(
    draft,
    readiness,
    deliverables,
    checkedDeliverables,
    ctx
  );
  doc.save(`briefready-${ctx?.projectType ?? 'project'}-brief.pdf`);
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
