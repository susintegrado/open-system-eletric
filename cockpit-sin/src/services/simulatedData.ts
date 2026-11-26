/**
 * Motor de Dados Simulados (Modo Offline / Demonstração)
 * Cockpit ONS-SIN
 *
 * Fornece séries horárias, previsões probabilísticas P10/P50/P90, eventos de rampa OpSDA,
 * topologia 7 zonas SIN, cenários NZB 2050, recomendações MPC/HiGHS, mapa geoespacial,
 * chat Hermes em streaming SSE e módulo de Mercado quando o usuário seleciona "Dados Simulados"
 * ou quando o servidor local da máquina está offline.
 */

import type {
  GenerationObservation,
  GenerationObservationsResponse,
  LoadObservation,
  LoadObservationsResponse,
  NetRampPoint,
  NetRampResponse,
} from './api';

// ============================================================================
// Helpers determinísticos e perfis realistas por subsistema (base ONS-SIN)
// ============================================================================

const SUBSYSTEM_SCALES: Record<
  string,
  { wind: number; solar: number; hydro: number; load: number; pldBase: number; earPct: number }
> = {
  NE: { wind: 16200, solar: 6400, hydro: 5200, load: 14600, pldBase: 118.4, earPct: 68.4 },
  SE: { wind: 420, solar: 11800, hydro: 31500, load: 46800, pldBase: 142.8, earPct: 62.1 },
  SE_CO: { wind: 420, solar: 11800, hydro: 31500, load: 46800, pldBase: 142.8, earPct: 62.1 },
  S: { wind: 2150, solar: 2800, hydro: 11200, load: 13800, pldBase: 136.5, earPct: 74.2 },
  N: { wind: 520, solar: 1150, hydro: 12400, load: 7400, pldBase: 112.9, earPct: 79.5 },
  ALL: { wind: 19290, solar: 22150, hydro: 60300, load: 82600, pldBase: 132.6, earPct: 66.8 },
};

function normSub(subsystem?: string | null): string {
  const s = (subsystem || 'NE').toUpperCase();
  if (s === 'SE_CO') return 'SE_CO';
  if (s === 'SE') return 'SE';
  if (s === 'S' || s === 'N' || s === 'NE' || s === 'ALL') return s;
  return 'NE';
}

function getScale(subsystem?: string | null) {
  return SUBSYSTEM_SCALES[normSub(subsystem)] ?? SUBSYSTEM_SCALES.NE;
}

function pad2(n: number): string {
  return String(n).padStart(2, '0');
}

function formatSourceTimestamp(date: Date): string {
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())} ${pad2(date.getHours())}:00:00`;
}

function formatIsoUtc(date: Date): string {
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}T${pad2(date.getHours())}:00:00`;
}

/**
 * Gera 168 horas (7 dias) ancoradas em uma janela de demonstração consistente.
 */
function buildHourlyTimeline(hours = 168): Date[] {
  const base = new Date(2026, 8, 15, 23, 0, 0, 0); // 2026-09-15 23:00 BRT (holdout)
  const list: Date[] = [];
  for (let i = hours - 1; i >= 0; i--) {
    list.push(new Date(base.getTime() - i * 3600 * 1000));
  }
  return list;
}

const TIMELINE_168H = buildHourlyTimeline(168);

function computeHourlyValues(sub: string, index: number, hour: number) {
  const scale = getScale(sub);
  const dayWave = Math.sin((2 * Math.PI * (index - 6)) / 24);
  const multiDay = Math.sin((2 * Math.PI * index) / 72) * 0.14;
  const microNoise = Math.sin(index * 1.73) * 0.045 + Math.cos(index * 0.61) * 0.035;

  // Rampa severa simulada nas últimas 48h para visualização clara (horários 140..146 e 158..162)
  const rampDip1 = index >= 140 && index <= 145 ? -0.26 * Math.sin(((index - 139) / 6) * Math.PI) : 0;
  const rampSurge = index >= 156 && index <= 161 ? 0.18 * Math.sin(((index - 155) / 6) * Math.PI) : 0;

  // Vento: mais forte à noite/madrugada no NE, cai no início da tarde
  const windFactor = Math.max(0.22, 0.72 - 0.19 * Math.sin((2 * Math.PI * (hour - 9)) / 24) + multiDay + microNoise + rampDip1 + rampSurge);
  const wind = Number((scale.wind * windFactor).toFixed(2));

  // Solar: curva senoidal entre 06h e 18h com nuvem convectiva em alguns dias
  const cloudFactor = index % 48 >= 34 && index % 48 <= 37 ? 0.68 : 1.0;
  const solarRaw = hour >= 6 && hour <= 18 ? Math.sin(((hour - 6) / 12) * Math.PI) : 0;
  const solar = Number((scale.solar * Math.max(0, solarRaw * (0.9 + microNoise) * cloudFactor)).toFixed(2));

  // Hídrica: compensa parcialmente a curva do pato no fim de tarde (17h-21h)
  const eveningBoost = hour >= 17 && hour <= 21 ? 0.16 : 0;
  const hydroFactor = Math.max(0.45, 0.76 + eveningBoost - 0.08 * solarRaw + microNoise * 0.5);
  const hydro = Number((scale.hydro * hydroFactor).toFixed(2));

  // Carga: vale madrugada (03h-05h), pico vespertino/noturno (18h-21h)
  const loadPeak = hour >= 18 && hour <= 21 ? 0.15 : hour >= 1 && hour <= 5 ? -0.18 : 0.02 * dayWave;
  const loadFactor = Math.max(0.65, 0.88 + loadPeak + microNoise * 0.35);
  const load = Number((scale.load * loadFactor).toFixed(2));

  const net = Number((wind + solar + hydro - load).toFixed(2));
  return { wind, solar, hydro, load, net };
}

function buildGenerationObservations(params: URLSearchParams): GenerationObservationsResponse {
  const subsystem = normSub(params.get('subsystem') || 'NE');
  const technology = params.get('technology') || 'Eólica';
  const start = params.get('start');
  const end = params.get('end');
  const limit = Math.min(20000, Math.max(1, Number(params.get('limit') || 20000)));
  const offset = Math.max(0, Number(params.get('offset') || 0));

  let rows: GenerationObservation[] = TIMELINE_168H.map((dt, idx) => {
    const vals = computeHourlyValues(subsystem, idx, dt.getHours());
    const rawVal =
      technology === 'Solar fotovoltaica'
        ? vals.solar
        : technology === 'Hidrelétrica'
          ? vals.hydro
          : vals.wind;

    // 2 pontos de auditoria simulados para enriquecer o painel de qualidade
    const isFlaggedNegative = idx === 72 && technology === 'Solar fotovoltaica';
    const isFlaggedIncomplete = idx === 110;
    return {
      source_timestamp: formatSourceTimestamp(dt),
      value_mwmed: isFlaggedIncomplete ? null : rawVal,
      quality_status: isFlaggedIncomplete ? 'incomplete' : 'complete',
      quality_flags: isFlaggedIncomplete
        ? ['component_missing_simulated']
        : isFlaggedNegative
          ? ['aux_consumption_negative_component']
          : [],
      source_component_count: subsystem === 'NE' ? 148 : 96,
      missing_component_count: isFlaggedIncomplete ? 2 : 0,
      negative_component_count: isFlaggedNegative ? 1 : 0,
      source_filename: `SIMULADO_ONS_GERACAO_${subsystem}_2026_09.parquet`,
      source_time_basis: 'America/Sao_Paulo (UTC-3 · Modo Simulado)',
    };
  });

  if (start) {
    const cleanStart = start.replace('T', ' ').slice(0, 19);
    rows = rows.filter((r) => r.source_timestamp >= cleanStart);
  }
  if (end) {
    const cleanEnd = end.replace('T', ' ').slice(0, 19);
    rows = rows.filter((r) => r.source_timestamp <= cleanEnd);
  }

  const total = rows.length;
  const sliced = rows.slice(offset, offset + limit);
  const complete = rows.filter((r) => r.quality_status === 'complete').length;
  const incomplete = total - complete;
  const missingComp = rows.reduce((acc, r) => acc + r.missing_component_count, 0);
  const negComp = rows.reduce((acc, r) => acc + r.negative_component_count, 0);

  return {
    data: sliced,
    page: { total, limit, offset, has_more: offset + sliced.length < total },
    series: {
      subsystem,
      technology,
      unit: 'MWmed',
      frequency: '1h',
      aggregation_level: 'subsystem_hourly',
      transform_version: 'simulated-holdout-v2.0',
      source_time_basis: 'America/Sao_Paulo (UTC-3 · Simulado)',
    },
    quality: {
      complete_observations: complete,
      incomplete_observations: incomplete,
      missing_components: missingComp,
      negative_components: negComp,
      first_timestamp: rows[0]?.source_timestamp ?? null,
      last_timestamp: rows[rows.length - 1]?.source_timestamp ?? null,
    },
  };
}

function buildLoadObservations(params: URLSearchParams): LoadObservationsResponse {
  const subsystem = normSub(params.get('subsystem') || 'NE');
  const start = params.get('start');
  const end = params.get('end');
  const limit = Math.min(20000, Math.max(1, Number(params.get('limit') || 20000)));
  const offset = Math.max(0, Number(params.get('offset') || 0));

  let rows: LoadObservation[] = TIMELINE_168H.map((dt, idx) => {
    const vals = computeHourlyValues(subsystem, idx, dt.getHours());
    return {
      source_timestamp: formatSourceTimestamp(dt),
      value_mwmed: vals.load,
      quality_status: 'complete',
      quality_flags: [],
      source_component_count: 1,
      missing_component_count: 0,
      negative_component_count: 0,
      source_filename: `SIMULADO_ONS_CARGA_${subsystem}_2026_09.parquet`,
      source_time_basis: 'America/Sao_Paulo (UTC-3 · Simulado)',
    };
  });

  if (start) {
    const cleanStart = start.replace('T', ' ').slice(0, 19);
    rows = rows.filter((r) => r.source_timestamp >= cleanStart);
  }
  if (end) {
    const cleanEnd = end.replace('T', ' ').slice(0, 19);
    rows = rows.filter((r) => r.source_timestamp <= cleanEnd);
  }

  const total = rows.length;
  const sliced = rows.slice(offset, offset + limit);

  return {
    data: sliced,
    page: { total, limit, offset, has_more: offset + sliced.length < total },
    series: {
      subsystem,
      unit: 'MWmed',
      frequency: '1h',
      aggregation_level: 'subsystem_hourly',
      voltage_level: 'AT',
      consumer_class: 'total',
      transform_version: 'simulated-load-v2.0',
      source_time_basis: 'America/Sao_Paulo (UTC-3 · Simulado)',
    },
    quality: {
      complete_observations: total,
      incomplete_observations: 0,
      missing_components: 0,
      negative_components: 0,
      first_timestamp: rows[0]?.source_timestamp ?? null,
      last_timestamp: rows[rows.length - 1]?.source_timestamp ?? null,
    },
  };
}

function buildNetRamp(params: URLSearchParams): NetRampResponse {
  const subsystem = normSub(params.get('subsystem') || 'NE');
  const start = params.get('start');
  const end = params.get('end');
  const limit = Math.min(20000, Math.max(1, Number(params.get('limit') || 20000)));

  let data: NetRampPoint[] = TIMELINE_168H.map((dt, idx) => {
    const vals = computeHourlyValues(subsystem, idx, dt.getHours());
    return {
      source_timestamp: formatSourceTimestamp(dt),
      wind_mwmed: vals.wind,
      solar_mwmed: vals.solar,
      hydro_mwmed: vals.hydro,
      load_mwmed: vals.load,
      net_mwmed: vals.net,
    };
  });

  if (start) {
    const cleanStart = start.replace('T', ' ').slice(0, 19);
    data = data.filter((r) => r.source_timestamp >= cleanStart);
  }
  if (end) {
    const cleanEnd = end.replace('T', ' ').slice(0, 19);
    data = data.filter((r) => r.source_timestamp <= cleanEnd);
  }

  data = data.slice(-limit);
  return {
    data,
    page: { total: data.length, limit, offset: 0, has_more: false },
    series: {
      subsystem,
      unit: 'MWmed',
      frequency: '1h',
      net_formula: 'net = (eólica + solar + hídrica) - carga (simulado)',
      sources: ['wind', 'solar', 'hydro'],
    },
    quality: {
      hours_returned: data.length,
      hours_with_load: data.length,
      hours_missing_load: 0,
    },
  };
}

function buildForecasts(params: URLSearchParams) {
  const subsystem = normSub(params.get('subsystem') || 'NE');
  const horizon = params.get('horizon') || '1h';
  const limit = Math.min(500, Math.max(1, Number(params.get('limit') || 72)));
  const slice = TIMELINE_168H.slice(-Math.min(72, limit));

  return slice.map((dt, i) => {
    const idx = TIMELINE_168H.length - slice.length + i;
    const vals = computeHourlyValues(subsystem, idx, dt.getHours());
    const observed = vals.wind;
    const bandHalf = Math.round(observed * (idx >= 140 && idx <= 145 ? 0.14 : 0.085));
    const p50 = Number((observed + Math.sin(idx * 0.9) * 260).toFixed(1));
    const p10 = Number(Math.max(0, p50 - bandHalf).toFixed(1));
    const p90 = Number((p50 + bandHalf).toFixed(1));

    const isCriticalDown = idx === 142 || idx === 143;
    const isWarnUp = idx === 158;

    return {
      id: `SIM-FCST-${subsystem}-${idx}`,
      subsystem,
      horizon,
      model: 'lightgbm_quantile',
      timestamp_utc: formatIsoUtc(dt),
      p10_mw: p10,
      p50_mw: p50,
      p90_mw: p90,
      observed_mw: observed,
      real_mw: observed,
      patchtst_mw: Number((p50 + Math.cos(idx * 0.7) * 180).toFixed(1)),
      informer_mw: Number((p50 - Math.sin(idx * 0.5) * 240).toFixed(1)),
      lightgbm_mw: p50,
      xgboost_mw: Number((p50 + Math.sin(idx * 1.1) * 210).toFixed(1)),
      sarimax_mw: Number((p50 - Math.cos(idx * 0.4) * 320).toFixed(1)),
      ramp_detected: isCriticalDown || isWarnUp,
      ramp_type: isCriticalDown ? 'RAMP_DOWN' : isWarnUp ? 'RAMP_UP' : undefined,
      ramp_severity: isCriticalDown ? 'CRITICAL' : isWarnUp ? 'WARNING' : 'NOMINAL',
      quantile_loss: 0.029,
      metadata: { simulated: true, conformal_q: 3.00027 },
    };
  });
}

