/**
 * React Hooks for Hermes Orchestrator API
 * Cockpit ONS-SIN
 */

import { useState, useEffect, useCallback } from 'react';
import { api } from '../services/api';
import type { GenerationObservationsResponse, LoadObservationsResponse, NetRampResponse, Recommendation } from '../services/api';

/**
 * Serializa params para dependência estável de useCallback/useEffect.
 * Evita loop de fetch quando parametros são objetos literais recriados a cada render.
 */
function paramsKey(params?: Record<string, unknown>): string {
  if (!params) return '{}';
  const keys = Object.keys(params).sort();
  return JSON.stringify(keys.map((k) => [k, params[k]]));
}

/**
 * Hook for fetching forecasts
 */
export function useForecasts(params?: {
  subsystem?: string;
  horizon?: string;
  model?: string;
  limit?: number;
}) {
  const [data, setData] = useState<unknown[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const key = paramsKey(params);

  const fetch = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const result = await api.forecasts.list(params);
      setData(result || []);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to fetch forecasts');
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  useEffect(() => {
    fetch();
  }, [fetch]);

  return { data, loading, error, refetch: fetch };
}

/**
 * Hook for fetching ramp events
 */
export function useRampEvents(params?: {
  subsystem?: string;
  severity?: string;
  limit?: number;
}) {
  const [data, setData] = useState<unknown[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const key = paramsKey(params);

  const fetch = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const result = await api.rampEvents.list(params);
      setData(result || []);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to fetch ramp events');
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  useEffect(() => {
    fetch();
  }, [fetch]);

  return { data, loading, error, refetch: fetch };
}

/**
 * Hook for fetching recommendations
 */
export function useRecommendations(params?: {
  rampEventId?: string;
  status?: string;
  limit?: number;
}) {
  const [data, setData] = useState<unknown[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const key = paramsKey(params);

  const fetch = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const result = await api.recommendations.list(params);
      setData(result || []);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to fetch recommendations');
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  useEffect(() => {
    fetch();
  }, [fetch]);

  return { data, loading, error, refetch: fetch };
}

/**
 * Hook for job queue stats
 */
export function useQueueStats(intervalMs = 5000) {
  const [data, setData] = useState<{
    jobs_by_status: Record<string, number>;
    running_jobs: number;
    agents_by_status: Record<string, number>;
    workers: number;
    queue_running: boolean;
  } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetch = useCallback(async () => {
    try {
      const result = await api.jobs.stats();
      setData(result);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to fetch queue stats');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetch();
    const interval = setInterval(fetch, intervalMs);
    return () => clearInterval(interval);
  }, [fetch, intervalMs]);

  return { data, loading, error, refetch: fetch };
}

/**
 * Hook for agents health
 */
export function useAgents() {
  const [data, setData] = useState<unknown[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetch = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const result = await api.agents.list();
      setData(result || []);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to fetch agents');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetch();
  }, [fetch]);

  return { data, loading, error, refetch: fetch };
}

/**
 * Hook for health check
 */
export function useHealth() {
  const [data, setData] = useState<{ status: string; timestamp: string } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetch = useCallback(async () => {
    try {
      const result = await api.health();
      setData(result);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Health check failed');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetch();
  }, [fetch]);

  return { data, loading, error, refetch: fetch };
}

export function useGenerationObservations(params?: {
  subsystem?: string;
  technology?: string;
  start?: string;
  end?: string;
  limit?: number;
  offset?: number;
}) {
  const subsystem = params?.subsystem ?? 'NE';
  const technology = params?.technology ?? 'Eólica';
  const start = params?.start;
  const end = params?.end;
  const limit = params?.limit ?? 20000;
  const offset = params?.offset ?? 0;
  const [data, setData] = useState<GenerationObservationsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetch = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const result = await api.generation.observations({
        subsystem,
        technology,
        start,
        end,
        limit,
        offset,
      });
      setData(result);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Falha ao carregar a série observada');
    } finally {
      setLoading(false);
    }
  }, [subsystem, technology, start, end, limit, offset]);

  useEffect(() => {
    void fetch();
  }, [fetch]);

  return { data, loading, error, refetch: fetch };
}

/**
 * Hook for observed ONS load (curva-carga AT/total) — load_observations table.
 */
export function useLoadObservations(params?: {
  subsystem?: string;
  start?: string;
  end?: string;
  limit?: number;
  offset?: number;
}) {
  const subsystem = params?.subsystem ?? 'NE';
  const start = params?.start;
  const end = params?.end;
  const limit = params?.limit ?? 20000;
  const offset = params?.offset ?? 0;
  const [data, setData] = useState<LoadObservationsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetch = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const result = await api.load.observations({
        subsystem,
        start,
        end,
        limit,
        offset,
      });
      setData(result);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Falha ao carregar a série de carga');
    } finally {
      setLoading(false);
    }
  }, [subsystem, start, end, limit, offset]);

  useEffect(() => {
    void fetch();
  }, [fetch]);

  return { data, loading, error, refetch: fetch };
}

