/**
 * Header — Barra superior fixa: identidade + seletor de modo [Operação SIN | Mercado] + status global
 * Cockpit ONS-SIN
 */

import { useState, useEffect } from 'react';
import { Zap, Pause, Play, User, LogOut, BookOpen, BarChart3, Activity, Wifi, Database } from 'lucide-react';
import type { ViewMode, Subsystem } from '../../types';
import type { DataMode } from '../../services/connection';
import { cn } from '../../design-system/utils';
import { useSimulation } from '../../context/SimulationContext';

interface HeaderProps {
  activeView: ViewMode;
  onViewChange?: (view: ViewMode) => void;
  activeSubsystem?: Subsystem;
  pageTitle?: string;
  liveMode?: boolean;
  onLiveModeToggle?: () => void;
  onReturnToArticle?: () => void;
  dataMode?: DataMode;
  connectedEndpointLabel?: string | null;
  onOpenConnectionModal?: () => void;
}

export function Header({
  activeView,
  onViewChange,
  activeSubsystem,
  pageTitle,
  liveMode = true,
  onLiveModeToggle,
  onReturnToArticle,
  dataMode,
  connectedEndpointLabel,
  onOpenConnectionModal,
}: HeaderProps) {
  const { state: simState } = useSimulation();
  const [currentTime, setCurrentTime] = useState(new Date());
  const [userMenuOpen, setUserMenuOpen] = useState(false);

  // Frequency shown only when a simulation supplies a real value.
  const frequency = simState.status !== 'IDLE' ? simState.frequency_hz : null;
  const inSimulation = simState.status !== 'IDLE';
  const isMarketMode = activeView === 'MERCADO';

  useEffect(() => {
    const interval = setInterval(() => setCurrentTime(new Date()), 1000);
    return () => clearInterval(interval);
  }, []);

  const formatTime = (date: Date) => {
    return date.toLocaleTimeString('pt-BR', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
      timeZone: 'America/Sao_Paulo',
    });
  };

  return (
    <header
      className={cn(
        'fixed top-0 left-0 right-0 z-[100]',
        'h-[var(--header-height)] bg-[var(--color-bg-secondary)] border-b border-[var(--color-border)]',
        'flex items-center justify-between px-4',
        'transition-transform-normal'
      )}
      role="banner"
    >
      {/* Left: Logo + Top Mode Switcher [Operação SIN | Mercado] + mode badge + page title + subsystem chip */}
      <div className="flex items-center gap-3 min-w-0 flex-1">
        <div className="flex items-center gap-2 shrink-0">
          <Zap size={20} className="text-[var(--color-semantic-warning)]" aria-hidden="true" />
          <span className="text-sm font-bold tracking-wide text-[var(--color-text-primary)] hidden sm:inline">
            COCKPIT ONS-SIN
          </span>
        </div>

        {/* Top-level Mode Switcher: [Operação SIN] | [Mercado] */}
        {onViewChange && (
          <>
            <div className="h-6 w-px bg-[var(--color-border)] shrink-0" aria-hidden="true" />
            <div
              className="flex items-center bg-[var(--color-bg-primary)] border border-[var(--color-border)] rounded-lg p-0.5 shrink-0"
              role="tablist"
              aria-label="Modo do Sistema"
            >
              <button
                type="button"
                role="tab"
                aria-selected={!isMarketMode}
                onClick={() => {
                  if (isMarketMode) onViewChange('ANALYTICAL');
                }}
                className={cn(
                  'flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold transition-colors-fast',
                  !isMarketMode
                    ? 'bg-[var(--color-semantic-info)] text-white shadow-sm'
                    : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]'
                )}
              >
                <Activity size={13} />
                <span>Operação SIN</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={isMarketMode}
                onClick={() => onViewChange('MERCADO')}
                className={cn(
                  'flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold transition-colors-fast',
                  isMarketMode
                    ? 'bg-[var(--color-semantic-info)] text-white shadow-sm'
                    : 'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]'
                )}
              >
                <BarChart3 size={13} />
                <span>Mercado</span>
              </button>
            </div>
          </>
        )}

        <div className="h-6 w-px bg-[var(--color-border)] shrink-0 hidden md:block" aria-hidden="true" />

        {/* Mode badge: simulation state when active, otherwise real data (ou oculta "HISTÓRICO REAL" se em dados simulados) */}
        {(inSimulation || dataMode !== 'simulated') && (
          <div
            className={cn(
              'flex items-center gap-1.5 px-2 py-0.5 rounded-full border hidden md:flex',
              inSimulation
                ? 'bg-[var(--color-semantic-warning)]/10 border-[var(--color-semantic-warning)]/30'
                : 'bg-[var(--color-semantic-info)]/10 border-[var(--color-semantic-info)]/30'
            )}
          >
            <span
              className={cn(
                'text-label',
                inSimulation ? 'text-[var(--color-semantic-warning)]' : 'text-[var(--color-semantic-info)]'
              )}
            >
              {inSimulation ? 'SIMULAÇÃO' : 'HISTÓRICO REAL'}
            </span>
          </div>
        )}

        {/* Data Source Indicator: Online (Servidor Local) vs Dados Simulados */}
        {dataMode && (
          <button
            type="button"
            onClick={onOpenConnectionModal}
            className={cn(
              'flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[10px] font-bold uppercase tracking-wider transition-colors-fast cursor-pointer shrink-0',
              dataMode === 'simulated'
                ? 'bg-amber-500/15 border-amber-500/40 text-amber-400 hover:bg-amber-500/25'
                : 'bg-emerald-500/15 border-emerald-500/40 text-emerald-400 hover:bg-emerald-500/25'
            )}
            title={
              dataMode === 'simulated'
                ? 'Operando com Dados Simulados — clique para testar o servidor local ou conectar online'
                : `Conectado com sucesso (${connectedEndpointLabel || 'servidor local'}) — clique para gerenciar conexão`
            }
          >
            {dataMode === 'simulated' ? (
              <>
                <Database size={11} />
                <span>Dados Simulados</span>
              </>
            ) : (
              <>
                <Wifi size={11} />
                <span>Online · Conectado</span>
              </>
            )}
          </button>
        )}

        {/* Page title */}
        {pageTitle && (
          <div className="hidden lg:flex items-center gap-2 min-w-0">
            <div className="h-6 w-px bg-[var(--color-border)]" aria-hidden="true" />
            <h1 className="text-sm font-semibold text-[var(--color-text-primary)] truncate max-w-[300px]">
              {pageTitle}
            </h1>
          </div>
        )}

        {/* Subsystem chip */}
        {activeSubsystem && (
          <div className="flex items-center gap-2 hidden md:flex">
            <div className="h-6 w-px bg-[var(--color-border)]" aria-hidden="true" />
            <span
              className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase tracking-[0.12em]"
              style={{
                backgroundColor: `var(--color-sub-${activeSubsystem === 'SE_CO' ? 'se-co' : activeSubsystem.toLowerCase()})1A`,
                borderColor: `var(--color-sub-${activeSubsystem === 'SE_CO' ? 'se-co' : activeSubsystem.toLowerCase()})33`,
                color: `var(--color-sub-${activeSubsystem === 'SE_CO' ? 'se-co' : activeSubsystem.toLowerCase()})`,
              }}
            >
              {activeSubsystem}
            </span>
          </div>
        )}
      </div>

      {/* Right: Live Mode, Clock, User */}
      <div className="flex items-center gap-3 shrink-0">
        {/* System frequency only when a simulation supplies a value */}
        {inSimulation && (
          <div className="flex items-center gap-2 hidden sm:flex" aria-label="Frequência do sistema">
            <div
              className={cn(
                'w-2 h-2 rounded-full',
                frequency ? 'bg-[var(--color-semantic-nominal)] animate-pulse-subtle' : 'bg-[var(--color-text-muted)]'
              )}
              aria-hidden="true"
            />
            <span className="text-label">Freq</span>
            <span className="font-mono-data text-sm font-semibold text-[var(--color-text-secondary)]">
              {frequency === null ? 'Sem medição' : `${frequency.toFixed(2)} Hz`}
            </span>
          </div>
        )}

        {inSimulation && <div className="h-6 w-px bg-[var(--color-border)] hidden sm:block" aria-hidden="true" />}

        {/* Live/Pause — contextual to simulation views */}
        {inSimulation && onLiveModeToggle && (
          <button
            onClick={onLiveModeToggle}
            className={cn(
              'flex items-center gap-1.5 px-2 py-1 rounded text-xs font-medium',
              'transition-colors-fast',
              liveMode
                ? 'bg-[var(--color-semantic-nominal)]/10 text-[var(--color-semantic-nominal)] border border-[var(--color-semantic-nominal)]/30'
                : 'bg-[var(--color-semantic-warning)]/10 text-[var(--color-semantic-warning)] border border-[var(--color-semantic-warning)]/30'
            )}
            aria-pressed={liveMode}
            aria-label={liveMode ? 'Pausar atualização automática' : 'Retomar tempo real'}
          >
            {liveMode ? <Pause size={12} /> : <Play size={12} />}
            <span className="hidden sm:inline">{liveMode ? 'AO VIVO' : 'PAUSADO'}</span>
          </button>
        )}

        <div className="h-6 w-px bg-[var(--color-border)] hidden sm:block" aria-hidden="true" />

        {/* Clock — single, consistent label */}
        <div className="flex items-center gap-1.5" aria-label="Hora oficial do Brasil">
          <span className="font-mono-data text-sm font-semibold text-[var(--color-text-primary)]">
            {formatTime(currentTime)}
          </span>
          <span className="text-label hidden sm:inline">BRT</span>
        </div>

        {/* Botão de retorno ao Artigo Científico */}
        {onReturnToArticle && (
          <button
            type="button"
            onClick={onReturnToArticle}
            className="flex items-center gap-1.5 px-2.5 py-1 rounded text-xs font-medium border border-[var(--color-border)] text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] transition-colors-fast"
            title="Voltar para a página do Artigo Científico"
          >
            <BookOpen size={13} />
            <span className="hidden sm:inline">Artigo</span>
          </button>
        )}

        {/* User Menu */}
        <div className="relative" role="menubar">
          <button
            onClick={() => setUserMenuOpen(!userMenuOpen)}
            className="flex items-center gap-2 px-2 py-1.5 rounded hover:bg-[var(--color-bg-hover)] transition-colors-fast"
            aria-expanded={userMenuOpen}
            aria-haspopup="true"
            aria-label="Menu do usuário"
          >
            <div className="w-7 h-7 rounded-full bg-[var(--color-border)] flex items-center justify-center">
              <User size={14} className="text-[var(--color-text-secondary)]" />
            </div>
            <span className="text-xs font-medium text-[var(--color-text-secondary)] hidden lg:inline">Operador</span>
          </button>

          {userMenuOpen && (
            <>
              <div className="fixed inset-0 z-[299]" onClick={() => setUserMenuOpen(false)} aria-hidden="true" />
              <div className="absolute right-0 top-full mt-2 w-44 bg-[var(--color-bg-card)] border border-[var(--color-border)] rounded-lg shadow-[var(--shadow-lg)] py-1 z-[300] animate-fade-in">
                <div className="px-3 py-2 border-b border-[var(--color-border)]">
                  <p className="text-xs font-medium text-[var(--color-text-primary)]">Operador ONS</p>
                  <p className="text-[10px] text-[var(--color-text-muted)]">Nível: Operação</p>
                </div>
                {onReturnToArticle && (
                  <button
                    onClick={() => {
                      setUserMenuOpen(false);
                      onReturnToArticle();
                    }}
                    className="w-full flex items-center gap-2 px-3 py-2 text-sm text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] transition-colors-fast"
                    role="menuitem"
                  >
                    <BookOpen size={14} />
                    Artigo Científico
                  </button>
                )}
                <button
                  onClick={() => {
                    setUserMenuOpen(false);
                    if (onReturnToArticle) {
                      onReturnToArticle();
                    }
                  }}
                  className="w-full flex items-center gap-2 px-3 py-2 text-sm text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-bg-hover)] transition-colors-fast"
                  role="menuitem"
                >
                  <LogOut size={14} />
                  Sair
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
