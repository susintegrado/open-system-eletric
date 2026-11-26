/**
 * Gerenciamento de Modo de Dados (Online vs. Simulado) e Verificação do Servidor Local
 * Cockpit ONS-SIN
 */

export type DataMode = 'online' | 'simulated';

export interface ServerProbeResult {
  online: boolean;
  endpoint: string | null;
  label: string | null;
  latencyMs?: number;
  error?: string;
}

export interface ConnectionSnapshot {
  dataMode: DataMode;
  apiBaseUrl: string;
  connectedEndpointLabel: string | null;
  hasChosenMode: boolean;
}

const STORAGE_MODE_KEY = 'cockpit_sin_data_mode';
const STORAGE_API_BASE_KEY = 'cockpit_sin_api_base';
const STORAGE_ENDPOINT_LABEL_KEY = 'cockpit_sin_endpoint_label';
const STORAGE_CUSTOM_URL_KEY = 'cockpit_sin_custom_server_url';

export const DEFAULT_TUNNEL_URL =
  import.meta.env.VITE_COCKPIT_EXTERNAL_URL?.trim() || '';

export function isVercelStaticHost(): boolean {
  if (typeof window === 'undefined') return false;
  const host = window.location.hostname.toLowerCase();
  return host.endsWith('.vercel.app') || import.meta.env.VITE_STATIC_ONLY === 'true';
}