function buildRampEvents(params: URLSearchParams) {
  const subsystemFilter = params.get('subsystem');
  const severityFilter = params.get('severity');
  const limit = Number(params.get('limit') || 50);

  const ts = (idx: number) => formatSourceTimestamp(TIMELINE_168H[Math.min(TIMELINE_168H.length - 1, Math.max(0, idx))]);

  const allEvents = [
    {
      id: 'SIM-RAMP-001',
      event_id: 'SIM-RAMP-001',
      subsystem: 'NE',
      asset_id: 'NE_WIND_AGG',
      event_type: 'DOWN',
      direction: 'DOWN',
      severity: 'CRITICAL',
      start_time_utc: ts(140),
      end_time_utc: ts(144),
      delta_power_mw: -2840.5,
      ramp_mw: -2840.5,
      ramp_rate_mw_min: -47.3,
      primary_driver: 'Queda simultânea de vento alísio + rampa solar vespertina (Duck Curve)',
      status: 'active',
      created_at: ts(140),
    },
    {
      id: 'SIM-RAMP-002',
      event_id: 'SIM-RAMP-002',
      subsystem: 'NE',
      asset_id: 'NE_WIND_AGG',
      event_type: 'UP',
      direction: 'UP',
      severity: 'WARNING',
      start_time_utc: ts(156),
      end_time_utc: ts(160),
      delta_power_mw: 2180.0,
      ramp_mw: 2180.0,
      ramp_rate_mw_min: 36.3,
      primary_driver: 'Intensificação de rajadas noturnas no litoral RN/CE',
      status: 'monitored',
      created_at: ts(156),
    },
    {
      id: 'SIM-RAMP-003',
      event_id: 'SIM-RAMP-003',
      subsystem: 'SE_CO',
      asset_id: 'SE_SOLAR_AGG',
      event_type: 'DOWN',
      direction: 'DOWN',
      severity: 'CRITICAL',
      start_time_utc: ts(114),
      end_time_utc: ts(117),
      delta_power_mw: -2420.0,
      ramp_mw: -2420.0,
      ramp_rate_mw_min: -40.3,
      primary_driver: 'Rampa vespertina MMGD + ponta residencial SE/CO',
      status: 'mitigated',
      created_at: ts(114),
    },
    {
      id: 'SIM-RAMP-004',
      event_id: 'SIM-RAMP-004',
      subsystem: 'S',
      asset_id: 'S_WIND_AGG',
      event_type: 'DOWN',
      direction: 'DOWN',
      severity: 'WARNING',
      start_time_utc: ts(92),
      end_time_utc: ts(95),
      delta_power_mw: -1350.0,
      ramp_mw: -1350.0,
      ramp_rate_mw_min: -22.5,
      primary_driver: 'Passagem de frente fria no Rio Grande do Sul (cut-out preventivo)',
      status: 'mitigated',
      created_at: ts(92),
    },
    {
      id: 'SIM-RAMP-005',
      event_id: 'SIM-RAMP-005',
      subsystem: 'N',
      asset_id: 'N_HYDRO_AGG',
      event_type: 'UP',
      direction: 'UP',
      severity: 'WARNING',
      start_time_utc: ts(128),
      end_time_utc: ts(131),
      delta_power_mw: 1490.0,
      ramp_mw: 1490.0,
      ramp_rate_mw_min: 24.8,
      primary_driver: 'Redespacho rápido Belo Monte / Tucuruí para exportação ao SE',
      status: 'mitigated',
      created_at: ts(128),
    },
  ];

  return allEvents
    .filter((e) => !subsystemFilter || subsystemFilter === 'ALL' || e.subsystem === subsystemFilter || (subsystemFilter === 'SE' && e.subsystem === 'SE_CO'))
    .filter((e) => !severityFilter || e.severity === severityFilter)
    .slice(0, limit);
}

function buildBottlenecks() {
  const ts = formatIsoUtc(TIMELINE_168H[TIMELINE_168H.length - 1]);
  return [
    {
      id: 1,
      element_id: 'FNESE_500kV_IMPERATRIZ_PRES_DUTRA',
      element_type: 'INTERTIE_500KV',
      voltage_kv: 500,
      loading_pct: 88.4,
      severity: 'CRITICAL',
      subsystem: 'NE',
      forecast_timestamp: ts,
      scenario: 'NZB10_EP_SIM',
    },
    {
      id: 2,
      element_id: 'FBMSE_800kV_HVDC_XINGU_RIO',
      element_type: 'HVDC_BIPOLE',
      voltage_kv: 800,
      loading_pct: 81.5,
      severity: 'WARNING',
      subsystem: 'N',
      forecast_timestamp: ts,
      scenario: 'NZB10_EP_SIM',
    },
    {
      id: 3,
      element_id: 'LT_500kV_XINGO_PETROLINA_C2',
      element_type: 'LINE_500KV',
      voltage_kv: 500,
      loading_pct: 82.1,
      severity: 'WARNING',
      subsystem: 'NE',
      forecast_timestamp: ts,
      scenario: 'OP_INTRADIARIO_SIM',
    },
    {
      id: 4,
      element_id: 'SE_RIBEIRAO_PRETO_500kV_AT1',
      element_type: 'TRANSFORMER',
      voltage_kv: 500,
      loading_pct: 77.6,
      severity: 'WARNING',
      subsystem: 'SE_CO',
      forecast_timestamp: ts,
      scenario: 'OP_INTRADIARIO_SIM',
    },
  ];
}

function buildRecommendations() {
  const now = new Date().toISOString();
  return [
    {
      id: 'SIM-REC-01',
      ramp_event_id: 'SIM-RAMP-001',
      asset_id: 'BESS_REGISTRO_SP',
      asset_name: 'BESS Registro (ISA CTEEP)',
      asset_type: 'BESS',
      action: 'DISCHARGE',
      mw: 180,
      response_time_min: 1,
      cost_estimate: 18500,
      confidence: 0.96,
      status: 'pending',
      created_at: now,
    },
    {
      id: 'SIM-REC-02',
      ramp_event_id: 'SIM-RAMP-001',
      asset_id: 'UHE_XINGO',
      asset_name: 'UHE Xingó (CHESF)',
      asset_type: 'HYDRO',
      action: 'RAMP_UP_DISPATCH',
      mw: 1450,
      response_time_min: 4,
      cost_estimate: 42000,
      confidence: 0.94,
      status: 'pending',
      created_at: now,
    },
    {
      id: 'SIM-REC-03',
      ramp_event_id: 'SIM-RAMP-001',
      asset_id: 'UHE_SOBRADINHO',
      asset_name: 'UHE Sobradinho (CHESF)',
      asset_type: 'HYDRO',
      action: 'RESERVE_SPINNING',
      mw: 620,
      response_time_min: 6,
      cost_estimate: 21400,
      confidence: 0.91,
      status: 'pending',
      created_at: now,
    },
    {
      id: 'SIM-REC-04',
      ramp_event_id: 'SIM-RAMP-002',
      asset_id: 'BESS_POLO_NE',
      asset_name: 'BESS Pólo Bom Jesus da Lapa',
      asset_type: 'BESS',
      action: 'CHARGE',
      mw: 150,
      response_time_min: 1,
      cost_estimate: 6200,
      confidence: 0.93,
      status: 'pending',
      created_at: now,
    },
    {
      id: 'SIM-REC-05',
      ramp_event_id: 'SIM-RAMP-003',
      asset_id: 'UHE_FURNAS',
      asset_name: 'UHE Furnas (Eletrobras)',
      asset_type: 'HYDRO',
      action: 'RAMP_UP_DISPATCH',
      mw: 840,
      response_time_min: 5,
      cost_estimate: 31800,
      confidence: 0.92,
      status: 'pending',
      created_at: now,
    },
    {
      id: 'SIM-REC-06',
      ramp_event_id: 'SIM-RAMP-003',
      asset_id: 'UHE_ITAIPU',
      asset_name: 'UHE Itaipu Binacional',
      asset_type: 'HYDRO',
      action: 'AGC_PRIMARY_SUPPORT',
      mw: 1100,
      response_time_min: 3,
      cost_estimate: 28900,
      confidence: 0.95,
      status: 'pending',
      created_at: now,
    },
  ];
}

function buildMpcRecommendations() {
  const baseDate = new Date(2026, 8, 15, 0, 0, 0);
  return Array.from({ length: 24 }, (_, hour) => {
    const dt = new Date(baseDate.getTime() + hour * 3600 * 1000);
    const solarPeak = hour >= 10 && hour <= 15;
    const eveningPeak = hour >= 17 && hour <= 21;
    const bChg = solarPeak ? Math.round(140 + Math.sin(hour) * 40) : 0;
    const bDis = eveningPeak ? Math.round(190 + Math.cos(hour) * 35) : 0;
    const soc = Math.min(90, Math.max(18, Math.round(48 + Math.sin((hour - 9) / 3.2) * 34)));
    const hydroFlow = Number((860 + (eveningPeak ? 420 : 0) + Math.cos(hour / 4) * 160).toFixed(1));
    const gridImport = Number((2100 + (eveningPeak ? 1250 : -350) + Math.sin(hour / 2.5) * 420).toFixed(1));
    const p50 = Number((12600 + Math.sin((hour - 6) / 3.8) * 2700).toFixed(1));
    const p10 = Number((p50 - 1950).toFixed(1));
    const p90 = Number((p50 + 2050).toFixed(1));
    const expectedCost = Number((2850 + (eveningPeak ? 1350 : 280) + hour * 22).toFixed(2));
    const deterministicCost = Number((expectedCost * 1.18).toFixed(2));
    const savingsVsBaseline = Number((deterministicCost - expectedCost).toFixed(2));

    return {
      id: `SIM-MPC-${pad2(hour)}`,
      ramp_event_id: 'SIM-RAMP-001',
      asset_id: 'SIN_MPC_AGG',
      asset_name: 'Otimizador Estocástico MPC (HiGHS)',
      asset_type: 'BESS',
      action: bDis > 0 ? 'DISCHARGE' : bChg > 0 ? 'CHARGE' : 'HOLD',
      mw: bDis || bChg || 0,
      response_time_min: 1,
      cost_estimate: expectedCost,
      confidence: 0.94,
      status: 'optimal',
      created_at: formatIsoUtc(dt),
      timestamp: formatIsoUtc(dt),
      horizon: '24h',
      source: 'simulated_mpc_cvar95',
      battery_charge_kw: bChg,
      battery_discharge_kw: bDis,
      hydro_turbine_flow_lps: hydroFlow,
      grid_import_kw: gridImport,
      expected_cost: expectedCost,
      cost_cvar_95: Number((expectedCost * 1.24).toFixed(2)),
      cost_std: Number((expectedCost * 0.085).toFixed(2)),
      deterministic_cost: deterministicCost,
      savings_vs_baseline: savingsVsBaseline,
      savings_vs_conventional: Number((savingsVsBaseline * 1.12).toFixed(2)),
      savings_percent_vs_baseline: 15.4,
      prediction_horizon_hours: 24,
      num_scenarios_used: 50,
      computation_time_seconds: 0.14,
      actions_json: {
        subsystem: 'NE',
        battery_charge_kw: bChg,
        battery_discharge_kw: bDis,
        hydro_turbine_flow_lps: hydroFlow,
        grid_import_kw: gridImport,
        soc_pct: soc,
        p10_mw: p10,
        p50_mw: p50,
        p90_mw: p90,
      },
    };
  }).reverse();
}

// ============================================================================
// Map / GIS (DigitalTwinView)
// ============================================================================

