export type ThemeId = 'neon-galaxy' | 'cyber-mint' | 'solar-flare';
export type VibeId = ThemeId;

export const DEFAULT_THEME_ID: ThemeId = 'neon-galaxy';
export const THEME_STORAGE_KEY = 'briefready_theme_v1';

export interface ThemeDefinition {
  id: ThemeId;
  label: string;
  tagline: string;
  swatches: {
    bg: string;
    secondary: string;
    card: string;
    primary: string;
    secondaryAccent: string;
  };
  heroSectionClass: string;
  eyebrowStyle: string;
  titleGradientClass: string;
  subtitleClass: string;
  chipClass: string;
  cardClass: string;
  stepBadgeClass: string;
  featureTitleClass: string;
  primaryBtnClass: string;
  ringGlowClass: string;
}

export const THEMES: Record<ThemeId, ThemeDefinition> = {
  'neon-galaxy': {
    id: 'neon-galaxy',
    label: 'Neon Galaxy',
    tagline: 'Cosmic purple, violet & magenta',
    swatches: {
      bg: '#100B2D',
      secondary: '#1C1244',
      card: '#24164A',
      primary: '#8B5CF6',
      secondaryAccent: '#EC4899',
    },
    heroSectionClass: 'theme-hero-neon-galaxy text-[#F5F3FF]',
    eyebrowStyle: 'text-[#C4B5FD]',
    titleGradientClass:
      'bg-gradient-to-r from-[#EC4899] via-[#A855F7] to-[#8B5CF6] bg-clip-text text-transparent',
    subtitleClass: 'text-[#D8D0F0]',
    chipClass:
      'border border-[#8B5CF6]/55 bg-[#1C1244]/80 text-[#EDE9FE] shadow-[0_0_16px_rgba(139,92,246,0.22)]',
    cardClass:
      'rounded-2xl border border-[#8B5CF6]/35 bg-[#24164A]/88 backdrop-blur-md shadow-[0_8px_28px_rgba(16,11,45,0.65)] hover:border-[#EC4899]/65 hover:shadow-[0_0_24px_rgba(139,92,246,0.32)]',
    stepBadgeClass:
      'bg-gradient-to-br from-[#EC4899] to-[#8B5CF6] text-white shadow-[0_0_16px_rgba(236,72,153,0.45)]',
    featureTitleClass: 'text-[#EC4899]',
    primaryBtnClass:
      'bg-gradient-to-r from-[#EC4899] to-[#8B5CF6] text-white shadow-[0_4px_20px_rgba(139,92,246,0.38)] hover:shadow-[0_0_26px_rgba(236,72,153,0.55)] hover:brightness-110',
    ringGlowClass:
      'p-[3px] rounded-full bg-gradient-to-tr from-[#EC4899] via-[#8B5CF6] to-[#C084FC] shadow-[0_0_42px_rgba(139,92,246,0.42),0_0_72px_rgba(236,72,153,0.24)]',
  },
  'cyber-mint': {
    id: 'cyber-mint',
    label: 'Cyber Mint',
    tagline: 'Midnight teal, neon mint & cyan',
    swatches: {
      bg: '#031B25',
      secondary: '#082E38',
      card: '#10434B',
      primary: '#2CF7C8',
      secondaryAccent: '#22D3EE',
    },
    heroSectionClass: 'theme-hero-cyber-mint text-[#ECFEFF]',
    eyebrowStyle: 'text-[#2CF7C8]',
    titleGradientClass:
      'bg-gradient-to-r from-[#2CF7C8] via-[#22D3EE] to-[#67E8F9] bg-clip-text text-transparent',
    subtitleClass: 'text-[#BFEBF2]',
    chipClass:
      'border border-[#2CF7C8]/50 bg-[#082E38]/85 text-[#CCFBF1] shadow-[0_0_16px_rgba(44,247,200,0.18)]',
    cardClass:
      'rounded-2xl border border-[#2CF7C8]/30 bg-[#10434B]/88 backdrop-blur-md shadow-[0_8px_28px_rgba(3,27,37,0.65)] hover:border-[#2CF7C8]/70 hover:shadow-[0_0_24px_rgba(44,247,200,0.28)]',
    stepBadgeClass:
      'bg-gradient-to-br from-[#2CF7C8] to-[#22D3EE] text-[#031B25] shadow-[0_0_16px_rgba(44,247,200,0.45)]',
    featureTitleClass: 'text-[#2CF7C8]',
    primaryBtnClass:
      'bg-gradient-to-r from-[#2CF7C8] to-[#22D3EE] text-[#031B25] font-bold shadow-[0_4px_20px_rgba(34,211,238,0.35)] hover:shadow-[0_0_26px_rgba(44,247,200,0.52)] hover:brightness-105',
    ringGlowClass:
      'p-[3px] rounded-full bg-gradient-to-tr from-[#2CF7C8] via-[#22D3EE] to-[#0EA5E9] shadow-[0_0_42px_rgba(44,247,200,0.36),0_0_72px_rgba(34,211,238,0.22)]',
  },
  'solar-flare': {
    id: 'solar-flare',
    label: 'Solar Flare',
    tagline: 'Deep burgundy, orange & coral',
    swatches: {
      bg: '#210D19',
      secondary: '#381526',
      card: '#52253A',
      primary: '#FF754A',
      secondaryAccent: '#FF9C65',
    },
    heroSectionClass: 'theme-hero-solar-flare text-[#FFF5F2]',
    eyebrowStyle: 'text-[#FF9C65]',
    titleGradientClass:
      'bg-gradient-to-r from-[#FF754A] via-[#FF9C65] to-[#FDBA74] bg-clip-text text-transparent',
    subtitleClass: 'text-[#F3D2DF]',
    chipClass:
      'border border-[#FF754A]/50 bg-[#381526]/85 text-[#FFEDD5] shadow-[0_0_16px_rgba(255,117,74,0.2)]',
    cardClass:
      'rounded-2xl border border-[#FF754A]/35 bg-[#52253A]/88 backdrop-blur-md shadow-[0_8px_28px_rgba(33,13,25,0.65)] hover:border-[#FF9C65]/70 hover:shadow-[0_0_24px_rgba(255,117,74,0.32)]',
    stepBadgeClass:
      'bg-gradient-to-br from-[#FF754A] to-[#FF9C65] text-[#210D19] shadow-[0_0_16px_rgba(255,117,74,0.45)]',
    featureTitleClass: 'text-[#FF9C65]',
    primaryBtnClass:
      'bg-gradient-to-r from-[#FF754A] to-[#FF9C65] text-[#210D19] font-bold shadow-[0_4px_20px_rgba(255,117,74,0.38)] hover:shadow-[0_0_26px_rgba(255,156,101,0.55)] hover:brightness-105',
    ringGlowClass:
      'p-[3px] rounded-full bg-gradient-to-tr from-[#FF754A] via-[#FF9C65] to-[#F43F5E] shadow-[0_0_42px_rgba(255,117,74,0.4),0_0_72px_rgba(255,156,101,0.24)]',
  },
};

export const THEME_LIST: ThemeDefinition[] = [
  THEMES['neon-galaxy'],
  THEMES['cyber-mint'],
  THEMES['solar-flare'],
];

export const VIBES = THEMES;

export function isValidThemeId(value: string | null | undefined): value is ThemeId {
  return value === 'neon-galaxy' || value === 'cyber-mint' || value === 'solar-flare';
}

export function loadSavedTheme(): ThemeId {
  try {
    const saved = window.localStorage.getItem(THEME_STORAGE_KEY);
    if (isValidThemeId(saved)) return saved;
  } catch {
    // Ignore storage access errors
  }
  return DEFAULT_THEME_ID;
}
