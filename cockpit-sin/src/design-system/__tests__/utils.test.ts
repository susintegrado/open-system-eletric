import { describe, it, expect, vi } from 'vitest'
import {
  cn,
  formatMW,
  formatMWMin,
  formatHz,
  formatPct,
  getSeverityColor,
  getSubsystemColor,
  getSubsystemShortLabel,
  clamp,
  lerp,
  mapRange,
  generateId,
  debounce,
  throttle,
} from '../utils'

describe('design-system/utils — funções puras', () => {
  it('formatMW formata MW em pt-BR com sinal opcional', () => {
    expect(formatMW(1234.5)).toBe('1.235 MW')
    expect(formatMW(1234.5, { sign: true })).toBe('+1.235 MW')
    expect(formatMW(-500)).toBe('-500 MW')
    expect(formatMW(1234.5, { decimals: 2 })).toBe('1.234,50 MW')
  })

  it('formatMWMin formata taxa com 1 decimal por padrão', () => {
    expect(formatMWMin(104.12)).toBe('104,1 MW/min')
    expect(formatMWMin(-12.34)).toBe('-12,3 MW/min')
    expect(formatMWMin(33, { sign: true })).toBe('+33,0 MW/min')
  })

  it('formatHz e formatPct usam vírgula pt-BR', () => {
    expect(formatHz(59.82)).toBe('59,82 Hz')
    expect(formatHz(60, 3)).toBe('60,000 Hz')
    expect(formatPct(94.7)).toBe('94,7%')
  })

  it('cn combina classes', () => {
    expect(cn('a', false && 'b', null, 'c')).toBe('a c')
  })

  it('getSeverityColor mapeia severidades', () => {
    expect(getSeverityColor('CRITICAL')).toBe('var(--color-semantic-critical)')
    expect(getSeverityColor('WARNING')).toBe('var(--color-semantic-warning)')
    expect(getSeverityColor('NOMINAL')).toBe('var(--color-semantic-nominal)')
  })

  it('getSubsystemColor e getSubsystemShortLabel mapeiam subsistemas', () => {
    expect(getSubsystemColor('NE')).toBe('var(--color-sub-ne)')
    expect(getSubsystemColor('SE_CO')).toBe('var(--color-sub-se-co)')
    expect(getSubsystemColor('X')).toBe('var(--color-text-muted)')
    expect(getSubsystemShortLabel('SE_CO')).toBe('SE/CO')
    expect(getSubsystemShortLabel('X')).toBe('ALL')
  })

  it('clamp/lerp/mapRange matemática', () => {
    expect(clamp(15, 0, 10)).toBe(10)
    expect(clamp(-2, 0, 10)).toBe(0)
    expect(clamp(5, 0, 10)).toBe(5)
    expect(lerp(0, 10, 0.5)).toBe(5)
    expect(mapRange(50, 0, 100, 0, 10)).toBe(5)
  })

  it('generateId tem prefixo e é único', () => {
    const a = generateId('asset')
    const b = generateId('asset')
    expect(a.startsWith('asset-')).toBe(true)
    expect(a).not.toBe(b)
  })

  it('debounce atrasa a chamada', async () => {
    const fn = vi.fn()
    const debounced = debounce(fn, 50)
    debounced()
    debounced()
    expect(fn).not.toHaveBeenCalled()
    await new Promise((r) => setTimeout(r, 80))
    expect(fn).toHaveBeenCalledTimes(1)
  })

  it('throttle limita a frequência de chamadas', async () => {
    const fn = vi.fn()
    const throttled = throttle(fn, 50)
    throttled()
    throttled()
    expect(fn).toHaveBeenCalledTimes(1)
    await new Promise((r) => setTimeout(r, 70))
    expect(fn).toHaveBeenCalledTimes(1)
  })
})
