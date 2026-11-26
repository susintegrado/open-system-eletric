export type Subsystem = 'ALL' | 'SE_CO' | 'NE' | 'S' | 'N'

export type TimeHorizon = '15m' | '1h' | '4h' | '24h'

export type ViewMode = 'ANALYTICAL' | 'DIGITAL_TWIN' | 'CONTINGENCIES' | 'HERMES' | 'MPC' | 'SCIENTIFIC' | 'PLANNING' | 'MERCADO'

export type SidebarSection = 'overview' | 'ramps' | 'hermes' | 'map' | 'contingencies' | 'settings' | 'sources' | 'mpc' | 'scientific' | 'planning' | 'mercado'

export type MarketSectionId =
  | 'overview'
  | 'prices_curves'
  | 'supply_load'
  | 'renewables_curtailment'
  | 'climate_hydro'
  | 'portfolios_ccee'
  | 'bess_flex'
  | 'assets_grid'
  | 'scenarios_risk'
  | 'regulation_auctions'
  | 'retail_consumer'
  | 'alerts_journal'
  | 'sources_quality'

export type SourceTab = 'wind' | 'solar' | 'hydro' | 'load' | 'bess'

export type AlertSeverity = 'NOMINAL' | 'WARNING' | 'CRITICAL'

export type RampType = 'RAMP_UP' | 'RAMP_DOWN'

export type AssetType = 'HYDRO' | 'SOLAR' | 'WIND' | 'BATTERY_FTM' | 'BATTERY_BTM'

export type HermesStatus = 'OK' | 'LATENCY' | 'PAUSED' | 'ERROR'

export type ModelName = 'patchtst' | 'informer' | 'lightgbm_quantile' | 'xgboost' | 'sarimax'

export interface SubsystemMeta {
  id: Subsystem
  label: string
  shortLabel: string
  color: string
  icon: string
}

export interface SourceTabMeta {
  id: SourceTab
  label: string
  shortLabel: string
  color: string
  icon: React.ReactNode
}

export interface KPIData {
  rampPredicted: {
    deltaPowerMW: number
    subsystem: Subsystem
    direction: RampType
    timeWindow: string
  }
  rampRate: {
    mwPerMin: number
    severity: AlertSeverity
  }
  dominantModel: {
    name: ModelName
    accuracy: number
    quantileLoss: number
  }
  hermesStatus: {
    status: HermesStatus
    lastIngestion: string
    latencyMs: number
  }
  generationMargin: {
    totalGenerationMW: number
    totalLoadMW: number
    marginMW: number
    marginPercent: number
    bySubsystem: Record<Subsystem, { generation: number; load: number; margin: number }>
  }
  netRamp: {
    mwPerHour: number
    direction: RampType
    severity: AlertSeverity
    bySource: Record<SourceTab, number>
  }
}

export interface TimeSeriesPoint {
  time: string
  observedMW: number | null
  p10MW: number
  p50MW: number
  p90MW: number
  models: Record<ModelName, number>
}

export interface RampEvent {
  id: string
  type: RampType
  severity: AlertSeverity
  subsystem: Subsystem
  startTime: string
  endTime: string
  deltaPowerMW: number
  rampRateMWPerMin: number
  primaryDriver: string
  suggestedActions: SuggestedAction[]
}

export interface SuggestedAction {
  assetId: string
  name: string
  type: AssetType
  action: string
  availableCapacityMW: number
  responseTimeMinutes: number
}

export interface GeoAsset {
  id: string
  name: string
  type: AssetType
  installedCapacityMW: number
  currentGenerationMW: number
  subsystem: Subsystem
  status: 'OPERATIONAL' | 'MAINTENANCE' | 'OFFLINE'
  coordinates: [number, number]
  rampRisk: AlertSeverity
}

export const SUBSYSTEM_META: Record<Subsystem, SubsystemMeta> = {
  ALL: { id: 'ALL', label: 'Todos os Subsistemas', shortLabel: 'Todos', color: '#9CA3AF', icon: '⚡' },
  SE_CO: { id: 'SE_CO', label: 'Sudeste / Centro-Oeste', shortLabel: 'SE/CO', color: '#3B82F6', icon: '🔵' },
  NE: { id: 'NE', label: 'Nordeste', shortLabel: 'NE', color: '#EAB308', icon: '🟡' },
  S: { id: 'S', label: 'Sul', shortLabel: 'S', color: '#059669', icon: '🟢' },
  N: { id: 'N', label: 'Norte', shortLabel: 'N', color: '#06B6D4', icon: '🔷' },
};


// Chat types
export interface ChatMessage {
  role: 'user' | 'assistant' | 'system';
  content: string;
  timestamp?: string;
  metadata?: Record<string, unknown>;
}

export interface ChatContext {
  subsystem?: Subsystem;
  horizon?: TimeHorizon;
  view?: ViewMode;
  selectedAsset?: string;
}

export interface ChatResponse {
  response: string;
  context: ChatContext;
  metadata?: {
    active_ramps: Array<{ subsystem: string; type: string; severity: string; ramp_mw: number; driver: string }>;
    pending_actions: Array<{ asset: string; action: string; mw: number; confidence: number }>;
  };
}

// Map types
export interface MapAsset {
  id: string;
  name: string;
  type: AssetType;
  subsystem: Subsystem;
  lat: number;
  lon: number;
  capacity_mw: number;
  current_generation_mw: number;
  p10_mw: number;
  p50_mw: number;
  p90_mw: number;
  ramp_risk: AlertSeverity;
  status: 'OPERATIONAL' | 'MAINTENANCE' | 'OFFLINE';
}

export interface MapTransmissionLine {
  id: string;
  from: string;
  to: string;
  voltage_kv: number;
  loading_pct: number;
  subsystem: string;
}

export interface MapWeatherPoint {
  lat: number;
  lon: number;
  subsystem: Subsystem;
  wind_speed_100m: number;
  wind_dir_deg: number;
  ghi_w_m2: number;
  temperature_c: number;
}

export interface MapRampAlert {
  id: string;
  event_id: string;
  subsystem: Subsystem;
  asset_id: string;
  type: RampType;
  severity: AlertSeverity;
  ramp_mw: number;
  ramp_rate_mw_min: number;
  start_time_utc: string;
  end_time_utc: string;
  primary_driver?: string;
}

export type LayerId = 'assets' | 'transmission' | 'transmission-7zones' | 'weather' | 'ramp-alerts';
