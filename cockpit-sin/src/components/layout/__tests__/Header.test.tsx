import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, cleanup } from '@testing-library/react'
import { Header } from '../Header'

vi.mock('../../../context/SimulationContext', () => ({
  useSimulation: () => ({ state: { status: 'RUNNING', frequency_hz: 60.02 } }),
}))

describe('Header', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    cleanup()
    vi.useRealTimers()
  })

  it('nao renderiza mais tabs de view (navegacao unica no Sidebar)', () => {
    render(<Header activeView="ANALYTICAL" />)
    expect(screen.queryByRole('tab', { name: /Visao Analitica/ })).not.toBeInTheDocument()
    expect(screen.getByText('COCKPIT ONS-SIN')).toBeInTheDocument()
  })

  it('com simulacao rodando mostra badge SIMULACAO, frequencia e AO VIVO', () => {
    render(<Header activeView="DIGITAL_TWIN" liveMode onLiveModeToggle={() => {}} />)
    expect(screen.getByText('SIMULAÇÃO')).toBeInTheDocument()
    expect(screen.getByText(/60[.,]02\s*Hz/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Pausar atualização automática' })).toBeInTheDocument()
  })

  it('alterna entre AO VIVO e PAUSADO', () => {
    const onToggle = vi.fn()
    render(<Header activeView="DIGITAL_TWIN" liveMode={false} onLiveModeToggle={onToggle} />)
    fireEvent.click(screen.getByRole('button', { name: 'Retomar tempo real' }))
    expect(onToggle).toHaveBeenCalled()
  })

  it('abre o menu do usuario ao clicar no botao do operador', () => {
    render(<Header activeView="ANALYTICAL" />)
    fireEvent.click(screen.getByRole('button', { name: 'Menu do usuário' }))
    expect(screen.getByRole('menuitem', { name: /Sair/ })).toBeInTheDocument()
  })
})
