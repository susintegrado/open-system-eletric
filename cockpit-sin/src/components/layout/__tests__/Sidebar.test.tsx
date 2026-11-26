import { describe, it, expect, vi, afterEach } from 'vitest'
import { render, screen, fireEvent, cleanup } from '@testing-library/react'
import { Sidebar } from '../Sidebar'

vi.mock('../../../design-system/hooks', () => ({
  useSlideIn: () => ({ open: vi.fn() }),
}))

vi.mock('../../../services/api', () => ({
  api: {
    rampEvents: {
      list: vi.fn().mockResolvedValue([]),
    },
  },
}))

const baseProps = {
  collapsed: false,
  onToggle: vi.fn(),
  activeSection: 'overview' as const,
  onNavigate: vi.fn(),
  activeSubsystem: 'NE' as const,
  onSubsystemChange: vi.fn(),
}

describe('Sidebar', () => {
  afterEach(cleanup)

  it('expande o menu e navega', () => {
    render(<Sidebar {...baseProps} />)
    fireEvent.click(screen.getByRole('button', { name: 'Recolher menu' }))
    expect(baseProps.onToggle).toHaveBeenCalled()
  })

  it('navega para secao ao clicar em item', () => {
    render(<Sidebar {...baseProps} />)
    fireEvent.click(screen.getByRole('button', { name: /Rampas/ }))
    expect(baseProps.onNavigate).toHaveBeenCalledWith('ramps')
  })

  it('navega para MPC quando clicado', () => {
    render(<Sidebar {...baseProps} />)
    fireEvent.click(screen.getByRole('button', { name: /MPC/ }))
    expect(baseProps.onNavigate).toHaveBeenCalledWith('mpc')
  })

  it('muda subsistema ao clicar em um subsistema', () => {
    render(<Sidebar {...baseProps} />)
    fireEvent.click(screen.getByRole('button', { name: /SE\/CO/ }))
    expect(baseProps.onSubsystemChange).toHaveBeenCalledWith('SE_CO')
  })

  it('nao exibe badge de contingencias sem eventos criticos reais', () => {
    render(<Sidebar {...baseProps} />)
    expect(screen.queryByText('3')).not.toBeInTheDocument()
  })

  it('modo colapsado mostra icones de navegacao com aria-label', () => {
    render(<Sidebar {...baseProps} collapsed />)
    expect(screen.getAllByRole('button').length).toBeGreaterThan(0)
    expect(screen.getAllByRole('button', { name: 'Chat com Hermes' }).length).toBeGreaterThan(0)
    fireEvent.click(screen.getAllByRole('button', { name: 'Chat com Hermes' })[0])
  })
})