const SIMULATED_MAP_ASSETS = [
  { id: 'UHE_XINGO', name: 'UHE Xingó', type: 'HYDRO', subsystem: 'NE', lat: -9.62, lon: -37.8, capacity_mw: 3162, current_generation_mw: 2640, p10_mw: 2380, p50_mw: 2640, p90_mw: 2910, ramp_risk: 'WARNING', status: 'OPERATIONAL' },
  { id: 'UHE_SOBRADINHO', name: 'UHE Sobradinho', type: 'HYDRO', subsystem: 'NE', lat: -9.37, lon: -40.82, capacity_mw: 1050, current_generation_mw: 860, p10_mw: 790, p50_mw: 860, p90_mw: 940, ramp_risk: 'NOMINAL', status: 'OPERATIONAL' },
  { id: 'COMPLEXO_EOLICO_RIACHO_SECO', name: 'Complexo Eólico Riacho Seco', type: 'WIND', subsystem: 'NE', lat: -5.12, lon: -35.89, capacity_mw: 1420, current_generation_mw: 1085, p10_mw: 810, p50_mw: 1085, p90_mw: 1290, ramp_risk: 'CRITICAL', status: 'OPERATIONAL' },
  { id: 'COMPLEXO_EOLICO_LAGOA_DOS_VENTOS', name: 'Complexo Eólico Lagoa dos Ventos', type: 'WIND', subsystem: 'NE', lat: -7.84, lon: -40.98, capacity_mw: 1063, current_generation_mw: 812, p10_mw: 640, p50_mw: 812, p90_mw: 960, ramp_risk: 'CRITICAL', status: 'OPERATIONAL' },
  { id: 'PARQUE_SOLAR_BOM_JESUS_LAPA', name: 'Pólo Solar Bom Jesus da Lapa', type: 'SOLAR', subsystem: 'NE', lat: -13.25, lon: -43.41, capacity_mw: 920, current_generation_mw: 640, p10_mw: 480, p50_mw: 640, p90_mw: 790, ramp_risk: 'WARNING', status: 'OPERATIONAL' },
  { id: 'BESS_POLO_NE', name: 'BESS Pólo Nordeste (4h LFP)', type: 'BATTERY_FTM', subsystem: 'NE', lat: -9.45, lon: -39.2, capacity_mw: 250, current_generation_mw: 180, p10_mw: 120, p50_mw: 180, p90_mw: 240, ramp_risk: 'NOMINAL', status: 'OPERATIONAL' },
  { id: 'BESS_REGISTRO', name: 'BESS Registro (ISA CTEEP)', type: 'BATTERY_FTM', subsystem: 'SE_CO', lat: -24.49, lon: -47.84, capacity_mw: 200, current_generation_mw: 150, p10_mw: 100, p50_mw: 150, p90_mw: 190, ramp_risk: 'NOMINAL', status: 'OPERATIONAL' },
  { id: 'UHE_FURNAS', name: 'UHE Furnas', type: 'HYDRO', subsystem: 'SE_CO', lat: -20.68, lon: -46.32, capacity_mw: 1216, current_generation_mw: 980, p10_mw: 890, p50_mw: 980, p90_mw: 1090, ramp_risk: 'NOMINAL', status: 'OPERATIONAL' },
  { id: 'UHE_ITAIPU', name: 'UHE Itaipu', type: 'HYDRO', subsystem: 'SE_CO', lat: -25.41, lon: -54.59, capacity_mw: 14000, current_generation_mw: 11250, p10_mw: 10400, p50_mw: 11250, p90_mw: 12100, ramp_risk: 'NOMINAL', status: 'OPERATIONAL' },
  { id: 'PARQUE_SOLAR_JANAUBA', name: 'Complexo Solar Janaúba', type: 'SOLAR', subsystem: 'SE_CO', lat: -15.78, lon: -43.31, capacity_mw: 1200, current_generation_mw: 820, p10_mw: 640, p50_mw: 820, p90_mw: 980, ramp_risk: 'WARNING', status: 'OPERATIONAL' },
  { id: 'UHE_SALTO_SANTIAGO', name: 'UHE Salto Santiago', type: 'HYDRO', subsystem: 'S', lat: -25.68, lon: -52.0, capacity_mw: 1420, current_generation_mw: 1140, p10_mw: 1020, p50_mw: 1140, p90_mw: 1260, ramp_risk: 'NOMINAL', status: 'OPERATIONAL' },
  { id: 'PARQUE_EOLICO_OSORIO', name: 'Parque Eólico Osório', type: 'WIND', subsystem: 'S', lat: -29.88, lon: -50.27, capacity_mw: 317, current_generation_mw: 224, p10_mw: 170, p50_mw: 224, p90_mw: 280, ramp_risk: 'WARNING', status: 'OPERATIONAL' },
  { id: 'UHE_BELO_MONTE', name: 'UHE Belo Monte', type: 'HYDRO', subsystem: 'N', lat: -3.12, lon: -51.77, capacity_mw: 11233, current_generation_mw: 6840, p10_mw: 6120, p50_mw: 6840, p90_mw: 7520, ramp_risk: 'NOMINAL', status: 'OPERATIONAL' },
  { id: 'UHE_TELES_PIRES', name: 'UHE Teles Pires', type: 'HYDRO', subsystem: 'N', lat: -9.42, lon: -55.98, capacity_mw: 1820, current_generation_mw: 1310, p10_mw: 1180, p50_mw: 1310, p90_mw: 1450, ramp_risk: 'NOMINAL', status: 'OPERATIONAL' },
];

const SIMULATED_LINES = [
  { id: 'LT_FURNAS_RIBEIRAO', from: 'SE_FURNAS', to: 'SE_RIBEIRAO_PRETO', voltage_kv: 500, loading_pct: 67, subsystem: 'SE_CO' },
  { id: 'LT_ITAIPU_RIBEIRAO', from: 'SE_ITAIPU', to: 'SE_RIBEIRAO_PRETO', voltage_kv: 500, loading_pct: 78, subsystem: 'SE_CO' },
  { id: 'LT_XINGO_PETROLINA', from: 'SE_XINGO', to: 'SE_PETROLINA', voltage_kv: 500, loading_pct: 82, subsystem: 'NE' },
  { id: 'LT_SOBRADINHO_PETROLINA', from: 'SE_SOBRADINHO', to: 'SE_PETROLINA', voltage_kv: 500, loading_pct: 71, subsystem: 'NE' },
  { id: 'LT_SALTO_IGUACU', from: 'SE_SALTO_SANTIAGO', to: 'SE_IGUACU', voltage_kv: 525, loading_pct: 63, subsystem: 'S' },
  { id: 'LT_TELES_TUCURUI', from: 'SE_TELES_PIRES', to: 'SE_TUCURUI', voltage_kv: 500, loading_pct: 58, subsystem: 'N' },
  { id: 'LT_RIBEIRAO_PETROLINA', from: 'SE_RIBEIRAO_PRETO', to: 'SE_PETROLINA', voltage_kv: 500, loading_pct: 88, subsystem: 'SE_CO-NE' },
  { id: 'LT_ARARAQUARA_IGUACU', from: 'SE_ARARAQUARA', to: 'SE_IGUACU', voltage_kv: 440, loading_pct: 54, subsystem: 'SE_CO-S' },
];

function buildMapWeather() {
  const points = [];
  for (let i = 0; i < 6; i++) {
    for (let j = 0; j < 6; j++) {
      const lat = Number((-30 + i * 6.5).toFixed(2));
      const lon = Number((-65 + j * 5.8).toFixed(2));
      const sub = lat > -10 && lon < -50 ? 'N' : lat > -13 ? 'NE' : lat < -23 ? 'S' : 'SE_CO';
      points.push({
        lat,
        lon,
        subsystem: sub,
        wind_speed_100m: Number((sub === 'NE' ? 10.4 + (i % 3) * 1.1 : 6.8 + (j % 3) * 0.9).toFixed(1)),
        wind_dir_deg: (i * 45 + j * 30) % 360,
        ghi_w_m2: Math.round(sub === 'NE' ? 760 - i * 25 : 590 - j * 20),
        temperature_c: Number((sub === 'NE' ? 29.4 : sub === 'S' ? 19.8 : 25.2).toFixed(1)),
      });
    }
  }
  return { points, count: points.length };
}

function buildMapRampAlerts() {
  const now = Date.now();
  const iso = (offsetMin: number) => new Date(now + offsetMin * 60000).toISOString();
  const alerts = [
    {
      id: 'ALERT-NE-01',
      event_id: 'SIM-RAMP-001',
      subsystem: 'NE',
      asset_id: 'COMPLEXO_EOLICO_RIACHO_SECO',
      type: 'RAMP_DOWN',
      severity: 'CRITICAL',
      ramp_mw: -2840,
      ramp_rate_mw_min: -47.3,
      start_time_utc: iso(15),
      end_time_utc: iso(75),
      primary_driver: 'Queda simultânea de geração eólica/solar (Curva do Pato NE)',
    },
    {
      id: 'ALERT-NE-02',
      event_id: 'SIM-RAMP-002',
      subsystem: 'NE',
      asset_id: 'PARQUE_SOLAR_BOM_JESUS_LAPA',
      type: 'RAMP_DOWN',
      severity: 'WARNING',
      ramp_mw: -1420,
      ramp_rate_mw_min: -28.4,
      start_time_utc: iso(40),
      end_time_utc: iso(85),
      primary_driver: 'Frente convectiva detectada sobre pólo solar BA',
    },
    {
      id: 'ALERT-SE-01',
      event_id: 'SIM-RAMP-003',
      subsystem: 'SE_CO',
      asset_id: 'PARQUE_SOLAR_JANAUBA',
      type: 'RAMP_DOWN',
      severity: 'WARNING',
      ramp_mw: -1860,
      ramp_rate_mw_min: -31.0,
      start_time_utc: iso(60),
      end_time_utc: iso(120),
      primary_driver: 'Rampa vespertina de carga líquida SE/CO',
    },
  ];
  return { alerts, count: alerts.length };
}

// ============================================================================
// NZB 2050 & Topologia 7 Zonas SIN
// ============================================================================

const NZB_SCENARIOS = [
  {
    scenario_id: 'NZB10_EP',
    code: 'NZB10_EP',
    canonical_code: 'NZB10_EP',
    canonical_name: 'Net Zero Brasil — Trajetória de Referência (EP)',
    family: 'NZB10',
    net_zero_year: 2050,
    is_flagship: true,
    description: 'Cenário de referência Net Zero 2050 com expansão acelerada de solar, eólica onshore/offshore e armazenamento BESS.',
    capacities_gw: {
      '2030': { solar: 84.5, wind: 58.2, battery: 8.4, hydro: 112.1 },
      '2050': { solar: 297.2, wind: 132.6, battery: 65.8, hydro: 115.4 },
    },
    overview_br: { accumulated_emissions_gtco2e: 14.82, energy_cost_ratio_pct_gdp: 4.18 },
  },
  {
    scenario_id: 'NZB10_BE',
    code: 'NZB10_BE',
    canonical_code: 'NZB10_BE',
    canonical_name: 'Alta Eletrificação + Armazenamento BESS (BE)',
    family: 'NZB10',
    net_zero_year: 2050,
    is_flagship: false,
    description: 'Forte penetração de armazenamento eletroquímico LFP (4h–8h) para mitigação da Curva do Pato e reserva girante.',
    capacities_gw: {
      '2030': { solar: 92.1, wind: 61.4, battery: 14.2, hydro: 112.1 },
      '2050': { solar: 334.6, wind: 141.8, battery: 88.4, hydro: 115.4 },
    },
    overview_br: { accumulated_emissions_gtco2e: 13.45, energy_cost_ratio_pct_gdp: 4.05 },
  },
  {
    scenario_id: 'NZB10_NZ40',
    code: 'NZB10_NZ40',
    canonical_code: 'NZB10_BE_NZ40',
    canonical_name: 'Descarbonização Acelerada Net Zero 2040',
    family: 'NZB10',
    net_zero_year: 2040,
    is_flagship: false,
    description: 'Antecipação da neutralidade climática para 2040 com forte reforço de transmissão NE→SE e reserva conformal.',
    capacities_gw: {
      '2030': { solar: 108.4, wind: 72.0, battery: 18.6, hydro: 112.5 },
      '2050': { solar: 368.0, wind: 159.4, battery: 102.5, hydro: 116.0 },
    },
    overview_br: { accumulated_emissions_gtco2e: 10.94, energy_cost_ratio_pct_gdp: 4.42 },
  },
  {
    scenario_id: 'NZB10_PV',
    code: 'NZB10_PV',
    canonical_code: 'NZB10_PV',
    canonical_name: 'Hiper-Expansão Solar Fotovoltaica (PV)',
    family: 'NZB10',
    net_zero_year: 2050,
    is_flagship: false,
    description: 'Redução agressiva de CAPEX fotovoltaico ampliando a rampa líquida vespertina em >45 GW/3h no SIN.',
    capacities_gw: {
      '2030': { solar: 115.0, wind: 54.0, battery: 12.0, hydro: 111.8 },
      '2050': { solar: 412.5, wind: 118.2, battery: 94.0, hydro: 114.9 },
    },
    overview_br: { accumulated_emissions_gtco2e: 14.12, energy_cost_ratio_pct_gdp: 3.96 },
  },
  {
    scenario_id: 'NZB10_H2',
    code: 'NZB10_H2',
    canonical_code: 'NZB10_H2',
    canonical_name: 'Hub Exportador de Hidrogênio Verde (H2V)',
    family: 'H2',
    net_zero_year: 2050,
    is_flagship: false,
    description: 'Demanda adicional de eletrolisadores no Nordeste absorvendo curtailment ENE nos horários de excesso eólico/solar.',
    capacities_gw: {
      '2030': { solar: 98.4, wind: 68.5, battery: 11.2, hydro: 112.1 },
      '2050': { solar: 356.2, wind: 174.0, battery: 72.4, hydro: 115.4 },
    },
    overview_br: { accumulated_emissions_gtco2e: 13.78, energy_cost_ratio_pct_gdp: 4.29 },
  },
  {
    scenario_id: 'NZB10_CL',
    code: 'NZB10_CL',
    canonical_code: 'NZB10_CL',
    canonical_name: 'Estresse Climático Hidrológico Severo (CL)',
    family: 'NZB10',
    net_zero_year: 2050,
    is_flagship: false,
    description: 'Redução de afluências nas bacias do Paraná e São Francisco exigindo maior participação de BESS e reserva dinâmica.',
    capacities_gw: {
      '2030': { solar: 88.2, wind: 63.1, battery: 15.8, hydro: 109.5 },
      '2050': { solar: 318.4, wind: 148.9, battery: 96.2, hydro: 110.2 },
    },
    overview_br: { accumulated_emissions_gtco2e: 15.34, energy_cost_ratio_pct_gdp: 4.61 },
  },
];

