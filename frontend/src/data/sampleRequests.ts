export interface SamplePreset {
  id: string;
  label: string;
  tag: string;
  subtitle: string;
  meta: string;
  text: string;
  suggestedReply?: string;
}

export const AQUASHARE_SAMPLE =
  `We manage a residential community with 1,200 families across 8 apartment blocks in Bengaluru. We want an application to manage our water supply from municipal connections, borewells, and private tankers.\n\nResidents should be able to view water availability, report leakage, and understand their daily consumption. The apartment management team should monitor water tank levels, track tanker deliveries, and receive alerts when water levels become low.\n\nWe also want the system to predict water shortages at least 7 days in advance using AI. The application should work even in basement areas where internet connectivity is poor.\n\nWe need individual consumption reports for residents, but we do not want a complicated registration process. We want to avoid expensive IoT sensors and high monthly cloud charges.\n\nThe application should be ready within 15 days. Our total budget is ₹40,000. We have not finalized the sensor specifications, measurement method, payment process, or maintenance responsibilities.`;

export const SAMPLE_REQUESTS: SamplePreset[] = [
  {
    id: 'aquashare',
    label: 'AquaShare Community Water App',
    tag: 'Featured Demo',
    subtitle: '1,200 families • AI prediction • Offline basement • Unfinalized IoT',
    meta: '₹40,000 • 15 days',
    text: AQUASHARE_SAMPLE,
  },
  {
    id: 'bakery-reply',
    label: 'Bakery Website (Reply Loop)',
    tag: 'Reply Loop Demo',
    subtitle: 'Short bakery brief with suggested client reply for pages & deadline',
    meta: 'Website • Missing -> Confirmed',
    text: 'Build a website for my bakery.',
    suggestedReply: 'The website should have five pages and must be completed by 20 January 2027.',
  },
  {
    id: 'mobile-vague',
    label: 'Vague Mobile App Brief',
    tag: 'App Checklist',
    subtitle: 'Tests mobile app detection & app-specific platform/auth/API questions',
    meta: 'Mobile App • Low clarity',
    text: 'Build a mobile app with a simple interface.',
  },
  {
    id: 'brand-design',
    label: 'Brand Identity Design',
    tag: 'Design Checklist',
    subtitle: 'Tests design detection & design-specific format/revision/brand questions',
    meta: 'Design • Brand Identity',
    text: 'Create a modern brand identity.',
  },
  {
    id: 'contradictory',
    label: 'Conflicting SaaS Requirements',
    tag: 'Contradictions',
    subtitle: 'Real-time cloud sync vs. completely offline + simple vs. all features',
    meta: 'High scope risk',
    text: 'Build a simple, cheap website with all features, real-time cloud sync, completely offline mode, and unlimited revisions ASAP.',
  },
  {
    id: 'clear',
    label: 'Salon Booking Portal',
    tag: 'Well-Scoped',
    subtitle: 'Clear audience, booking workflow, email reminders, deadline & budget',
    meta: '$8,500 • 3 weeks',
    text: 'We manage 50 salon customers and want a web portal so customers should be able to book appointments and receive email reminders. Ready within 3 weeks. Our total budget is $8,500.',
  },
];
