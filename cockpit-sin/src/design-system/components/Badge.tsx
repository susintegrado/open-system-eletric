/**
 * Badge — Indicador de status/categoria
 * Cockpit ONS-SIN Design System v2.0
 */

import { cn } from '../utils';

export interface BadgeProps {
  variant?: 'default' | 'semantic' | 'subsystem' | 'outline';
  semantic?: 'critical' | 'warning' | 'nominal' | 'info';
  subsystem?: 'se_co' | 'ne' | 's' | 'n';
  size?: 'sm' | 'md' | 'lg';
  children: React.ReactNode;
  dot?: boolean;
}

export function Badge({
  variant = 'default',
  semantic,
  subsystem,
  size = 'md',
  children,
  dot = false,
}: BadgeProps) {
  const sizeStyles = {
    sm: 'px-2 py-0.5 text-[10px] gap-1',
    md: 'px-2.5 py-1 text-[11px] gap-1.5',
    lg: 'px-3 py-1.5 text-sm gap-2',
  };

  const variantStyles = {
    default: 'bg-[var(--color-bg-hover)] text-[var(--color-text-secondary)] border border-transparent',
    outline: 'bg-transparent text-[var(--color-text-secondary)] border border-[var(--color-border-default)]',
    semantic: semantic ? (
      semantic === 'critical' ? 'bg-[var(--color-semantic-critical)]/15 text-[var(--color-semantic-critical)] border border-[var(--color-semantic-critical)]/30' :
      semantic === 'warning' ? 'bg-[var(--color-semantic-warning)]/15 text-[var(--color-semantic-warning)] border border-[var(--color-semantic-warning)]/30' :
      semantic === 'nominal' ? 'bg-[var(--color-semantic-nominal)]/15 text-[var(--color-semantic-nominal)] border border-[var(--color-semantic-nominal)]/30' :
      'bg-[var(--color-semantic-info)]/15 text-[var(--color-semantic-info)] border border-[var(--color-semantic-info)]/30'
    ) : 'bg-[var(--color-bg-hover)] text-[var(--color-text-secondary)] border border-transparent',
    subsystem: subsystem ? (
      subsystem === 'se_co' ? 'bg-[var(--color-sub-se-co)]/15 text-[var(--color-sub-se-co)] border border-[var(--color-sub-se-co)]/30' :
      subsystem === 'ne' ? 'bg-[var(--color-sub-ne)]/15 text-[var(--color-sub-ne)] border border-[var(--color-sub-ne)]/30' :
      subsystem === 's' ? 'bg-[var(--color-sub-s)]/15 text-[var(--color-sub-s)] border border-[var(--color-sub-s)]/30' :
      'bg-[var(--color-sub-n)]/15 text-[var(--color-sub-n)] border border-[var(--color-sub-n)]/30'
    ) : 'bg-[var(--color-bg-hover)] text-[var(--color-text-secondary)] border border-transparent',
  };

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full font-medium',
        'transition-colors-fast',
        sizeStyles[size],
        variantStyles[variant],
        'font-medium',
      )}
    >
      {dot && <span className="w-1.5 h-1.5 rounded-full bg-current opacity-80" aria-hidden="true" />}
      {children}
    </span>
  );
}

export default Badge;
