/**
 * KpiCard — Card de KPI padronizado
 * Cockpit ONS-SIN Design System v2.0
 */

import { cn } from '../utils';

export interface KpiCardProps {
  label: string;
  value: string;
  detail: string;
  icon: React.ReactNode;
  accent?: string;
  trend?: number;
  className?: string;
}

export function KpiCard({
  label,
  value,
  detail,
  icon,
  accent,
  trend,
  className,
}: KpiCardProps) {
  return (
    <section
      className={cn(
        'min-w-0 rounded-xl border border-[var(--color-border-default)] bg-[var(--color-bg-raised)] px-4 py-3',
        className,
      )}
    >
      <div className="flex items-center gap-2 text-[var(--color-text-tertiary)]">
        <span className="p-2 rounded-lg bg-[var(--color-bg-hover)] text-[var(--color-text-secondary)]">
          {icon}
        </span>
        <h3 className="text-label truncate">{label}</h3>
      </div>
      <p className={cn('mt-2 truncate font-mono-data text-xl font-semibold tabular-nums text-[var(--color-text-primary)]', accent)}>
        {value}
      </p>
      <div className="mt-1 flex items-center justify-between">
        <p className="truncate text-[11px] text-[var(--color-text-tertiary)]">{detail}</p>
        {trend !== undefined && (
          <span
            className={cn(
              'text-[10px] font-medium',
              trend >= 0 ? 'text-[var(--color-semantic-nominal)]' : 'text-[var(--color-semantic-critical)]',
            )}
          >
            {trend >= 0 ? '↑' : '↓'} {Math.abs(trend).toFixed(1)}%
          </span>
        )}
      </div>
    </section>
  );
}

export default KpiCard;
