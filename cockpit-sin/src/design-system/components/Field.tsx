/**
 * Field / Input — Campo de formulário padronizado
 * Cockpit ONS-SIN Design System v2.0
 */

import { forwardRef, type InputHTMLAttributes } from 'react';
import { cn } from '../utils';

export interface FieldProps {
  label?: string;
  hint?: string;
  error?: string;
  required?: boolean;
  children: React.ReactNode;
  className?: string;
}

export function Field({
  label,
  hint,
  error,
  required,
  children,
  className,
}: FieldProps) {
  return (
    <div className={cn('w-full', className)}>
      {label && (
        <label className="block text-[11px] font-medium text-[var(--color-text-secondary)] mb-1.5">
          {label}
          {required && <span className="ml-1 text-[var(--color-semantic-critical)]" aria-hidden="true">*</span>}
        </label>
      )}
      <div className="relative">{children}</div>
      {(hint || error) && (
        <p className="mt-1.5 text-[10px]" style={{ color: error ? 'var(--color-semantic-critical)' : 'var(--color-text-tertiary)' }}>
          {error || hint}
        </p>
      )}
    </div>
  );
}

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  hint?: string;
  error?: string;
  required?: boolean;
  leftIcon?: React.ReactNode;
  rightIcon?: React.ReactNode;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  (
    {
      label,
      hint,
      error,
      required,
      leftIcon,
      rightIcon,
      className,
      disabled,
      id,
      ...props
    },
    ref,
  ) => {
    const hasError = !!error;
    const inputId = id || `input-${Math.random().toString(36).slice(2, 9)}`;

    return (
      <div className="w-full">
        {label && (
          <label htmlFor={inputId} className="block text-[11px] font-medium text-[var(--color-text-secondary)] mb-1.5">
            {label}
            {required && <span className="ml-1 text-[var(--color-semantic-critical)]" aria-hidden="true">*</span>}
          </label>
        )}
        <div className="relative">
          {leftIcon && (
            <div className="absolute inset-y-0 left-0 flex items-center pl-3 pointer-events-none text-[var(--color-text-tertiary)]">
              {leftIcon}
            </div>
          )}
          <input
            ref={ref}
            id={inputId}
            className={cn(
              'w-full rounded-lg border bg-[var(--color-bg-raised)]',
              'text-[var(--color-text-primary)] placeholder:text-[var(--color-text-tertiary)]',
              'transition-colors-fast',
              'disabled:opacity-50 disabled:cursor-not-allowed',
              hasError
                ? 'border-[var(--color-semantic-critical)] focus:border-[var(--color-semantic-critical)] focus:ring-[var(--color-semantic-critical)]/30'
                : 'border-[var(--color-border-input)] focus:border-[var(--color-accent)] focus:ring-[var(--color-accent-ring)]',
              'disabled:bg-[var(--color-disabled-bg)] disabled:text-[var(--color-disabled)] disabled:border-[var(--color-disabled)]',
              leftIcon && 'pl-10',
              rightIcon && 'pr-10',
              'px-3 py-2 text-sm',
              'transition-colors-fast',
              'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--color-accent-ring)]',
            )}
            disabled={disabled}
            aria-invalid={hasError}
            aria-describedby={error ? `${id}-error` : hint ? `${id}-hint` : undefined}
            {...props}
          />
          {rightIcon && (
            <div className="absolute inset-y-0 right-0 flex items-center pr-3 pointer-events-none text-[var(--color-text-tertiary)]">
              {rightIcon}
            </div>
          )}
        </div>
        {(hint || error) && (
          <p id={`${inputId}-${error ? 'error' : 'hint'}`} className="mt-1.5 text-[10px]" style={{ color: error ? 'var(--color-semantic-critical)' : 'var(--color-text-tertiary)' }}>
            {error || hint}
          </p>
        )}
      </div>
    );
  },
);

Input.displayName = 'Input';

export default Input;
