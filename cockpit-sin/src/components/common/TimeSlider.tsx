/**
 * TimeSlider — Controle temporal (player estilo YouTube)
 * Cockpit ONS-SIN
 * Sincronizado entre gráfico analítico e mapa
 */

import { useState, useCallback, useEffect, useRef } from 'react';
import {
  SkipBack,
  Play,
  Pause,
  SkipForward,
  RotateCcw,
} from 'lucide-react';
import { cn } from '../../design-system/utils';

interface TimeSliderProps {
  /** Intervalo em horas: [-24, +4] por padrão */
  range?: [number, number];
  /** Posição atual em horas relativas ao agora (0 = agora) */
  position: number;
  /** Callback quando posição muda */
  onChange: (hours: number) => void;
  /** Modo ao vivo (segue tempo real) */
  liveMode?: boolean;
  /** Callback toggle live mode */
  onLiveModeToggle?: () => void;
  /** Marcadores de eventos de rampa (horas relativas) */
  rampMarkers?: Array<{ hour: number; severity: 'NOMINAL' | 'WARNING' | 'CRITICAL'; type: 'UP' | 'DOWN' }>;
  /** Desabilitado */
  disabled?: boolean;
  /** Mostrar labels de tempo */
  showTimeLabels?: boolean;
}

const DEFAULT_RANGE: [number, number] = [-24, 4];
const STEP_MINUTES = 15; // 15 minutos = 0.25h
const STEP_HOURS = STEP_MINUTES / 60;

