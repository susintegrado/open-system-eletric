/**
 * Design System Tokens — Cockpit ONS-SIN v2.0
 * Paleta ISA-101 / WCAG AA — Separação estrita: Marca/Interação | Semânticas | Subsistemas
 */

export const colors = {
  // ===== SUPERFÍCIES (escala de profundidade) =====
  surface: {
    canvas:      '#0B1220',  // Fundo raiz da aplicação
    surface:     '#121B2D',  /* Header, Sidebar, containers principais */
    raised:      '#1A2539',  /* Cards, painéis, inputs, item ativo */
    hover:       '#233149',  /* Hover sobre raised (visível: 1.18:1) */
    active:      '#2A3A52',  /* Item ativo/pressed */
  },

  // ===== BORDAS =====
  border: {
    subtle:    '#26334A',  /* Divisores internos */
    default:   '#34435E',  /* Contorno de cards */
    input:     '#5A6A85',  /* Inputs, controles (3.1–3.4:1 ✅) */
    strong:    '#4A5D7A',  /* Foco, item ativo */
  },

  // ===== TEXTO (WCAG AA ✅) =====
  text: {
    primary:   '#F1F5F9',  /* 17.1:1 canvas, 15.7:1 surface, 14.0:1 raised */
    secondary: '#B6C2D3',  /* 10.4:1 canvas, 9.5:1 surface, 8.5:1 raised */
    tertiary:  '#8D9BB0',  /* 6.6:1 canvas ✅ — substitui muted */
    inverse:   '#0A0E17',  /* Texto sobre cores semânticas */
  },

  // ===== SEMÂNTICAS (uso restrito: alertas, rampas, falhas) =====
  semantic: {
    critical: '#F87171',  /* Rampa DOWN crítica, ERAC disparado, blackout — 5.55:1 sobre raised ✅ */
    warning:  '#FBBF24',  /* Rampa UP warning, curtailment, latência — 9.20:1 ✅ */
    nominal:  '#34D399',  /* Operação normal, reserva disponível, OK — 7.99:1 ✅ */
    info:     '#7DD3FC',  /* Info pipeline, status Hermes OK, frequência — 9.21:1 ✅ */
  },

  // ===== SUBSISTEMAS (Proposta A — NE magenta) =====
  subsystem: {
    se_co: '#60A5FA',  /* SE/CO — Azul claro (distinto de info) */
    ne:    '#F0ABFC',  /* NE — Magenta (elimina confusão com warning) */
    s:     '#A78BFA',  /* Sul — Violeta */
    n:     '#2DD4BF',  /* Norte — Turquesa */
  },

  // ===== MARCA / INTERAÇÃO (nova) =====
  brand: {
    accent:       '#7B93FF',  /* Índigo SIN — item ativo, botão primário, foco, links, logo */
    accentHover:  '#93A8FF',
    accentRing:   'rgba(123, 147, 255, 0.4)',
  },

  // ===== ESTADOS INTERATIVOS =====
  interactive: {
    focus:       '#7B93FF',
    focusRing:   'rgba(123, 147, 255, 0.4)',
    disabled:    '#4A5D7A',
    disabledBg:  '#1A2539',
  },

  // ===== OVERLAYS / SLIDE-IN =====
  overlay: {
    backdrop: 'rgba(11, 18, 32, 0.7)',
    panelBg:  '#121B2D',
  },
} as const;

// ===== ESPAÇAMENTO (base-4) =====
export const spacing = {
  base: 4,
  scale: {
    0: 0,
    1: 4,
    2: 8,
    3: 12,
    4: 16,
    5: 24,
    6: 32,
    8: 48,
    10: 64,
    12: 96,
  },
  // Aliases semânticos
  xs: 4,
  sm: 8,
  md: 16,
  lg: 24,
  xl: 32,
  '2xl': 48,
  '3xl': 64,
} as const;

