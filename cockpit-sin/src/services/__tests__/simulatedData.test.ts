import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { api } from '../api';
import { setDataMode, resetConnectionStateForTest } from '../connection';

describe('Simulated Data Mode across API client', () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    resetConnectionStateForTest();
    setDataMode('simulated');
    globalThis.fetch = vi.fn(() => {
      throw new Error('fetch não deve ser chamado em Modo Simulado');
    }) as unknown as typeof fetch;
  });

  afterEach(() => {
    resetConnectionStateForTest();
    globalThis.fetch = originalFetch;
    vi.restoreAllMocks();
  });

  it('serve geração, carga, rampa líquida, previsões e eventos sem chamar fetch', async () => {
    const health = await api.health();
    expect(health.status).toBe('healthy');

    const gen = await api.generation.observations({ subsystem: 'NE', technology: 'Eólica' });
    expect(gen.data.length).toBe(168);
    expect(gen.page.total).toBe(168);

    const load = await api.load.observations({ subsystem: 'NE' });
    expect(load.data.length).toBe(168);

    const net = await api.system.netRamp({ subsystem: 'NE' });
    expect(net.data.length).toBe(168);
    expect(net.quality.hours_with_load).toBe(168);

    const fcst = await api.forecasts.list({ subsystem: 'NE', horizon: '1h' });
    expect(fcst.length).toBeGreaterThan(20);
    expect(fcst[0].p50_mw).toBeGreaterThan(0);

    const ramps = await api.rampEvents.list({ subsystem: 'NE' });
    expect(ramps.length).toBeGreaterThan(0);

    const bottlenecks = await api.bottlenecks.list();
    expect(bottlenecks.length).toBeGreaterThan(0);

    const recs = await api.recommendations.list();
    expect(recs.length).toBeGreaterThan(0);

    const mpc = await api.recommendations.mpc();
    expect(mpc.length).toBe(24);
    expect(mpc[0].actions_json).toBeDefined();

    expect(globalThis.fetch).not.toHaveBeenCalled();
  });

  it('serve Gêmeo Digital, Topologia 7 Zonas, NZB 2050, Métricas Científicas e Mercado em modo simulado', async () => {
    const assets = await api.map.assets({ subsystem: 'NE' });
    expect(assets.assets.length).toBeGreaterThan(0);

    const lines = await api.map.transmission('NE');
    expect(lines.lines.length).toBeGreaterThan(0);

    const weather = await api.map.weather();
    expect(weather.points.length).toBeGreaterThan(0);

    const alerts = await api.map.rampAlerts();
    expect(alerts.alerts.length).toBeGreaterThan(0);

    const flows = await api.nzb.topology7ZonesFlows('NE');
    expect(flows.zonas_7_sin.length).toBe(7);
    expect(flows.interligacoes_8_corredores.length).toBe(8);

    const scenarios = await api.nzb.scenarios();
    expect(scenarios.scenarios.length).toBeGreaterThan(0);

    const params = await api.nzb.parameters('NZB10_EP');
    expect(params.effective_parameters_count).toBe(38);

    const stress = await api.nzb.stress('NZB10_EP', { subsystem: 'NE', year: 2050 });
    expect(stress.hourly_dispatch.length).toBe(24);
    expect(stress.solver_status).toBe('OPTIMAL');

    const tdr = await api.nzb.tdrComparison('NZB10_EP', { subsystem: 'NE', year: 2050 });
    expect(tdr.tdr_comparison.hybrid_opsda_12w).toBeDefined();

    const sci = await api.scientific.metrics();
    expect(sci.conditional_coverage_groups.length).toBeGreaterThan(0);

    const mktOverview = await api.market.overview('NE');
    expect(mktOverview.pld_latest.value_brl_mwh).toBeGreaterThan(0);

    const mktPrices = await api.market.prices('NE', 72);
    expect(mktPrices.pld_horario.series.length).toBe(72);

    const mktBess = await api.market.bessSimulation({ subsystem: 'NE' });
    expect(mktBess.simulation_24h.length).toBe(24);

    const mktPortfolios = await api.market.portfolios('NE');
    expect(mktPortfolios.contracts.length).toBeGreaterThan(0);

    const mktCalc = await api.market.retailMigrationCalc({
      distributor_code: 'ENEL_SP',
      consumption_mwh_month: 250,
    });
    expect(mktCalc.economia.economia_mensal_brl).toBeGreaterThan(0);

    const chatRes = await api.chat.stream([{ role: 'user', content: 'Explique a reserva conformal NZB 2050' }], {
      subsystem: 'NE',
    });
    expect(chatRes.ok).toBe(true);
    const reader = chatRes.body?.getReader();
    expect(reader).toBeDefined();
    const chunk = await reader!.read();
    const decoded = new TextDecoder().decode(chunk.value);
    expect(decoded).toContain('Modo Simulado');

    expect(globalThis.fetch).not.toHaveBeenCalled();
  });
});