export function TimeSlider({
  range = DEFAULT_RANGE,
  position,
  onChange,
  liveMode = false,
  onLiveModeToggle,
  rampMarkers = [],
  disabled = false,
  showTimeLabels = true,
}: TimeSliderProps) {
  const [isDragging, setIsDragging] = useState(false);
  const [hoverHour, setHoverHour] = useState<number | null>(null);
  const sliderRef = useRef<HTMLDivElement>(null);
  const rafRef = useRef<number | null>(null);

  const [minHour, maxHour] = range;
  const totalHours = maxHour - minHour;

  // Converter posição (horas) para porcentagem [0, 100]
  const positionToPercent = (hour: number): number => {
    return ((hour - minHour) / totalHours) * 100;
  };

  // Converter porcentagem para horas
  const percentToPosition = (percent: number): number => {
    return minHour + (percent / 100) * totalHours;
  };

  // Snap para step de 15 min
  const snapToStep = (hour: number): number => {
    return Math.round(hour / STEP_HOURS) * STEP_HOURS;
  };

  // Formatar hora para exibição
  const formatHourLabel = (hour: number): string => {
    if (hour === 0) return 'AGORA';
    if (hour < 0) return `${Math.abs(hour)}h atrás`;
    return `+${hour}h`;
  };

  // Handle mouse/touch drag
  const handlePointerDown = useCallback(
    (e: React.PointerEvent<HTMLDivElement>) => {
      if (disabled || liveMode) return;
      e.preventDefault();
      setIsDragging(true);
      sliderRef.current?.setPointerCapture(e.pointerId);
      updatePositionFromEvent(e);
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [disabled, liveMode]
  );

  const handlePointerMove = useCallback(
    (e: React.PointerEvent<HTMLDivElement>) => {
      if (!isDragging) return;
      updatePositionFromEvent(e);
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [isDragging]
  );

  const handlePointerUp = useCallback(() => {
    setIsDragging(false);
  }, []);

  const updatePositionFromEvent = (e: React.PointerEvent<HTMLDivElement>) => {
    const rect = sliderRef.current?.getBoundingClientRect();
    if (!rect) return;

    const percent = clamp(((e.clientX - rect.left) / rect.width) * 100, 0, 100);
    const hour = snapToStep(percentToPosition(percent));
    const clampedHour = clamp(hour, minHour, maxHour);

    setHoverHour(clampedHour);
    onChange(clampedHour);
  };

  // Handle click on track (not dragging)
  const handleTrackClick = useCallback(
    (e: React.MouseEvent<HTMLDivElement>) => {
      if (disabled || liveMode || isDragging) return;
      const rect = sliderRef.current?.getBoundingClientRect();
      if (!rect) return;

      const percent = clamp(((e.clientX - rect.left) / rect.width) * 100, 0, 100);
      const hour = snapToStep(percentToPosition(percent));
      onChange(clamp(hour, minHour, maxHour));
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [disabled, liveMode, isDragging, onChange]
  );

  // Keyboard navigation
  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent<HTMLDivElement>) => {
      if (disabled || liveMode) return;
      let newHour = position;
      const step = e.shiftKey ? 1 : STEP_HOURS; // Shift = 1h, normal = 15min

      switch (e.key) {
        case 'ArrowLeft':
        case 'ArrowDown':
          e.preventDefault();
          newHour = snapToStep(position - step);
          break;
        case 'ArrowRight':
        case 'ArrowUp':
          e.preventDefault();
          newHour = snapToStep(position + step);
          break;
        case 'Home':
          e.preventDefault();
          newHour = minHour;
          break;
        case 'End':
          e.preventDefault();
          newHour = maxHour;
          break;
        default:
          return;
      }

      onChange(clamp(newHour, minHour, maxHour));
    },
    [disabled, liveMode, position, onChange, minHour, maxHour]
  );

  // Live mode: auto-advance position to 0 (now)
  useEffect(() => {
    if (!liveMode) return;
    rafRef.current = requestAnimationFrame(() => {
      onChange(0); // Snap to "now"
    });
    return () => {
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
    };
  }, [liveMode, onChange]);

  const currentPercent = positionToPercent(position);
  const nowPercent = positionToPercent(0);

  return (
    <div
      className={cn(
        'relative',
        'h-[var(--time-slider-height)]',
        'w-full',
        disabled && 'opacity-50 pointer-events-none'
      )}
      role="slider"
      aria-label="Controle temporal"
      aria-valuemin={minHour}
      aria-valuemax={maxHour}
      aria-valuenow={position}
      aria-valuetext={formatHourLabel(position)}
      tabIndex={disabled ? -1 : 0}
      onPointerDown={handlePointerDown}
      onPointerMove={handlePointerMove}
      onPointerUp={handlePointerUp}
      onPointerLeave={handlePointerUp}
      onPointerCancel={handlePointerUp}
      onClick={handleTrackClick}
      onKeyDown={handleKeyDown}
      ref={sliderRef}
    >
      {/* Ramp Markers Track */}
      <div className="absolute inset-0" aria-hidden="true">
        {rampMarkers.map((marker, idx) => {
          const markerPercent = positionToPercent(marker.hour);
          const isVisible = markerPercent >= 0 && markerPercent <= 100;
          if (!isVisible) return null;

          const severityColor = {
            CRITICAL: 'var(--color-semantic-critical)',
            WARNING: 'var(--color-semantic-warning)',
            NOMINAL: 'var(--color-semantic-nominal)',
          }[marker.severity];

          return (
            <div
              key={idx}
              className="absolute top-0 bottom-0 w-[2px] pointer-events-none"
              style={{
                left: `${markerPercent}%`,
                backgroundColor: severityColor,
                opacity: 0.8,
              }}
              title={`${marker.type === 'UP' ? '▲' : '▼'} Rampa ${marker.severity} — ${formatHourLabel(marker.hour)}`}
            />
          );
        })}
      </div>

      {/* Now Line (Current Time) */}
      <div
        className="absolute top-0 bottom-0 w-[2px] pointer-events-none z-10"
        style={{
          left: `${nowPercent}%`,
          backgroundColor: 'var(--color-semantic-info)',
          boxShadow: '0 0 8px var(--color-semantic-info)',
        }}
        aria-hidden="true"
      />

      {/* Main Track */}
      <div
        className="absolute left-0 right-0 top-1/2 h-1 -translate-y-1/2 rounded-full"
        style={{
          backgroundColor: 'var(--color-border)',
        }}
      >
        {/* Filled Progress (past) */}
        <div
          className="absolute left-0 top-0 bottom-0 rounded-full pointer-events-none"
          style={{
            width: `${Math.min(currentPercent, nowPercent)}%`,
            backgroundColor: 'var(--color-semantic-info)',
            opacity: 0.3,
          }}
          aria-hidden="true"
        />

        {/* Future Progress (forecast) */}
        <div
          className="absolute top-0 bottom-0 rounded-full pointer-events-none"
          style={{
            left: `${nowPercent}%`,
            width: `${Math.max(0, currentPercent - nowPercent)}%`,
            backgroundColor: 'var(--color-semantic-warning)',
            opacity: 0.2,
          }}
          aria-hidden="true"
        />
      </div>

      {/* Thumb */}
      <div
        className={cn(
          'absolute top-1/2 -translate-y-1/2 w-4 h-4 rounded-full',
          'bg-[var(--color-text-primary)] border-2 border-[var(--color-semantic-info)]',
          'shadow-[var(--shadow-md)] transition-transform-fast',
          'pointer-events-none z-20',
          isDragging && 'scale-125',
          liveMode && 'animate-pulse-subtle'
        )}
        style={{ left: `${currentPercent}%` }}
        aria-hidden="true"
      >
        {/* Center dot when live */}
        {liveMode && (
          <div className="absolute inset-1/2 -translate-x-1/2 -translate-y-1/2 w-1.5 h-1.5 rounded-full bg-[var(--color-semantic-info)]" />
        )}
      </div>

      {/* Hover Tooltip */}
      {hoverHour !== null && !isDragging && (
        <div
          className="absolute bottom-full left-1/2 -translate-x-1/2 mb-2 px-2 py-1 rounded bg-[var(--color-bg-card)] border border-[var(--color-border)] text-[10px] font-mono-data text-[var(--color-text-primary)] whitespace-nowrap shadow-[var(--shadow-lg)] pointer-events-none animate-fade-in"
          style={{ left: `${positionToPercent(hoverHour)}%` }}
        >
          {formatHourLabel(hoverHour)}
        </div>
      )}

      {/* Time Labels */}
      {showTimeLabels && (
        <div className="absolute left-0 right-0 top-[calc(100%+4px)] flex justify-between text-[10px] text-[var(--color-text-muted)] font-mono-data">
          <span>{formatHourLabel(minHour)}</span>
          <span className="text-[var(--color-semantic-info)]">AGORA</span>
          <span>{formatHourLabel(maxHour)}</span>
        </div>
      )}

      {/* Controls */}
      <div className="absolute left-0 right-0 bottom-[calc(100%+8px)] flex items-center justify-center gap-2 pointer-events-none">
        <div className="flex items-center gap-1.5 pointer-events-auto">
          <button
            onClick={() => onChange(minHour)}
            disabled={disabled || liveMode}
            className={cn(
              'p-1.5 rounded hover:bg-[var(--color-bg-hover)]',
              'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]',
              'transition-colors-fast',
              disabled && 'opacity-30 pointer-events-none'
            )}
            aria-label="Início do histórico (-24h)"
            title="Início (-24h)"
          >
            <SkipBack size={14} />
          </button>

          <button
            onClick={() => onLiveModeToggle?.()}
            disabled={disabled}
            className={cn(
              'p-1.5 rounded',
              'transition-colors-fast',
              liveMode
                ? 'bg-[var(--color-semantic-nominal)]/20 text-[var(--color-semantic-nominal)]'
                : 'hover:bg-[var(--color-bg-hover)] text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]'
            )}
            aria-label={liveMode ? 'Pausar modo tempo real' : 'Ativar modo tempo real'}
            title={liveMode ? 'Pausar (AO VIVO)' : 'Tempo Real'}
          >
            {liveMode ? <Pause size={14} /> : <Play size={14} />}
          </button>

          <button
            onClick={() => onChange(0)}
            disabled={disabled || liveMode || position === 0}
            className={cn(
              'p-1.5 rounded hover:bg-[var(--color-bg-hover)]',
              'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]',
              'transition-colors-fast',
              (disabled || liveMode || position === 0) && 'opacity-30 pointer-events-none'
            )}
            aria-label="Ir para agora"
            title="Agora"
          >
            <RotateCcw size={14} />
          </button>

          <button
            onClick={() => onChange(maxHour)}
            disabled={disabled || liveMode}
            className={cn(
              'p-1.5 rounded hover:bg-[var(--color-bg-hover)]',
              'text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]',
              'transition-colors-fast',
              disabled && 'opacity-30 pointer-events-none'
            )}
            aria-label="Fim da previsão (+4h)"
            title="Fim (+4h)"
          >
            <SkipForward size={14} />
          </button>
        </div>
      </div>
    </div>
  );
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), max);
}