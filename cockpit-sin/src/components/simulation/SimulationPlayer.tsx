/**
 * SimulationPlayer Component — Cockpit ONS-SIN (Fase 5)
 * Controls bar for running stress scenarios, adjusting speed (1x, 5x, 10x), and viewing simulation telemetry.
 */

import { useState } from 'react';
import {
  Play,
  Pause,
  RotateCcw,
  Zap,
  Gauge,
  SunDim,
  CloudRain,
  ZapOff,
  FileSpreadsheet,
  AlertTriangle,
  ChevronDown,
} from 'lucide-react';
import { useSimulation } from '../../context/SimulationContext';
import { cn } from '../../design-system/utils';

export function SimulationPlayer() {
  const {
    scenarios,
    state,
    startSimulation,
    pauseSimulation,
    setSpeed,
    resetSimulation,
    openReport,
    reportData,
  } = useSimulation();

  const [dropdownOpen, setDropdownOpen] = useState(false);

  const isSimulating = state.status !== 'IDLE';
  const isRunning = state.status === 'RUNNING';
  const progressPct = state.max_ticks > 0 ? (state.current_tick / state.max_ticks) * 100 : 0;

  const getScenarioIcon = (id?: string) => {
    switch (id) {
      case 'SCENARIO_A':
        return <SunDim size={16} className="text-amber-400" />;
      case 'SCENARIO_B':
        return <CloudRain size={16} className="text-cyan-400" />;
      case 'SCENARIO_C':
        return <ZapOff size={16} className="text-rose-400" />;
      default:
        return <Zap size={16} className="text-emerald-400" />;
    }
  };

  return (
    <div className="w-full bg-[var(--color-bg-secondary)] border-b border-[var(--color-border)] px-4 py-2 flex flex-wrap items-center justify-between gap-3 shadow-md z-[90]">
      {/* Left: Scenario Selector */}
      <div className="flex items-center gap-3 min-w-0">
        <div className="relative">
          <button
            onClick={() => setDropdownOpen(!dropdownOpen)}
            className={cn(
              'flex items-center gap-2 px-3 py-1.5 rounded-md text-xs font-semibold',
              'border transition-colors-fast',
              isSimulating
                ? 'bg-amber-500/10 border-amber-500/40 text-amber-300'
                : 'bg-[var(--color-bg-card)] border-[var(--color-border)] text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)]'
            )}
          >
            {getScenarioIcon(state.active_scenario?.id)}
            <span className="truncate max-w-[200px] sm:max-w-[280px]">
              {state.active_scenario ? state.active_scenario.name : 'Selecione um Cenário de Estresse...'}
            </span>
            <ChevronDown size={14} className="text-[var(--color-text-secondary)]" />
          </button>

          {dropdownOpen && (
            <>
              <div
                className="fixed inset-0 z-[190]"
                onClick={() => setDropdownOpen(false)}
              />
              <div className="absolute left-0 top-full mt-1.5 w-80 bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg shadow-xl p-2 z-[200] space-y-1">
                <div className="px-2 py-1 border-b border-[var(--color-border)] mb-1">
                  <p className="text-[11px] font-bold uppercase tracking-wider text-[var(--color-text-muted)]">
                    Cenários de Estresse do SIN (Fase 5)
                  </p>
                </div>
                {scenarios.map((sc) => (
                  <button
                    key={sc.id}
                    onClick={() => {
                      setDropdownOpen(false);
                      startSimulation(sc.id, state.speed);
                    }}
                    className={cn(
                      'w-full text-left p-2 rounded flex items-start gap-2.5 text-xs transition-colors-fast',
                      state.active_scenario?.id === sc.id
                        ? 'bg-amber-500/20 text-white border border-amber-500/40'
                        : 'hover:bg-[var(--color-bg-hover)] text-[var(--color-text-secondary)] hover:text-white'
                    )}
                  >
                    <div className="mt-0.5">{getScenarioIcon(sc.id)}</div>
                    <div className="min-w-0 flex-1">
                      <p className="font-semibold text-white truncate">{sc.name}</p>
                      <p className="text-[10px] text-[var(--color-text-muted)] truncate">{sc.subtitle}</p>
                    </div>
                  </button>
                ))}
              </div>
            </>
          )}
        </div>

        {/* Simulation Badge */}
        {isSimulating && (
          <div className="hidden md:flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-amber-500/10 border border-amber-500/30">
            <div className={cn('w-2 h-2 rounded-full bg-amber-400', isRunning && 'animate-ping')} />
            <span className="text-[11px] font-bold text-amber-400 tracking-wider">
              {state.status === 'RUNNING' ? 'SIMULANDO' : state.status === 'PAUSED' ? 'PAUSADO' : 'CONCLUÍDO'}
            </span>
          </div>
        )}
      </div>

      {/* Center: Controls [Play/Pause] [Speed: 1x, 5x, 10x] [Reset] */}
      <div className="flex items-center gap-2">
        {/* Play/Pause Button */}
        <button
          onClick={() => {
            if (state.status === 'IDLE') {
              startSimulation('SCENARIO_A', state.speed);
            } else {
              pauseSimulation();
            }
          }}
          className={cn(
            'flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-bold transition-all shadow-sm',
            isRunning
              ? 'bg-amber-500 text-black hover:bg-amber-400'
              : 'bg-emerald-500 text-black hover:bg-emerald-400'
          )}
        >
          {isRunning ? <Pause size={14} /> : <Play size={14} />}
          <span>{isRunning ? 'PAUSAR' : state.status === 'PAUSED' ? 'RETOMAR' : 'INICIAR SIMULAÇÃO'}</span>
        </button>

        {/* Speed Selector */}
        <div className="flex items-center bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-md p-0.5 text-xs font-medium">
          <span className="px-2 text-[10px] text-[var(--color-text-muted)] hidden sm:inline flex items-center gap-1">
            <Gauge size={12} /> Vel:
          </span>
          {([1, 5, 10] as const).map((spd) => (
            <button
              key={spd}
              onClick={() => setSpeed(spd)}
              className={cn(
                'px-2 py-1 rounded text-[11px] font-mono transition-colors-fast',
                state.speed === spd
                  ? 'bg-purple-500/30 text-purple-300 font-bold border border-purple-500/50'
                  : 'text-[var(--color-text-secondary)] hover:text-white'
              )}
            >
              {spd}x
            </button>
          ))}
        </div>

        {/* Reset Button */}
        {isSimulating && (
          <button
            onClick={resetSimulation}
            className="flex items-center gap-1 px-2.5 py-1.5 rounded-md text-xs font-medium text-[var(--color-text-secondary)] hover:text-white hover:bg-[var(--color-bg-hover)] border border-[var(--color-border)] transition-colors-fast"
            title="Resetar Simulação"
          >
            <RotateCcw size={13} />
            <span className="hidden sm:inline">Resetar</span>
          </button>
        )}
      </div>

      {/* Right: Real-time Telemetry Bar & Executive Report Button */}
      <div className="flex items-center gap-3 min-w-0">
        {/* Frequency Monitor */}
        <div className="hidden lg:flex items-center gap-2 px-2.5 py-1 rounded bg-[var(--color-bg-card)] border border-[var(--color-border)] text-xs">
          <span className="text-[10px] text-[var(--color-text-muted)] font-semibold">FREQ:</span>
          <span
            className={cn(
              'font-mono font-bold text-xs',
              state.frequency_hz < 59.5 ? 'text-rose-400 animate-pulse' : 'text-emerald-400'
            )}
          >
            {state.frequency_hz.toFixed(2)} Hz
          </span>
        </div>

        {/* Alert Pill if active */}
        {state.active_alert && (
          <div className="hidden xl:flex items-center gap-1.5 px-2.5 py-1 rounded bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs font-semibold animate-pulse">
            <AlertTriangle size={13} />
            <span className="truncate max-w-[140px]">{state.active_alert}</span>
          </div>
        )}

        {/* Executive Report Trigger */}
        {(isSimulating || reportData) && (
          <button
            onClick={openReport}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-purple-600/30 hover:bg-purple-600/50 text-purple-200 border border-purple-500/50 text-xs font-bold transition-all shadow-md"
          >
            <FileSpreadsheet size={14} className="text-purple-300" />
            <span>Relatório Executivo</span>
          </button>
        )}
      </div>

      {/* Bottom Progress Bar during simulation */}
      {isSimulating && (
        <div className="w-full h-1 bg-[var(--color-bg-card)] rounded-full overflow-hidden mt-1">
          <div
            className="h-full bg-gradient-to-r from-amber-500 via-purple-500 to-emerald-400 transition-all duration-300"
            style={{ width: `${progressPct}%` }}
          />
        </div>
      )}
    </div>
  );
}
