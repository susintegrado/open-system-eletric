/**
 * DigitalTwinView — Gêmeo Digital Geoespacial (Mapa)
 * Cockpit ONS-SIN
 * Integração com endpoints /map/* do backend
 */

import { useEffect, useState, useRef, useCallback } from 'react';
import {
  Globe,
  Search,
  RotateCcw,
  MapPin,
  Zap,
  AlertTriangle,
  RefreshCw,
  Cloud,
  Network,
} from 'lucide-react';
import { api } from '../../services/api';
import { cn, getSubsystemColor } from '../../design-system/utils';
import { TimeSlider } from '../common/TimeSlider';
import { WeatherLayer } from './DigitalTwin/WeatherLayer';
import { TransmissionLayer } from './DigitalTwin/TransmissionLayer';
import { Transmission7ZonesLayer } from './DigitalTwin/Transmission7ZonesLayer';
import { AssetsLayer } from './DigitalTwin/AssetsLayer';
import { RampAlertsLayer } from './DigitalTwin/RampAlertsLayer';
import { NowIndicator } from './DigitalTwin/NowIndicator';
import { SelectedAssetPanel } from './DigitalTwin/SelectedAssetPanel';
import type { MapAsset, MapTransmissionLine, MapWeatherPoint, MapRampAlert, Subsystem, TimeHorizon } from '../../types';

const LAYER_CONFIG = [
  { id: 'assets', label: 'Usinas', Icon: MapPin, enabled: true },
  { id: 'transmission', label: 'Transmissão', Icon: Zap, enabled: true },
  { id: 'transmission-7zones', label: '7 Zonas SIN (PTDF)', Icon: Network, enabled: false },
  { id: 'weather', label: 'Clima (Vento/Irrad.)', Icon: Cloud, enabled: false },
  { id: 'ramp-alerts', label: 'Alertas Rampa', Icon: AlertTriangle, enabled: true },
] as const;

type LayerId = typeof LAYER_CONFIG[number]['id'];

interface DigitalTwinViewProps {
  activeSubsystem: Subsystem;
  activeHorizon: TimeHorizon;
  onSubsystemChange: (sub: Subsystem) => void;
  onOpenChatWithContext: (context: {
    subsystem: Subsystem;
    horizon: TimeHorizon;
    view: 'DIGITAL_TWIN';
    assetId?: string;
    assetName?: string;
  }) => void;
}

function getSubsystemMeta(sub: Subsystem) {
  const metas: Record<Subsystem, { label: string; shortLabel: string; color: string }> = {
    ALL: { label: 'Todos', shortLabel: 'Todos', color: '#9CA3AF' },
    SE_CO: { label: 'SE/CO', shortLabel: 'SE/CO', color: '#3B82F6' },
    NE: { label: 'NE', shortLabel: 'NE', color: '#EAB308' },
    S: { label: 'S', shortLabel: 'S', color: '#059669' },
    N: { label: 'N', shortLabel: 'N', color: '#06B6D4' },
  };
  return metas[sub];
}