function buildNzbParameters(scenarioId: string) {
  const baseParams = [
    { parameter_id: 1, category_pt: 'Macroeconomia', name_pt: 'Trajetória de Crescimento do PIB', selected_option_code: 'B', selected_option_label: 'Crescimento moderado (2,8% a.a.)', is_omitted: false },
    { parameter_id: 2, category_pt: 'Clima', name_pt: 'Orçamento de Carbono Cumulativo', selected_option_code: 'A', selected_option_label: 'Alinhado à meta Net Zero 2050 (1,5°C)', is_omitted: false },
    { parameter_id: 3, category_pt: 'Auditoria E002', name_pt: 'ID 3 Omitido na Planilha Oficial NZBv1.0', selected_option_code: null, selected_option_label: 'Saltado oficialmente entre ID 2 e ID 4 em User_Input_variables_NZBv1.0.xlsx', is_omitted: true, audit_note: 'Evidência E002 preservada integralmente.' },
    { parameter_id: 4, category_pt: 'Demanda', name_pt: 'População e Demanda Residencial', selected_option_code: 'B', selected_option_label: 'Projeção IBGE revisão 2024', is_omitted: false },
    { parameter_id: 5, category_pt: 'Transportes', name_pt: 'Eletrificação de Frota Leve e Pesada', selected_option_code: 'C', selected_option_label: 'Adoção acelerada EVs urbanos pós-2032', is_omitted: false },
    { parameter_id: 6, category_pt: 'Oferta Elétrica', name_pt: 'CAPEX Solar Fotovoltaico Utility + MMGD', selected_option_code: 'A', selected_option_label: 'Curva de aprendizado otimista NREL ATB', is_omitted: false },
    { parameter_id: 7, category_pt: 'Oferta Elétrica', name_pt: 'CAPEX Eólica Onshore & Offshore NE/S', selected_option_code: 'B', selected_option_label: 'Referência EPE / PDE 2034', is_omitted: false },
    { parameter_id: 8, category_pt: 'Flexibilidade', name_pt: 'Custo e Eficiência BESS LFP (4h / 8h)', selected_option_code: 'A', selected_option_label: 'Redução de 42% até 2040 · η = 88%', is_omitted: false },
    { parameter_id: 9, category_pt: 'Transmissão', name_pt: 'Reforço de Interligação NE → SE (Imperatriz)', selected_option_code: 'B', selected_option_label: 'Expansão 500 kV + Bipolo HVDC 800 kV', is_omitted: false },
    { parameter_id: 10, category_pt: 'Hidrologia', name_pt: 'Regime de Afluências (15 Bacias SIN)', selected_option_code: 'B', selected_option_label: 'Série histórica ONS + estresse IPCC SSP2-4.5', is_omitted: false },
    { parameter_id: 11, category_pt: 'Indústria', name_pt: 'Demanda de Hidrogênio Verde (H2V) NE', selected_option_code: 'C', selected_option_label: 'Eletrolisadores flexíveis no Pecém/Suape', is_omitted: false },
    { parameter_id: 12, category_pt: 'Operação', name_pt: 'Reserva Operativa Dinâmica Conformal', selected_option_code: 'A', selected_option_label: 'Q = 3,00027 · Cobertura >= 80% em rampas', is_omitted: false },
  ];

  return {
    scenario_id: scenarioId,
    scenario: { code: scenarioId, canonical_code: scenarioId },
    canonical_code: scenarioId,
    label: scenarioId,
    effective_parameters_count: 38,
    audit_note_id3:
      'A planilha oficial User_Input_variables_NZBv1.0.xlsx salta do ID 2 diretamente para o ID 4, resultando em 38 variáveis efetivas auditadas (Modo Simulado).',
    omitted_parameter_audit:
      'Evidência E002: ID 3 oficialmente omitido na matriz NZB v1.0 (38 parâmetros efetivos).',
    hydro_basins_audit: { table39_count: 16, implemented_count: 15, total_gw: 100.38 },
    parameters: baseParams,
  };
}

function buildNzbStress(scenarioId: string, body: Record<string, unknown>) {
  const year = Number(body.year ?? 2050);
  const subsystem = String(body.subsystem ?? 'NE').toUpperCase();
  const useConformal = body.apply_conformal_reserve !== false;
  const useCutout19 = body.apply_cutout_19th_feature !== false;
  const yearScale = year >= 2050 ? 1.0 : year >= 2040 ? 0.72 : 0.48;
  const subScale = subsystem === 'SE' || subsystem === 'SE_CO' ? 1.45 : subsystem === 'S' ? 0.78 : subsystem === 'N' ? 0.55 : 1.0;

  let soc = 44;
  const hourly_dispatch = Array.from({ length: 24 }, (_, hour) => {
    const solarCurve = hour >= 6 && hour <= 18 ? Math.sin(((hour - 6) / 12) * Math.PI) : 0;
    const solar_mw = Math.round(28400 * yearScale * subScale * solarCurve);
    const wind_mw = Math.round((19200 - 3400 * Math.sin(((hour - 8) / 24) * 2 * Math.PI)) * yearScale * subScale);
    const load_mw = Math.round((24500 + (hour >= 17 && hour <= 21 ? 6800 : hour <= 5 ? -4200 : 1200)) * yearScale * subScale);
    const net_load_mw = Math.round(load_mw - (solar_mw + wind_mw * 0.65));

    const bess_charge_mw = hour >= 10 && hour <= 15 ? Math.round(5200 * yearScale * subScale) : 0;
    const bess_discharge_mw = hour >= 17 && hour <= 21 ? Math.round(6400 * yearScale * subScale) : 0;
    soc = Math.max(12, Math.min(92, Math.round(soc + (bess_charge_mw > 0 ? 9 : bess_discharge_mw > 0 ? -12 : 1))));

    const isEveningRamp = hour >= 16 && hour <= 20;
    const baseReserve = isEveningRamp ? 4200 : 1850;
    const conformalMultiplier = useConformal ? (useCutout19 && isEveningRamp ? 1.18 : 1.05) : 0.78;
    const conformal_reserve_req_mw = Math.round(baseReserve * conformalMultiplier * yearScale * subScale);

    return {
      hour,
      label: `${pad2(hour)}:00`,
      solar_mw,
      wind_mw,
      load_mw,
      net_load_mw,
      bess_charge_mw,
      bess_discharge_mw,
      bess_soc_pct: soc,
      conformal_reserve_req_mw,
      hydro_mw: Math.round(Math.max(2500, load_mw * 0.35 + (isEveningRamp ? 2800 : 0))),
    };
  });

  const maxDischarge = Math.max(...hourly_dispatch.map((d) => d.bess_discharge_mw));
  const avgReserve = Math.round(
    hourly_dispatch.reduce((s, d) => s + d.conformal_reserve_req_mw, 0) / hourly_dispatch.length,
  );
  const peakReserve = Math.max(...hourly_dispatch.map((d) => d.conformal_reserve_req_mw));

  return {
    scenario_id: scenarioId,
    scenario_code: scenarioId,
    subsystem,
    year,
    solver_status: 'OPTIMAL',
    capacities_gw: {
      solar: Number((297.2 * yearScale).toFixed(1)),
      wind: Number((132.6 * yearScale).toFixed(1)),
      battery: Number((65.8 * yearScale).toFixed(1)),
      hydro: 115.4,
    },
    summary: {
      solver_status: 'OPTIMAL',
      max_hourly_net_ramp_mw: Math.round(14850 * yearScale * subScale),
      evening_duck_ramp_3h_mw: Math.round(31200 * yearScale * subScale),
      avg_conformal_reserve_req_mw: avgReserve,
      peak_conformal_reserve_req_mw: peakReserve,
      bess_peak_discharge_mw: maxDischarge,
      bess_power_capacity_mw: Math.round(65800 * yearScale),
      bess_daily_cycles: 1.18,
      imperatriz_peak_export_mw: 10608,
      ne_se_corridor_utilization_pct: 88.4,
      ne_se_remaining_margin_mw: 1392,
      max_reserve_deficit_mw: useConformal ? 0.0 : 412.5,
    },
    hourly_dispatch,
  };
}

function buildNzbTdrComparison(scenarioId: string, params: URLSearchParams) {
  const year = Number(params.get('year') || 2050);
  const scale = year >= 2050 ? 1.0 : 0.72;
  return {
    scenario_id: scenarioId,
    year,
    subsystem: params.get('subsystem') || 'NE',
    tdr_comparison: {
      kmeans_standard_12w: {
        peak_ramp_captured_mw_h: Math.round(11180 * scale),
        underestimated_bess_reserve_pct: 24.8,
        energy_balance_Closure_error_pct: 0.42,
      },
      hybrid_opsda_12w: {
        peak_ramp_captured_mw_h: Math.round(14850 * scale),
        peak_ramp_capture_ratio_pct: 100,
        energy_balance_Closure_error_pct: 0.0,
      },
    },
  };
}

function buildTopology7ZonesFlows(subsystem = 'NE') {
  const zonas_7_sin = [
    { id: 'N', name: 'Norte', zone_type: 'subsystem', inertia_constant_h: 4.8 },
    { id: 'BM', name: 'Belo Monte', zone_type: 'hub', inertia_constant_h: 5.1 },
    { id: 'IMP', name: 'Imperatriz', zone_type: 'hub', inertia_constant_h: 3.4 },
    { id: 'NE', name: 'Nordeste', zone_type: 'subsystem', inertia_constant_h: 2.9 },
    { id: 'SE', name: 'Sudeste/CO', zone_type: 'subsystem', inertia_constant_h: 5.4 },
    { id: 'ITA', name: 'Itaipu', zone_type: 'hub', inertia_constant_h: 6.2 },
    { id: 'S', name: 'Sul', zone_type: 'subsystem', inertia_constant_h: 4.6 },
  ];

  const interligacoes_8_corredores = [
    { id: 'FNIMP', from_zone: 'N', to_zone: 'IMP', capacity_mw: 6500, flow_mw: 5102, loading_pct: 78.5, voltage_kv: 500 },
    { id: 'FNEN', from_zone: 'NE', to_zone: 'IMP', capacity_mw: 6089, flow_mw: 5127, loading_pct: 84.2, voltage_kv: 500 },
    { id: 'FNESE', from_zone: 'NE', to_zone: 'SE', capacity_mw: 9911, flow_mw: 8761, loading_pct: 88.4, voltage_kv: 500 },
    { id: 'FNS', from_zone: 'IMP', to_zone: 'SE', capacity_mw: 8400, flow_mw: 6384, loading_pct: 76.0, voltage_kv: 500 },
    { id: 'FBMSE', from_zone: 'BM', to_zone: 'SE', capacity_mw: 8000, flow_mw: 6520, loading_pct: 81.5, voltage_kv: 800 },
    { id: 'FITSE', from_zone: 'ITA', to_zone: 'SE', capacity_mw: 12600, flow_mw: 9324, loading_pct: 74.0, voltage_kv: 750 },
    { id: 'RSUL', from_zone: 'SE', to_zone: 'S', capacity_mw: 7200, flow_mw: 4464, loading_pct: 62.0, voltage_kv: 525 },
    { id: 'FSUL', from_zone: 'ITA', to_zone: 'S', capacity_mw: 5800, flow_mw: 3393, loading_pct: 58.5, voltage_kv: 525 },
  ];

  return {
    subsistema_filtro: subsystem,
    zonas_7_sin,
    zones: zonas_7_sin,
    interligacoes_8_corredores,
    interties: interligacoes_8_corredores,
    resumo_escoamento_imperatriz: {
      imperatriz_peak_export_mw: 10104,
      ne_se_transient_limit_mw: 12000,
      ne_se_corridor_utilization_pct: 84.2,
      ne_se_remaining_margin_mw: 1896,
      bottleneck_alert: true,
      bottleneck_message: 'Escoamento NE→SE próximo do limite transitório em Imperatriz (Dados Simulados).',
    },
    gargalos_n1_ativos: [
      { id: 'FNESE', subsystem: 'NE', loading_pct: 88.4, severity: 'CRITICAL' },
    ],
  };
}

// ============================================================================
// Scientific Validation Metrics
// ============================================================================

function buildScientificMetrics() {
  return {
    manuscript_version: 'v2.0 (Simulado)',
    protocol: {
      training_split: '2023-01-01 to 2025-12-31 (26,246 hours)',
      calibration_split: '2026-01-01 to 2026-03-31 (2,160 hours)',
      holdout_split: '2026-04-01 to 2026-09-30 (4,391 hours)',
      subsystem: 'NE (Nordeste)',
      temporal_leakage: 'ZERO (Strict chronological block holdout)',
      nominal_coverage_target: 0.8,
    },
    conditional_coverage_groups: [
      { grupo: 'Global (Holdout Completo)', n: 4391, cobertura: 0.834, largura: 1680, P50_medio: 14820 },
      { grupo: 'Rampas Severas (|ΔP| ≥ 2.000 MW/h)', n: 300, cobertura: 0.801, largura: 2490, P50_medio: 13950 },
      { grupo: 'Rampas de Alta (RAMP_UP)', n: 158, cobertura: 0.829, largura: 2380, P50_medio: 15110 },
      { grupo: 'Rampas de Queda (RAMP_DOWN + 19ª Feature)', n: 142, cobertura: 0.804, largura: 2610, P50_medio: 12640 },
      { grupo: 'Horário de Ponta Vespertina (17h–21h)', n: 915, cobertura: 0.828, largura: 1890, P50_medio: 15430 },
      { grupo: 'Madrugada / Vento Alísio (00h–06h)', n: 1281, cobertura: 0.846, largura: 1510, P50_medio: 16210 },
    ],
    ramp_contingency_matrix: {
      threshold_mw: 2000.0,
      n_real: 300,
      n_pred: 364,
      pod: 0.93,
      far: 0.2335,
      csi: 0.7247,
      fbias: 1.2133,
      tp: 279,
      fp: 85,
      fn: 21,
      skill_score_ramp: 0.5971,
      amplitude_correlation: 0.8228,
    },
    point_benchmarks: {
      persistence: { mae_mwmed: 1038.71, rmse_mwmed: 1409.73 },
      lightgbm_p50: { mae_mwmed: 490.76, skill_vs_persistence: '+52.75%' },
      sarima_kalman: { model: 'SARIMA(1,0,1)(0,1,1,24)', mae_mwmed: 474.17, rmse_mwmed: 646.1, reduction_vs_persistence: '54.3%' },
    },
  };
}

