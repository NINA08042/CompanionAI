import { useCallback, useEffect, useRef, useState } from 'react'


type ViewerState = 'loading' | 'ready' | 'error'

interface Live2DViewerProps {
  modelUrl: string
  textureUrl?: string | null
  emotion?: string
  action?: string
  parameterOverrides?: Record<string, number>
  frameToken?: number
  transitionMs?: number
  speakingLevel?: number
  emotionMap?: Record<string, string>
  actionMap?: Record<string, string>
  mouthOpenParam?: string
  width?: number
  height?: number
  scale?: number
  className?: string
  onStateChange?: (state: ViewerState, error?: Error) => void
}

type AnyRecord = Record<string, unknown>

type Live2DModelLike = {
  width: number
  height: number
  x: number
  y: number
  anchor: { set: (x: number, y?: number) => void }
  scale: { set: (value: number) => void }
  position?: { x: number; y: number }
  interactive?: boolean
  on?: (event: string, cb: (event: AnyRecord) => void) => void
  motion?: (...args: unknown[]) => unknown
  expression?: (emotion: string) => unknown
  destroy: () => void
  internalModel?: {
    coreModel?: {
      setParameterValueById?: (name: string, value: number) => void
    }
  }
}

type PixiApplicationLike = {
  stage: {
    addChild: (model: Live2DModelLike) => void
    removeChildren: () => void
  }
  view: { width: number; height: number }
  renderer?: {
    screen?: { width: number; height: number }
  }
  destroy: (removeView?: boolean, stageOptions?: AnyRecord) => void
}

function toError(error: unknown, fallback: string): Error {
  if (error instanceof Error) return error
  return new Error(fallback)
}

function isMouthLikeParameter(paramId: string, mouthOpenParam?: string) {
  if (mouthOpenParam && paramId === mouthOpenParam) return true
  return /(mouth|jaw|tongue)/i.test(paramId)
}

