import { render, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { Live2DViewer } from '../Live2DViewer'


function createModel() {
  return {
    width: 400,
    height: 600,
    x: 0,
    y: 0,
    anchor: { set: vi.fn() },
    position: { x: 0, y: 0 },
    scale: { set: vi.fn() },
    interactive: false,
    on: vi.fn(),
    motion: vi.fn(),
    expression: vi.fn(),
    destroy: vi.fn(),
    internalModel: {
      coreModel: {
        setParameterValueById: vi.fn(() => {
          throw new Error('missing parameter')
        }),
      },
    },
  }
}

describe('Live2DViewer', () => {
  beforeEach(() => {
    vi.restoreAllMocks()
  })

  it('keeps rendering when mouth parameter ids are missing', async () => {
    const onStateChange = vi.fn()
    const model = createModel()
    const addChild = vi.fn()

    window.PIXI = {
      Application: class {
        stage = { addChild, removeChildren: vi.fn() }
        view = { width: 800, height: 500 }
        renderer = { screen: { width: 800, height: 500 } }
        destroy() {}
      } as never,
      Ticker: {},
      settings: {},
      ENV: { WEBGL_LEGACY: 1 },
      live2d: {
        Live2DModel: {
          registerTicker: vi.fn(),
          from: vi.fn(async () => model),
        },
      },
    }

    render(<Live2DViewer modelUrl="/live2d-model/demo.model3.json" speakingLevel={0.8} onStateChange={onStateChange} />)

    await waitFor(() => {
      expect(onStateChange).toHaveBeenCalledWith('ready', undefined)
      expect(addChild).toHaveBeenCalledTimes(1)
    })
  })
})