// ============================================================================
// Market Module (F1–F5 — Estado em memória para CRUD interativo simulado)
// ============================================================================

let simulatedPortfolios = [
  {
    id: 1,
    contract_name: 'PPA Eólico Rio Grande do Norte I',
    contract_type: 'PPA_WIND',
    subsystem: 'NE',
    volume_mwmed: 45.0,
    strike_price_brl_mwh: 158.0,
    counterparty: 'Geradora Ventos do Atlântico',
    flexibility_pct: 10,
    current_pld_brl_mwh: 118.4,
    mtm_hourly_brl: 1782.0,
    estimated_monthly_result_brl: 1283040.0,
    status: 'ATIVO',
  },
  {
    id: 2,
    contract_name: 'PPA Solar Bahia Sul',
    contract_type: 'PPA_SOLAR',
    subsystem: 'NE',
    volume_mwmed: 32.0,
    strike_price_brl_mwh: 146.5,
    counterparty: 'Solaris Energia',
    flexibility_pct: 5,
    current_pld_brl_mwh: 118.4,
    mtm_hourly_brl: 899.2,
    estimated_monthly_result_brl: 647424.0,
    status: 'ATIVO',
  },
  {
    id: 3,
    contract_name: 'Compra ACL Industrial SE/CO',
    contract_type: 'ACL_COMPRA',
    subsystem: 'SE',
    volume_mwmed: 60.0,
    strike_price_brl_mwh: 162.0,
    counterparty: 'Comercializadora Sudeste',
    flexibility_pct: 15,
    current_pld_brl_mwh: 142.8,
    mtm_hourly_brl: -1152.0,
    estimated_monthly_result_brl: -829440.0,
    status: 'ATIVO',
  },
];

let simulatedJournalEntries = [
  {
    id: 101,
    subsystem: 'NE',
    alert_category: 'RAMPA_LIQUIDA',
    trigger_reference: 'Alerta OpSDA Rampa Líquida P90 (-2.840 MW)',
    action_taken: 'Ajuste preventivo de posição MCP + pré-carregamento BESS para janela 17h–20h.',
    responsible_operator: 'Mesa de Operação (Modo Simulado)',
    observed_outcome: 'Mitigação integral sem exposição ao pico de PLD vespertino.',
    snapshot_sha256: 'sim9a7c2e41b08f3d6a21c8e504f1b7a9d3c2e1f0',
    event_time: formatIsoUtc(TIMELINE_168H[TIMELINE_168H.length - 4]),
    created_at: formatIsoUtc(TIMELINE_168H[TIMELINE_168H.length - 4]),
  },
];

const SIMULATED_RETAIL_TARIFFS = [
  { id: 1, distributor_code: 'ENEL_SP', distributor_name: 'Enel Distribuição São Paulo', subsystem: 'SE', uf: 'SP', consumer_class: 'A4 Verde', tusd_ponta_mwh: 520.4, tusd_fora_ponta_mwh: 142.8, te_ponta_mwh: 438.2, te_fora_ponta_mwh: 294.6, bandeira_vigente: 'AMARELA', adicional_bandeira_mwh: 18.85, source_name: 'ANEEL Homologada (Simulado)' },
  { id: 2, distributor_code: 'COELBA', distributor_name: 'Neoenergia Coelba', subsystem: 'NE', uf: 'BA', consumer_class: 'A4 Verde', tusd_ponta_mwh: 564.1, tusd_fora_ponta_mwh: 161.2, te_ponta_mwh: 452.0, te_fora_ponta_mwh: 308.4, bandeira_vigente: 'AMARELA', adicional_bandeira_mwh: 18.85, source_name: 'ANEEL Homologada (Simulado)' },
  { id: 3, distributor_code: 'CPFL_PAULISTA', distributor_name: 'CPFL Paulista', subsystem: 'SE', uf: 'SP', consumer_class: 'A4 Verde', tusd_ponta_mwh: 498.7, tusd_fora_ponta_mwh: 138.5, te_ponta_mwh: 421.9, te_fora_ponta_mwh: 286.1, bandeira_vigente: 'AMARELA', adicional_bandeira_mwh: 18.85, source_name: 'ANEEL Homologada (Simulado)' },
  { id: 4, distributor_code: 'COPEL', distributor_name: 'Copel Distribuição', subsystem: 'S', uf: 'PR', consumer_class: 'A4 Verde', tusd_ponta_mwh: 472.3, tusd_fora_ponta_mwh: 129.4, te_ponta_mwh: 405.8, te_fora_ponta_mwh: 274.2, bandeira_vigente: 'AMARELA', adicional_bandeira_mwh: 18.85, source_name: 'ANEEL Homologada (Simulado)' },
  { id: 5, distributor_code: 'EQUATORIAL_PA', distributor_name: 'Equatorial Pará', subsystem: 'N', uf: 'PA', consumer_class: 'A4 Verde', tusd_ponta_mwh: 588.6, tusd_fora_ponta_mwh: 174.0, te_ponta_mwh: 468.5, te_fora_ponta_mwh: 319.0, bandeira_vigente: 'AMARELA', adicional_bandeira_mwh: 18.85, source_name: 'ANEEL Homologada (Simulado)' },
];

function buildSimulatedFrozenTargets() {
  const subs = ['NE', 'SE', 'S', 'N'];
  const assets = ['WIND', 'SOLAR', 'HYDRO', 'LOAD'];
  const targets = [];
  for (const sub of subs) {
    for (const asset of assets) {
      const isNeWind = sub === 'NE' && asset === 'WIND';
      targets.push({
        target_id: `${sub}_${asset}`,
        subsystem: sub,
        asset_type: asset,
        cover_all: isNeWind ? 0.834 : Number((0.81 + ((sub.length + asset.length) % 4) * 0.008).toFixed(3)),
        cover_ramp: isNeWind ? 0.801 : Number((0.802 + ((sub.length + asset.length) % 3) * 0.009).toFixed(3)),
        POD: isNeWind ? 0.93 : 0.89,
        FAR: isNeWind ? 0.233 : 0.21,
        CSI: isNeWind ? 0.725 : 0.69,
        mae_mw: isNeWind ? 490.8 : 340.5,
        conformal_method: 'heteroscedastic_continuous',
      });
    }
  }
  return targets;
}

