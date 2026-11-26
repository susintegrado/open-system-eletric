/**
 * Button — Componente primário de ação
 * Cockpit ONS-SIN Design System v2.0
 */

import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from 'react';
import { cn } from '../utils';

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger';
  size?: 'sm' | 'md' | 'lg';
  isLoading?: boolean;
  leftIcon?: ReactNode;
  rightIcon?: ReactNode;
  fullWidth?: boolean;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      variant = 'primary',
      size = 'md',
      isLoading = false,
      leftIcon,
      rightIcon,
      fullWidth = false,
      className,
      disabled,
      children,
      ...props
    },
    ref,
  ) => {
    const baseStyles = [
      'inline-flex items-center justify-center gap-2 font-medium',
      'transition-colors-fast',
      'rounded-lg',
      'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-accent-ring)]',
      'disabled:opacity-50 disabled:cursor-not-allowed',
      fullWidth && 'w-full',
    ];

    const variantStyles = {
      primary: [
        'bg-[var(--color-accent)] text-[var(--color-text-inverse)]',
        'hover:bg-[var(--color-accent-hover)]',
        'border border-transparent',
      ],
      secondary: [
        'bg-[var(--color-bg-raised)] text-[var(--color-text-primary)]',
        'border border-[var(--color-border-default)]',
        'hover:bg-[var(--color-bg-hover)]',
      ],
      ghost: [
        'bg-transparent text-[var(--color-text-secondary)]',
        'border border-transparent',
        'hover:bg-[var(--color-bg-hover)] hover:text-[var(--color-text-primary)]',
      ],
      danger: [
        'bg-[var(--color-semantic-critical)] text-[var(--color-text-inverse)]',
        'hover:brightness-110',
        'border border-transparent',
      ],
    };

    const sizeStyles = {
      sm: 'px-3 py-1.5 text-xs gap-1.5',
      md: 'px-4 py-2 text-sm gap-2',
      lg: 'px-6 py-3 text-base gap-2.5',
    };

    return (
      <button
        ref={ref}
        className={cn(
          baseStyles,
          variantStyles[variant],
          sizeStyles[size],
          className,
        )}
        disabled={disabled || isLoading}
        {...props}
      >
        {isLoading ? (
          <span className="flex items-center gap-1.5">
            <svg
              className="animate-spin h-4 w-4"
              xmlns="http://www.w3.org/2000/svg"
              fill="none"
              viewBox="0 0 24 24"
            >
              <circle
                className="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                strokeWidth="4"
              />
              <path
                className="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
              />
            </svg>
            <span>Carregando...</span>
          </span>
        ) : (
          <>
            {leftIcon && <span className="flex-shrink-0">{leftIcon}</span>}
            {children}
            {rightIcon && <span className="flex-shrink-0">{rightIcon}</span>}
          </>
        )}
      </button>
    );
  },
);

Button.displayName = 'Button';

export default Button;