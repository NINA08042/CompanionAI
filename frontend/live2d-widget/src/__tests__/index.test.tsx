import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'


const renderMock = vi.fn()
const createRootMock = vi.fn(() => ({ render: renderMock }))

vi.mock('react-dom/client', () => ({
  createRoot: createRootMock,
}))

vi.mock('../AvatarWidget', () => ({
  AvatarWidget: () => null,
}))

describe('live2d widget bootstrap', () => {
  const readyStateDescriptor = Object.getOwnPropertyDescriptor(document, 'readyState')

  beforeEach(() => {
    vi.resetModules()
    createRootMock.mockClear()
    renderMock.mockClear()
    document.body.innerHTML = ''
    Object.defineProperty(document, 'readyState', {
      configurable: true,
      get: () => 'loading',
    })
  })

  afterEach(() => {
    if (readyStateDescriptor) {
      Object.defineProperty(document, 'readyState', readyStateDescriptor)
    }
  })

  it('waits for the mount node until DOMContentLoaded', async () => {
    const readySpy = vi.fn()
    window.addEventListener('live2d-avatar-ready', readySpy, { once: true })

    await import('../index.tsx')
    expect(createRootMock).not.toHaveBeenCalled()

    const mountNode = document.createElement('div')
    mountNode.id = 'live2d-avatar-root'
    document.body.appendChild(mountNode)

    document.dispatchEvent(new Event('DOMContentLoaded'))
    await Promise.resolve()

    expect(createRootMock).toHaveBeenCalledWith(mountNode)
    expect(renderMock).toHaveBeenCalledTimes(1)
    expect(mountNode.dataset.avatarMounted).toBe('true')
    expect(readySpy).toHaveBeenCalledTimes(1)
  })

  it('emits an explicit bootstrap error when the mount node never appears', async () => {
    const errorSpy = vi.fn()
    window.addEventListener('live2d-avatar-error', errorSpy, { once: true })

    await import('../index.tsx')
    document.dispatchEvent(new Event('DOMContentLoaded'))
    await Promise.resolve()

    expect(createRootMock).not.toHaveBeenCalled()
    expect(errorSpy).toHaveBeenCalledTimes(1)
    expect(errorSpy.mock.calls[0]?.[0]?.detail?.message).toContain('missing Live2D mount node')
  })
})
