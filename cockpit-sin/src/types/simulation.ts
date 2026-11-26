/**
 * Simulation Types — Cockpit ONS-SIN (Fase 5)
 */

export interface ModelAccuracy {
  ramp_score: number;
  loss_p50: number;
  dominant?: boolean;
}

export interface SimulationKeyMetrics {
  curtailment_mitigated_mwh: number;
  cost_saved_brl: number;
  lead_time_min: number;
  frequency_nadir_hz: number;
  erac_triggered: boolean;
  models: Record<string, ModelAccuracy>;
}

export interface ScenarioInfo {
  id: string;
  name: string;
  subtitle: string;
  subsystem: string;
  duration_ticks: number;
  start_sim_time: string;
  end_sim_time: string;
  description: string;
  severity: 'NOMINAL' | 'WARNING' | 'CRITICAL';
  icon?: string;
  key_metrics?: SimulationKeyMetrics;
}

export interface AgentLogItem {
  time: string;
  agent: string;
  message: string;
}

export interface SimulationState {
  active_scenario: {
    id: string;
    name: string;
    subtitle: string;
    subsystem: string;
    severity: 'NOMINAL' | 'WARNING' | 'CRITICAL';
  } | null;
  status: 'IDLE' | 'RUNNING' | 'PAUSED' | 'COMPLETED';
  speed: 1 | 5 | 10;
  current_tick: number;
  max_ticks: number;
  simulated_time: string;
  solar_mw: number;
  demand_mw: number;
  hydro_mw: number;
  bess_mw: number;
  frequency_hz: number;
  erac_margin_hz: number;
  active_alert: string | null;
  agent_logs: AgentLogItem[];
}

export interface SimulationReport {
  scenario: {
    id: string;
    name: string;
    subtitle: string;
    subsystem: string;
    description: string;
  };
  status: string;
  metrics: SimulationKeyMetrics;
  agent_timeline: AgentLogItem[];
  generated_at: string;
}
