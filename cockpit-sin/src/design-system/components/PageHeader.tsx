/**
 * PageHeader — Cabeçalho padrão de página/view
 * Cockpit ONS-SIN Design System v2.0
 */

import { cn } from '../utils';

export interface PageHeaderProps {
  title: string;
  subtitle?: string;
  icon?: React.ReactNode;
  iconColor?: string;
  actions?: React.ReactNode;
  badge?: React.ReactNode;
  className?: string;
}

export function PageHeader({
  title,
  subtitle,
  icon,
  iconColor,
  actions,
  badge,
  className,
}: PageHeaderProps) {
  return (
    <header className={cn('flex flex-wrap items-start justify-between gap-4 mb-4', className)}>
      <div className="flex items-center gap-3 min-w-0 flex-1">
        {icon && (
          <div
            className="w-10 h-10 rounded-xl flex items-center justify-center"
            style={{
              backgroundColor: `${iconColor}1A`,
              borderColor: `${iconColor}33`,
              color: iconColor,
            }}
          >
            {icon}
          </div>
        )}
        <div className="min-w-0">
          <h1 className="text-lg font-semibold text-[var(--color-text-primary)] truncate">{title}</h1>
          {subtitle && (
            <p className="mt-1 text-sm text-[var(--color-text-secondary)] truncate">{subtitle}</p>
          )}
        </div>
        {badge && <div className="ml-auto shrink-0">{badge}</div>}
      </div>
      {actions && <div className="flex items-center gap-2 shrink-0">{actions}</div>}
    </header>
  );
}

export default PageHeader;