function readStorage(key: string): string | null {
  if (typeof window === 'undefined') return null;
  try {
    return window.sessionStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeStorage(key: string, value: string | null): void {
  if (typeof window === 'undefined') return;
  try {
    if (value === null) {
      window.sessionStorage.removeItem(key);
    } else {
      window.sessionStorage.setItem(key, value);
    }
  } catch {
    // ignore storage failures (private browsing / sandbox)
  }
}

function resolveDefaultApiBase(): string {
  const raw = import.meta.env.VITE_API_BASE?.trim();
  if (raw && !raw.includes('seu-backend.railway.app')) {
    return normalizeBaseUrl(raw);
  }
  if (typeof window !== 'undefined' && import.meta.env.MODE !== 'test') {
    return '';
  }
  return 'http://localhost:8000';
}

export function normalizeBaseUrl(url: string): string {
  return url.trim().replace(/#.*$/, '').replace(/\/+$/, '');
}

const storedMode = readStorage(STORAGE_MODE_KEY);
let state: ConnectionSnapshot = {
  dataMode: storedMode === 'simulated' ? 'simulated' : 'online',
  apiBaseUrl: readStorage(STORAGE_API_BASE_KEY) ?? resolveDefaultApiBase(),
  connectedEndpointLabel: readStorage(STORAGE_ENDPOINT_LABEL_KEY),
  hasChosenMode: storedMode === 'online' || storedMode === 'simulated',
};

const listeners = new Set<() => void>();

function emit(): void {
  listeners.forEach((listener) => listener());
}

export function subscribeConnectionState(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function getConnectionSnapshot(): ConnectionSnapshot {
  return state;
}

export function getDataMode(): DataMode {
  return state.dataMode;
}

export function isSimulatedMode(): boolean {
  return state.dataMode === 'simulated';
}

export function hasChosenAccessMode(): boolean {
  return state.hasChosenMode;
}

export function getRuntimeApiBase(): string {
  return state.apiBaseUrl;
}

export function getConnectedEndpointLabel(): string | null {
  return state.connectedEndpointLabel;
}

export function getSavedCustomServerUrl(): string {
  return readStorage(STORAGE_CUSTOM_URL_KEY) ?? '';
}

export function saveCustomServerUrl(url: string): void {
  const clean = normalizeBaseUrl(url);
  writeStorage(STORAGE_CUSTOM_URL_KEY, clean || null);
}

export function setDataMode(
  mode: DataMode,
  options?: { apiBaseUrl?: string; endpointLabel?: string | null },
): void {
  const nextApiBase =
    options?.apiBaseUrl !== undefined
      ? normalizeBaseUrl(options.apiBaseUrl)
      : state.apiBaseUrl;
  const nextLabel =
    options?.endpointLabel !== undefined
      ? options.endpointLabel
      : mode === 'simulated'
        ? 'Dados Simulados (Offline)'
        : state.connectedEndpointLabel;

  state = {
    dataMode: mode,
    apiBaseUrl: nextApiBase,
    connectedEndpointLabel: nextLabel,
    hasChosenMode: true,
  };

  writeStorage(STORAGE_MODE_KEY, mode);
  writeStorage(STORAGE_API_BASE_KEY, nextApiBase);
  writeStorage(STORAGE_ENDPOINT_LABEL_KEY, nextLabel);
  emit();
}

export function resetConnectionStateForTest(): void {
  state = {
    dataMode: 'online',
    apiBaseUrl: resolveDefaultApiBase(),
    connectedEndpointLabel: null,
    hasChosenMode: false,
  };
  writeStorage(STORAGE_MODE_KEY, null);
  writeStorage(STORAGE_API_BASE_KEY, null);
  writeStorage(STORAGE_ENDPOINT_LABEL_KEY, null);
  writeStorage(STORAGE_CUSTOM_URL_KEY, null);
  emit();
}

interface CandidateEndpoint {
  baseUrl: string;
  label: string;
  priority: number;
}

function buildCandidates(customUrl?: string): CandidateEndpoint[] {
  const candidates: CandidateEndpoint[] = [];
  const seen = new Set<string>();

  const push = (baseUrl: string, label: string) => {
    const clean = normalizeBaseUrl(baseUrl);
    if (seen.has(clean)) return;
    seen.add(clean);
    candidates.push({ baseUrl: clean, label, priority: candidates.length });
  };

  if (customUrl && customUrl.trim()) {
    const cleanCustom = normalizeBaseUrl(customUrl);
    push(cleanCustom, cleanCustom);
  }

  const envApi = import.meta.env.VITE_API_BASE?.trim();
  if (envApi && !envApi.includes('seu-backend.railway.app')) {
    push(envApi, envApi);
  }

  const onVercel = isVercelStaticHost();

  if (!onVercel) {
    // Em máquina local ou via túnel, primeiro testa o proxy da origem atual (/health -> :8000)
    push('', 'Servidor local (origem atual)');
    push('http://localhost:8000', 'Servidor local (localhost:8000)');
    push('http://127.0.0.1:8000', 'Servidor local (127.0.0.1:8000)');
  } else {
    // Na Vercel estática, testa o servidor da máquina local (localhost:8000/3000) e o túnel Cloudflare
    push('http://localhost:8000', 'Máquina local (localhost:8000)');
    push('http://127.0.0.1:8000', 'Máquina local (127.0.0.1:8000)');
    push('http://localhost:3000', 'Máquina local (localhost:3000)');
    if (DEFAULT_TUNNEL_URL) {
      push(DEFAULT_TUNNEL_URL, `Túnel da máquina (${DEFAULT_TUNNEL_URL.replace(/^https?:\/\//, '')})`);
    }
  }

  return candidates;
}

async function probeSingleEndpoint(
  candidate: CandidateEndpoint,
  timeoutMs: number,
): Promise<ServerProbeResult> {
  const startedAt = Date.now();
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const url = `${candidate.baseUrl}/health`;
    const res = await fetch(url, {
      method: 'GET',
      cache: 'no-store',
      signal: controller.signal,
    });
    clearTimeout(timer);

    if (!res.ok) {
      return {
        online: false,
        endpoint: candidate.baseUrl,
        label: candidate.label,
        error: `HTTP ${res.status}`,
      };
    }

    // Garante que a resposta é JSON real do backend (evita falso positivo com rewrite HTML da Vercel)
    const contentType = res.headers?.get?.('content-type') ?? '';
    if (contentType && !contentType.toLowerCase().includes('json')) {
      return {
        online: false,
        endpoint: candidate.baseUrl,
        label: candidate.label,
        error: 'Resposta não-JSON em /health',
      };
    }

    const payload = (await res.json().catch(() => null)) as
      | { status?: string; service?: string }
      | null;

    const isHealthy =
      Boolean(payload) &&
      (payload?.status === 'healthy' ||
        payload?.status === 'ok' ||
        payload?.service === 'hermes-orchestrator');

    if (!isHealthy) {
      return {
        online: false,
        endpoint: candidate.baseUrl,
        label: candidate.label,
        error: 'Resposta de saúde inválida',
      };
    }

    return {
      online: true,
      endpoint: candidate.baseUrl,
      label: candidate.label,
      latencyMs: Math.max(1, Date.now() - startedAt),
    };
  } catch (err) {
    clearTimeout(timer);
    return {
      online: false,
      endpoint: candidate.baseUrl,
      label: candidate.label,
      error: err instanceof Error ? err.message : 'Falha de conexão',
    };
  }
}

/**
 * Testa se o servidor local da máquina (Hermes Orchestrator) está ligado e respondendo.
 * Retorna imediatamente quando um endpoint válido responde com JSON saudável.
 */
export async function probeLocalServer(
  customUrl?: string,
  timeoutMs = 3000,
): Promise<ServerProbeResult> {
  const candidates = buildCandidates(customUrl);
  if (candidates.length === 0) {
    return { online: false, endpoint: null, label: null, error: 'Nenhum endpoint configurado' };
  }

  // Se o usuário forneceu uma URL personalizada, testa ela primeiro exclusivamente com prioridade
  if (customUrl && customUrl.trim()) {
    const customResult = await probeSingleEndpoint(candidates[0], timeoutMs);
    if (customResult.online) {
      return customResult;
    }
    return {
      online: false,
      endpoint: null,
      label: null,
      error: customResult.error || 'Servidor offline no endereço informado',
    };
  }

  // Testa os candidatos em paralelo e resolve assim que o primeiro responder saudável
  try {
    const winner = await Promise.any(
      candidates.map(async (candidate) => {
        const result = await probeSingleEndpoint(candidate, timeoutMs);
        if (!result.online) {
          throw new Error(result.error || 'offline');
        }
        return result;
      }),
    );
    return winner;
  } catch {
    return {
      online: false,
      endpoint: null,
      label: null,
      error: 'Servidor offline',
    };
  }
}
