import { describe, it, expect, afterEach, vi } from 'vitest'
import { render, screen, cleanup } from '@testing-library/react'
import { KPIBar } from '../KPIBar'

vi.mock('../../../hooks/useApi', () => ({
  useRampEvents: () => ({
    data: [
      {
        event_type: 'UP',
        delta_power_mw: 1234.5,
        ramp_rate_mw_min: 20.6,
        severity: 'WARNING',
        start_time_utc: '2026-09-22T14:00:00',
        subsystem: 'NE',
      },
    ],
    loading: false,
    error: null,
    refetch: vi.fn(),
  }),
  useForecasts: () => ({ data: [], loading: false, error: null, refetch: vi.fn() }),
  useGenerationObservations: () => ({
    data: {
      data: [{ value_mwmed: 18500, source_timestamp: '2026-09-22 14:00:00' }],
      page: { total: 32856, limit: 2, offset: 0, has_more: false },
      series: {
        subsystem: 'NE',
        technology: 'Eolica',
        unit: 'MWmed',
        frequency: '1h',
        aggregation_level: 'subsystem_hourly',
        transform_version: 'ons-ne-wind-hourly-v1',
        source_time_basis: 'America/Sao_Paulo (UTC-3)',
      },
      quality: {
        complete_observations: 32000,
        incomplete_observations: 856,
        missing_components: 0,
        negative_components: 0,
        first_timestamp: null,
        last_timestamp: null,
      },
    },
    loading: false,
    error: null,
    refetch: vi.fn(),
  }),
  useLoadObservations: () => ({
    data: {
      data: [{ value_mwmed: 16400, source_timestamp: '2026-09-22 14:00:00' }],
      page: { total: 33048, limit: 24, offset: 0, has_more: false },
      series: {
        subsystem: 'NE',
        unit: 'MWmed',
        frequency: '1h',
        aggregation_level: 'subsystem_hourly',
        voltage_level: 'AT',
        consumer_class: 'total',
        transform_version: 'ons-load-hourly-v1',
        source_time_basis: 'America/Sao_Paulo',
      },
      quality: {
        complete_observations: 33000,
        incomplete_observations: 1048,
        missing_components: 0,
        negative_components: 0,
        first_timestamp: null,
        last_timestamp: null,
      },
    },
    loading: false,
    error: null,
    refetch: vi.fn(),
  }),
}))

describe('KPIBar', () => {
  afterEach(cleanup)

  it('renderiza a barra de indicadores com dados mockados', () => {
    render(<KPIBar />)
    expect(screen.getByRole('region', { name: 'Indicadores principais' })).toBeInTheDocument()
    expect(screen.getAllByText(/MW\/min/).length).toBeGreaterThan(0)
  })

  it('mostra o ultimo evento de rampa persistido', () => {
    render(<KPIBar />)
    // formatMW(1234.5, decimals=0) arredonda para 1.235 (pt-BR)
    expect(screen.getAllByText(/\+1[.,]235/).length).toBeGreaterThan(0)
  })

  it('exibe margem NE calculada de valores reais', () => {
    render(<KPIBar />)
    expect(screen.getByText(/\+2[.,]100 MW/)).toBeInTheDocument()
    expect(screen.getByText(/Margem NE/)).toBeInTheDocument()
  })

  it('estado vazio honesto quando dado ausente', () => {
    render(<KPIBar />)
    expect(screen.getByText(/S\u00e9rie observada/)).toBeInTheDocument()
    expect(screen.getByText(/Carga NE/)).toBeInTheDocument()
  })
})
