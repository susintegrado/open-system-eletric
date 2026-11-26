/**
 * HermesView — Console do Agente Hermes + Chat
 * Cockpit ONS-SIN
 * Telemetria ingestão, logs inferência, kanban operacional + Chat interativo
 */

import {
  Bot,
  Database,
  Cloud,
  Server,
  Cpu,
  Activity,
  CheckCircle,
  AlertCircle,
  XCircle,
  Loader2,
  Filter,
  Download,
  Terminal,
  ChevronDown,
  ChevronUp,
  Zap,
  MapPin,
  MessageSquare,
  LayoutDashboard,
} from 'lucide-react';
import { useState, useMemo } from 'react';
import { cn, formatTimeLocal } from '../../design-system/utils';
import type { Subsystem, TimeHorizon, ViewMode } from '../../types';
import { ChatPanel } from '../chat/ChatPanel';
import { useSimulation } from '../../context/SimulationContext';

const PIPELINE_SOURCES = [
  { id: 'ckan', name: 'API CKAN / ONS', type: 'dados-abertos', status: 'OK', latency: '145ms', lastSync: '2026-09-22T14:29:45-03:00', records: '2.4M' },
  { id: 'era5', name: 'ERA5 (ECMWF)', type: 'reanalise', status: 'OK', latency: '320ms', lastSync: '2026-09-22T14:29:30-03:00', records: '180k' },
  { id: 'inmet', name: 'INMET (EMAs)', type: 'observacao', status: 'OK', latency: '89ms', lastSync: '2026-09-22T14:29:50-03:00', records: '450' },
  { id: 'nsrdb', name: 'NSRDB (NREL)', type: 'satelite', status: 'WARNING', latency: '1.2s', lastSync: '2026-09-22T12:15:00-03:00', records: '3.2M' },
  { id: 'sigel', name: 'SIGEL / ANEEL', type: 'georreferenciado', status: 'OK', latency: '210ms', lastSync: '2026-09-22T10:00:00-03:00', records: '12k' },
];

const INFERENCE_LOGS = [
  { id: 'inf-001', model: 'patchtst', horizon: '1h', subsystem: 'NE', quantileLoss: 0.032, status: 'OK', timestamp: '2026-09-22T14:29:40-03:00', duration: '145ms' },
  { id: 'inf-002', model: 'informer', horizon: '1h', subsystem: 'NE', quantileLoss: 0.041, status: 'OK', timestamp: '2026-09-22T14:29:38-03:00', duration: '167ms' },
  { id: 'inf-003', model: 'lightgbm_quantile', horizon: '15m', subsystem: 'SE_CO', quantileLoss: 0.028, status: 'OK', timestamp: '2026-09-22T14:29:35-03:00', duration: '89ms' },
  { id: 'inf-004', model: 'patchtst', horizon: '4h', subsystem: 'NE', quantileLoss: 0.058, status: 'OK', timestamp: '2026-09-22T14:29:30-03:00', duration: '156ms' },
  { id: 'inf-005', model: 'xgboost', horizon: '1h', subsystem: 'S', quantileLoss: 0.067, status: 'OK', timestamp: '2026-09-22T14:29:25-03:00', duration: '112ms' },
  { id: 'inf-006', model: 'sarimax', horizon: '1h', subsystem: 'NE', quantileLoss: 0.124, status: 'WARNING', timestamp: '2026-09-22T14:29:20-03:00', duration: '203ms' },
  { id: 'inf-007', model: 'patchtst', horizon: '15m', subsystem: 'N', quantileLoss: 0.035, status: 'OK', timestamp: '2026-09-22T14:29:15-03:00', duration: '134ms' },
  { id: 'inf-008', model: 'informer', horizon: '4h', subsystem: 'SE_CO', quantileLoss: 0.072, status: 'OK', timestamp: '2026-09-22T14:29:10-03:00', duration: '178ms' },
];

