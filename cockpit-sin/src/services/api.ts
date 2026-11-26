/**
 * Hermes Orchestrator API Client
 * Cockpit ONS-SIN
 */

import { getRuntimeApiBase, isSimulatedMode } from './connection';
import {
  createSimulatedChatStreamResponse,
  createSimulatedPsrFactoryBlob,
  resolveSimulatedRequest,
} from './simulatedData';

/**
 * Prefixes domain API paths with /api/v1, keeping root-only endpoints (/health, /metrics) untouched.
 * Usa dinamicamente a URL do servidor local conectado (getRuntimeApiBase).
 */
function buildUrl(path: string): string {
  const apiBase = getRuntimeApiBase();
  const rootOnly = ['/health', '/metrics'];
  if (rootOnly.some((p) => path === p || path.startsWith(`${p}?`) || path.startsWith(`${p}/`))) {
    return `${apiBase}${path}`;
  }
  return `${apiBase}/api/v1${path.startsWith('/') ? path : `/${path}`}`;
}

/**
 * Generic API request function
 */
async function request<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  if (isSimulatedMode()) {
    return resolveSimulatedRequest<T>(path, options);
  }

  const url = buildUrl(path);

  const response = await fetch(url, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(`API Error ${response.status}: ${JSON.stringify(error)}`);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json();
}

/**
 * Build query string from params object
 */
function buildQuery(params: Record<string, unknown> = {}): string {
  const searchParams = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null) {
      if (Array.isArray(value)) {
        value.forEach(v => searchParams.append(key, String(v)));
      } else {
        searchParams.append(key, String(value));
      }
    }
  }
  const query = searchParams.toString();
  return query ? `?${query}` : '';
}

export interface GenerationObservation {
  source_timestamp: string;
  value_mwmed: number | null;
  quality_status: 'complete' | 'incomplete';
  quality_flags: string[];
  source_component_count: number;
  missing_component_count: number;
  negative_component_count: number;
  source_filename: string;
  source_time_basis: string;
}

export interface GenerationObservationsResponse {
  data: GenerationObservation[];
  page: { total: number; limit: number; offset: number; has_more: boolean };
  series: {
    subsystem: string;
    technology: string;
    unit: string;
    frequency: string;
    aggregation_level: string;
    transform_version: string;
    source_time_basis: string;
  };
  quality: {
    complete_observations: number;
    incomplete_observations: number;
    missing_components: number;
    negative_components: number;
    first_timestamp: string | null;
    last_timestamp: string | null;
  };
}

export interface LoadObservation {
  source_timestamp: string;
  value_mwmed: number | null;
  quality_status: 'complete' | 'incomplete';
  quality_flags: string[];
  source_component_count: number;
  missing_component_count: number;
  negative_component_count: number;
  source_filename: string;
  source_time_basis: string;
}

export interface LoadObservationsResponse {
  data: LoadObservation[];
  page: { total: number; limit: number; offset: number; has_more: boolean };
  series: {
    subsystem: string;
    unit: string;
    frequency: string;
    aggregation_level: string;
    voltage_level: string;
    consumer_class: string;
    transform_version: string;
    source_time_basis: string;
  };
  quality: {
    complete_observations: number;
    incomplete_observations: number;
    missing_components: number;
    negative_components: number;
    first_timestamp: string | null;
    last_timestamp: string | null;
  };
}

export interface NetRampPoint {
  source_timestamp: string;
  wind_mwmed: number | null;
  solar_mwmed: number | null;
  hydro_mwmed: number | null;
  load_mwmed: number | null;
  net_mwmed: number | null;
}

export interface NetRampResponse {
  data: NetRampPoint[];
  page: { total: number; limit: number; offset: number; has_more: boolean };
  series: {
    subsystem: string;
    unit: string;
    frequency: string;
    net_formula: string;
    sources: string[];
  };
  quality: {
    hours_returned: number;
    hours_with_load: number;
    hours_missing_load: number;
  };
}

/**
 * API Client with typed methods
 */
