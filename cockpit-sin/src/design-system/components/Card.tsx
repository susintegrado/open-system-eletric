/**
 * Card — Container de conteúdo com elevação
 * Cockpit ONS-SIN Design System v2.0
 */

import { forwardRef, type HTMLAttributes, type ReactNode } from 'react';
import { cn } from '../utils';

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  variant?: 'default' | 'outlined' | 'elevated';
  padding?: 'none' | 'sm' | 'md' | 'lg';
  hoverable?: boolean;
  children: ReactNode;
}

export const Card = forwardRef<HTMLDivElement, CardProps>(
  (
    {
      variant = 'default',
      padding = 'md',
      hoverable = false,
      className,
      children,
      ...props
    },
    ref,
  ) => {
    const variantStyles = {
      default: [
        'bg-[var(--color-bg-raised)]',
        'border border-[var(--color-border-default)]',
      ],
      outlined: [
        'bg-transparent',
        'border-2 border-[var(--color-border-default)]',
      ],
      elevated: [
        'bg-[var(--color-bg-raised)]',
        'shadow-lg',
        'border border-[var(--color-border-subtle)]',
      ],
    };

    const paddingStyles = {
      none: '',
      sm: 'p-3',
      md: 'p-4',
      lg: 'p-6',
    };

    return (
      <div
        ref={ref}
        className={cn(
          'rounded-xl transition-all',
          variantStyles[variant],
          paddingStyles[padding],
          hoverable && 'hover:shadow-lg transition-shadow',
          className,
        )}
        {...props}
      >
        {children}
      </div>
    );
  },
);

Card.displayName = 'Card';

export default Card;
