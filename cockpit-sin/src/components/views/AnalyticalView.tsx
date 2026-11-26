import { BarChart3, Eye, Download, RotateCcw, Zap, ExternalLink, Wifi, WifiOff, Database } from 'lucide-react';
import { useState, useCallback, useEffect } from 'react';
import { useForecasts } from '../../hooks/useApi';
import { api } from '../../services/api';
import { isSimulatedMode } from '../../services/connection';
import type { ModelName } from '../../types';
import { cn } from '../../design-system/utils';
import { TimeSlider } from '../common/TimeSlider';
import { TimeSeriesChart } from '../charts';

const MODEL_COLORS: Record<ModelName, string> = {
  patchtst: '#8B5CF6',
  informer: '#06B6D4',
  lightgbm_quantile: '#10B981',
  xgboost: '#F59E0B',
  sarimax: '#EF4444',
};

const MODEL_LABELS: Record<ModelName, string> = {
  patchtst: 'PatchTST',
  informer: 'Informer',
  lightgbm_quantile: 'LightGBM Quantile',
  xgboost: 'XGBoost',
  sarimax: 'SARIMAX',
};

interface AnalyticalViewProps {
  activeSubsystem: string;
  activeHorizon: string;
}

export function AnalyticalView({ activeSubsystem, activeHorizon }: AnalyticalViewProps) {
  const [visibleModels, setVisibleModels] = useState<ModelName[]>(['patchtst', 'informer', 'lightgbm_quantile']);
  const [showQuantiles, setShowQuantiles] = useState(true);
  const [showRampMarkers, setShowRampMarkers] = useState(true);
  const [timePosition, setTimePosition] = useState(0);
  const [liveMode, setLiveMode] = useState(true);
  const [connectionStatus, setConnectionStatus] = useState<'connected' | 'simulated' | 'disconnected'>(
    isSimulatedMode() ? 'simulated' : 'connected',
  );

  const { data: forecasts, loading, error, refetch } = useForecasts({
    subsystem: activeSubsystem,
    horizon: activeHorizon,
    limit: 500,
  });

  const toggleModel = useCallback((model: ModelName) => {
    setVisibleModels((prev) => (prev.includes(model) ? prev.filter((m) => m !== model) : [...prev, model]));
  }, []);

  const handleRampMarkerClick = useCallback((event: any) => {
    console.log('Ramp marker clicked:', event);
  }, []);

  // Check connection status
  useEffect(() => {
    if (isSimulatedMode()) {
      return;
    }

    const checkConnection = async () => {
      try {
        const res = await api.health();
        if (res?.status === 'healthy' || res?.status === 'ok') {
          setConnectionStatus('connected');
        } else {
          setConnectionStatus('disconnected');
        }
      } catch {
        setConnectionStatus('disconnected');
      }
    };

    void checkConnection();
    const interval = setInterval(checkConnection, 30000);
    return () => clearInterval(interval);
  }, []);

  // Marcadores de rampa para o TimeSlider (fallback seguro + tipos estritos)
  const rampMarkers: Array<{ hour: number; severity: 'NOMINAL' | 'WARNING' | 'CRITICAL'; type: 'UP' | 'DOWN' }> =
    forecasts && forecasts.length > 0
      ? forecasts
          .filter((f: any) => f.ramp_detected)
          .map((f: any) => {
            const rawType = String(f.ramp_type || '').toUpperCase();
            const normalizedType: 'UP' | 'DOWN' = rawType.includes('UP') ? 'UP' : 'DOWN';

            const rawSeverity = String(f.ramp_severity || '').toUpperCase();
            const normalizedSeverity: 'NOMINAL' | 'WARNING' | 'CRITICAL' =
              rawSeverity === 'CRITICAL' ? 'CRITICAL' :
              rawSeverity === 'WARNING' ? 'WARNING' : 'NOMINAL';

            const diffHours = (new Date(f.timestamp_utc).getTime() - new Date().getTime()) / (1000 * 60 * 60);

            return {
              hour: Math.round(diffHours * 10) / 10,
              severity: normalizedSeverity,
              type: normalizedType,
            };
          })
      : [
          { hour: -2.5, severity: 'CRITICAL', type: 'DOWN' },
          { hour: -1.8, severity: 'WARNING', type: 'UP' },
          { hour: 1.2, severity: 'NOMINAL', type: 'DOWN' },
        ];

  // Transforma os dados da API para o formato do gráfico
  const chartData = forecasts?.map((f: any) => ({
    time: f.timestamp_utc,
    observedMW: f.observed_mw ?? f.real_mw ?? null,
    p10MW: f.p10_mw ?? f.ensemble_p10_mw ?? 0,
    p50MW: f.p50_mw ?? f.ensemble_p50_mw ?? 0,
    p90MW: f.p90_mw ?? f.ensemble_p90_mw ?? 0,
    rampDetected: Boolean(f.ramp_detected),
    rampType: f.ramp_type,
    rampSeverity: f.ramp_severity,
    models: {
      patchtst: f.patchtst_mw ?? 0,
      informer: f.informer_mw ?? 0,
      lightgbm_quantile: f.lightgbm_mw ?? 0,
      xgboost: f.xgboost_mw ?? 0,
      sarimax: f.sarimax_mw ?? 0,
    },
  })) || [];

  return (
    <div className="flex-1 flex flex-col overflow-hidden p-4 gap-4">
      {/* Toolbar */}
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-[var(--color-semantic-info)]/10 border border-[var(--color-semantic-info)]/30 flex items-center justify-center">
            <BarChart3 size={20} className="text-[var(--color-semantic-info)]" />
          </div>
          <div>
            <h2 className="text-lg font-semibold text-[var(--color-text-primary)]">Visão Analítica de Séries Temporais</h2>
            <p className="text-sm text-[var(--color-text-secondary)]">
              Curva de Carga Líquida vs. Previsão de Rampa — {activeSubsystem} • Horizonte: {activeHorizon}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          {/* Connection Status */}
          <span className="flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium transition-colors-fast">
            {connectionStatus === 'connected' && (
              <>
                <Wifi size={12} className="text-[var(--color-semantic-nominal)]" />
                <span className="text-[var(--color-semantic-nominal)]">Conectado</span>
              </>
            )}
            {connectionStatus === 'simulated' && (
              <>
                <Database size={12} className="text-[var(--color-semantic-warning)]" />
                <span className="text-[var(--color-semantic-warning)]">Dados Simulados</span>
              </>
            )}
            {connectionStatus === 'disconnected' && (
              <>
                <WifiOff size={12} className="text-[var(--color-semantic-critical)]" />
                <span className="text-[var(--color-semantic-critical)]">Servidor Offline</span>
              </>
            )}
          </span>

          {/* Quantiles Toggle */}
          <button
            onClick={() => setShowQuantiles(!showQuantiles)}
            className={cn(
              'flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium',
              'transition-colors-fast',
              showQuantiles
                ? 'bg-[var(--color-semantic-info)]/20 text-[var(--color-semantic-info)] border border-[var(--color-semantic-info)]/40'
                : 'bg-[var(--color-bg-card)] text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] border border-transparent'
            )}
            aria-pressed={showQuantiles}
          >
            <Eye size={12} />
            Bandas P10/P50/P90
          </button>

          {/* Ramp Markers Toggle */}
          <button
            onClick={() => setShowRampMarkers(!showRampMarkers)}
            className={cn(
              'flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium',
              'transition-colors-fast',
              showRampMarkers
                ? 'bg-[var(--color-semantic-warning)]/20 text-[var(--color-semantic-warning)] border border-[var(--color-semantic-warning)]/40'
                : 'bg-[var(--color-bg-card)] text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] border border-transparent'
            )}
            aria-pressed={showRampMarkers}
          >
            <Zap size={12} />
            Marcadores Rampa
          </button>

          {/* Model Toggles */}
          <div className="flex items-center gap-1" role="group" aria-label="Modelos visíveis">
            {(Object.keys(MODEL_LABELS) as ModelName[]).map((model) => (
              <button
                key={model}
                onClick={() => toggleModel(model)}
                className={cn(
                  'flex items-center gap-1 px-2 py-1.5 rounded text-[10px] font-medium',
                  'transition-colors-fast',
                  visibleModels.includes(model)
                    ? 'text-[var(--color-text-primary)] border'
                    : 'text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)]'
                )}
                style={{
                  borderColor: visibleModels.includes(model) ? MODEL_COLORS[model] : 'transparent',
                  backgroundColor: visibleModels.includes(model) ? `${MODEL_COLORS[model]}20` : 'transparent',
                }}
                aria-pressed={visibleModels.includes(model)}
              >
                <span className="w-2 h-2 rounded" style={{ backgroundColor: MODEL_COLORS[model] }} />
                {MODEL_LABELS[model]}
              </button>
            ))}
          </div>

          {/* Export */}
          <button className="flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] transition-colors-fast">
            <Download size={12} />
            Exportar PNG
          </button>

          {/* Export CSV */}
          <button className="flex items-center gap-1.5 px-3 py-1.5 rounded text-xs font-medium text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] transition-colors-fast">
            <ExternalLink size={12} />
            Exportar CSV
          </button>

          {/* Reset View */}
          <button className="p-1.5 rounded text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] transition-colors-fast" aria-label="Resetar zoom">
            <RotateCcw size={14} />
          </button>
        </div>
      </div>

      {/* Chart Area — ECharts Real */}
      <div className="flex-1 relative bg-[var(--color-bg-card)] rounded-lg border border-[var(--color-border)] overflow-hidden min-h-0">
        {loading ? (
          <div className="flex items-center justify-center h-full">
            <div className="flex flex-col items-center gap-3 text-[var(--color-text-secondary)]">
              <div className="w-8 h-8 border-2 border-[var(--color-semantic-info)] border-t-transparent rounded-full animate-spin" />
              <span className="text-sm">Carregando previsões...</span>
            </div>
          </div>
        ) : error ? (
          <div className="flex items-center justify-center h-full p-4 text-center">
            <div className="text-[var(--color-semantic-critical)]">
              <p className="font-medium mb-2">Erro ao carregar previsões</p>
              <p className="text-sm text-[var(--color-text-secondary)]">{error}</p>
              <button
                onClick={refetch}
                className="mt-3 px-4 py-2 bg-[var(--color-semantic-info)] text-white rounded text-sm hover:bg-[var(--color-semantic-info)]/80"
              >
                Tentar novamente
              </button>
            </div>
          </div>
        ) : (
          <>
            <TimeSeriesChart
              data={chartData}
              visibleModels={visibleModels}
              showQuantiles={showQuantiles}
              showRampMarkers={showRampMarkers}
              horizon={activeHorizon}
              timePosition={timePosition}
              onRampMarkerClick={handleRampMarkerClick}
            />
          </>
        )}
      </div>

      {/* Time Slider */}
      <div className="px-2">
        <TimeSlider
          position={timePosition}
          onChange={setTimePosition}
          liveMode={liveMode}
          onLiveModeToggle={() => setLiveMode(!liveMode)}
          rampMarkers={rampMarkers}
          showTimeLabels={true}
        />
      </div>

      {/* Status Bar */}
      <div className="flex items-center justify-between px-4 py-2 text-[10px] text-[var(--color-text-muted)] border-t border-[var(--color-border)]">
        <div className="flex items-center gap-4">
          <span className="flex items-center gap-1">
            <span
              className={`w-2 h-2 rounded-full ${
                connectionStatus === 'connected'
                  ? 'bg-[var(--color-semantic-nominal)] animate-pulse'
                  : connectionStatus === 'simulated'
                    ? 'bg-[var(--color-semantic-warning)]'
                    : 'bg-[var(--color-semantic-critical)]'
              }`}
            />
            {connectionStatus === 'connected'
              ? 'Online (Servidor Local)'
              : connectionStatus === 'simulated'
                ? 'Modo Offline (Dados Simulados)'
                : 'Servidor Offline'}
          </span>
          <span className="flex items-center gap-1">
            {chartData.length} pontos • 15 min
          </span>
        </div>
        <div className="flex items-center gap-2">
          <span>Última atualização: {new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })}</span>
        </div>
      </div>
    </div>
  );
}