function buildMarketResponse(subPath: string, params: URLSearchParams, method: string, body: Record<string, unknown>) {
  const sub = normSub(params.get('subsystem') || params.get('submarket') || 'NE');
  const subNorm = sub === 'SE_CO' ? 'SE' : sub;
  const scale = getScale(sub);
  const nowIso = new Date().toISOString();
  const latestTs = formatIsoUtc(TIMELINE_168H[TIMELINE_168H.length - 1]);

  if (subPath === '/market/status') {
    return {
      status: 'operacional_simulado',
      fonte: 'Modo Simulado (ONS + CCEE + ANEEL SIGA + Especialistas 4×4)',
      zero_mock_policy: false,
      simulated_mode: true,
      specialist_models_loaded: 16,
      market_prices_count: 168,
      asset_catalog_count: SIMULATED_MAP_ASSETS.length,
      connected_sources: ['ons_geracao', 'ons_carga', 'ccee_pld', 'aneel_siga', 'era5_nwp'],
      pending_sources: [],
      checked_at_utc: nowIso,
    };
  }

  if (subPath === '/market/sync') {
    return {
      status: 'synced',
      ccee: { total_rows: 168 },
      aneel: { total_assets: SIMULATED_MAP_ASSETS.length },
      ons: { status: 'simulado' },
      synced_at_utc: nowIso,
    };
  }

  if (subPath === '/market/overview') {
    const lastVals = computeHourlyValues(sub, TIMELINE_168H.length - 1, 18);
    return {
      subsystem_requested: sub,
      subsystem_normalized: subNorm,
      generation_latest: {
        'Eólica': { value_mwmed: lastVals.wind, event_time: latestTs, source: 'Simulado ONS (geracao_usina_2)', freshness: 'simulado' },
        'Solar fotovoltaica': { value_mwmed: lastVals.solar, event_time: latestTs, source: 'Simulado ONS (geracao_usina_2)', freshness: 'simulado' },
        'Hidrelétrica': { value_mwmed: lastVals.hydro, event_time: latestTs, source: 'Simulado ONS (geracao_usina_2)', freshness: 'simulado' },
      },
      load_latest: {
        status: 'conectado',
        value_mwmed: lastVals.load,
        event_time: latestTs,
        source: 'Simulado ONS Carga Verificada',
        freshness: 'recente',
      },
      pld_latest: {
        status: 'conectado',
        submarket: sub === 'SE' ? 'SE_CO' : sub,
        price_type: 'PLD_HORARIO',
        value_brl_mwh: scale.pldBase,
        unit: 'BRL/MWh',
        event_time: latestTs,
        publish_time: latestTs,
        collected_time: nowIso,
        source_version: 'ccee-pld-simulado-v2',
        freshness: 'recente',
        license: 'Dados Simulados',
      },
      recent_ramp_events: buildRampEvents(params),
      frozen_evaluation_summary: {
        protocol_version: 'frozen-v2.0 (simulado)',
        canonical_window: '2026-04-01 a 2026-09-30',
        summary: { total_targets: 16, mean_cover_all: 0.824, mean_cover_ramp: 0.808, mean_pod: 0.91 },
        ne_wind_reconciliation: {
          summary: 'Reconciliação auditada entre modelo especialista NE_WIND (79 features ERA5) e grade 4×4.',
          article_model_era5: { mae_mw: 490.8, cover_all: 0.834, cover_ramp: 0.801, pod: 0.93 },
          multitarget_model_ne_wind: { mae_mw: 512.4, cover_all: 0.826, cover_ramp: 0.804, pod: 0.91 },
        },
      },
    };
  }

  if (subPath === '/market/prices') {
    const series = TIMELINE_168H.slice(-72).map((dt, i) => {
      const h = dt.getHours();
      const peakAdd = h >= 18 && h <= 21 ? 48.5 : h >= 11 && h <= 15 ? -22.0 : 0;
      const val = Number(Math.max(61.07, scale.pldBase + peakAdd + Math.sin(i / 4) * 14).toFixed(2));
      return {
        event_time: formatIsoUtc(dt),
        publish_time: formatIsoUtc(dt),
        collected_time: nowIso,
        source_version: 'ccee-pld-simulado-v2',
        price_type: 'PLD_HORARIO',
        value_brl_mwh: val,
        unit: 'BRL/MWh',
        freshness: 'recente',
        license: 'Dados Simulados',
      };
    });
    return {
      submarket: sub === 'SE' ? 'SE_CO' : sub,
      pld_horario: { status: 'conectado', source: 'CCEE PLD Horário (Simulado)', missing_reason: null, count: series.length, series },
      forward_curve: { status: 'em_preparacao', source: 'BBCE Connect / EHUB', missing_reason: 'Curva forward comercial requer credenciais BBCE no servidor online.', count: 0, series: [] },
    };
  }

  if (subPath === '/market/supply') {
    const series = TIMELINE_168H.slice(-72).map((dt, i) => {
      const vals = computeHourlyValues(sub, TIMELINE_168H.length - 72 + i, dt.getHours());
      return {
        event_time: formatIsoUtc(dt),
        wind_mw: vals.wind,
        solar_mw: vals.solar,
        hydro_mw: vals.hydro,
        load_mw: vals.load,
        net_load_mw: Number((vals.load - (vals.wind + vals.solar)).toFixed(2)),
      };
    });
    return {
      status: 'conectado',
      subsystem: subNorm,
      source: 'ONS Dados Simulados (4×4)',
      timezone_basis: 'America/Sao_Paulo (UTC-3)',
      freshness: 'recente',
      count: series.length,
      series,
    };
  }

  if (subPath === '/market/delta-ons') {
    const series = TIMELINE_168H.slice(-24).map((dt, i) => {
      const h = dt.getHours();
      const vals = computeHourlyValues(sub, TIMELINE_168H.length - 24 + i, h);
      const net = vals.load - (vals.wind + vals.solar);
      const delta = Number((Math.sin((h - 10) / 3) * 680).toFixed(1));
      return {
        event_time: formatIsoUtc(dt),
        hour_label: `${pad2(h)}:00`,
        hermes_net_load_p10_mw: Number((net - 950).toFixed(1)),
        hermes_net_load_p50_mw: Number(net.toFixed(1)),
        hermes_net_load_p90_mw: Number((net + 1020).toFixed(1)),
        ons_net_load_mw: Number((net - delta).toFixed(1)),
        delta_p50_vs_ons_mw: delta,
        status_alert: delta > 500 ? 'SUBESTIMACAO_RISCO_PONTA' : delta < -500 ? 'SUPERESTIMACAO_EXCESSO_SOBRA' : 'ALINHADO',
      };
    });
    return {
      status: 'conectado',
      subsystem: subNorm,
      source: 'Hermes 4×4 Simulado vs DESSEM ONS',
      description: 'Comparativo simulado entre carga líquida probabilística Hermes e despacho programado.',
      points_count: series.length,
      max_asymmetry_mw: 678,
      critical_hour: '18:00',
      regulatory_curtailment_dominant: 'CNF_CANDIDATO_ESS',
      asymmetry_signal: 'Reforçar reserva girante/BESS na rampa vespertina 17h–20h (+678 MW vs programação base).',
      series,
      run_to_run: [],
    };
  }

  if (subPath === '/market/pld-sombra') {
    const shadow = Array.from({ length: 24 }, (_, hour) => {
      const peakAdd = hour >= 17 && hour <= 21 ? 64 : hour >= 10 && hour <= 15 ? -28 : 0;
      const p50 = Number(Math.max(61.07, scale.pldBase + peakAdd + Math.sin(hour / 3) * 12).toFixed(2));
      return {
        hour,
        hour_label: `16/09 ${pad2(hour)}:00`,
        event_time: `2026-09-16T${pad2(hour)}:00:00`,
        pld_sombra_p10_brl_mwh: Number(Math.max(61.07, p50 - 22).toFixed(2)),
        pld_sombra_p50_brl_mwh: p50,
        pld_sombra_p90_brl_mwh: Number((p50 + 34).toFixed(2)),
        ccee_piso: 61.07,
        ccee_teto: 716.8,
        ear_subsystem_pct: scale.earPct,
      };
    });
    return {
      status: 'conectado',
      subsystem: subNorm,
      ear_reference_pct: scale.earPct,
      ccee_limits: { piso: 61.07, teto: 716.8, minimo_historico_brl_mwh: 61.07, maximo_historico_brl_mwh: 716.8 },
      forecast_hours: 24,
      d_plus_1_hourly_shadow: shadow,
      historical_analogs: [
        { date: '2026-08-21', similarity_score: 0.94, capture_price_brl_mwh: 124.6 },
        { date: '2026-07-14', similarity_score: 0.91, capture_price_brl_mwh: 131.2 },
        { date: '2026-06-03', similarity_score: 0.88, capture_price_brl_mwh: 115.8 },
      ],
      predictive_curtailment: { status: 'simulado', risk_level: 'MODERADO' },
    };
  }

  if (subPath === '/market/curtailment-and-ramps') {
    const events = [
      { plant_name: 'Complexo Eólico Riacho Seco', ceg: 'EOL.CV.RN.034211-1', subsystem: 'NE', source_type: 'Eólica', reason_code: 'CNF', reason_code_raw: 'CNF', classification: 'CNF', curtailed_mwmed: 185.4, available_mwmed: 1120.0, limited_mwmed: 934.6, verified_mwmed: 930.2, event_duration_minutes: 120, compensation_regime: 'ESS', eligibility_status: 'eligible_candidate', reimbursable_mwh: 370.8, non_reimbursable_mwh: 0, event_time: latestTs, freshness: 'recente' },
      { plant_name: 'Pólo Solar Bom Jesus da Lapa', ceg: 'UFV.RS.BA.040112-8', subsystem: 'NE', source_type: 'Solar', reason_code: 'ENE', reason_code_raw: 'ENE', classification: 'ENE', curtailed_mwmed: 240.0, available_mwmed: 780.0, limited_mwmed: 540.0, verified_mwmed: 538.5, event_duration_minutes: 90, compensation_regime: 'NONE', eligibility_status: 'non_reimbursable', reimbursable_mwh: 0, non_reimbursable_mwh: 360.0, event_time: latestTs, freshness: 'recente' },
      { plant_name: 'Complexo Eólico Lagoa dos Ventos', ceg: 'EOL.CV.PI.038922-4', subsystem: 'NE', source_type: 'Eólica', reason_code: 'REL', reason_code_raw: 'REL', classification: 'REL', curtailed_mwmed: 142.0, available_mwmed: 890.0, limited_mwmed: 748.0, verified_mwmed: 745.1, event_duration_minutes: 60, compensation_regime: 'ESS', eligibility_status: 'franchise_check', reimbursable_mwh: 142.0, non_reimbursable_mwh: 0, event_time: latestTs, freshness: 'recente' },
    ];
    return {
      subsystem: subNorm,
      specialist_models_metrics: {
        status: 'conectado',
        protocol_version: 'frozen-v2.0 (simulado)',
        ne_wind_reconciliation: {
          summary: 'Comparativo reconciliado entre o modelo do artigo (ERA5 79 features) e o roteador 4×4.',
          article_model_era5: { mae_mw: 490.8, cover_all: 0.834, cover_ramp: 0.801, pod: 0.93 },
          multitarget_model_ne_wind: { mae_mw: 512.4, cover_all: 0.826, cover_ramp: 0.804, pod: 0.91 },
        },
        targets: buildSimulatedFrozenTargets(),
      },
      curtailment_constrained_off: {
        status: 'conectado',
        source: 'ONS Constrained-Off (Modo Simulado)',
        missing_reason: null,
        count: events.length,
        ccee_claim_calculator: {
          status: 'candidato_ressarcimento',
          mwh_nao_ressarcivel_total: 360.0,
          mwh_nao_ressarcivel_ene_par: 360.0,
          mwh_nao_ressarcivel_cnf_por_excecao: 0,
          mwh_consumido_pela_franquia_rel: 42.0,
          mwh_ess_rel_ressarcivel_apos_franquia: 100.0,
          mwh_ess_cnf_elegivel_candidato: 370.8,
          mwh_ess_ressarcivel_total_candidato: 470.8,
          ess_candidate_events: 2,
          mwh_candidato_compensacao_historica_termo: 0,
          mwh_pendente_de_elegibilidade_ou_franquia: 0,
          pending_events_by_reason: {},
          historical_events_pending_term: 0,
          events_with_unmapped_reason_code: 0,
          events_missing_duration: 0,
          result_scope: 'estimativa_simulada',
          basis: 'Simulação demonstrativa da separação ENE/PAR vs REL/CNF (Lei 15.269/2025).',
        },
        events,
      },
    };
  }

  if (subPath === '/market/hydro') {
    const daily = Array.from({ length: 30 }, (_, i) => {
      const dt = new Date(2026, 7, 17 + i);
      return {
        event_time: `${dt.getFullYear()}-${pad2(dt.getMonth() + 1)}-${pad2(dt.getDate())}`,
        ear_pct: Number((scale.earPct - 2.4 + i * 0.08 + Math.sin(i / 4) * 0.6).toFixed(1)),
        ear_mwmes: Math.round(42000 + i * 110),
        ena_mwmed: Math.round(6800 + Math.cos(i / 5) * 950),
        ena_pct_mlt: Number((88 + Math.sin(i / 6) * 11).toFixed(1)),
        cmo_brl_mwh: Number((scale.pldBase + Math.cos(i / 4) * 18).toFixed(2)),
      };
    });
    return {
      status: 'conectado',
      subsystem: subNorm,
      category: 'observacao_simulada + previsao_meteorologica',
      source: 'ONS Hidrologia + 15 Bacias NZB (Modo Simulado)',
      basins_count: 5,
      latest_hydrology_by_subsystem: {
        SE: { subsystem: 'SE', event_time: '2026-09-15', ear_pct: 62.1, ear_mwmes: 126400, ena_mwmed: 24800, ena_pct_mlt: 89.4, cmo_brl_mwh: 142.8 },
        S: { subsystem: 'S', event_time: '2026-09-15', ear_pct: 74.2, ear_mwmes: 14800, ena_mwmed: 9420, ena_pct_mlt: 104.2, cmo_brl_mwh: 136.5 },
        NE: { subsystem: 'NE', event_time: '2026-09-15', ear_pct: 68.4, ear_mwmes: 35200, ena_mwmed: 6410, ena_pct_mlt: 92.1, cmo_brl_mwh: 118.4 },
        N: { subsystem: 'N', event_time: '2026-09-15', ear_pct: 79.5, ear_mwmes: 12100, ena_mwmed: 8920, ena_pct_mlt: 96.8, cmo_brl_mwh: 112.9 },
      },
      daily_hydro_history: daily,
      basins: [
        { id: 'SAO_FRANCISCO', basin_name: 'São Francisco', subsystem: 'NE', installed_capacity_gw: 10.7, storage_capacity_hm3: 48200, ear_pct: 68.4, initial_ear_pct: 68.4, min_ecological_flow_m3s: 800, max_ramp_rate_mw_h: 1850 },
        { id: 'PARANA', basin_name: 'Paraná / Grande', subsystem: 'SE', installed_capacity_gw: 38.4, storage_capacity_hm3: 112400, ear_pct: 62.1, initial_ear_pct: 62.1, min_ecological_flow_m3s: 1400, max_ramp_rate_mw_h: 4200 },
        { id: 'TOCANTINS', basin_name: 'Tocantins-Araguaia', subsystem: 'N', installed_capacity_gw: 14.2, storage_capacity_hm3: 54100, ear_pct: 79.5, initial_ear_pct: 79.5, min_ecological_flow_m3s: 1100, max_ramp_rate_mw_h: 2400 },
        { id: 'XINGU', basin_name: 'Xingu (Belo Monte)', subsystem: 'N', installed_capacity_gw: 11.2, storage_capacity_hm3: 3900, ear_pct: 79.5, initial_ear_pct: 79.5, min_ecological_flow_m3s: 700, max_ramp_rate_mw_h: 2100 },
        { id: 'IGUACU', basin_name: 'Iguaçu / Uruguai', subsystem: 'S', installed_capacity_gw: 13.8, storage_capacity_hm3: 24600, ear_pct: 74.2, initial_ear_pct: 74.2, min_ecological_flow_m3s: 450, max_ramp_rate_mw_h: 1950 },
      ],
      hydro_generation_series: TIMELINE_168H.slice(-48).map((dt, i) => ({
        event_time: formatIsoUtc(dt),
        hydro_mwmed: computeHourlyValues(sub, TIMELINE_168H.length - 48 + i, dt.getHours()).hydro,
      })),
      meteo_vintages: [
        { provider: 'ECMWF Open Data', cycle_utc: '2026-09-15T12:00Z', product_name: 'IFS 0.25° Wind/Precip', sha256: 'sim8f2a14c90', freshness: 'recente' },
        { provider: 'NOAA GFS', cycle_utc: '2026-09-15T12:00Z', product_name: 'GFS 0.25° Global', sha256: 'sim4c91e7b22', freshness: 'recente' },
        { provider: 'GOES-19 East', cycle_utc: '2026-09-15T18:00Z', product_name: 'ABI Cloud Mask / GHI', sha256: 'sim1d6b83a44', freshness: 'recente' },
      ],
      meteo_basin_vintages: [
        { basin_id: 'São Francisco', cycle_utc: '2026-09-15T00:00Z', variable: 'precip_24h', value: 12.4, unit: 'mm', direction: 'estavel' },
        { basin_id: 'São Francisco', cycle_utc: '2026-09-15T06:00Z', variable: 'precip_24h', value: 14.8, unit: 'mm', direction: 'subiu' },
        { basin_id: 'São Francisco', cycle_utc: '2026-09-15T12:00Z', variable: 'precip_24h', value: 16.2, unit: 'mm', direction: 'subiu' },
        { basin_id: 'Paraná', cycle_utc: '2026-09-15T00:00Z', variable: 'precip_24h', value: 21.0, unit: 'mm', direction: 'estavel' },
        { basin_id: 'Paraná', cycle_utc: '2026-09-15T06:00Z', variable: 'precip_24h', value: 19.4, unit: 'mm', direction: 'caiu' },
        { basin_id: 'Paraná', cycle_utc: '2026-09-15T12:00Z', variable: 'precip_24h', value: 22.8, unit: 'mm', direction: 'subiu' },
      ],
    };
  }

  if (subPath === '/market/meteo-vintages') {
    return { status: 'conectado', total_archived_runs: 3, vintages: [], basin_values: [] };
  }

  if (subPath === '/market/bess-simulation') {
    const powerMw = Number(params.get('bess_power_mw') || 100);
    const energyMwh = Number(params.get('bess_energy_mwh') || 400);
    const eff = Number(params.get('roundtrip_efficiency') || 0.88);
    let soc = 40;
    const simulation_24h = Array.from({ length: 24 }, (_, hour) => {
      const charge = hour >= 10 && hour <= 14 ? Math.round(powerMw * 0.75) : 0;
      const discharge = hour >= 18 && hour <= 21 ? Math.round(powerMw * 0.85) : 0;
      soc = Math.max(12, Math.min(90, Math.round(soc + (charge / energyMwh) * 100 - (discharge / energyMwh) * 100)));
      const pld = Number((scale.pldBase + (discharge > 0 ? 78 : charge > 0 ? -36 : 0)).toFixed(2));
      return {
        hour,
        event_time: `2026-09-15T${pad2(hour)}:00:00`,
        price_brl_mwh: pld,
        net_load_mw: Math.round(scale.load * (0.72 + (discharge > 0 ? 0.22 : -0.14))),
        charge_mw: charge,
        discharge_mw: discharge,
        soc_pct: soc,
        action: discharge > 0 ? 'DESCARGA' : charge > 0 ? 'RECARGA' : 'ESPERA',
      };
    });
    return {
      status: 'calculated',
      subsystem: subNorm,
      automation_gate: 'MODO SIMULADO — apoio à decisão (sem despacho automático EMS/SCADA).',
      regulatory_note: 'Arbitragem simulada em janela de 24h; não inclui receita de disponibilidade LRCAP.',
      revenue_waterfall: {
        gross_arbitrage_brl: 46820.5,
        degradation_cost_brl: 11900.0,
        net_operating_value_brl: 34920.5,
        curtailment_absorption_mwh: 185.0,
        perfect_foresight_benchmark_brl: 38200.0,
        perfect_foresight_capture_pct: 91.4,
        capture_metric_status: 'Simulação demonstrativa com eficiência round-trip LFP.',
      },
      parameters: {
        bess_power_mw: powerMw,
        bess_energy_mwh: energyMwh,
        roundtrip_efficiency: eff,
        chemistry_reference: 'LFP (LiFePO4) — SoC operacional 10% a 90%',
        degradation_cost_brl_mwh: 35.0,
      },
      simulation_24h,
    };
  }

  if (subPath === '/market/assets') {
    const filtered = SIMULATED_MAP_ASSETS.filter((a) => sub === 'ALL' || a.subsystem === sub || (sub === 'SE' && a.subsystem === 'SE_CO'));
    return {
      status: 'conectado',
      source: 'ANEEL SIGA / SIGEL (Simulado)',
      license: 'Dados Abertos ANEEL (Simulado)',
      count: filtered.length,
      assets: filtered.map((a, idx) => ({
        ceg: `SIM.${a.type.slice(0, 3)}.${a.subsystem}.00${idx + 10}-1`,
        plant_name: a.name,
        subsystem: a.subsystem,
        uf: a.subsystem === 'NE' ? 'BA' : a.subsystem === 'S' ? 'PR' : a.subsystem === 'N' ? 'PA' : 'SP',
        source_type: a.type,
        operation_phase: 'Operação',
        granted_capacity_mw: a.capacity_mw,
        latitude: a.lat,
        longitude: a.lon,
        event_time: latestTs,
        source_version: 'aneel-siga-simulado',
        freshness: 'recente',
      })),
    };
  }

  if (subPath === '/market/hosting-capacity') {
    return {
      status: 'calculado',
      subsystem: subNorm,
      headroom_mw: 380,
      historical_ene_mwh: 12450,
      load_absorbed_mwh: 4620,
      absorbable_share_pct: 37.1,
      missing_reason: null,
    };
  }

  if (subPath === '/market/regulation') {
    return {
      status: 'conectado',
      items: [
        { code: 'Portaria MME nº 118/2025 (LRCAP / BESS)', status_vigencia: 'Edital previsto', effective_supply_year: 2028, organ: 'MME / ANEEL / ONS', summary: 'Diretrizes para Leilão de Reserva de Capacidade incluindo armazenamento em baterias (BESS) com suprimento a partir de 2028.', official_url: 'https://www.gov.br/mme/pt-br' },
        { code: 'REN ANEEL nº 1.030/2022 e Lei nº 15.269/2025', status_vigencia: 'Vigente', effective_supply_year: 2025, organ: 'ANEEL / CCEE / ONS', summary: 'Critérios de apuração e ressarcimento de Constrained-Off renovável separando razão energética (ENE) de confiabilidade elétrica (CNF/REL).', official_url: 'https://www.gov.br/aneel/pt-br' },
        { code: 'Portaria MME nº 50/2022 (Abertura ACL)', status_vigencia: 'Vigente Grupo A', effective_supply_year: 2024, organ: 'MME / CCEE', summary: 'Migração integral do Grupo A para o Mercado Livre sob representação varejista e cronograma previsto para Grupo B em 2027/2028.', official_url: 'https://www.ccee.org.br/' },
      ],
    };
  }

  if (subPath === '/market/journal') {
    if (method === 'POST') {
      const entry = {
        id: Date.now(),
        subsystem: String(body.subsystem || subNorm),
        alert_category: String(body.alert_category || 'RAMPA_LIQUIDA'),
        trigger_reference: String(body.trigger_reference || 'Alerta Simulado'),
        action_taken: String(body.action_taken || 'Ação registrada em modo simulado'),
        responsible_operator: String(body.responsible_operator || 'Operador ONS (Simulado)'),
        observed_outcome: String(body.observed_outcome || 'Registrado localmente'),
        snapshot_sha256: `sim${Date.now().toString(16)}`,
        event_time: nowIso,
        created_at: nowIso,
      };
      simulatedJournalEntries = [entry, ...simulatedJournalEntries];
      return { status: 'created', ...entry };
    }
    return { status: 'conectado', count: simulatedJournalEntries.length, entries: simulatedJournalEntries };
  }

  if (subPath === '/market/health') {
    const sources = [
      { source_key: 'ons_geracao', display_name: 'ONS Geração Horária (Simulado)', category: 'operacao', provider_org: 'ONS', status: 'conectado', freshness: 'recente', row_count: 168, license: 'Modo Simulado' },
      { source_key: 'ons_carga', display_name: 'ONS Curva de Carga AT (Simulado)', category: 'operacao', provider_org: 'ONS', status: 'conectado', freshness: 'recente', row_count: 168, license: 'Modo Simulado' },
      { source_key: 'ccee_pld', display_name: 'CCEE PLD Horário (Simulado)', category: 'mercado', provider_org: 'CCEE', status: 'conectado', freshness: 'recente', row_count: 168, license: 'Modo Simulado' },
      { source_key: 'aneel_siga', display_name: 'ANEEL SIGA / SIGEL (Simulado)', category: 'ativos', provider_org: 'ANEEL', status: 'conectado', freshness: 'recente', row_count: SIMULATED_MAP_ASSETS.length, license: 'Modo Simulado' },
      { source_key: 'era5_nwp', display_name: 'ERA5 / ECMWF Vintages (Simulado)', category: 'clima', provider_org: 'ECMWF', status: 'conectado', freshness: 'recente', row_count: 3, license: 'Modo Simulado' },
    ];
    return { total_sources: sources.length, connected_count: sources.length, stale_count: 0, stale_alerts: [], sources };
  }

  if (subPath === '/market/skill-scoreboard') {
    return {
      status: 'conectado',
      subsystem: subNorm,
      window_days: Number(params.get('window_days') || 30),
      scores: [
        { model: 'LightGBM Quantile + Conformal', target: 'WIND', sample_count: 720, mae_mw: 490.8, cnmae_pct: 3.1, rmse_mw: 642.1, bias_mw: -12.4, pinball_mean: 118.2, cover_p10_p90: 0.834, gate_status: 'calculated' },
        { model: 'SARIMA Kalman', target: 'WIND', sample_count: 720, mae_mw: 474.2, cnmae_pct: 3.0, rmse_mw: 646.1, bias_mw: 8.6, pinball_mean: 131.5, cover_p10_p90: 0.796, gate_status: 'calculated' },
        { model: 'LightGBM Quantile + Conformal', target: 'SOLAR', sample_count: 720, mae_mw: 218.4, cnmae_pct: 3.4, rmse_mw: 301.2, bias_mw: -6.2, pinball_mean: 64.8, cover_p10_p90: 0.822, gate_status: 'calculated' },
        { model: 'LightGBM Quantile + Conformal', target: 'LOAD', sample_count: 720, mae_mw: 312.0, cnmae_pct: 2.1, rmse_mw: 418.7, bias_mw: 14.1, pinball_mean: 88.4, cover_p10_p90: 0.841, gate_status: 'calculated' },
      ],
    };
  }

  if (subPath === '/market/portfolios') {
    if (method === 'POST') {
      const vol = Number(body.volume_mwmed || 20);
      const strike = Number(body.strike_price_brl_mwh || 155);
      const pld = getScale(String(body.subsystem || subNorm)).pldBase;
      const mtm = Number(((strike - pld) * vol).toFixed(2));
      const created = {
        id: Date.now(),
        contract_name: String(body.contract_name || 'Contrato Simulado'),
        contract_type: String(body.contract_type || 'PPA_SOLAR'),
        subsystem: String(body.subsystem || subNorm),
        volume_mwmed: vol,
        strike_price_brl_mwh: strike,
        counterparty: String(body.counterparty || 'Contraparte Simulada'),
        flexibility_pct: Number(body.flexibility_pct || 0),
        current_pld_brl_mwh: pld,
        mtm_hourly_brl: mtm,
        estimated_monthly_result_brl: Number((mtm * 720).toFixed(0)),
        status: 'ATIVO',
      };
      simulatedPortfolios = [created, ...simulatedPortfolios];
      return { status: 'created', id: created.id, contract_name: created.contract_name };
    }
    const totalVol = simulatedPortfolios.reduce((s, c) => s + c.volume_mwmed, 0);
    const weightedStrike = totalVol > 0 ? simulatedPortfolios.reduce((s, c) => s + c.strike_price_brl_mwh * c.volume_mwmed, 0) / totalVol : 0;
    const totalMtm = simulatedPortfolios.reduce((s, c) => s + c.mtm_hourly_brl, 0);
    const hourlyExposure = Array.from({ length: 24 }, (_, hour) => {
      const p50 = Number((scale.pldBase + (hour >= 18 && hour <= 21 ? 45 : hour >= 11 && hour <= 15 ? -20 : 0)).toFixed(2));
      return { hour, pld_p50_brl_mwh: p50, pld_p90_brl_mwh: Number((p50 + 28).toFixed(2)), portfolio_mtm_brl_h: Number((totalMtm * (hour >= 18 && hour <= 21 ? 0.65 : 1.15)).toFixed(2)), price_samples: 30 };
    });
    return {
      status: 'conectado',
      contracts_count: simulatedPortfolios.length,
      total_volume_mwmed: totalVol,
      weighted_avg_strike_brl_mwh: Number(weightedStrike.toFixed(2)),
      total_mtm_hourly_brl: Number(totalMtm.toFixed(2)),
      total_estimated_monthly_result_brl: Number((totalMtm * 720).toFixed(0)),
      contracts: simulatedPortfolios,
      hourly_exposure: hourlyExposure,
      hourly_exposure_profile: hourlyExposure,
      latest_plds: { NE: 118.4, SE: 142.8, S: 136.5, N: 112.9 },
    };
  }

  if (subPath.startsWith('/market/portfolios/') && method === 'DELETE') {
    const id = Number(subPath.split('/').pop());
    simulatedPortfolios = simulatedPortfolios.filter((c) => c.id !== id);
    return { status: 'deleted', id };
  }

  if (subPath === '/market/scenarios/stress-test') {
    const pldShock = Number(body.pld_shock_pct ?? 20);
    const curtShock = Number(body.curtailment_shock_pct ?? 15);
    const enaShock = Number(body.ena_shock_pct ?? -20);
    const baseMonthly = simulatedPortfolios.reduce((s, c) => s + c.estimated_monthly_result_brl, 0);
    const stressed = Math.round(baseMonthly * (1 - (pldShock * 0.008 + curtShock * 0.012 + Math.abs(enaShock) * 0.006)));
    return {
      status: 'calculated',
      risk_metrics: {
        value_at_risk_95_monthly_brl: Math.abs(Math.round(baseMonthly * 0.28 + Math.abs(pldShock) * 14500)),
        earnings_at_risk_monthly_brl: Math.abs(Math.round(baseMonthly - stressed)),
        interpretation: `Simulação de choque (PLD ${pldShock >= 0 ? '+' : ''}${pldShock}%, Curtailment +${curtShock}%, ENA ${enaShock}%) sobre carteira ativa.`,
      },
      scenarios: {
        base: { label: 'Cenário Base Atual', monthly_result_brl: Math.round(baseMonthly), delta_vs_base_brl: 0, pld_effective_brl_mwh: scale.pldBase },
        stress_custom: { label: 'Choque Configurado', monthly_result_brl: stressed, delta_vs_base_brl: Math.round(stressed - baseMonthly), pld_effective_brl_mwh: Number((scale.pldBase * (1 + pldShock / 100)).toFixed(2)) },
        severo_hidro: { label: 'Estresse Hídrico Severo (ENA -35%)', monthly_result_brl: Math.round(baseMonthly * 0.62), delta_vs_base_brl: Math.round(-baseMonthly * 0.38), pld_effective_brl_mwh: Number((scale.pldBase * 1.48).toFixed(2)) },
      },
    };
  }

  if (subPath === '/market/scenarios/historical') {
    return {
      status: 'parcial',
      subsystem: subNorm,
      scenarios: [
        { key: 'crise_hidrica_2021', name: 'Crise hídrica 2021', status: 'replay_disponivel', observations: { hydro_days: 365, min_ear_pct: 17.4, mean_pld_brl_mwh: 412.6 }, missing_reason: null },
        { key: 'super_curtailment', name: 'Super-curtailment renovável NE', status: 'replay_disponivel', observations: { ene_events: 142, ene_energy_mwh: 18420 }, missing_reason: null },
        { key: 'domo_calor_el_nino', name: 'Domo de calor / El Niño', status: 'replay_disponivel', observations: { temperature_vintage_points: 96 }, missing_reason: null },
        { key: 'saturacao_intercambio_ne_se', name: 'Saturação intercâmbio NE → SE/CO', status: 'replay_disponivel', observations: { operator_flow_points: 168 }, missing_reason: null },
      ],
    };
  }

  if (subPath === '/market/om-windows') {
    const windows = Array.from({ length: 8 }, (_, idx) => ({
      event_time: `2026-09-${pad2(16 + Math.floor(idx / 2))}T${pad2(idx % 2 === 0 ? 11 : 14)}:00:00`,
      wind_p50_mw: Math.round(scale.wind * 0.34),
      solar_p50_mw: Math.round(scale.solar * 0.42),
      generation_p50_mw: Math.round(scale.wind * 0.34 + scale.solar * 0.42),
    }));
    return {
      status: 'candidatos_com_gate_pendente',
      subsystem: subNorm,
      generation_threshold_p25_mw: Math.round(scale.wind * 0.4),
      candidate_count: windows.length,
      windows,
      safety_gate: { safe_to_schedule: false, weather_status: 'Modo Simulado — validar rajadas e CAPE em campo antes da execução.', electrical_status: 'simulado' },
    };
  }

  if (subPath === '/market/retail/tariffs') {
    return {
      status: 'conectado',
      bandeira_vigente: 'AMARELA',
      bandeiras_catalogo: {
        VERDE: { label: 'Bandeira Verde', adicional_mwh: 0 },
        AMARELA: { label: 'Bandeira Amarela', adicional_mwh: 18.85 },
        VERMELHA_1: { label: 'Vermelha Patamar 1', adicional_mwh: 44.63 },
        VERMELHA_2: { label: 'Vermelha Patamar 2', adicional_mwh: 78.77 },
      },
      distributors_count: SIMULATED_RETAIL_TARIFFS.length,
      tariffs: SIMULATED_RETAIL_TARIFFS,
    };
  }

  if (subPath === '/market/retail/migration-calculator') {
    const distCode = String(body.distributor_code || 'ENEL_SP').toUpperCase();
    const dist = SIMULATED_RETAIL_TARIFFS.find((t) => t.distributor_code === distCode) ?? SIMULATED_RETAIL_TARIFFS[0];
    const mwh = Number(body.consumption_mwh_month ?? 250);
    const peakRatio = Number(body.peak_ratio ?? 0.15);
    const freePrice = Number(body.free_market_energy_price_brl_mwh ?? 170);
    const bandeiraAdd = body.bandeira === 'VERMELHA_2' ? 78.77 : body.bandeira === 'VERMELHA_1' ? 44.63 : body.bandeira === 'VERDE' ? 0 : 18.85;

    const peakMwh = mwh * peakRatio;
    const offPeakMwh = mwh * (1 - peakRatio);
    const cativoTotal = peakMwh * (dist.tusd_ponta_mwh + dist.te_ponta_mwh) + offPeakMwh * (dist.tusd_fora_ponta_mwh + dist.te_fora_ponta_mwh) + mwh * bandeiraAdd;
    const livreTotal = peakMwh * dist.tusd_ponta_mwh + offPeakMwh * dist.tusd_fora_ponta_mwh + mwh * (freePrice + 15);
    const ecoMensal = Math.max(0, cativoTotal - livreTotal);
    const ecoPct = cativoTotal > 0 ? Number(((ecoMensal / cativoTotal) * 100).toFixed(1)) : 0;
    const smfCost = 38000;

    return {
      status: 'calculated',
      distributor: dist.distributor_name,
      cativo_acr: { total_mensal_brl: Math.round(cativoTotal) },
      mercado_livre_acl: { total_mensal_brl: Math.round(livreTotal) },
      economia: {
        economia_mensal_brl: Math.round(ecoMensal),
        economia_anual_brl: Math.round(ecoMensal * 12),
        economia_percentual: ecoPct,
        custo_adequacao_smf_brl: smfCost,
        payback_estimado_meses: ecoMensal > 0 ? Math.max(1, Math.round(smfCost / ecoMensal)) : 0,
      },
    };
  }

  return { status: 'conectado', simulated: true };
}

