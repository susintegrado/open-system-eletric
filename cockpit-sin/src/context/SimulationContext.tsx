/**
 * Simulation Context — Cockpit ONS-SIN (Fase 5)
 * Controls historical stress scenarios, real-time telemetry injection, and executive reporting.
 */

import { createContext, useContext, useState, useEffect, useCallback, type ReactNode } from 'react';
import type { ScenarioInfo, SimulationState, SimulationReport } from '../types/simulation';
import { api } from '../services/api';
import { isSimulatedMode } from '../services/connection';

// Pre-configured scenario metadata for instant offline/standalone capability
const DEFAULT_SCENARIOS: ScenarioInfo[] = [
  {
    id: 'SCENARIO_A',
    name: 'A Queda do Pato no Nordeste',
    subtitle: 'Pico de Rampa Vespertina (Solar Drop + Duck Curve)',
    subsystem: 'NE',
    duration_ticks: 60,
    start_sim_time: '17:00',
    end_sim_time: '18:00',
    description: 'Queda simultânea de 5.200 MW solares no fim da tarde combinada ao aumento rápido da demanda residencial no Nordeste. O sistema prevê a rampa com 45 min de antecedência e despacha BESS Registro + UHE Xingó.',
    severity: 'CRITICAL',
    icon: 'SunDim',
    key_metrics: {
      curtailment_mitigated_mwh: 340,
      cost_saved_brl: 145000.00,
      lead_time_min: 45,
      frequency_nadir_hz: 59.82,
      erac_triggered: false,
      models: {
        patchtst: { ramp_score: 96.4, loss_p50: 0.021, dominant: true },
        informer: { ramp_score: 91.2, loss_p50: 0.043, dominant: false },
        sarimax: { ramp_score: 78.5, loss_p50: 0.098, dominant: false },
      },
    },
  },
  {
    id: 'SCENARIO_B',
    name: 'Oclusão Abrupta por Frente Convectiva',
    subtitle: 'Nowcasting 0–30 min (Nuvem em Bom Jesus da Lapa)',
    subsystem: 'NE',
    duration_ticks: 45,
    start_sim_time: '13:15',
    end_sim_time: '14:00',
    description: 'Uma linha de instabilidade nebulosa repentina detectada por câmeras de céu/satélite encobrindo o pólo solar de Bom Jesus da Lapa. Queda de 1.800 MW em apenas 15 minutos.',
    severity: 'CRITICAL',
    icon: 'CloudRain',
    key_metrics: {
      curtailment_mitigated_mwh: 180,
      cost_saved_brl: 98000.00,
      lead_time_min: 12,
      frequency_nadir_hz: 59.68,
      erac_triggered: false,
      models: {
        nowcast_cnn_lgbm: { ramp_score: 98.1, loss_p50: 0.015, dominant: true },
        patchtst: { ramp_score: 88.5, loss_p50: 0.056, dominant: false },
        sarimax: { ramp_score: 62.0, loss_p50: 0.142, dominant: false },
      },
    },
  },
  {
    id: 'SCENARIO_C',
    name: 'Desligamento de Tronco 500 kV / Bipolo HVDC',
    subtitle: 'Teste de Contingência N-1 e Atuação ECE / ERAC',
    subsystem: 'SE_CO',
    duration_ticks: 40,
    start_sim_time: '10:45',
    end_sim_time: '11:25',
    description: 'Perda repentina do Bipolo HVDC Xingu-Rio (3.000 MW de escoamento N->SE). Demonstra o barômetro de frequência despencando, margem do ERAC e atuação do ECE em 48ms.',
    severity: 'CRITICAL',
    icon: 'ZapOff',
    key_metrics: {
      curtailment_mitigated_mwh: 850,
      cost_saved_brl: 320000.00,
      lead_time_min: 0,
      frequency_nadir_hz: 59.15,
      erac_triggered: false,
      models: {
        pypsa_n1_optimizer: { ramp_score: 99.2, loss_p50: 0.008, dominant: true },
        patchtst: { ramp_score: 94.0, loss_p50: 0.031, dominant: false },
        sarimax: { ramp_score: 55.0, loss_p50: 0.180, dominant: false },
      },
    },
  },
];