const KANBAN_COLUMNS = [
  { id: 'ingestion', title: 'Ingestão', icon: Database, items: ['CKAN/ONS ✓', 'ERA5 ✓', 'INMET ✓', 'NSRDB ⚠', 'SIGEL ✓'] },
  { id: 'features', title: 'Feature Eng.', icon: Cpu, items: ['UTC→UTC-3 ✓', 'Interp. espacial ✓', 'Conv. radiativa ✓', 'Vento shear ✓', 'Bias correction ⏳'] },
  { id: 'inference', title: 'Inferência', icon: Activity, items: ['PatchTST 1h NE ✓', 'Informer 1h NE ✓', 'LightGBM-Q 15m ✓', 'PatchTST 4h NE ✓', 'XGBoost 1h S ✓'] },
  { id: 'alerts', title: 'Alertas', icon: AlertCircle, items: ['Rampa NE CRÍTICA', 'Rampa SE/CO WARNING', 'NSRDB latency ⚠'] },
  { id: 'actions', title: 'Ações', icon: Zap, items: ['UHE Xingó +1.5GW', 'BESS Registro +30MW', 'Despacho confirmado'] },
];

const HERMES_TABS = [
  { id: 'console', label: 'Console', icon: LayoutDashboard },
  { id: 'chat', label: 'Chat', icon: MessageSquare },
] as const;

type HermesTab = 'console' | 'chat';