export function DigitalTwinView({
  activeSubsystem,
  activeHorizon,
  onSubsystemChange,
  onOpenChatWithContext,
}: DigitalTwinViewProps) {
  const [activeLayers, setActiveLayers] = useState<LayerId[]>(
    LAYER_CONFIG.filter((l) => l.enabled).map((l) => l.id)
  );
  const [assets, setAssets] = useState<MapAsset[]>([]);
  const [transmissionLines, setTransmissionLines] = useState<MapTransmissionLine[]>([]);
  const [weatherPoints, setWeatherPoints] = useState<MapWeatherPoint[]>([]);
  const [rampAlerts, setRampAlerts] = useState<MapRampAlert[]>([]);
  const [selectedAsset, setSelectedAsset] = useState<MapAsset | null>(null);
  const [timePosition, setTimePosition] = useState(0);
  const [liveMode, setLiveMode] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const mapContainerRef = useRef<HTMLDivElement>(null);

  /**
   * Alterna camadas do mapa com exclusão mútua entre `transmission` (linhas físicas)
   * e `transmission-7zones` (topologia equivalente de 7 zonas + 8 corredores PTDF)
   * para evitar sobreposição visual de linhas no mesmo canvas SVG.
   */
  const toggleLayer = (id: LayerId) => {
    setActiveLayers((prev) => {
      if (prev.includes(id)) {
        return prev.filter((l) => l !== id);
      }
      if (id === 'transmission-7zones') {
        return [...prev.filter((l) => l !== 'transmission'), 'transmission-7zones'];
      }
      if (id === 'transmission') {
        return [...prev.filter((l) => l !== 'transmission-7zones'), 'transmission'];
      }
      return [...prev, id];
    });
  };

  const fetchMapData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [assetsRes, transmissionRes, weatherRes, alertsRes] = await Promise.all([
        api.map.assets({ subsystem: activeSubsystem === 'ALL' ? undefined : activeSubsystem }),
        api.map.transmission(activeSubsystem === 'ALL' ? undefined : activeSubsystem),
        api.map.weather(),
        api.map.rampAlerts(),
      ]);
      setAssets(assetsRes.assets || []);
      setTransmissionLines(transmissionRes.lines || []);
      setWeatherPoints(weatherRes.points || []);
      setRampAlerts(alertsRes.alerts || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Erro ao carregar dados do mapa');
      console.error('Map data fetch error:', err);
    } finally {
      setLoading(false);
    }
  }, [activeSubsystem]);

  useEffect(() => {
    fetchMapData();
  }, [fetchMapData]);

  const rampMarkers = rampAlerts.map((alert) => ({
    hour: (new Date(alert.start_time_utc).getTime() - Date.now()) / (1000 * 60 * 60),
    severity: alert.severity,
    type: alert.type === 'RAMP_UP' ? ('UP' as const) : ('DOWN' as const),
  }));

  const filteredAssets = assets.filter((asset) => {
    if (searchQuery && !asset.name.toLowerCase().includes(searchQuery.toLowerCase())) return false;
    return true;
  });

  const handleOpenChatForAsset = (asset: MapAsset) => {
    onOpenChatWithContext({
      subsystem: activeSubsystem,
      horizon: activeHorizon,
      view: 'DIGITAL_TWIN',
      assetId: asset.id,
      assetName: asset.name,
    });
  };

  return (
    <div className="flex-1 min-h-0 flex flex-col overflow-hidden h-full">
      {/* Map Header — Layer Controls */}
      <div className="flex items-center justify-between gap-4 px-4 py-3 bg-[var(--color-bg-secondary)] border-b border-[var(--color-border)] shrink-0">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-[var(--color-semantic-info)]/10 border border-[var(--color-semantic-info)]/30 flex items-center justify-center">
            <Globe size={20} className="text-[var(--color-semantic-info)]" />
          </div>
          <div>
            <h2 className="text-lg font-semibold text-[var(--color-text-primary)]">Gêmeo Digital Geoespacial</h2>
            <p className="text-sm text-[var(--color-text-secondary)]">
              Mapa interativo SIN — {assets.length} usinas, {transmissionLines.length} linhas, {rampAlerts.length} alertas
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          {/* Search */}
          <div className="relative hidden sm:block">
            <Search size={14} className="absolute left-2 top-1/2 -translate-y-1/2 text-[var(--color-text-muted)]" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Buscar usina..."
              className="w-56 pl-8 pr-3 py-1.5 bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded text-sm text-[var(--color-text-primary)] placeholder-[var(--color-text-muted)] focus:border-[var(--color-focus)] focus:outline-none transition-colors-fast"
            />
          </div>

          {/* Layer Toggles */}
          <div className="flex items-center gap-1" role="group" aria-label="Camadas do mapa">
            {LAYER_CONFIG.map((layer) => (
              <button
                key={layer.id}
                onClick={() => toggleLayer(layer.id)}
                className={cn(
                  'flex items-center gap-1 px-2 py-1.5 rounded text-xs font-medium',
                  'transition-colors-fast',
                  activeLayers.includes(layer.id)
                    ? 'bg-[var(--color-semantic-info)]/20 text-[var(--color-semantic-info)] border border-[var(--color-semantic-info)]/40'
                    : 'bg-[var(--color-bg-card)] text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] border border-transparent'
                )}
                aria-pressed={activeLayers.includes(layer.id)}
              >
                <layer.Icon size={12} className="flex-shrink-0" />
                <span className="hidden lg:inline">{layer.label}</span>
              </button>
            ))}
          </div>

          {/* Subsystem Filter (inline) */}
          <div className="flex items-center gap-1 ml-2" role="group" aria-label="Subsistema">
            {(['ALL', 'SE_CO', 'NE', 'S', 'N'] as Subsystem[]).map((sub) => {
              const meta = getSubsystemMeta(sub);
              const isActive = activeSubsystem === sub;
              return (
                <button
                  key={sub}
                  onClick={() => onSubsystemChange(sub)}
                  className={cn(
                    'px-2 py-1 rounded text-xs font-medium transition-all',
                    isActive
                      ? 'bg-[var(--color-bg-card)] text-[var(--color-text-primary)] border border-[var(--color-border-strong)]'
                      : 'bg-[var(--color-bg-card)] text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] border border-transparent'
                  )}
                  style={isActive ? { borderColor: meta.color, color: meta.color } : undefined}
                >
                  {meta.shortLabel}
                </button>
              );
            })}
          </div>

          {/* Refresh */}
          <button
            onClick={fetchMapData}
            disabled={loading}
            className="p-1.5 rounded text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] transition-colors-fast"
            aria-label="Atualizar dados do mapa"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          </button>

          {/* Reset View */}
          <button
            onClick={() =>
              setActiveLayers(LAYER_CONFIG.filter((l) => l.enabled).map((l) => l.id))
            }
            className="p-1.5 rounded text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] transition-colors-fast"
            aria-label="Resetar vista mapa"
          >
            <RotateCcw size={14} />
          </button>
        </div>
      </div>

      {/* Map Area */}
      <div className="flex-1 relative overflow-hidden bg-[var(--color-bg-primary)]">
        {/* Loading / Error State */}
        {(loading || error) && (
          <div className="absolute inset-0 flex items-center justify-center z-10 pointer-events-none">
            <div className="text-center p-8 bg-[var(--color-bg-card)]/95 backdrop-blur-sm rounded-xl border border-[var(--color-border)] max-w-md mx-4">
              {loading ? (
                <>
                  <div className="w-12 h-12 rounded-full border-4 border-[var(--color-semantic-info)] border-t-transparent animate-spin mx-auto mb-4" />
                  <p className="text-sm text-[var(--color-text-secondary)]">Carregando mapa operacional...</p>
                </>
              ) : (
                <>
                  <AlertTriangle size={32} className="text-[var(--color-semantic-warning)] mx-auto mb-2" />
                  <p className="text-sm text-[var(--color-text-secondary)] mb-2">{error}</p>
                  <button
                    onClick={fetchMapData}
                    className="px-3 py-1.5 text-xs bg-[var(--color-semantic-info)] text-white rounded hover:bg-[var(--color-semantic-info)]/90"
                  >
                    Tentar novamente
                  </button>
                </>
              )}
            </div>
          </div>
        )}

        {/* Map Canvas */}
        {!loading && !error && (
          <div ref={mapContainerRef} className="absolute inset-0">
            <div className="absolute inset-0 bg-[var(--color-bg-primary)]">
              <div className="absolute inset-0 overflow-hidden">
                {/* Brazil Outline SVG - fallback visual */}
                <svg
                  width="100%"
                  height="100%"
                  viewBox="0 0 600 500"
                  preserveAspectRatio="xMidYMid meet"
                  className="text-[var(--color-border)] opacity-15"
                >
                  <path
                    d="M100,100 C150,80 250,70 350,90 C450,110 500,150 480,250 C460,350 400,420 300,400 C200,380 120,320 80,250 C40,180 60,120 100,100 Z"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.5"
                  />
                  <g fill="none" strokeWidth="0.5" opacity="0.3">
                    <path d="M180,150 C220,140 280,150 320,180 C300,220 240,230 200,200 Z" stroke="#3B82F6" />
                    <path d="M280,80 C350,70 420,100 450,160 C430,200 380,210 320,180 Z" stroke="#EAB308" />
                    <path d="M200,300 C260,290 300,320 280,360 C250,380 210,370 200,340 Z" stroke="#059669" />
                    <path d="M80,150 C130,130 160,180 140,220 C120,250 80,230 80,200 Z" stroke="#06B6D4" />
                  </g>
                </svg>

                <WeatherLayer weatherPoints={weatherPoints} activeLayers={activeLayers} />
                <TransmissionLayer transmissionLines={transmissionLines} activeLayers={activeLayers} />
                <Transmission7ZonesLayer activeLayers={activeLayers} />
                <AssetsLayer
                  assets={assets}
                  filteredAssets={filteredAssets}
                  selectedAsset={selectedAsset}
                  onSelectAsset={setSelectedAsset}
                  activeLayers={activeLayers}
                  getSubsystemColor={getSubsystemColor}
                />
                <RampAlertsLayer rampAlerts={rampAlerts} assets={assets} activeLayers={activeLayers} />
                <NowIndicator
                  liveMode={liveMode}
                  filteredAssets={filteredAssets}
                  transmissionLines={transmissionLines}
                  rampAlerts={rampAlerts}
                  activeSubsystem={activeSubsystem}
                />
                <div id="maplibre-container" className="absolute inset-0" style={{ zIndex: 0 }} />
              </div>
            </div>
          </div>
        )}

        {/* Selected Asset Panel */}
        {selectedAsset && (
          <SelectedAssetPanel
            selectedAsset={selectedAsset}
            onClose={() => setSelectedAsset(null)}
            onOpenChat={handleOpenChatForAsset}
            getSubsystemColor={getSubsystemColor}
          />
        )}

        {/* Time Slider Overlay */}
        <div className="absolute bottom-0 left-0 right-0 p-4 bg-gradient-to-t from-[var(--color-bg-primary)] to-transparent pointer-events-none">
          <div className="pointer-events-auto max-w-4xl mx-auto">
            <TimeSlider
              position={timePosition}
              onChange={setTimePosition}
              liveMode={liveMode}
              onLiveModeToggle={() => setLiveMode(!liveMode)}
              rampMarkers={rampMarkers}
              showTimeLabels={true}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