export const api = {
  // Health & Metrics
  health: () => request<{ status: string; timestamp: string; version?: string }>('/health'),
  metrics: () => request<string>('/metrics'),

  // Jobs
  jobs: {
    list: (params?: { status?: string; domain?: string; agent?: string; limit?: number; offset?: number }) =>
      request<any[]>(
        `/jobs${buildQuery(params as Record<string, unknown>)}`
      ),
    create: (data: { domain: string; agent: string; action: string; payload: Record<string, unknown>; priority?: number; depends_on?: string[]; scheduled_at?: string; max_retries?: number; timeout_sec?: number }) =>
      request<any>(
        '/jobs',
        { method: 'POST', body: JSON.stringify(data) }
      ),
    get: (jobId: string) =>
      request<any>(`/jobs/${jobId}`),
    cancel: (jobId: string) =>
      request<{ success: boolean }>(
        `/jobs/${jobId}/cancel`,
        { method: 'POST' }
      ),
    retry: (jobId: string) =>
      request<any>(
        `/jobs/${jobId}/retry`,
        { method: 'POST' }
      ),
    stats: () =>
      request<{ jobs_by_status: Record<string, number>; running_jobs: number; agents_by_status: Record<string, number>; workers: number; queue_running: boolean }>('/queue/stats'),
  },

  // Forecasts
  forecasts: {
    list: (params?: { subsystem?: string; horizon?: string; model?: string; limit?: number }) =>
      request<any[]>(
        `/forecasts${buildQuery(params as Record<string, unknown>)}`
      ),
  },

  // Real ONS generation observations (not model forecasts)
  generation: {
    observations: (params?: {
      subsystem?: string;
      technology?: string;
      start?: string;
      end?: string;
      limit?: number;
      offset?: number;
    }) =>
      request<GenerationObservationsResponse>(
        `/generation/observations${buildQuery((params ?? {}) as Record<string, unknown>)}`
      ),
  },

  // Real ONS load observations (curva-carga, Fase 4)
  load: {
    observations: (params?: {
      subsystem?: string;
      start?: string;
      end?: string;
      limit?: number;
      offset?: number;
    }) =>
      request<LoadObservationsResponse>(
        `/load/observations${buildQuery((params ?? {}) as Record<string, unknown>)}`
      ),
  },

  // System crossings: net ramp = (gen eólica+solar+hidro) − carga & Real-Time KPIs
  system: {
    kpis: (params?: { subsystem?: string }) =>
      request<{
        subsystem: string;
        latest_timestamp: string;
        wind_generation_mw: number;
        total_load_mw: number;
        net_load_mw: number;
        capacity_factor_pct: number;
        frequency_hz: number;
        active_critical_ramps: number;
        pending_recommendations: number;
        total_forecasts: number;
        grid_status: string;
      }>(`/system/kpis${buildQuery((params ?? {}) as Record<string, unknown>)}`),
    netRamp: (params?: {
      subsystem?: string;
      start?: string;
      end?: string;
      limit?: number;
    }) =>
      request<NetRampResponse>(
        `/system/net-ramp${buildQuery((params ?? {}) as Record<string, unknown>)}`
      ),
  },

  // Scientific & Validation Metrics for Academic Defense Committee
  scientific: {
    metrics: () =>
      request<any>('/scientific/metrics'),
    conformalBand: (params?: { subsystem?: string; horizon_hours?: number; apply_cutout_19th_feature?: boolean }) =>
      request<any>(`/scientific/conformal-band${buildQuery((params ?? {}) as Record<string, unknown>)}`),
  },
  nzb: {
    scenarios: () =>
      request<{
        total_curated: number;
        total_raw_in_db: number;
        audit_note_id3: string;
        hydro_basins_audit: Record<string, unknown>;
        scenarios: any[];
      }>('/nzb/scenarios'),
    parameters: (scenarioId: string) =>
      request<{
        scenario_id: string;
        canonical_code: string;
        label: string;
        effective_parameters_count: number;
        audit_note_id3: string;
        hydro_basins_audit: Record<string, unknown>;
        parameters: any[];
      }>(`/nzb/scenarios/${encodeURIComponent(scenarioId)}/parameters`),
    capacity: (scenarioId: string, params?: { subsystem?: string; year?: number }) =>
      request<{
        scenario_id: string;
        total_rows: number;
        data: any[];
      }>(`/nzb/scenarios/${encodeURIComponent(scenarioId)}/capacity${buildQuery((params ?? {}) as Record<string, unknown>)}`),
    netRamp: (scenarioId: string, params?: { subsystem?: string; year?: number }) =>
      request<{
        scenario_id: string;
        subsystem: string;
        year: number;
        total_hours: number;
        data: any[];
      }>(`/nzb/scenarios/${encodeURIComponent(scenarioId)}/net-ramp${buildQuery((params ?? {}) as Record<string, unknown>)}`),
    stress: (
      scenarioId: string,
      body: {
        subsystem?: string;
        year?: number;
        apply_conformal_reserve?: boolean;
        apply_cutout_19th_feature?: boolean;
      } = {}
    ) =>
      request<any>(`/nzb/scenarios/${encodeURIComponent(scenarioId)}/stress`, {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    tdrComparison: (scenarioId: string, params?: { subsystem?: string; year?: number }) =>
      request<any>(
        `/nzb/scenarios/${encodeURIComponent(scenarioId)}/tdr-comparison${buildQuery((params ?? {}) as Record<string, unknown>)}`
      ),
    topology7Zones: () =>
      request<{
        zones_count: number;
        interties_count: number;
        hydro_basins_count: number;
        total_hydro_installed_gw: number;
        hydro_basins_audit: Record<string, unknown>;
        zones: any[];
        interties: any[];
        hydro_basins: any[];
        active_bottlenecks: any[];
      }>('/nzb/topology/7zones'),
    topology7ZonesFlows: (subsystem = 'NE') =>
      request<{
        subsistema_filtro: string;
        zonas_7_sin: any[];
        interligacoes_8_corredores: any[];
        resumo_escoamento_imperatriz: {
          imperatriz_peak_export_mw: number;
          ne_se_transient_limit_mw: number;
          ne_se_corridor_utilization_pct: number;
          ne_se_remaining_margin_mw: number;
          bottleneck_alert: boolean;
          bottleneck_message: string;
        };
        gargalos_n1_ativos: any[];
      }>(`/nzb/topology/7zones/flows${buildQuery({ subsystem })}`),
    _tag: 'nzb_v4',
  },

  // Data Catalog & Quality Contract Runs
  catalog: {
    manifests: () =>
      request<{
        manifests_count: number;
        manifests: any[];
        tracked_files_count: number;
        tracked_files: any[];
      }>('/data-catalog'),
    validationRuns: () =>
      request<{
        total_runs: number;
        runs: any[];
      }>('/validation-runs'),
  },

  // Ramp Events
  rampEvents: {
    list: (params?: { subsystem?: string; severity?: string; limit?: number }) =>
      request<any[]>(
        `/ramp-events${buildQuery(params as Record<string, unknown>)}`
      ),
  },

  // Recorded grid bottlenecks
  bottlenecks: {
    list: (params?: { subsystem?: string; severity?: string; scenario?: string; limit?: number }) =>
      request<any[]>(`/bottlenecks${buildQuery((params ?? {}) as Record<string, unknown>)}`),
  },

  // Recommendations
  recommendations: {
    list: (params?: { ramp_event_id?: string; status?: string; limit?: number }) =>
      request<any[]>(
        `/recommendations${buildQuery(params as Record<string, unknown>)}`
      ),
    mpc: (params?: { limit?: number }) =>
      request<any[]>(
        `/mpc/recommendations${buildQuery(params as Record<string, unknown>)}`
      ),
  },

  // Agents
  agents: {
    list: () =>
      request<any[]>('/agents'),
    heartbeat: (agentId: string) =>
      request<{ success: boolean }>(
        `/agents/${agentId}/heartbeat`,
        { method: 'POST' }
      ),
  },

  // Map / GIS (DigitalTwinView)
  map: {
    assets: (params?: { subsystem?: string; zoom?: number; min_lon?: number; min_lat?: number; max_lon?: number; max_lat?: number }) =>
      request<any>(
        `/map/assets${buildQuery(params as Record<string, unknown>)}`
      ),
    transmission: (subsystem?: string) =>
      request<any>(`/map/transmission${subsystem ? `?subsystem=${subsystem}` : ''}`),
    weather: (params?: { min_lon?: number; min_lat?: number; max_lon?: number; max_lat?: number; step?: number }) =>
      request<any>(
        `/map/weather${buildQuery(params as Record<string, unknown>)}`
      ),
    rampAlerts: () =>
      request<any>('/map/ramp-alerts'),
  },

  // Chat / Hermes Agent
  chat: {
    stream: async (
      messages: Array<{ role: string; content: string }>,
      context?: Record<string, unknown>,
      signal?: AbortSignal,
    ) => {
      if (isSimulatedMode()) {
        return createSimulatedChatStreamResponse(messages, context);
      }
      const response = await fetch(buildUrl('/chat/stream'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ messages, context, stream: true }),
        signal,
      });
      if (!response.ok) {
        const error = await response.json().catch(() => ({}));
        throw new Error(`API Error ${response.status}: ${JSON.stringify(error)}`);
      }
      if (!response.body) throw new Error('A API não retornou um stream de resposta.');
      return response;
    },
    message: (messages: Array<{ role: string; content: string }>, context?: Record<string, unknown>) =>
      request<{ response: string; context: Record<string, unknown> }>('/chat/message', {
        method: 'POST',
        body: JSON.stringify({ messages, context, stream: false }),
      }),
  },

  // Simulation (Fase 5)
  simulation: {
    scenarios: () =>
      request<any[]>('/simulation/scenarios'),
    start: (scenarioId: string, speed: number = 5) =>
      request<any>('/simulation/start', {
        method: 'POST',
        body: JSON.stringify({ scenario_id: scenarioId, speed }),
      }),
    pause: () =>
      request<any>('/simulation/pause', { method: 'POST' }),
    setSpeed: (speed: number) =>
      request<any>('/simulation/speed', {
        method: 'POST',
        body: JSON.stringify({ speed }),
      }),
    reset: () =>
      request<any>('/simulation/reset', { method: 'POST' }),
    tick: () =>
      request<any>('/simulation/tick', { method: 'POST' }),
    state: () =>
      request<any>('/simulation/state'),
    report: () =>
      request<any>('/simulation/report'),
  },

  // Market Module (F1/F2/F3/F4/F5 — /api/v1/market/...)
  market: {
    status: () =>
      request<any>('/market/status'),
    health: (refresh = false) =>
      request<any>(`/market/health${buildQuery({ refresh })}`),
    syncPublicSources: () =>
      request<any>('/market/sync', { method: 'POST' }),
    overview: (subsystem = 'NE') =>
      request<any>(`/market/overview${buildQuery({ subsystem })}`),
    prices: (submarket = 'NE', limit = 168) =>
      request<any>(`/market/prices${buildQuery({ submarket, limit })}`),
    supply: (subsystem = 'NE', limit = 168) =>
      request<any>(`/market/supply${buildQuery({ subsystem, limit })}`),
    curtailmentAndRamps: (subsystem = 'NE') =>
      request<any>(`/market/curtailment-and-ramps${buildQuery({ subsystem })}`),
    assets: (subsystem?: string) =>
      request<any>(`/market/assets${buildQuery({ subsystem })}`),
    meteoVintages: (archiveNow = false) =>
      request<any>(`/market/meteo-vintages${buildQuery({ archive_now: archiveNow })}`),
    hydro: (subsystem = 'NE') =>
      request<any>(`/market/hydro${buildQuery({ subsystem })}`),
    bessSimulation: (params?: { subsystem?: string; bess_power_mw?: number; bess_energy_mwh?: number; roundtrip_efficiency?: number; poi_limit_mw?: number }) =>
      request<any>(`/market/bess-simulation${buildQuery((params ?? {}) as Record<string, unknown>)}`),
    regulation: () =>
      request<any>('/market/regulation'),
    journalList: (subsystem?: string) =>
      request<any>(`/market/journal${buildQuery({ subsystem })}`),
    journalCreate: (body: {
      subsystem: string;
      alert_category: string;
      trigger_reference: string;
      action_taken: string;
      responsible_operator?: string;
      observed_outcome?: string;
    }) =>
      request<any>('/market/journal', {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    sectionMetadata: (sectionId: string) =>
      request<any>(`/market/section/${encodeURIComponent(sectionId)}`),
    portfolios: (subsystem?: string) =>
      request<any>(`/market/portfolios${buildQuery({ subsystem })}`),
    createPortfolio: (body: any) =>
      request<any>('/market/portfolios', {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    deletePortfolio: (id: number) =>
      request<any>(`/market/portfolios/${id}`, { method: 'DELETE' }),
    stressTest: (body: { pld_shock_pct?: number; curtailment_shock_pct?: number; ena_shock_pct?: number }) =>
      request<any>('/market/scenarios/stress-test', {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    retailTariffs: (subsystem?: string) =>
      request<any>(`/market/retail/tariffs${buildQuery({ subsystem })}`),
    retailMigrationCalc: (body: any) =>
      request<any>('/market/retail/migration-calculator', {
        method: 'POST',
        body: JSON.stringify(body),
      }),
    deltaOns: (subsystem = 'NE') =>
      request<any>(`/market/delta-ons${buildQuery({ subsystem })}`),
    pldSombra: (subsystem = 'NE') =>
      request<any>(`/market/pld-sombra${buildQuery({ subsystem })}`),
    omWindows: (subsystem = 'NE') =>
      request<any>(`/market/om-windows${buildQuery({ subsystem })}`),
    skillScoreboard: (subsystem = 'NE', window_days = 30) =>
      request<any>(`/market/skill-scoreboard${buildQuery({ subsystem, window_days })}`),
    historicalScenarios: (subsystem = 'NE') =>
      request<any>(`/market/scenarios/historical${buildQuery({ subsystem })}`),
    hostingCapacity: (params?: { subsystem?: string; load_type?: string; additional_load_mw?: number; days?: number }) =>
      request<any>(`/market/hosting-capacity${buildQuery((params ?? {}) as Record<string, unknown>)}`),
    downloadPsrFactory: async (subsystem = 'NE', format: 'csv' | 'json' = 'csv') => {
      if (isSimulatedMode()) {
        return createSimulatedPsrFactoryBlob(subsystem, format);
      }
      const response = await fetch(buildUrl(`/market/export/psr-factory${buildQuery({ subsystem, format })}`));
      if (!response.ok) throw new Error(`API Error ${response.status}`);
      return response.blob();
    },
  },
};

// Shared domain types
export type Forecast = {
  id: string;
  subsystem: string;
  horizon: string;
  model: string;
  timestamp_utc: string;
  p10_mw: number;
  p50_mw: number;
  p90_mw: number;
  quantile_loss?: number;
  metadata?: Record<string, unknown>;
  real_mw?: number;
  observed_mw?: number;
  patchtst_mw?: number;
  informer_mw?: number;
  lightgbm_mw?: number;
  ramp_detected?: boolean;
  ramp_type?: string;
  ramp_severity?: string;
};

export type RampEvent = {
  id: string;
  subsystem: string;
  event_type: string;
  severity: string;
  start_time_utc: string;
  end_time_utc: string;
  delta_power_mw: number;
  ramp_rate_mw_min: number;
  primary_driver?: string;
  suggested_actions?: unknown[];
  status: string;
  created_at: string;
};

export type Recommendation = {
  id: string;
  ramp_event_id: string;
  asset_id: string;
  asset_name: string;
  asset_type: string;
  action: string;
  mw: number;
  response_time_min: number;
  cost_estimate?: number;
  confidence: number;
  status: string;
  created_at: string;
  executed_at?: string;
};
