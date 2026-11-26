import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { AccessModeModal } from '../AccessModeModal';
import { resetConnectionStateForTest } from '../../../services/connection';

describe('AccessModeModal', () => {
  const originalFetch = globalThis.fetch;

  beforeEach(() => {
    resetConnectionStateForTest();
  });

  afterEach(() => {
    cleanup();
    globalThis.fetch = originalFetch;
    vi.restoreAllMocks();
  });

  it('pergunta ao usuário se deseja carregar dados online ou dados simulados', () => {
    render(
      <AccessModeModal
        isOpen
        onClose={vi.fn()}
        onEnterOnline={vi.fn()}
        onEnterSimulated={vi.fn()}
      />,
    );

    expect(screen.getByRole('dialog')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Carregar Dados Online/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Carregar Dados Simulados/i })).toBeInTheDocument();
  });

  it('entra imediatamente com dados simulados ao clicar em Carregar Dados Simulados', () => {
    const onEnterSimulated = vi.fn();
    render(
      <AccessModeModal
        isOpen
        onClose={vi.fn()}
        onEnterOnline={vi.fn()}
        onEnterSimulated={onEnterSimulated}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: /Carregar Dados Simulados/i }));
    expect(onEnterSimulated).toHaveBeenCalledTimes(1);
  });

  it('informa "Conectado com sucesso" quando a máquina local está ligada', async () => {
    const onEnterOnline = vi.fn();
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      headers: { get: (k: string) => (k.toLowerCase() === 'content-type' ? 'application/json' : null) },
      json: async () => ({ status: 'healthy', service: 'hermes-orchestrator' }),
    }) as unknown as typeof fetch;

    render(
      <AccessModeModal
        isOpen
        onClose={vi.fn()}
        onEnterOnline={onEnterOnline}
        onEnterSimulated={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: /Carregar Dados Online/i }));

    await waitFor(() => {
      expect(screen.getByText(/Conectado com sucesso ao servidor local/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Entrar no Cockpit \(Dados Online\)/i }));
    expect(onEnterOnline).toHaveBeenCalledWith(
      expect.objectContaining({
        online: true,
      }),
    );
  });

  it('informa "Servidor offline" quando a máquina está desligada e oferece carregar dados simulados', async () => {
    const onEnterSimulated = vi.fn();
    globalThis.fetch = vi.fn().mockRejectedValue(new Error('Failed to fetch')) as unknown as typeof fetch;

    render(
      <AccessModeModal
        isOpen
        onClose={vi.fn()}
        onEnterOnline={vi.fn()}
        onEnterSimulated={onEnterSimulated}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: /Carregar Dados Online/i }));

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /Servidor offline/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Carregar Dados Simulados/i }));
    expect(onEnterSimulated).toHaveBeenCalledTimes(1);
  });

  it('trata resposta HTML 200 (rewrite SPA da Vercel) em /health como "Servidor offline"', async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      headers: { get: (k: string) => (k.toLowerCase() === 'content-type' ? 'text/html; charset=utf-8' : null) },
      json: async () => {
        throw new Error('Unexpected token <');
      },
    }) as unknown as typeof fetch;

    render(
      <AccessModeModal
        isOpen
        onClose={vi.fn()}
        onEnterOnline={vi.fn()}
        onEnterSimulated={vi.fn()}
      />,
    );

    fireEvent.click(screen.getByRole('button', { name: /Carregar Dados Online/i }));

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /Servidor offline/i })).toBeInTheDocument();
    });
  });
});
