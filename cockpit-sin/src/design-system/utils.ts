/**
 * Utility Functions — Design System
 * Cockpit ONS-SIN
 */

import { type ClassValue, clsx } from 'clsx';

/**
 * Combina classnames com clsx (alternativa leve a classnames/twMerge)
 * Para Tailwind v4, não precisamos de twMerge pois não há conflitos de utilitários
 */
export function cn(...inputs: ClassValue[]) {
  return clsx(inputs);
}

/**
 * Formata valor em MW com separador de milhares pt-BR
 */
export function formatMW(value: number, options?: { sign?: boolean; decimals?: number }): string {
  const { sign = false, decimals = 0 } = options ?? {};
  const formatted = value.toLocaleString('pt-BR', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
  const prefix = sign && value > 0 ? '+' : '';
  return `${prefix}${formatted} MW`;
}

/**
 * Formata taxa de rampa MW/min
 */
export function formatMWMin(value: number, options?: { sign?: boolean; decimals?: number }): string {
  const { sign = false, decimals = 1 } = options ?? {};
  const formatted = value.toLocaleString('pt-BR', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
  const prefix = sign && value > 0 ? '+' : '';
  return `${prefix}${formatted} MW/min`;
}

/**
 * Formata frequência Hz
 */
export function formatHz(value: number, decimals = 2): string {
  return value.toLocaleString('pt-BR', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }) + ' Hz';
}

/**
 * Formata porcentagem
 */
export function formatPct(value: number, decimals = 1): string {
  return value.toLocaleString('pt-BR', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }) + '%';
}

/**
 * Formata timestamp para hora local (UTC-3)
 */
export function formatTimeLocal(isoString: string): string {
  return new Date(isoString).toLocaleTimeString('pt-BR', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
    timeZone: 'America/Sao_Paulo',
  });
}

/**
 * Formata timestamp para data/hora local
 */
export function formatDateTimeLocal(isoString: string): string {
  return new Date(isoString).toLocaleString('pt-BR', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    timeZone: 'America/Sao_Paulo',
  });
}

/**
 * Retorna cor semântica baseada na severidade
 */
export function getSeverityColor(severity: 'NOMINAL' | 'WARNING' | 'CRITICAL'): string {
  switch (severity) {
    case 'CRITICAL':
      return 'var(--color-semantic-critical)';
    case 'WARNING':
      return 'var(--color-semantic-warning)';
    case 'NOMINAL':
    default:
      return 'var(--color-semantic-nominal)';
  }
}

/**
 * Retorna cor do subsistema
 */
export function getSubsystemColor(subsystem: string): string {
  switch (subsystem) {
    case 'SE_CO':
      return 'var(--color-sub-se-co)';
    case 'NE':
      return 'var(--color-sub-ne)';
    case 'S':
      return 'var(--color-sub-s)';
    case 'N':
      return 'var(--color-sub-n)';
    default:
      return 'var(--color-text-muted)';
  }
}

/**
 * Retorna label curto do subsistema
 */
export function getSubsystemShortLabel(subsystem: string): string {
  switch (subsystem) {
    case 'SE_CO':
      return 'SE/CO';
    case 'NE':
      return 'NE';
    case 'S':
      return 'S';
    case 'N':
      return 'N';
    default:
      return 'ALL';
  }
}

/**
 * Debounce function
 */
export function debounce<T extends (...args: unknown[]) => unknown>(
  fn: T,
  delay: number
): (...args: Parameters<T>) => void {
  let timeoutId: ReturnType<typeof setTimeout>;
  return (...args: Parameters<T>) => {
    clearTimeout(timeoutId);
    timeoutId = setTimeout(() => fn(...args), delay);
  };
}

/**
 * Throttle function
 */
export function throttle<T extends (...args: unknown[]) => unknown>(
  fn: T,
  limit: number
): (...args: Parameters<T>) => void {
  let inThrottle = false;
  return (...args: Parameters<T>) => {
    if (!inThrottle) {
      fn(...args);
      inThrottle = true;
      setTimeout(() => (inThrottle = false), limit);
    }
  };
}

/**
 * Gera ID único simples
 */
export function generateId(prefix = 'id'): string {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}

/**
 * Clamp value between min and max
 */
export function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max);
}

/**
 * Linear interpolation
 */
export function lerp(start: number, end: number, factor: number): number {
  return start + (end - start) * factor;
}

/**
 * Map value from one range to another
 */
export function mapRange(
  value: number,
  inMin: number,
  inMax: number,
  outMin: number,
  outMax: number
): number {
  return outMin + ((value - inMin) / (inMax - inMin)) * (outMax - outMin);
}