export function Live2DViewer({
  modelUrl,
  textureUrl,
  emotion,
  action,
  parameterOverrides,
  frameToken = 0,
  transitionMs = 600,
  speakingLevel = 0,
  emotionMap,
  actionMap,
  mouthOpenParam,
  width = 800,
  height = 500,
  scale = 1,
  className,
  onStateChange,
}: Live2DViewerProps) {
  void textureUrl
  const normalizedScale = Math.max(0.6, Math.min(1.8, scale))
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const appRef = useRef<PixiApplicationLike | null>(null)
  const modelRef = useRef<Live2DModelLike | null>(null)
  const baseScaleRef = useRef(0.1)
  const mountedRef = useRef(true)
  const widthRef = useRef(width)
  const heightRef = useRef(height)
  const normalizedScaleRef = useRef(normalizedScale)
  const onStateChangeRef = useRef(onStateChange)
  const lastActionRef = useRef<string | null>(null)
  const lastEmotionRef = useRef<string | null>(null)
  const lastActionTokenRef = useRef<number>(-1)
  const lastEmotionTokenRef = useRef<number>(-1)
  const appliedParametersRef = useRef<Record<string, number>>({})
  const parameterAnimationRef = useRef<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [interactionError, setInteractionError] = useState<string | null>(null)
  const [modelReadyVersion, setModelReadyVersion] = useState(0)

  useEffect(() => {
    widthRef.current = width
    heightRef.current = height
  }, [height, width])

  useEffect(() => {
    normalizedScaleRef.current = normalizedScale
  }, [normalizedScale])

  useEffect(() => {
    onStateChangeRef.current = onStateChange
  }, [onStateChange])

  const reportState = useCallback((state: ViewerState, maybeError?: Error) => {
    onStateChangeRef.current?.(state, maybeError)
  }, [])

  const reportError = useCallback(
    (rawError: unknown, fallbackMessage: string) => {
      const parsed = toError(rawError, fallbackMessage)
      setError(parsed.message)
      reportState('error', parsed)
    },
    [reportState],
  )

  const createPixiApplication = useCallback((): PixiApplicationLike | null => {
    const pixi = window.PIXI
    if (!pixi?.Application || !canvasRef.current) {
      return null
    }

    const options = {
      view: canvasRef.current,
      autoStart: true,
      backgroundAlpha: 0,
      antialias: true,
      autoDensity: true,
      preserveDrawingBuffer: true,
      resolution: Math.max(1, window.devicePixelRatio || 1),
      width: widthRef.current,
      height: heightRef.current,
      resizeTo: canvasRef.current.parentElement as HTMLElement | null,
    }

    try {
      return new pixi.Application(options) as PixiApplicationLike
    } catch (error) {
      const message = String((error as Error)?.message ?? '').toLowerCase()
      if (message.includes('checkmaxifstatementsinshader') && pixi.settings && pixi.ENV?.WEBGL_LEGACY !== undefined) {
        pixi.settings.PREFER_ENV = pixi.ENV.WEBGL_LEGACY
        return new pixi.Application(options) as PixiApplicationLike
      }
      throw error
    }
  }, [])

  useEffect(() => {
    mountedRef.current = true
    reportState('loading')
    setError(null)

    if (!window.PIXI) {
      reportError(new Error('PIXI is not loaded.'), 'PIXI is not loaded.')
      return () => {
        mountedRef.current = false
      }
    }
    if (!window.PIXI.live2d?.Live2DModel) {
      reportError(new Error('The Live2D SDK is not loaded.'), 'The Live2D SDK is not loaded.')
      return () => {
        mountedRef.current = false
      }
    }

    window.PIXI.live2d.Live2DModel.registerTicker?.(window.PIXI.Ticker)

    try {
      appRef.current = createPixiApplication()
    } catch (initError) {
      reportError(initError, 'Failed to initialize PIXI.')
    }

    return () => {
      mountedRef.current = false
      if (appRef.current) {
        appRef.current.destroy(false, { children: true, texture: true, baseTexture: true })
        appRef.current = null
      }
      modelRef.current = null
      if (parameterAnimationRef.current) {
        cancelAnimationFrame(parameterAnimationRef.current)
        parameterAnimationRef.current = null
      }
    }
  }, [createPixiApplication, reportError, reportState])

  const setupInteraction = useCallback((model: Live2DModelLike) => {
    model.interactive = true
    let dragging = false
    let pointerX = 0
    let pointerY = 0

    model.on?.('pointerdown', (event: AnyRecord) => {
      const data = event.data as AnyRecord | undefined
      const global = data?.global as AnyRecord | undefined
      const x = Number(global?.x ?? 0)
      const y = Number(global?.y ?? 0)
      dragging = true
      pointerX = x - model.x
      pointerY = y - model.y
    })

    model.on?.('pointermove', (event: AnyRecord) => {
      if (!dragging) return
      const data = event.data as AnyRecord | undefined
      const global = data?.global as AnyRecord | undefined
      const x = Number(global?.x ?? model.x)
      const y = Number(global?.y ?? model.y)
      if (model.position) {
        model.position.x = x - pointerX
        model.position.y = y - pointerY
      } else {
        model.x = x - pointerX
        model.y = y - pointerY
      }
    })

    const stopDrag = () => {
      dragging = false
    }
    model.on?.('pointerup', stopDrag)
    model.on?.('pointerupoutside', stopDrag)
  }, [])

  const applyModelLayout = useCallback(() => {
    const app = appRef.current
    const model = modelRef.current
    if (!app || !model) return

    model.scale.set(1)
    model.anchor.set(0.5, 0.5)

    const canvasEl = canvasRef.current
    const containerEl = canvasEl?.parentElement
    const cssWidth = containerEl?.clientWidth || canvasEl?.clientWidth || widthRef.current
    const cssHeight = containerEl?.clientHeight || canvasEl?.clientHeight || heightRef.current
    const logicalWidth = app.renderer?.screen?.width || cssWidth
    const logicalHeight = app.renderer?.screen?.height || cssHeight

    model.x = logicalWidth / 2
    model.y = logicalHeight / 2

    const mWidth = model.width
    const mHeight = model.height
    if (mHeight > 0 && mWidth > 0) {
      const targetHeight = logicalHeight * 0.84
      const scaleY = targetHeight / mHeight
      const targetWidth = logicalWidth * 0.88
      const scaleX = targetWidth / mWidth
      const calculatedScale = Math.min(scaleX, scaleY)
      baseScaleRef.current = calculatedScale
      model.scale.set(calculatedScale * normalizedScaleRef.current)
      return
    }

    baseScaleRef.current = 0.25
    model.scale.set(0.25 * normalizedScaleRef.current)
  }, [])

  useEffect(() => {
    if (!appRef.current || !modelUrl || !window.PIXI?.live2d?.Live2DModel) return

    reportState('loading')
    setError(null)
    setInteractionError(null)

    let canceled = false
    ;(async () => {
      try {
        const model = (await window.PIXI?.live2d?.Live2DModel?.from(modelUrl, {
          autoInteract: false,
        })) as Live2DModelLike
        if (canceled || !mountedRef.current || !appRef.current) {
          model.destroy()
          return
        }

        appRef.current.stage.removeChildren()
        if (modelRef.current) {
          modelRef.current.destroy()
        }

        modelRef.current = model
        appliedParametersRef.current = {}
        appRef.current.stage.addChild(model)
        applyModelLayout()
        setupInteraction(model)
        setModelReadyVersion((value) => value + 1)
        reportState('ready')
      } catch (loadError) {
        if (!canceled) {
          reportError(loadError, 'Failed to load the Live2D model.')
        }
      }
    })()

    return () => {
      canceled = true
    }
  }, [applyModelLayout, modelUrl, reportError, reportState, setupInteraction])

  useEffect(() => {
    const handleResize = () => {
      applyModelLayout()
    }
    window.addEventListener('resize', handleResize)
    return () => {
      window.removeEventListener('resize', handleResize)
    }
  }, [applyModelLayout])

  useEffect(() => {
    applyModelLayout()
  }, [applyModelLayout, normalizedScale, width, height])

  useEffect(() => {
    const model = modelRef.current
    if (!model) return
    const paramId = mouthOpenParam || 'ParamMouthOpenY'
    try {
      model.internalModel?.coreModel?.setParameterValueById?.(paramId, Math.max(0, Math.min(1, speakingLevel)))
    } catch (syncError) {
      console.warn('Live2D speakingLevel sync failed', syncError)
    }
  }, [mouthOpenParam, speakingLevel])

  useEffect(() => {
    const model = modelRef.current
    if (!model || !action) return
    if (action === lastActionRef.current && frameToken === lastActionTokenRef.current) return
    lastActionRef.current = action
    lastActionTokenRef.current = frameToken
    const mappedAction = actionMap?.[action] ?? (actionMap && Object.values(actionMap).includes(action) ? action : null)
    if (!mappedAction) {
      setInteractionError(null)
      return
    }
    try {
      model.motion?.(mappedAction, 0, 3)
      setInteractionError(null)
    } catch (actionError) {
      try {
        model.motion?.(mappedAction)
        setInteractionError(null)
      } catch (fallbackError) {
        console.warn('Live2D action trigger failed', actionError, fallbackError)
        setInteractionError(`Could not trigger motion: ${mappedAction}`)
      }
    }
  }, [action, actionMap, frameToken, modelReadyVersion])

  useEffect(() => {
    const model = modelRef.current
    if (!model || !emotion) return
    if (emotion === lastEmotionRef.current && frameToken === lastEmotionTokenRef.current) return
    const mappedEmotion = emotionMap?.[emotion] ?? emotion
    lastEmotionRef.current = emotion
    lastEmotionTokenRef.current = frameToken
    try {
      const result = model.expression?.(mappedEmotion)
      if (result === false) {
        setInteractionError(`Could not trigger expression: ${mappedEmotion}`)
      } else {
        setInteractionError(null)
      }
    } catch (emotionError) {
      console.warn('Live2D emotion trigger failed', emotionError)
      setInteractionError(`Could not trigger expression: ${mappedEmotion}`)
    }
  }, [emotion, emotionMap, frameToken, modelReadyVersion])

  useEffect(() => {
    const model = modelRef.current
    if (!model || !parameterOverrides) return
    const coreModel = model.internalModel?.coreModel
    if (!coreModel?.setParameterValueById) return

    if (parameterAnimationRef.current) {
      cancelAnimationFrame(parameterAnimationRef.current)
      parameterAnimationRef.current = null
    }

    const nextParameters = { ...parameterOverrides }
    const currentParameters = { ...appliedParametersRef.current }
    for (const paramId of Object.keys(currentParameters)) {
      if (paramId in nextParameters) continue
      if (isMouthLikeParameter(paramId, mouthOpenParam)) continue
      nextParameters[paramId] = 0
    }
    if (Object.keys(nextParameters).length === 0 && Object.keys(currentParameters).length === 0) return

    const startedAt = performance.now()
    const duration = Math.max(0, transitionMs)

    const applyFrame = (progress: number) => {
      for (const [paramId, targetValue] of Object.entries(nextParameters)) {
        const startValue = currentParameters[paramId] ?? 0
        const value = startValue + (targetValue - startValue) * progress
        coreModel.setParameterValueById?.(paramId, value)
      }
    }

    const tick = (now: number) => {
      const elapsed = duration === 0 ? 1 : Math.min(1, (now - startedAt) / duration)
      applyFrame(elapsed)
      if (elapsed < 1) {
        parameterAnimationRef.current = requestAnimationFrame(tick)
        return
      }
      appliedParametersRef.current = { ...nextParameters }
      parameterAnimationRef.current = null
    }

    parameterAnimationRef.current = requestAnimationFrame(tick)

    return () => {
      if (parameterAnimationRef.current) {
        cancelAnimationFrame(parameterAnimationRef.current)
        parameterAnimationRef.current = null
      }
    }
  }, [mouthOpenParam, parameterOverrides, transitionMs, modelReadyVersion])

  return (
    <div className={className || ''} style={{ width: '100%', height: '100%', position: 'relative' }}>
      {error ? <div className="avatar-stage-pill" style={{ position: 'absolute', top: 12, left: 12, zIndex: 10 }}>{error}</div> : null}
      {interactionError ? (
        <div className="avatar-stage-pill" style={{ position: 'absolute', bottom: 12, left: 12, zIndex: 10 }}>
          {interactionError}
        </div>
      ) : null}
      <canvas ref={canvasRef} />
    </div>
  )
}
