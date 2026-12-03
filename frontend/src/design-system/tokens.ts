/**
 * Quantara colour tokens (docs/UI_UX_SPEC.md §2.1). This module is the reference the CSS in
 * `styles.css` must match; `tokens.test.ts` enforces both the match and WCAG contrast.
 */
export const THEMES = ['light', 'dark'] as const
export type ThemeName = (typeof THEMES)[number]

export type TokenName =
  | 'bg'
  | 'surface'
  | 'surface-2'
  | 'border'
  | 'border-strong'
  | 'text'
  | 'text-muted'
  | 'text-subtle'
  | 'accent'
  | 'accent-hover'
  | 'accent-fg'
  | 'accent-weak'
  | 'positive'
  | 'negative'
  | 'warning'
  | 'info'
  | 'replay'
  | 'frame'
  | 'frame-2'
  | 'frame-fg'
  | 'frame-muted'
  | 'brass'
  | 'positive-weak'
  | 'negative-weak'
  | 'warning-weak'
  | 'ac-equity'
  | 'ac-bond'
  | 'ac-commodity'
  | 'ac-real-estate'
  | 'ac-crypto'
  | 'ac-cash'

export const tokens: Record<ThemeName, Record<TokenName, string>> = {
  light: {
    bg: '#F3EFE6',
    surface: '#FFFDF9',
    'surface-2': '#ECE7DB',
    border: '#DCD5C6',
    'border-strong': '#7C8196',
    text: '#0F1733',
    'text-muted': '#3A4058',
    'text-subtle': '#585D71',
    accent: '#2340B0',
    'accent-hover': '#172C86',
    'accent-fg': '#FBF8F1',
    'accent-weak': '#DDE3F5',
    positive: '#0B6B3A',
    negative: '#B3261E',
    warning: '#8A4B00',
    info: '#2D5BA6',
    replay: '#6B3FA0',
    'positive-weak': '#DCEFE2',
    'negative-weak': '#FBE1DC',
    'warning-weak': '#FAEBCB',
    'ac-equity': '#2440A8',
    'ac-bond': '#0F766E',
    'ac-commodity': '#A16207',
    'ac-real-estate': '#7C3AED',
    'ac-crypto': '#C2410C',
    'ac-cash': '#6B665C',
    frame: '#0F1838',
    'frame-2': '#1A2550',
    'frame-fg': '#EEE9DC',
    'frame-muted': '#A9B1D0',
    brass: '#D9AA57',
  },
  dark: {
    bg: '#0A1128',
    surface: '#10193A',
    'surface-2': '#16214A',
    border: '#253263',
    'border-strong': '#6E7BAE',
    text: '#EFE9DB',
    'text-muted': '#C6CEEA',
    'text-subtle': '#A6B0D6',
    accent: '#A4B6F7',
    'accent-hover': '#C0CDF9',
    'accent-fg': '#0C1650',
    'accent-weak': '#1F2C66',
    positive: '#6FD39B',
    negative: '#FF968A',
    warning: '#F2C25A',
    info: '#93B2F5',
    replay: '#C6A8F5',
    'positive-weak': '#173A2E',
    'negative-weak': '#3D2330',
    'warning-weak': '#3A2F12',
    'ac-equity': '#93A9F0',
    'ac-bond': '#5EC8BE',
    'ac-commodity': '#E8B44C',
    'ac-real-estate': '#B79CF5',
    'ac-crypto': '#F59A5B',
    'ac-cash': '#B8B2A7',
    frame: '#050917',
    'frame-2': '#111A38',
    'frame-fg': '#EDE7D8',
    'frame-muted': '#9CA6CB',
    brass: '#E6B862',
  },
}

/** Pairs that must reach WCAG 2.2 AA: [foreground, background, minimum ratio]. */
export const CONTRAST_REQUIREMENTS: ReadonlyArray<[TokenName, TokenName, number]> = [
  ...(['bg', 'surface', 'surface-2'] as const).flatMap(
    (bg) =>
      [
        ['text', bg, 4.5],
        ['text-muted', bg, 4.5],
        ['text-subtle', bg, 4.5],
        ['accent', bg, 4.5],
        ['positive', bg, 4.5],
        ['negative', bg, 4.5],
        ['warning', bg, 4.5],
        ['info', bg, 4.5],
        ['replay', bg, 4.5],
      ] as Array<[TokenName, TokenName, number]>,
  ),
  ['accent-fg', 'accent', 4.5],
  ['accent-fg', 'accent-hover', 4.5],
  ['text', 'accent-weak', 4.5],
  ['accent', 'accent-weak', 4.5],
  ['border-strong', 'surface', 3], // form-control boundaries (WCAG 1.4.11)
  // The navy frame (rail and header) carries its own text colours.
  ['frame-fg', 'frame', 4.5],
  ['frame-muted', 'frame', 4.5],
  ['frame-fg', 'frame-2', 4.5],
  ['frame-muted', 'frame-2', 4.5],
  ['brass', 'frame', 3],
  ['brass', 'frame-2', 3],
  ['positive', 'positive-weak', 4.5], // change chips: text on their tinted background
  ['negative', 'negative-weak', 4.5],
  ['warning', 'warning-weak', 4.5],
  // Asset-class marks are graphics next to text labels (WCAG 1.4.11: 3:1)
  ...(['bg', 'surface', 'surface-2'] as const).flatMap(
    (bg) =>
      (['ac-equity', 'ac-bond', 'ac-commodity', 'ac-real-estate', 'ac-crypto', 'ac-cash'] as const).map(
        (ac) => [ac, bg, 3],
      ) as Array<[TokenName, TokenName, number]>,
  ),
]

function channel(c: number): number {
  const s = c / 255
  return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
}

export function relativeLuminance(hex: string): number {
  const m = /^#([0-9a-f]{6})$/i.exec(hex)
  if (!m?.[1]) throw new Error(`not a #RRGGBB colour: ${hex}`)
  const n = Number.parseInt(m[1], 16)
  const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map(channel) as [number, number, number]
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

export function contrastRatio(a: string, b: string): number {
  const [hi, lo] = [relativeLuminance(a), relativeLuminance(b)].sort((x, y) => y - x) as [number, number]
  return (hi + 0.05) / (lo + 0.05)
}
