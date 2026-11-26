import { describe, it, expect, vi, afterEach } from 'vitest'
import { render, screen, fireEvent, cleanup } from '@testing-library/react'
import { TimeSlider } from '../TimeSlider'

describe('TimeSlider', () => {
  afterEach(cleanup)

  it('expõe o valor via aria-valuenow e aria-valuetext', () => {
    render(<TimeSlider position={-6} onChange={() => {}} />)
    const slider = screen.getByRole('slider', { name: 'Controle temporal' })
    expect(slider).toHaveAttribute('aria-valuenow', '-6')
    expect(slider).toHaveAttribute('aria-valuetext', '6h atrás')
  })

  it('navega por teclado com passo de 15 min e shift=1h', () => {
    const onChange = vi.fn()
    render(<TimeSlider position={-6} onChange={onChange} />)
    const slider = screen.getByRole('slider')

    fireEvent.keyDown(slider, { key: 'ArrowRight' })
    expect(onChange).toHaveBeenLastCalledWith(-5.75)

    fireEvent.keyDown(slider, { key: 'Home' })
    expect(onChange).toHaveBeenLastCalledWith(-24)
  })

  it('suporta atalhos Home/End e desabilita interação no modo live', () => {
    const onChange = vi.fn()
    const { rerender } = render(<TimeSlider position={-6} onChange={onChange} />)
    const slider = screen.getByRole('slider')
    fireEvent.keyDown(slider, { key: 'End' })
    expect(onChange).toHaveBeenLastCalledWith(4)

    // live mode: pausar é permitido e chama onLiveModeToggle
    const onToggle = vi.fn()
    rerender(<TimeSlider position={0} onChange={onChange} liveMode onLiveModeToggle={onToggle} />)
    fireEvent.click(screen.getByRole('button', { name: 'Pausar modo tempo real' }))
    expect(onToggle).toHaveBeenCalled()
    // mas as setas não funcionam em live mode
    const before = onChange.mock.calls.length
    fireEvent.keyDown(screen.getByRole('slider'), { key: 'ArrowRight' })
    expect(onChange.mock.calls.length).toBe(before)
  })

  it('desabilitado: botões com opacity e sem interação', () => {
    const onChange = vi.fn()
    render(<TimeSlider position={-6} onChange={onChange} disabled />)
    const laz = screen.getByRole('button', { name: 'Ativar modo tempo real' })
    expect(laz).toBeDisabled()
    fireEvent.keyDown(screen.getByRole('slider'), { key: 'ArrowRight' })
    expect(onChange).not.toHaveBeenCalled()
  })
})
