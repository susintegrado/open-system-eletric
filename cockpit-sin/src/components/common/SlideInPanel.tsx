/**
 * SlideInPanel — Painel lateral slide-in (direita)
 * Cockpit ONS-SIN
 */

import { type ReactNode } from 'react';
import { cn } from '../../design-system/utils';

interface SlideInPanelProps {
  /** Título do painel */
  title: string;
  /** Conteúdo do painel */
  children: ReactNode;
  /** Largura customizada (padrão: 320px) */
  width?: string;
  /** Callback ao fechar */
  onClose?: () => void;
  /** Mostrar botão fechar (padrão: true) */
  showClose?: boolean;
}

export function SlideInPanel({
  title,
  children,
  width = 'var(--slidein-width)',
  onClose,
  showClose = true,
}: SlideInPanelProps) {
  return (
    <div
      className={cn(
        'flex flex-col h-full',
        'bg-[var(--color-overlay-panel)] border-l border-[var(--color-border)]',
        'animate-slide-in-right'
      )}
      style={{ width }}
      role="dialog"
      aria-modal="true"
      aria-labelledby="slidein-panel-title"
    >
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--color-border)] shrink-0">
        <h2 id="slidein-panel-title" className="text-sm font-semibold text-[var(--color-text-primary)]">
          {title}
        </h2>
        {showClose && (
          <button
            onClick={onClose}
            className="p-1.5 rounded hover:bg-[var(--color-bg-hover)] text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] transition-colors-fast"
            aria-label="Fechar painel"
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        )}
      </div>

      {/* Content */}
      <div className="flex-1 overflow-y-auto p-4">
        {children}
      </div>
    </div>
  );
}