const INITIAL_STATE: SimulationState = {
  active_scenario: null,
  status: 'IDLE',
  speed: 5,
  current_tick: 0,
  max_ticks: 0,
  simulated_time: '17:00',
  solar_mw: 5400.0,
  demand_mw: 11200.0,
  hydro_mw: 4800.0,
  bess_mw: 0.0,
  frequency_hz: 60.00,
  erac_margin_hz: 1.00,
  active_alert: null,
  agent_logs: [],
};

interface SimulationContextType {
  scenarios: ScenarioInfo[];
  state: SimulationState;
  startSimulation: (scenarioId: string, speed?: 1 | 5 | 10) => Promise<void>;
  pauseSimulation: () => Promise<void>;
  setSpeed: (speed: 1 | 5 | 10) => Promise<void>;
  resetSimulation: () => Promise<void>;
  isReportOpen: boolean;
  reportData: SimulationReport | null;
  openReport: () => void;
  closeReport: () => void;
}

const SimulationContext = createContext<SimulationContextType | undefined>(undefined);

export function SimulationProvider({ children }: { children: ReactNode }) {
  const [scenarios] = useState<ScenarioInfo[]>(DEFAULT_SCENARIOS);
  const [state, setState] = useState<SimulationState>(INITIAL_STATE);
  const [isReportOpen, setIsReportOpen] = useState(false);
  const [reportData, setReportData] = useState<SimulationReport | null>(null);

  // Sync state from backend or update locally
  const startSimulation = useCallback(async (scenarioId: string, speed: 1 | 5 | 10 = 5) => {
    if (!isSimulatedMode()) {
      try {
        const res = await api.simulation.start(scenarioId, speed);
        if (res && res.status) {
          setState(res);
          return;
        }
      } catch {
        // Fallback local execution below
      }
    }
    const targetScenario = DEFAULT_SCENARIOS.find((s) => s.id === scenarioId) || DEFAULT_SCENARIOS[0];
    setState({
      active_scenario: {
        id: targetScenario.id,
        name: targetScenario.name,
        subtitle: targetScenario.subtitle,
        subsystem: targetScenario.subsystem,
        severity: targetScenario.severity,
      },
      status: 'RUNNING',
      speed,
      current_tick: 0,
      max_ticks: targetScenario.duration_ticks,
      simulated_time: targetScenario.start_sim_time,
      solar_mw: 5400.0,
      demand_mw: 11200.0,
      hydro_mw: 4800.0,
      bess_mw: 0.0,
      frequency_hz: 60.00,
      erac_margin_hz: 1.00,
      active_alert: null,
      agent_logs: [],
    });
  }, []);

  const pauseSimulation = useCallback(async () => {
    if (!isSimulatedMode()) {
      try {
        const res = await api.simulation.pause();
        if (res && res.status) {
          setState(res);
          return;
        }
      } catch {
        // Local fallback below
      }
    }
    setState((prev) => ({
      ...prev,
      status: prev.status === 'RUNNING' ? 'PAUSED' : prev.status === 'PAUSED' ? 'RUNNING' : prev.status,
    }));
  }, []);

  const setSpeed = useCallback(async (speed: 1 | 5 | 10) => {
    if (!isSimulatedMode()) {
      try {
        const res = await api.simulation.setSpeed(speed);
        if (res && res.status) {
          setState(res);
          return;
        }
      } catch {
        // Local fallback below
      }
    }
    setState((prev) => ({ ...prev, speed }));
  }, []);

  const resetSimulation = useCallback(async () => {
    if (!isSimulatedMode()) {
      try {
        await api.simulation.reset();
      } catch {
        // ignore
      }
    }
    setState(INITIAL_STATE);
    setIsReportOpen(false);
    setReportData(null);
  }, []);

  // Interval loop for tick advancement
  useEffect(() => {
    if (state.status !== 'RUNNING') return;

    const intervalMs = Math.max(200, 1000 / state.speed);

    const timer = setInterval(async () => {
      if (!isSimulatedMode()) {
        try {
          const nextState = await api.simulation.tick();
          if (nextState && nextState.status) {
            setState(nextState);
            if (nextState.status === 'COMPLETED') {
              const report = await api.simulation.report();
              setReportData(report);
              setIsReportOpen(true);
            }
            return;
          }
        } catch {
          // Local fallback tick calculation below
        }
      }
      // Local fallback tick calculation
      setState((prev) => {
          if (!prev.active_scenario || prev.current_tick >= prev.max_ticks) {
            const currentScenario = DEFAULT_SCENARIOS.find((s) => s.id === prev.active_scenario?.id);
            if (currentScenario) {
              setReportData({
                scenario: {
                  id: currentScenario.id,
                  name: currentScenario.name,
                  subtitle: currentScenario.subtitle,
                  subsystem: currentScenario.subsystem,
                  description: currentScenario.description,
                },
                status: 'COMPLETED',
                metrics: currentScenario.key_metrics!,
                agent_timeline: prev.agent_logs,
                generated_at: new Date().toISOString(),
              });
              setIsReportOpen(true);
            }
            return { ...prev, status: 'COMPLETED' };
          }

          const nextTick = prev.current_tick + 1;
          const scId = prev.active_scenario.id;
          let solar = prev.solar_mw;
          let demand = prev.demand_mw;
          let hydro = prev.hydro_mw;
          let bess = prev.bess_mw;
          let freq = 60.00;
          let alert = prev.active_alert;
          const logs = [...prev.agent_logs];

          if (scId === 'SCENARIO_A') {
            solar = Math.max(200.0, 5400.0 - Math.pow(nextTick / 50.0, 1.8) * 5200.0);
            demand = 11200.0 + (nextTick / 60.0) * 1800.0;
            hydro = nextTick >= 15 ? 4800.0 + (Math.min(nextTick, 45) / 45.0) * 1500.0 : 4800.0;
            bess = nextTick >= 20 && nextTick <= 55 ? 200.0 : 0.0;
            freq = Number((60.00 - (nextTick >= 10 && nextTick <= 40 ? 0.18 * (nextTick / 40.0) : 0.18 * Math.max(0, 1 - (nextTick - 40) / 20.0))).toFixed(2));
            if (nextTick >= 15) alert = 'RAMP_DOWN_SOLAR_NE';
            if (nextTick === 15) logs.push({ time: `17:${nextTick.toString().padStart(2, '0')}`, agent: 'NowcastingAgent', message: 'Previsão detecta início de rampa solar vespertina (-104 MW/min)' });
            if (nextTick === 20) logs.push({ time: `17:${nextTick.toString().padStart(2, '0')}`, agent: 'DispatchRecommender', message: 'RECOMENDAÇÃO: Despachar BESS Registro (200 MW) + UHE Xingó (+1.500 MW)' });
            if (nextTick === 35) logs.push({ time: `17:${nextTick.toString().padStart(2, '0')}`, agent: 'GridSafetyAgent', message: 'Verificação N-1 OK: Carga suplementar absorvida com margem de 8.4%' });
            if (nextTick === 50) logs.push({ time: `17:${nextTick.toString().padStart(2, '0')}`, agent: 'CMOOptimizer', message: 'Despacho térmico evitado (Economia: R$ 145.000,00 em ESS)' });
          } else if (scId === 'SCENARIO_B') {
            solar = nextTick >= 5 && nextTick <= 20 ? Math.max(400.0, 2600.0 - (nextTick / 15.0) * 1800.0) : nextTick > 20 ? 400.0 + (nextTick - 20) * 30.0 : 2600.0;
            demand = 12800.0;
            hydro = nextTick >= 8 ? 5100.0 + (Math.min(nextTick, 25) / 25.0) * 1650.0 : 5100.0;
            bess = nextTick >= 6 && nextTick <= 30 ? 150.0 : 0.0;
            freq = Number((60.00 - (nextTick >= 5 && nextTick <= 20 ? 0.32 * (nextTick / 15.0) : 0.32 * Math.max(0, 1 - (nextTick - 20) / 15.0))).toFixed(2));
            if (nextTick >= 6) alert = 'CONVECTIVE_CLOUD_SUDDEN_DROP';
            if (nextTick === 4) logs.push({ time: '13:19', agent: 'ClimateVectorAgent', message: 'Sky Imagers detectam nuvem Cumulonimbus a 15 km de Bom Jesus da Lapa' });
            if (nextTick === 6) logs.push({ time: '13:21', agent: 'NowcastingAgent', message: 'NOWCAST ALERTA: Queda severa de 1.800 MW prevista para os próximos 12 min' });
            if (nextTick === 8) logs.push({ time: '13:23', agent: 'DispatchRecommender', message: 'Disparo imediato BESS Registro (150 MW em <2s) + Subida rampa UHE' });
            if (nextTick === 20) logs.push({ time: '13:35', agent: 'GridSafetyAgent', message: 'Frequência contida em 59.68 Hz sem contingência de carga' });
          } else if (scId === 'SCENARIO_C') {
            solar = 4500.0;
            demand = 38500.0;
            hydro = nextTick >= 3 ? 18200.0 + (Math.min(nextTick, 20) / 20.0) * 3000.0 : 18200.0;
            bess = nextTick >= 2 && nextTick <= 35 ? 200.0 : 0.0;
            freq = Number((60.00 - (nextTick >= 2 ? 0.85 * (1 / (1 + Math.pow(2, -(nextTick - 3)))) : 0) + (nextTick > 10 ? 0.65 * (nextTick - 10) / 25.0 : 0)).toFixed(2));
            if (nextTick >= 2) alert = 'HVDC_BIPOLE_TRIP_CRITICAL';
            if (nextTick === 2) logs.push({ time: '10:47', agent: 'GridSafetyAgent', message: 'CRÍTICO: Trip do Bipolo 800kV HVDC Xingu-Rio! Perda de 3.000 MW em t+0' });
            if (nextTick === 3) logs.push({ time: '10:48', agent: 'SentinelGuard', message: 'Atuação do ECE (Esquema de Controle de Emergência) e SEP em 48ms!' });
            if (nextTick === 5) logs.push({ time: '10:50', agent: 'DispatchRecommender', message: 'Injeção máxima de BESS + Giro rápido UHE Itaipu / Furnas' });
            if (nextTick === 12) logs.push({ time: '10:57', agent: 'GridSafetyAgent', message: 'Nadir de Frequência em 59.15 Hz (Limite ERAC: 59.00 Hz - NÃO DISPARADO)' });
          }

          const isCompleted = nextTick >= prev.max_ticks;
          if (isCompleted) {
            const currentScenario = DEFAULT_SCENARIOS.find((s) => s.id === prev.active_scenario?.id);
            if (currentScenario) {
              setReportData({
                scenario: {
                  id: currentScenario.id,
                  name: currentScenario.name,
                  subtitle: currentScenario.subtitle,
                  subsystem: currentScenario.subsystem,
                  description: currentScenario.description,
                },
                status: 'COMPLETED',
                metrics: currentScenario.key_metrics!,
                agent_timeline: logs,
                generated_at: new Date().toISOString(),
              });
              setIsReportOpen(true);
            }
          }

          return {
            ...prev,
            current_tick: nextTick,
            status: isCompleted ? 'COMPLETED' : 'RUNNING',
            simulated_time: `17:${nextTick.toString().padStart(2, '0')}`,
            solar_mw: solar,
            demand_mw: demand,
            hydro_mw: hydro,
            bess_mw: bess,
            frequency_hz: freq,
            erac_margin_hz: Number((freq - 59.00).toFixed(2)),
            active_alert: alert,
            agent_logs: logs,
          };
        });
    }, intervalMs);

    return () => clearInterval(timer);
  }, [state.status, state.speed]);

  const openReport = useCallback(() => setIsReportOpen(true), []);
  const closeReport = useCallback(() => setIsReportOpen(false), []);

  return (
    <SimulationContext.Provider
      value={{
        scenarios,
        state,
        startSimulation,
        pauseSimulation,
        setSpeed,
        resetSimulation,
        isReportOpen,
        reportData,
        openReport,
        closeReport,
      }}
    >
      {children}
    </SimulationContext.Provider>
  );
}

export function useSimulation() {
  const context = useContext(SimulationContext);
  if (!context) {
    throw new Error('useSimulation must be used within a SimulationProvider');
  }
  return context;
}