// ============================================================================
// Roteador Principal de Requisições Simuladas
// ============================================================================

export async function resolveSimulatedRequest<T>(
  rawPath: string,
  options: RequestInit = {},
): Promise<T> {
  const method = (options.method || 'GET').toUpperCase();
  const [pathOnly, queryString = ''] = rawPath.split('?');
  const normalizedPath = pathOnly.startsWith('/') ? pathOnly : `/${pathOnly}`;
  const params = new URLSearchParams(queryString);
  let body: Record<string, unknown> = {};
  if (typeof options.body === 'string' && options.body.trim()) {
    try {
      body = JSON.parse(options.body) as Record<string, unknown>;
    } catch {
      body = {};
    }
  }

  if (normalizedPath === '/health') {
    return {
      status: 'healthy',
      timestamp: new Date().toISOString(),
      version: '0.1.0-simulated',
      mode: 'simulated',
    } as T;
  }

  if (normalizedPath === '/metrics') {
    return '# simulated_mode 1\n' as T;
  }

  if (normalizedPath === '/generation/observations') {
    return buildGenerationObservations(params) as T;
  }

  if (normalizedPath === '/load/observations') {
    return buildLoadObservations(params) as T;
  }

  if (normalizedPath === '/system/net-ramp') {
    return buildNetRamp(params) as T;
  }

  if (normalizedPath === '/system/kpis') {
    const sub = normSub(params.get('subsystem') || 'NE');
    const last = computeHourlyValues(sub, TIMELINE_168H.length - 1, 18);
    return {
      subsystem: sub,
      latest_timestamp: formatIsoUtc(TIMELINE_168H[TIMELINE_168H.length - 1]),
      wind_generation_mw: last.wind,
      total_load_mw: last.load,
      net_load_mw: Number((last.load - last.wind).toFixed(1)),
      capacity_factor_pct: 64.2,
      frequency_hz: 60.0,
      active_critical_ramps: 2,
      pending_recommendations: 6,
      total_forecasts: 204766,
      grid_status: 'NORMAL',
    } as T;
  }

  if (normalizedPath === '/forecasts') {
    return buildForecasts(params) as T;
  }

  if (normalizedPath === '/ramp-events') {
    return buildRampEvents(params) as T;
  }

  if (normalizedPath === '/bottlenecks') {
    return buildBottlenecks() as T;
  }

  if (normalizedPath === '/recommendations') {
    return buildRecommendations() as T;
  }

  if (normalizedPath === '/mpc/recommendations') {
    return buildMpcRecommendations() as T;
  }

  if (normalizedPath === '/scientific/metrics') {
    return buildScientificMetrics() as T;
  }

  if (normalizedPath === '/scientific/conformal-band') {
    const hours = Number(params.get('horizon_hours') || 24);
    return {
      q_score: 3.00027,
      hours,
      band: Array.from({ length: hours }, (_, i) => ({
        hour: i,
        p50_mw: 11200 + Math.sin(i / 3) * 2400,
        lower_mw: 9400 + Math.sin(i / 3) * 2400,
        upper_mw: 13100 + Math.sin(i / 3) * 2400,
      })),
    } as T;
  }

  if (normalizedPath === '/map/assets') {
    const sub = params.get('subsystem');
    const filtered = sub && sub !== 'ALL'
      ? SIMULATED_MAP_ASSETS.filter((a) => a.subsystem === sub || (sub === 'SE' && a.subsystem === 'SE_CO'))
      : SIMULATED_MAP_ASSETS;
    return { assets: filtered, count: filtered.length } as T;
  }

  if (normalizedPath === '/map/transmission') {
    const sub = params.get('subsystem');
    const filtered = sub && sub !== 'ALL'
      ? SIMULATED_LINES.filter((l) => l.subsystem === sub || l.subsystem.includes(sub))
      : SIMULATED_LINES;
    return { lines: filtered, count: filtered.length } as T;
  }

  if (normalizedPath === '/map/weather') {
    return buildMapWeather() as T;
  }

  if (normalizedPath === '/map/ramp-alerts') {
    return buildMapRampAlerts() as T;
  }

  if (normalizedPath === '/nzb/scenarios') {
    return {
      count: NZB_SCENARIOS.length,
      total_curated: NZB_SCENARIOS.length,
      total_raw_in_db: 57,
      audit_note_id3: 'Evidência E002: ID 3 omitido oficialmente na planilha NZBv1.0 (38 variáveis efetivas).',
      hydro_basins_audit: { table39: 16, implemented: 15, total_gw: 100.38 },
      scenarios: NZB_SCENARIOS,
    } as T;
  }

  if (normalizedPath === '/nzb/topology/7zones/flows' || normalizedPath === '/nzb/topology/7zones') {
    return buildTopology7ZonesFlows(params.get('subsystem') || 'NE') as T;
  }

  const nzbMatch = normalizedPath.match(/^\/nzb\/scenarios\/([^/]+)\/(.+)$/);
  if (nzbMatch) {
    const scenarioId = decodeURIComponent(nzbMatch[1]);
    const action = nzbMatch[2];
    if (action === 'parameters') return buildNzbParameters(scenarioId) as T;
    if (action === 'stress') return buildNzbStress(scenarioId, body) as T;
    if (action === 'tdr-comparison') return buildNzbTdrComparison(scenarioId, params) as T;
    return { scenario_id: scenarioId, total_rows: 0, data: [] } as T;
  }

  if (normalizedPath === '/agents') {
    return [
      { id: 'nowcasting-agent', name: 'NowcastingAgent', status: 'idle', domain: 'forecasting' },
      { id: 'dispatch-agent', name: 'DispatchRecommender', status: 'idle', domain: 'decision_support' },
      { id: 'grid-safety', name: 'GridSafetyAgent', status: 'idle', domain: 'decision_support' },
      { id: 'sentinel-guard', name: 'SentinelGuard', status: 'idle', domain: 'security' },
    ] as T;
  }

  if (normalizedPath === '/queue/stats') {
    return {
      jobs_by_status: { completed: 42, pending: 0, running: 0 },
      running_jobs: 0,
      agents_by_status: { idle: 4, busy: 0 },
      workers: 4,
      queue_running: true,
    } as T;
  }

  if (normalizedPath === '/jobs') {
    return [] as T;
  }

  if (normalizedPath === '/data-catalog') {
    return { manifests_count: 4, manifests: [], tracked_files_count: 12, tracked_files: [] } as T;
  }

  if (normalizedPath === '/validation-runs') {
    return { total_runs: 3, runs: [] } as T;
  }

  if (normalizedPath.startsWith('/market/')) {
    return buildMarketResponse(normalizedPath, params, method, body) as T;
  }

  if (normalizedPath === '/chat/message') {
    return {
      response:
        'Modo Simulado ativo: os dados exibidos representam séries demonstrativas baseadas no protocolo ONS-SIN (Q = 3,00027, cenários NZB 2050 e topologia 7 zonas). Para consultas ao vivo no banco SQLite/LLM local, conecte-se ao servidor da máquina.',
      context: {},
    } as T;
  }

  return {} as T;
}

