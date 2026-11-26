/**
 * MetricCard — Cartão de métrica reutilizável
 */
import type { ReactNode } from 'react';

interface MetricCardProps {
  label: string;
  value: string;
  trend?: number;
  unit?: string;
  icon: ReactNode;
  color?: string;
}

export function MetricCard({ label, value, trend, unit, icon, color }: MetricCardProps) {
  return (
    <div
      className="rounded-xl border border-[var(--color-border)] bg-[var(--color-bg-secondary)] p-4 transition-all hover:border-[var(--color-border-strong)]"
      style={color ? { borderColor: color } : undefined}
    >
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 text-[var(--color-text-muted)]">
          <span className="p-2 rounded-lg bg-[var(--color-bg-tertiary)] text-[var(--color-text-secondary)]">
            {icon}
          </span>
          <span className="text-[10px] font-semibold uppercase tracking-[0.1em]">{label}</span>
        </div>
        <div className="text-right">
          <p className="font-mono-data text-xl font-semibold text-[var(--color-text-primary)] flex items-center gap-1">
            {value}
            {unit && <span className="text-sm font-normal text-[var(--color-text-muted)]">{unit}</span>}
          </p>
          {trend !== undefined && (
            <p className={`mt-1 text-[10px] font-medium ${trend >= 0 ? 'text-[var(--color-semantic-success)]' : 'text-[var(--color-semantic-critical)]'}`}>
              {trend >= 0 ? '↑' : '↓'} {Math.abs(trend).toFixed(1)}%
            </p>
          )}
        </div>
      </div>
    </div>
  );
}