// ===== TIPOGRAFIA =====
export const typography = {
  fontFamilies: {
    ui:     "'Inter', system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
    mono:   "'JetBrains Mono', 'Fira Code', 'Consolas', monospace",
    display: "'Inter', system-ui, -apple-system, sans-serif",
  },
  fontSizes: {
    xs:       '0.6875rem',  // 11px — labels, badges (era 10px → 11px WCAG)
    sm:       '0.75rem',    // 12px — metadata, timestamps
    base:     '0.875rem',   // 14px — body text
    lg:       '1rem',       // 16px — emphasized
    xl:       '1.125rem',   // 18px — KPI values
    '2xl':    '1.5rem',     // 24px — Display KPI critical
    '3xl':    '2rem',       // 32px — Hero numbers
  },
  fontWeights: {
    normal:   400,
    medium:   500,
    semibold: 600,
    bold:     700,
  },
  lineHeights: {
    tight:    1.1,
    normal:   1.5,
    relaxed:  1.75,
  },
  letterSpacing: {
    tight:   '-0.02em',
    normal:  '0',
    wide:    '0.02em',
    wider:   '0.1em',  // Uppercase labels
  },
} as const;

// ===== MOTION =====
export const motion = {
  durations: {
    fast:   '80ms',      // Hover, focus, toggle, button press
    normal: '150ms',     // Slide-in panel, tab switch, accordion
    slow:   '300ms',     // Map layer transitions, page transitions
  },
  easings: {
    standard:    'cubic-bezier(0.2, 0, 0, 1)',
    accelerate:  'cubic-bezier(0.4, 0, 1, 1)',
    decelerate:  'cubic-bezier(0, 0, 0.2, 1)',
    spring:      'cubic-bezier(0.34, 1.56, 0.64, 1)',
  },
} as const;

// ===== Z-INDEX =====
export const zIndex = {
  base:      0,
  header:    100,
  sidebar:   80,
  main:      10,
  slidein:   200,
  modal:     300,
  tooltip:   400,
  toast:     500,
} as const;

// ===== BREAKPOINTS =====
export const breakpoints = {
  sm:   '640px',
  md:   '768px',
  lg:   '1024px',
  xl:   '1280px',
  '2xl': '1536px',
} as const;

// ===== LAYOUT =====
export const layout = {
  headerHeight:      '48px',
  kpiBarHeight:      '56px',
  sidebarWidth: {
    collapsed:  '56px',
    expanded:   '240px',
  },
  slideInWidth:      '320px',
  timeSliderHeight:  '40px',
  chartMinHeight:    '400px',
} as const;

// ===== BORDER RADIUS =====
export const borderRadius = {
  none: '0',
  sm:   '4px',
  md:   '8px',
  lg:   '12px',
  xl:   '16px',
  full: '9999px',
} as const;

// ===== SHADOWS =====
export const shadows = {
  sm:   '0 1px 2px 0 rgba(0, 0, 0, 0.3)',
  md:   '0 4px 6px -1px rgba(0, 0, 0, 0.4), 0 2px 4px -2px rgba(0, 0, 0, 0.3)',
  lg:   '0 10px 15px -3px rgba(0, 0, 0, 0.4), 0 4px 6px -4px rgba(0, 0, 0, 0.3)',
  xl:   '0 20px 25px -5px rgba(0, 0, 0, 0.5), 0 8px 10px -6px rgba(0, 0, 0, 0.4)',
  focus:    '0 0 0 2px rgba(123, 147, 255, 0.4)',
  slideIn:  '0 -4px 20px -4px rgba(0, 0, 0, 0.5), 0 0 0 1px #34435E',
} as const;

// ===== TYPE EXPORTS =====
export type SurfaceKey    = keyof typeof colors.surface;
export type BorderKey     = keyof typeof colors.border;
export type TextKey       = keyof typeof colors.text;
export type SemanticKey   = keyof typeof colors.semantic;
export type SubsystemKey  = keyof typeof colors.subsystem;
export type BrandKey      = keyof typeof colors.brand;
export type InteractiveKey= keyof typeof colors.interactive;
export type OverlayKey    = keyof typeof colors.overlay;
export type SpacingScale  = keyof typeof spacing.scale;
export type FontSize      = keyof typeof typography.fontSizes;
export type FontWeight    = keyof typeof typography.fontWeights;
export type Duration      = keyof typeof motion.durations;
export type Easing        = keyof typeof motion.easings;
export type ZIndexLayer   = keyof typeof zIndex;
export type Breakpoint    = keyof typeof breakpoints;
export type BorderRadius  = keyof typeof borderRadius;
export type Shadow        = keyof typeof shadows;