/**
 * Cria uma resposta SSE sintética para o ChatPanel quando em Modo Simulado.
 */
export function createSimulatedChatStreamResponse(
  messages: Array<{ role: string; content: string }>,
  context?: Record<string, unknown>,
): Response {
  const lastUser = [...messages].reverse().find((m) => m.role === 'user')?.content?.toLowerCase() ?? '';
  const sub = String(context?.subsystem || 'NE');

  let reply =
    `[Modo Simulado · ${sub}] O Cockpit está operando com dados simulados locais (servidor da máquina offline ou modo demonstração selecionado).\n\n`;

  if (lastUser.includes('nzb') || lastUser.includes('2050') || lastUser.includes('tdr')) {
    reply +=
      '• Cenário referência NZB10_EP (2050): 297,2 GW Solar, 132,6 GW Eólica e 65,8 GW BESS.\n' +
      '• Ponte TDR Híbrida OpSDA (8 regulares + 4 críticas): preserva 100% do pico de rampa (14.850 MW/h) com erro de balanço energético 0,000% (8.760 h).\n' +
      '• Reserva dinâmica conformal (Q = 3,00027): elimina déficit de reserva nas rampas vespertinas.';
  } else if (lastUser.includes('bess') || lastUser.includes('bateria') || lastUser.includes('mpc')) {
    reply +=
      '• Despacho MPC Estocástico (CVaR 95%): recarga solar diurna (10h–15h) e descarga coordenada na ponta vespertina (17h–21h), reduzindo o custo operacional esperado em ~15,4% frente ao baseline determinístico.\n' +
      '• Ativos em destaque: BESS Registro (200 MW) e BESS Pólo NE (250 MW).';
  } else if (lastUser.includes('rampa') || lastUser.includes('conformal') || lastUser.includes('imperatriz') || lastUser.includes('fluxo')) {
    reply +=
      `• Alerta OpSDA simulado (${sub}): queda vespertina de -2.840 MW (-47,3 MW/min) monitorada com bandas P10/P50/P90 (cobertura global 83,4% · 80,1% em rampas severas).\n` +
      '• Tronco 500 kV NE→SE (Imperatriz): carregamento simulado em 84,2% (1.896 MW livres frente ao limite transitório de 12.000 MW).';
  } else {
    reply +=
      'Você pode explorar todas as telas (Painel Geral, Rampas & IA, Contingências, Fontes, Gêmeo Digital 7 Zonas, MPC, Rigor Científico, Planejamento NZB 2050 e Mercado) com dados simulados.\n' +
      'Quando ligar o servidor local da máquina, clique no indicador "Dados Simulados" no topo para reconectar em modo Online.';
  }

  const encoder = new TextEncoder();
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      const payload = `data: ${JSON.stringify({ content: reply })}\n\n` +
        `data: ${JSON.stringify({ done: true, metadata: { simulated: true } })}\n\n`;
      controller.enqueue(encoder.encode(payload));
      controller.close();
    },
  });

  return new Response(stream, {
    status: 200,
    headers: { 'Content-Type': 'text/event-stream; charset=utf-8' },
  });
}

/**
 * Gera arquivo CSV/JSON simulado para exportação PSR Factory no módulo de Mercado.
 */
export function createSimulatedPsrFactoryBlob(subsystem = 'NE', format: 'csv' | 'json' = 'csv'): Blob {
  const sub = normSub(subsystem);
  const rows = TIMELINE_168H.slice(-24).map((dt, i) => {
    const vals = computeHourlyValues(sub, TIMELINE_168H.length - 24 + i, dt.getHours());
    const net = Number((vals.load - (vals.wind + vals.solar)).toFixed(2));
    return {
      timestamp_local: formatIsoUtc(dt),
      subsystem: sub,
      load_p50_mw: vals.load,
      wind_p50_mw: vals.wind,
      solar_p50_mw: vals.solar,
      net_load_p50_mw: net,
      mode: 'simulated',
    };
  });

  if (format === 'json') {
    return new Blob([JSON.stringify({ status: 'simulado', subsystem: sub, rows }, null, 2)], {
      type: 'application/json;charset=utf-8',
    });
  }

  const header = Object.keys(rows[0]).join(',');
  const csv = [header, ...rows.map((r) => Object.values(r).join(','))].join('\n');
  return new Blob([csv], { type: 'text/csv;charset=utf-8' });
}