/**
 * Hook for the system net-ramp series (gen eólica+solar+hidro − carga).
 */
export function useNetRamp(params?: {
  subsystem?: string;
  start?: string;
  end?: string;
  limit?: number;
}) {
  const subsystem = params?.subsystem ?? 'NE';
  const start = params?.start;
  const end = params?.end;
  const limit = params?.limit ?? 20000;
  const [data, setData] = useState<NetRampResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetch = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const result = await api.system.netRamp({ subsystem, start, end, limit });
      setData(result);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Falha ao carregar a rampa líquida');
    } finally {
      setLoading(false);
    }
  }, [subsystem, start, end, limit]);

  useEffect(() => {
    void fetch();
  }, [fetch]);

  return { data, loading, error, refetch: fetch };
}


/**
 * Hook for fetching MPC recommendations
 * Filters recommendations that have MPC-specific actions
 */
export function useMpcRecommendations(params?: {
  subsystem?: string;
  limit?: number;
}) {
  const [data, setData] = useState<Recommendation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const key = paramsKey(params);

  const fetch = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const result = await api.recommendations.mpc(params);
      // Filter for MPC recommendations (those with MPC actions)
      const mpcRecs = (result || []).filter((r) => {
        const actions = (r.actions_json || {}) as Record<string, unknown>;
        return actions.battery_charge_kw !== undefined ||
               actions.battery_discharge_kw !== undefined ||
               actions.hydro_turbine_flow_lps !== undefined ||
               actions.grid_import_kw !== undefined;
      });
      setData(mpcRecs);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to fetch MPC recommendations');
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  useEffect(() => {
    fetch();
  }, [fetch]);

  return { data, loading, error, refetch: fetch };
}

/**
 * Hook for real-time operational KPIs for ONS Operator
 */
export function useSystemKpis(subsystem: string = 'NE') {
  const [data, setData] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetch = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const res = await api.system.kpis({ subsystem });
      setData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Falha ao buscar KPIs');
    } finally {
      setLoading(false);
    }
  }, [subsystem]);

  useEffect(() => {
    fetch();
    const interval = setInterval(fetch, 15000); // 15s poll
    return () => clearInterval(interval);
  }, [fetch]);

  return { data, loading, error, refetch: fetch };
}

/**
 * Hook for academic scientific validation metrics
 */
export function useScientificMetrics() {
  const [data, setData] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetch = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const res = await api.scientific.metrics();
      setData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Falha ao buscar métricas científicas');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetch();
  }, [fetch]);

  return { data, loading, error, refetch: fetch };
}

/**
 * Hook for data manifests catalog and validation runs
 */
export function useDataCatalog() {
  const [catalog, setCatalog] = useState<any | null>(null);
  const [validationRuns, setValidationRuns] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetch = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const [catRes, valRes] = await Promise.all([
        api.catalog.manifests(),
        api.catalog.validationRuns(),
      ]);
      setCatalog(catRes);
      setValidationRuns(valRes);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Falha ao buscar catálogo de dados');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetch();
  }, [fetch]);

  return { catalog, validationRuns, loading, error, refetch: fetch };
}