export function HermesView() {
  const { state: simState } = useSimulation();
  const [activeTab, setActiveTab] = useState<HermesTab>('console');
  const [logFilter, setLogFilter] = useState<'all' | 'OK' | 'WARNING' | 'ERROR'>('all');
  const [expandedLog, setExpandedLog] = useState<string | null>(null);

  const isSimulating = simState.status !== 'IDLE';

  const filteredLogs = useMemo(() => {
    if (logFilter === 'all') return INFERENCE_LOGS;
    return INFERENCE_LOGS.filter((l) => l.status === logFilter);
  }, [logFilter]);

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'OK':
        return <CheckCircle size={12} className="text-[var(--color-semantic-nominal)]" />;
      case 'WARNING':
        return <AlertCircle size={12} className="text-[var(--color-semantic-warning)]" />;
      case 'ERROR':
        return <XCircle size={12} className="text-[var(--color-semantic-critical)]" />;
      default:
        return <Loader2 size={12} className="text-[var(--color-semantic-info)] animate-spin" />;
    }
  };

  const getTypeIcon = (type: string) => {
    switch (type) {
      case 'dados-abertos':
        return <Database size={12} className="text-[var(--color-semantic-info)]" />;
      case 'reanalise':
        return <Cloud size={12} className="text-[var(--color-semantic-info)]" />;
      case 'observacao':
        return <Server size={12} className="text-[var(--color-semantic-nominal)]" />;
      case 'satelite':
        return <Cloud size={12} className="text-[var(--color-semantic-warning)]" />;
      case 'georreferenciado':
        return <MapPin size={12} className="text-[var(--color-sub-s)]" />;
      default:
        return <Database size={12} className="text-[var(--color-text-muted)]" />;
    }
  };

  const context = {
    subsystem: (simState.active_scenario?.subsystem as Subsystem) || 'NE',
    horizon: '1h' as TimeHorizon,
    view: 'HERMES' as ViewMode,
  };

  const renderConsole = () => (
    <div className="flex-1 min-h-0 flex flex-col overflow-hidden p-4 gap-4">
      {/* Header */}
      <div className="flex items-center justify-between gap-4 shrink-0">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-[var(--color-semantic-info)]/10 border border-[var(--color-semantic-info)]/30 flex items-center justify-center">
            <Bot size={20} className="text-[var(--color-semantic-info)]" />
          </div>
          <div>
            <h2 className="text-lg font-semibold text-[var(--color-text-primary)]">Console do Agente Hermes</h2>
            <p className="text-sm text-[var(--color-text-secondary)]">
              Telemetria da ingestão contínua em nuvem e esteira de inferência
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <span className="px-2 py-1 text-[10px] font-bold bg-[var(--color-semantic-nominal)]/20 text-[var(--color-semantic-nominal)] rounded border border-[var(--color-semantic-nominal)]/30">
            PIPELINE OPERACIONAL
          </span>
        </div>
      </div>

      <div className="flex-1 min-h-0 overflow-y-auto space-y-4">
        {/* Simulation Live Agent Stream (Fase 5) */}
        {isSimulating && (
          <section className="p-4 rounded-xl bg-purple-950/20 border border-purple-500/40 space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Terminal size={18} className="text-purple-400" />
                <h3 className="text-sm font-bold text-white">
                  Stream de Telemetria Multi-Agente em Tempo Real (Cenário Ativo)
                </h3>
              </div>
              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-purple-500/30 text-purple-300 border border-purple-500/50 animate-pulse">
                {simState.active_scenario?.name} (t+{simState.current_tick} min)
              </span>
            </div>

            <div className="bg-[#0A0E17] rounded-lg border border-purple-500/30 p-3 max-h-48 overflow-y-auto space-y-2 font-mono text-xs">
              {simState.agent_logs.length > 0 ? (
                simState.agent_logs.map((log, i) => (
                  <div key={i} className="flex items-start gap-3 p-1.5 border-b border-gray-800/60 last:border-0">
                    <span className="text-purple-400 font-bold">{log.time}</span>
                    <span className="px-1.5 py-0.5 text-[10px] font-semibold bg-emerald-500/20 text-emerald-300 rounded border border-emerald-500/30">
                      [{log.agent}]
                    </span>
                    <span className="text-gray-200">{log.message}</span>
                  </div>
                ))
              ) : (
                <p className="text-gray-500 italic">Iniciando enfileiramento GOAP dos agentes Hermes...</p>
              )}
            </div>
          </section>
        )}

        {/* Pipeline Sources */}
        <section className="bg-[var(--color-bg-card)] rounded-lg border border-[var(--color-border)] overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--color-border)] flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Database size={16} className="text-[var(--color-semantic-info)]" />
              <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">Fontes de Dados — Ingestão Contínua</h3>
            </div>
            <div className="flex items-center gap-2">
              <Download size={12} className="text-[var(--color-text-muted)]" />
              <Filter size={12} className="text-[var(--color-text-muted)]" />
            </div>
          </div>

          <div className="p-4">
            <div className="overflow-x-auto">
              <table className="w-full text-sm" role="table">
                <thead>
                  <tr className="text-left text-[10px] text-[var(--color-text-muted)] border-b border-[var(--color-border)]">
                    <th className="pb-2 px-3 font-semibold">Fonte</th>
                    <th className="pb-2 px-3 font-semibold">Tipo</th>
                    <th className="pb-2 px-3 font-semibold">Status</th>
                    <th className="pb-2 px-3 font-semibold">Latência</th>
                    <th className="pb-2 px-3 font-semibold">Última Sync</th>
                    <th className="pb-2 px-3 font-semibold">Registros</th>
                    <th className="pb-2 px-3 font-semibold">Ação</th>
                  </tr>
                </thead>
                <tbody>
                  {PIPELINE_SOURCES.map((src) => (
                    <tr key={src.id} className="border-b border-[var(--color-border)]/50 hover:bg-[var(--color-bg-secondary)]/50">
                      <td className="py-3 px-3">
                        <div className="flex items-center gap-2">
                          {getTypeIcon(src.type)}
                          <div>
                            <p className="font-medium text-[var(--color-text-primary)]">{src.name}</p>
                            <p className="text-[10px] text-[var(--color-text-muted)]">{src.id}</p>
                          </div>
                        </div>
                      </td>
                      <td className="py-3 px-3 text-[var(--color-text-secondary)]">{src.type}</td>
                      <td className="py-3 px-3">
                        <span
                          className={cn(
                            'inline-flex items-center gap-1 px-2 py-0.5 text-[10px] font-medium rounded-full',
                            src.status === 'OK' && 'bg-[var(--color-semantic-nominal)]/20 text-[var(--color-semantic-nominal)]',
                            src.status === 'WARNING' && 'bg-[var(--color-semantic-warning)]/20 text-[var(--color-semantic-warning)]',
                            src.status === 'ERROR' && 'bg-[var(--color-semantic-critical)]/20 text-[var(--color-semantic-critical)]'
                          )}
                        >
                          {getStatusIcon(src.status)}
                          {src.status}
                        </span>
                      </td>
                      <td className="py-3 px-3 font-mono-data text-[var(--color-text-primary)]">{src.latency}</td>
                      <td className="py-3 px-3 font-mono-data text-[var(--color-text-secondary)]">{formatTimeLocal(src.lastSync)}</td>
                      <td className="py-3 px-3 font-mono-data text-[var(--color-text-muted)]">{src.records}</td>
                      <td className="py-3 px-3">
                        <button
                          className="p-1.5 rounded hover:bg-[var(--color-bg-hover)] text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] transition-colors-fast"
                          aria-label="Ver detalhes"
                        >
                          <Terminal size={12} />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>

        {/* Kanban Pipeline */}
        <section className="bg-[var(--color-bg-card)] rounded-lg border border-[var(--color-border)] overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--color-border)] flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Activity size={16} className="text-[var(--color-semantic-warning)]" />
              <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">Kanban Operacional — Pipeline Hermes</h3>
            </div>
            <span className="text-label">Última execução: há 2 min</span>
          </div>

          <div className="p-4">
            <div className="flex gap-4 overflow-x-auto pb-4">
              {KANBAN_COLUMNS.map((col) => (
                <div key={col.id} className="flex-1 min-w-[240px] max-w-[280px] flex flex-col">
                  <div className="flex items-center gap-2 mb-3 px-2">
                    <col.icon size={14} className="text-[var(--color-semantic-info)]" />
                    <span className="text-label">{col.title}</span>
                    <span className="ml-auto px-2 py-0.5 text-[10px] font-bold rounded-full bg-[var(--color-bg-secondary)] text-[var(--color-text-secondary)]">
                      {col.items.length}
                    </span>
                  </div>
                  <div className="flex-1 overflow-y-auto space-y-2">
                    {col.items.map((item, idx) => (
                      <div key={idx} className="bg-[var(--color-bg-secondary)] rounded p-2 text-sm">
                        <div className="flex items-center gap-1.5">
                          {item.includes('✓') && <CheckCircle size={12} className="text-[var(--color-semantic-nominal)]" />}
                          {item.includes('⚠') && <AlertCircle size={12} className="text-[var(--color-semantic-warning)]" />}
                          {item.includes('⏳') && <Loader2 size={12} className="text-[var(--color-semantic-info)] animate-spin" />}
                          <span className="text-[var(--color-text-primary)]">
                            {item.replace(' ✓', '').replace(' ⚠', '').replace(' ⏳', '')}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Inference Logs */}
        <section className="bg-[var(--color-bg-card)] rounded-lg border border-[var(--color-border)] overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--color-border)] flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Cpu size={16} className="text-[var(--color-semantic-info)]" />
              <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">Logs de Inferência — Modelos de IA</h3>
            </div>
            <div className="flex items-center gap-1">
              <select
                value={logFilter}
                onChange={(e) => setLogFilter(e.target.value as typeof logFilter)}
                className="px-2 py-1 text-xs bg-[var(--color-bg-secondary)] border border-[var(--color-border)] rounded text-[var(--color-text-primary)] focus:border-[var(--color-focus)] focus:outline-none"
              >
                <option value="all">Todos ({INFERENCE_LOGS.length})</option>
                <option value="OK">OK ({INFERENCE_LOGS.filter((l) => l.status === 'OK').length})</option>
                <option value="WARNING">Warning ({INFERENCE_LOGS.filter((l) => l.status === 'WARNING').length})</option>
                <option value="ERROR">Error ({INFERENCE_LOGS.filter((l) => l.status === 'ERROR').length})</option>
              </select>
              <Download size={12} className="text-[var(--color-text-muted)] p-1 hover:text-[var(--color-text-primary)]" />
            </div>
          </div>

          <div className="p-4">
            <div className="overflow-x-auto">
              <table className="w-full text-sm" role="table">
                <thead>
                  <tr className="text-left text-[10px] text-[var(--color-text-muted)] border-b border-[var(--color-border)]">
                    <th className="pb-2 px-3 font-semibold">ID</th>
                    <th className="pb-2 px-3 font-semibold">Modelo</th>
                    <th className="pb-2 px-3 font-semibold">Horizonte</th>
                    <th className="pb-2 px-3 font-semibold">Subsistema</th>
                    <th className="pb-2 px-3 font-semibold">Quantile Loss</th>
                    <th className="pb-2 px-3 font-semibold">Status</th>
                    <th className="pb-2 px-3 font-semibold">Timestamp</th>
                    <th className="pb-2 px-3 font-semibold">Duração</th>
                    <th className="pb-2 px-3 font-semibold"></th>
                  </tr>
                </thead>
                <tbody>
                  {filteredLogs.map((log) => (
                    <tr
                      key={log.id}
                      className={cn(
                        'border-b border-[var(--color-border)]/50 hover:bg-[var(--color-bg-secondary)]/50',
                        expandedLog === log.id && 'bg-[var(--color-semantic-info)]/5'
                      )}
                    >
                      <td className="py-2 px-3 font-mono-data text-[var(--color-text-muted)]">{log.id}</td>
                      <td className="py-2 px-3">
                        <span
                          className={cn(
                            'px-1.5 py-0.5 text-[10px] font-medium rounded',
                            log.model === 'patchtst' && 'bg-purple-500/20 text-purple-300',
                            log.model === 'informer' && 'bg-cyan-500/20 text-cyan-300',
                            log.model === 'lightgbm_quantile' && 'bg-emerald-500/20 text-emerald-300',
                            log.model === 'xgboost' && 'bg-amber-500/20 text-amber-300',
                            log.model === 'sarimax' && 'bg-red-500/20 text-red-300'
                          )}
                        >
                          {log.model.toUpperCase()}
                        </span>
                      </td>
                      <td className="py-2 px-3 font-mono-data">{log.horizon}</td>
                      <td className="py-2 px-3 font-mono-data">{log.subsystem}</td>
                      <td
                        className="py-2 px-3 font-mono-data"
                        style={{
                          color:
                            log.quantileLoss < 0.04
                              ? 'var(--color-semantic-nominal)'
                              : log.quantileLoss < 0.07
                                ? 'var(--color-semantic-warning)'
                                : 'var(--color-semantic-critical)',
                        }}
                      >
                        {log.quantileLoss.toFixed(3)}
                      </td>
                      <td className="py-2 px-3">
                        <span
                          className={cn(
                            'inline-flex items-center gap-1 px-2 py-0.5 text-[10px] font-medium rounded-full',
                            log.status === 'OK' && 'bg-[var(--color-semantic-nominal)]/20 text-[var(--color-semantic-nominal)]',
                            log.status === 'WARNING' && 'bg-[var(--color-semantic-warning)]/20 text-[var(--color-semantic-warning)]',
                            log.status === 'ERROR' && 'bg-[var(--color-semantic-critical)]/20 text-[var(--color-semantic-critical)]'
                          )}
                        >
                          {getStatusIcon(log.status)}
                          {log.status}
                        </span>
                      </td>
                      <td className="py-2 px-3 font-mono-data text-[var(--color-text-secondary)]">{formatTimeLocal(log.timestamp)}</td>
                      <td className="py-2 px-3 font-mono-data text-[var(--color-text-muted)]">{log.duration}</td>
                      <td className="py-2 px-3">
                        <button
                          onClick={() => setExpandedLog(expandedLog === log.id ? null : log.id)}
                          className="p-1 rounded hover:bg-[var(--color-bg-hover)] text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)] transition-colors-fast"
                          aria-label={expandedLog === log.id ? 'Recolher' : 'Expandir'}
                        >
                          {expandedLog === log.id ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Expanded Log Detail */}
            {expandedLog &&
              filteredLogs.some((l) => l.id === expandedLog) &&
              (() => {
                const selectedLog = filteredLogs.find((l) => l.id === expandedLog)!;
                return (
                  <div className="mt-4 p-4 bg-[var(--color-bg-secondary)] rounded-lg border border-[var(--color-border)] animate-fade-in">
                    <div className="grid grid-cols-2 gap-3 text-[10px]">
                      <div>
                        <span className="text-[var(--color-text-muted)]">Modelo:</span>{' '}
                        <span className="font-mono-data ml-2">{selectedLog.model.toUpperCase()}</span>
                      </div>
                      <div>
                        <span className="text-[var(--color-text-muted)]">Horizonte:</span>{' '}
                        <span className="font-mono-data ml-2">{selectedLog.horizon}</span>
                      </div>
                      <div>
                        <span className="text-[var(--color-text-muted)]">Subsistema:</span>{' '}
                        <span className="font-mono-data ml-2">{selectedLog.subsystem}</span>
                      </div>
                      <div>
                        <span className="text-[var(--color-text-muted)]">Quantile Loss:</span>{' '}
                        <span className="font-mono-data ml-2">{selectedLog.quantileLoss.toFixed(3)}</span>
                      </div>
                      <div className="col-span-2">
                        <span className="text-[var(--color-text-muted)]">Features de entrada:</span>{' '}
                        <span className="font-mono-data ml-2">ERA5(u100,v100,SSRD,T2m), INMET(rad,vento), NSRDB(GHI,DNI), SIGEL(CEG,MW)</span>
                      </div>
                      <div className="col-span-2">
                        <span className="text-[var(--color-text-muted)]">Features engenheiradas:</span>{' '}
                        <span className="font-mono-data ml-2">vento_cubo, irradiacia_POA, temp_celula, shear_log, bias_corrected</span>
                      </div>
                    </div>
                  </div>
                );
              })()}
          </div>
        </section>

        {/* System Health */}
        <section className="bg-[var(--color-bg-card)] rounded-lg border border-[var(--color-border)] overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--color-border)] flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Activity size={16} className="text-[var(--color-semantic-nominal)]" />
              <h3 className="text-sm font-semibold text-[var(--color-text-primary)]">Saúde do Sistema</h3>
            </div>
          </div>

          <div className="p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {[
              { label: 'CPU Agente', value: '34%', status: 'OK', color: 'var(--color-semantic-nominal)' },
              { label: 'Memória', value: '2.1 GB / 8 GB', status: 'OK', color: 'var(--color-semantic-nominal)' },
              { label: 'Fila Inferência', value: '3 pendentes', status: 'OK', color: 'var(--color-semantic-nominal)' },
              { label: 'WebSocket', value: '12 conectados', status: 'OK', color: 'var(--color-semantic-nominal)' },
            ].map((metric) => (
              <div key={metric.label} className="bg-[var(--color-bg-secondary)] rounded p-3">
                <p className="text-label">{metric.label}</p>
                <div className="flex items-center justify-between mt-1">
                  <span className="font-mono-data text-xl" style={{ color: metric.color }}>
                    {metric.value}
                  </span>
                  <span
                    className={cn(
                      'px-1.5 py-0.5 text-[10px] font-medium rounded-full',
                      metric.status === 'OK' && 'bg-[var(--color-semantic-nominal)]/20 text-[var(--color-semantic-nominal)]'
                    )}
                  >
                    {metric.status}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );

  return (
    <div className="flex-1 min-h-0 flex flex-col overflow-hidden">
      {/* Hermes Tabs */}
      <div className="flex items-center gap-1 px-4 py-2 border-b border-[var(--color-border)] bg-[var(--color-bg-secondary)] shrink-0 z-10">
        {HERMES_TABS.map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={cn(
              'flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium',
              'transition-colors-fast',
              activeTab === tab.id
                ? 'bg-[var(--color-bg-card)] text-[var(--color-text-primary)] border border-[var(--color-border)]'
                : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)]'
            )}
          >
            <tab.icon size={16} />
            {tab.label}
          </button>
        ))}
      </div>

      <div className="flex-1 min-h-0 overflow-hidden flex flex-col">
        {activeTab === 'console' ? (
          renderConsole()
        ) : (
          <ChatPanel context={context} onClose={() => setActiveTab('console')} />
        )}
      </div>
    </div>
  );
}
