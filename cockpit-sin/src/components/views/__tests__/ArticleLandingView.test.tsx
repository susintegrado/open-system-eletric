import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { ArticleLandingView } from '../ArticleLandingView';

describe('ArticleLandingView', () => {
  beforeEach(() => {
    window.scrollTo = vi.fn();
  });

  afterEach(() => {
    cleanup();
  });

  it('renderiza por padrão a Versão de Leitura como página inicial', () => {
    const onAccess = vi.fn();
    render(<ArticleLandingView onAccess={onAccess} />);

    // Verifica abas do menu superior
    expect(screen.getByRole('tab', { name: /Leitura/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /Estendida/i })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /Apresentação/i })).toBeInTheDocument();

    // Verifica que Versão de Leitura está selecionada
    const readingTab = screen.getByRole('tab', { name: /Leitura/i });
    expect(readingTab).toHaveAttribute('aria-selected', 'true');

    // Verifica elementos do artigo de leitura
    expect(screen.getAllByText(/PREVENDO A CURVA DO PATO/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/Sumário · Leitura/i)).toBeInTheDocument();
  });

  it('permite alternar consecutivamente entre Versão de Leitura e Versão Estendida pelo menu superior', () => {
    const onAccess = vi.fn();
    const onModeChange = vi.fn();
    render(
      <ArticleLandingView
        onAccess={onAccess}
        activeMode="reading"
        onModeChange={onModeChange}
      />
    );

    const extendedTab = screen.getByRole('tab', { name: /Estendida/i });
    const readingTab = screen.getByRole('tab', { name: /Leitura/i });

    // Alterna para Versão Estendida
    fireEvent.click(extendedTab);
    expect(onModeChange).toHaveBeenCalledWith('extended');
    expect(extendedTab).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByText(/Sumário · Estendido/i)).toBeInTheDocument();
    expect(screen.getByText(/Versão Estendida · Análise Técnica Detalhada/i)).toBeInTheDocument();

    // Alterna de volta para Versão de Leitura
    fireEvent.click(readingTab);
    expect(onModeChange).toHaveBeenCalledWith('reading');
    expect(readingTab).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByText(/Sumário · Leitura/i)).toBeInTheDocument();
  }, 15000);

  it('permite alternar para o modo Apresentação pelo menu superior', () => {
    const onAccess = vi.fn();
    const onModeChange = vi.fn();
    render(
      <ArticleLandingView
        onAccess={onAccess}
        activeMode="reading"
        onModeChange={onModeChange}
      />
    );

    const presentationTab = screen.getByRole('tab', { name: /Apresentação/i });
    fireEvent.click(presentationTab);
    expect(onModeChange).toHaveBeenCalledWith('presentation');
    expect(presentationTab).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByText(/Apresentação Interativa · 10 Minutos · 6 Slides/i)).toBeInTheDocument();
  }, 15000);

  it('chama onAccess ao clicar no botão Acessar do topo', () => {
    const onAccess = vi.fn();
    render(<ArticleLandingView onAccess={onAccess} />);

    const accessButtons = screen.getAllByRole('button', { name: /Acessar/i });
    expect(accessButtons.length).toBeGreaterThan(0);

    // Clica no botão de acesso do cabeçalho
    fireEvent.click(accessButtons[0]);
    expect(onAccess).toHaveBeenCalled();
  });

  it('permite alternar versão através dos botões no banner e rodapé', () => {
    const onAccess = vi.fn();
    const onModeChange = vi.fn();
    render(
      <ArticleLandingView
        onAccess={onAccess}
        activeMode="reading"
        onModeChange={onModeChange}
      />
    );

    // Clica em um dos botões "Ver Versão Estendida" (banner ou sidebar)
    const bannerSwitchButtons = screen.getAllByRole('button', { name: /Ver Versão Estendida/i });
    expect(bannerSwitchButtons.length).toBeGreaterThan(0);
    fireEvent.click(bannerSwitchButtons[0]);
    expect(onModeChange).toHaveBeenCalledWith('extended');
    expect(screen.getByText(/Sumário · Estendido/i)).toBeInTheDocument();
  });
});
