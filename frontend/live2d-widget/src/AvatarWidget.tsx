import { useCallback, useEffect, useMemo, useRef, useState } from 'react'

import {
  getAvatarProfiles,
  getAvatarStatus,
  ingestAvatarEvent,
  interruptAvatarSession,
  sendAvatarSessionText,
  startAvatarSession,
  stopAvatarSession,
} from './api'
import { computeRmsLevel, normalizeSpeakingLevel, smoothSpeakingLevel } from './audioLipsync'
import { consumeEventStream } from './eventStream'
import { Live2DViewer } from './Live2DViewer'
import { ensureLive2DLoaded } from './live2dLoader'
import { scheduleMotionPlanFrames } from './motionPlan'
import { RTC_MESSAGE_TYPE, tlvToString } from './rtcMessages'
import { buildTranscriptDedupeKey, extractTranscriptCandidates, resolveCandidateRole } from './subtitleParser'
import type {
  AvatarProfile,
  AvatarStatus,
  MotionPlanFrame,
  SessionEventEnvelope,
  StartAvatarSessionResponse,
  TranscriptEntry,
} from './types'
import { BrowserVolcRtcClient, type VolcRtcIncomingMessage } from './volcRtcClient'

const PANEL_STORAGE_KEY = 'live2d-avatar-panel-layout-v1'
const PANEL_MIN_WIDTH = 480
const PANEL_MIN_HEIGHT = 620

type PanelLayout = {
  x: number
  y: number
  width: number
  height: number
  minimized: boolean
  open: boolean
}

function statusLabel(state: string) {
  switch (state) {
    case 'connecting':
      return 'Connecting'
    case 'connected':
      return 'Connected'
    case 'error':
      return 'Connection issue'
    default:
      return 'Offline'
  }
}

function transcriptRoleLabel(role: TranscriptEntry['role']) {
  switch (role) {
    case 'user':
      return 'User transcript'
    case 'assistant':
      return 'Avatar reply'
    default:
      return 'System'
  }
}

function assistantStateLabel(state: string) {
  switch (state) {
    case 'thinking':
      return 'Thinking'
    case 'speaking':
      return 'Speaking'
    case 'interrupted':
      return 'Interrupted'
    case 'finished':
      return 'Done'
    case 'idle':
      return 'Idle'
    default:
      return 'Listening'
  }
}

function normalizeUiMessage(message: string | undefined | null, fallback: string) {
  const appUi = (window as typeof window & {
    appUi?: {
      normalizeMessage?: (message?: string, fallback?: string) => string
    }
  }).appUi

  if (typeof appUi?.normalizeMessage === 'function') {
    return appUi.normalizeMessage(message || fallback, fallback)
  }

  return String(message || fallback)
}

function clampPanelLayout(layout: PanelLayout): PanelLayout {
  if (typeof window === 'undefined') {
    return layout
  }

  const margin = 16
  const maxWidth = Math.max(PANEL_MIN_WIDTH, window.innerWidth - margin * 2)
  const maxHeight = Math.max(PANEL_MIN_HEIGHT, window.innerHeight - margin * 2)
  const width = Math.min(Math.max(layout.width, PANEL_MIN_WIDTH), maxWidth)
  const height = Math.min(Math.max(layout.height, PANEL_MIN_HEIGHT), maxHeight)
  const x = Math.min(Math.max(layout.x, margin), Math.max(margin, window.innerWidth - width - margin))
  const shellHeight = layout.minimized ? 96 : height
  const y = Math.min(Math.max(layout.y, margin), Math.max(margin, window.innerHeight - shellHeight - margin))

  return {
    ...layout,
    width,
    height,
    x,
    y,
  }
}

function defaultPanelLayout(): PanelLayout {
  if (typeof window === 'undefined') {
    return {
      x: 24,
      y: 24,
      width: 560,
      height: 720,
      minimized: false,
      open: false,
    }
  }

  return clampPanelLayout({
    x: window.innerWidth - 600,
    y: 28,
    width: 560,
    height: Math.min(720, window.innerHeight - 56),
    minimized: false,
    open: false,
  })
}

function loadPanelLayout(): PanelLayout {
  if (typeof window === 'undefined') {
    return defaultPanelLayout()
  }

  try {
    const raw = window.localStorage.getItem(PANEL_STORAGE_KEY)
    if (!raw) {
      return defaultPanelLayout()
    }
    const parsed = JSON.parse(raw) as Partial<PanelLayout>
    return clampPanelLayout({
      ...defaultPanelLayout(),
      ...parsed,
      minimized: false,
      open: false,
    })
  } catch {
    return defaultPanelLayout()
  }
}

export function AvatarWidget() {
  const [panelLayout, setPanelLayout] = useState<PanelLayout>(() => loadPanelLayout())
  const [status, setStatus] = useState<AvatarStatus | null>(null)
  const [profiles, setProfiles] = useState<AvatarProfile[]>([])
  const [selectedProfileId, setSelectedProfileId] = useState('hiyori')
  const [session, setSession] = useState<StartAvatarSessionResponse | null>(null)
  const [connectionState, setConnectionState] = useState<'disconnected' | 'connecting' | 'connected' | 'error'>('disconnected')
  const [assistantState, setAssistantState] = useState('idle')
  const [error, setError] = useState('')
  const [transcripts, setTranscripts] = useState<TranscriptEntry[]>([])
  const [frameToken, setFrameToken] = useState(0)
  const [emotion, setEmotion] = useState<string>()
  const [action, setAction] = useState<string>()
  const [parameterOverrides, setParameterOverrides] = useState<Record<string, number>>({})
  const [speakingLevel, setSpeakingLevel] = useState(0)

  const rtcClientRef = useRef(new BrowserVolcRtcClient())
  const sessionRef = useRef<StartAvatarSessionResponse | null>(null)
  const assistantStateRef = useRef('idle')
  const dedupeRef = useRef<Map<string, number>>(new Map())
  const eventsAbortRef = useRef<AbortController | null>(null)
  const motionCleanupRef = useRef<(() => void) | null>(null)
  const audioElementRef = useRef<HTMLAudioElement | null>(null)
  const audioContextRef = useRef<AudioContext | null>(null)
  const analyserRef = useRef<AnalyserNode | null>(null)
  const animationFrameRef = useRef<number | null>(null)
  const speakingLevelRef = useRef(0)

  const open = panelLayout.open

  const activeProfile = useMemo(() => {
    return session?.profile || profiles.find((profile) => profile.id === selectedProfileId) || null
  }, [profiles, selectedProfileId, session])

  const latestUserTranscript = useMemo(() => {
    return [...transcripts].reverse().find((entry) => entry.role === 'user') || null
  }, [transcripts])

  const latestAssistantTranscript = useMemo(() => {
    return [...transcripts].reverse().find((entry) => entry.role === 'assistant') || null
  }, [transcripts])

  useEffect(() => {
    sessionRef.current = session
  }, [session])

  useEffect(() => {
    assistantStateRef.current = assistantState
  }, [assistantState])

  useEffect(() => {
    const panel = document.getElementById('avatar-panel')
    if (panel) {
      panel.classList.toggle('visible', open)
    }
  }, [open])

  useEffect(() => {
    if (!open) {
      return
    }
    window.ragManager?.closePanel?.()
    window.appUi?.closeTtsSettings?.()
  }, [open])

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape' || !open) {
        return
      }
      setPanelLayout((current) => ({ ...current, open: false }))
    }

    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [open])

  useEffect(() => {
    if (typeof window === 'undefined') {
      return
    }
    window.localStorage.setItem(PANEL_STORAGE_KEY, JSON.stringify(panelLayout))
  }, [panelLayout])

  useEffect(() => {
    const handleResize = () => {
      setPanelLayout((current) => clampPanelLayout(current))
    }

    window.addEventListener('resize', handleResize)
    return () => window.removeEventListener('resize', handleResize)
  }, [])

  const appendTranscript = useCallback((entry: TranscriptEntry) => {
    setTranscripts((previous) => {
      const last = previous[previous.length - 1]
      if (last && last.role === entry.role && last.text === entry.text && last.meta === entry.meta) {
        return previous
      }
      return [...previous.slice(-11), entry]
    })
  }, [])

  const notifyHistoryUpdated = useCallback((conversationId?: string) => {
    window.dispatchEvent(
      new CustomEvent('live2d-avatar-history-updated', {
        detail: {
          conversationId: conversationId || sessionRef.current?.conversation_id || null,
        },
      }),
    )
  }, [])

  const resetAudioAnalyser = useCallback(() => {
    if (animationFrameRef.current) {
      cancelAnimationFrame(animationFrameRef.current)
      animationFrameRef.current = null
    }
    analyserRef.current?.disconnect()
    analyserRef.current = null
    if (audioContextRef.current) {
      void audioContextRef.current.close().catch(() => undefined)
      audioContextRef.current = null
    }
    if (audioElementRef.current) {
      audioElementRef.current.pause()
      audioElementRef.current.srcObject = null
      audioElementRef.current = null
    }
    speakingLevelRef.current = 0
    setSpeakingLevel(0)
  }, [])

  const startAudioAnalyser = useCallback(
    async (track: MediaStreamTrack | null) => {
      resetAudioAnalyser()
      if (!track) {
        return
      }

      const stream = new MediaStream([track])
      const audio = new Audio()
      audio.autoplay = true
      audio.srcObject = stream
      audioElementRef.current = audio

      try {
        await audio.play()
      } catch {
        // autoplay may be blocked until the user interacts with the page
      }

      const context = new AudioContext()
      const analyser = context.createAnalyser()
      analyser.fftSize = 2048
      const source = context.createMediaStreamSource(stream)
      source.connect(analyser)
      audioContextRef.current = context
      analyserRef.current = analyser

      const gain = typeof activeProfile?.avatar_config?.live2d?.lip_sync?.gain === 'number'
        ? activeProfile.avatar_config.live2d.lip_sync.gain
        : 1.8
      const smoothing = typeof activeProfile?.avatar_config?.live2d?.lip_sync?.smoothing === 'number'
        ? activeProfile.avatar_config.live2d.lip_sync.smoothing
        : 0.74

      const frame = () => {
        const node = analyserRef.current
        if (!node) return
        const samples = new Uint8Array(node.fftSize)
        node.getByteTimeDomainData(samples)
        const next = normalizeSpeakingLevel(computeRmsLevel(samples), gain)
        speakingLevelRef.current = smoothSpeakingLevel(speakingLevelRef.current, next, smoothing)
        setSpeakingLevel(speakingLevelRef.current)
        animationFrameRef.current = requestAnimationFrame(frame)
      }
      animationFrameRef.current = requestAnimationFrame(frame)
    },
    [activeProfile, resetAudioAnalyser],
  )

  const applyExpressionFrame = useCallback((payload: Record<string, unknown>) => {
    setEmotion(typeof payload.emotion === 'string' ? payload.emotion : undefined)
    setAction(typeof payload.action === 'string' ? payload.action : undefined)
    setParameterOverrides(
      payload.parameters && typeof payload.parameters === 'object' && !Array.isArray(payload.parameters)
        ? (payload.parameters as Record<string, number>)
        : {},
    )
    setFrameToken((value) => value + 1)
  }, [])

  const cleanupMotionPlan = useCallback(() => {
    motionCleanupRef.current?.()
    motionCleanupRef.current = null
  }, [])

  const handleEventEnvelope = useCallback(
    async (event: SessionEventEnvelope) => {
      if (event.type === 'assistant_state') {
        setAssistantState(String(event.payload.state || 'idle'))
        return
      }

      if (event.type === 'user_transcript') {
        const text = String(event.payload.text || '').trim()
        if (text && (event.payload.stored || event.payload.definite || event.payload.paragraph)) {
          appendTranscript({
            id: String(event.payload.message_id || `user-${event.sequence}`),
            role: 'user',
            text,
            meta: String(event.payload.source || 'rtc'),
          })
          if (event.payload.stored) {
            notifyHistoryUpdated()
          }
        }
        return
      }

      if (event.type === 'assistant_text') {
        const text = String(event.payload.text || '').trim()
        if (!text) {
          return
        }
        appendTranscript({
          id: String(event.payload.message_id || `assistant-${event.sequence}`),
          role: 'assistant',
          text,
          meta: String(event.payload.source || 'backend_llm'),
        })
        if (sessionRef.current) {
          await rtcClientRef.current.speakText(sessionRef.current.agent_user_id, text, 1)
        }
        notifyHistoryUpdated()
        return
      }

      if (event.type === 'expression_frame') {
        applyExpressionFrame(event.payload)
        return
      }

      if (event.type === 'tts_motion_plan') {
        const frames = Array.isArray(event.payload.frames) ? (event.payload.frames as MotionPlanFrame[]) : []
        cleanupMotionPlan()
        motionCleanupRef.current = scheduleMotionPlanFrames(frames, (frame) => {
          applyExpressionFrame({
            emotion: frame.emotion,
            action: frame.action,
            parameters: frame.parameters || {},
          })
        })
        return
      }

      if (event.type === 'error') {
        setError(normalizeUiMessage(String(event.payload.message || ''), 'The realtime session reported an error.'))
        return
      }

      if (event.type === 'close') {
        setConnectionState('disconnected')
        setAssistantState('idle')
      }
    },
    [appendTranscript, applyExpressionFrame, cleanupMotionPlan, notifyHistoryUpdated],
  )

  const openEventStream = useCallback(
    async (activeSession: StartAvatarSessionResponse) => {
      const controller = new AbortController()
      eventsAbortRef.current = controller
      const response = await fetch(`${activeSession.events_url}?cursor=0`, {
        credentials: 'include',
        headers: {
          Accept: 'text/event-stream',
        },
        signal: controller.signal,
      })
      if (!response.ok) {
        throw new Error('Could not open the realtime event stream.')
      }
      await consumeEventStream(response, (event) => {
        void handleEventEnvelope(event)
      })
    },
    [handleEventEnvelope],
  )

  const loadBootstrapData = useCallback(async () => {
    try {
      const [nextStatus, nextProfiles] = await Promise.all([getAvatarStatus(), getAvatarProfiles(), ensureLive2DLoaded()])
      setStatus(nextStatus)
      setProfiles(nextProfiles)
      if (nextProfiles.length > 0 && !nextProfiles.some((profile) => profile.id === selectedProfileId)) {
        setSelectedProfileId(nextProfiles[0].id)
      }
    } catch (loadError) {
      setError(normalizeUiMessage(loadError instanceof Error ? loadError.message : '', 'Failed to load the avatar configuration.'))
    }
  }, [selectedProfileId])

  useEffect(() => {
    void loadBootstrapData()
  }, [loadBootstrapData])

  const startSession = useCallback(async () => {
    setPanelLayout((current) => ({ ...current, open: true, minimized: false }))
    setError('')

    if (status && !status.available) {
      setError(normalizeUiMessage(status.message, 'VolcRTC is not configured yet.'))
      return
    }

    const conversationId =
      window.chatAppBridge?.getCurrentConversationId?.() ||
      (await window.chatAppBridge?.ensureConversation?.())
    if (!conversationId) {
      setError('Could not find the current chat session.')
      return
    }

    if (sessionRef.current) {
      eventsAbortRef.current?.abort()
      eventsAbortRef.current = null
      await stopAvatarSession(sessionRef.current.session_id).catch(() => undefined)
      await rtcClientRef.current.disconnect().catch(() => undefined)
    }

    cleanupMotionPlan()
    resetAudioAnalyser()
    setTranscripts([])
    setConnectionState('connecting')
    setAssistantState('idle')

    try {
      const activeSession = await startAvatarSession(conversationId, selectedProfileId)
      sessionRef.current = activeSession
      setSession(activeSession)

      await rtcClientRef.current.connect(activeSession, {
        onConnectionStateChange: (nextState, nextError) => {
          setConnectionState(nextState)
          if (nextError) {
            setError(nextError.message)
          }
        },
        onRemoteAudioTrack: (track) => {
          void startAudioAnalyser(track)
        },
        onMessage: (message) => {
          void handleRtcMessage(message)
        },
      })

      void openEventStream(activeSession).catch((streamError) => {
        if (!controllerAborted(streamError)) {
          setError(normalizeUiMessage(streamError instanceof Error ? streamError.message : '', 'The realtime event stream was interrupted.'))
        }
      })
    } catch (startError) {
      setConnectionState('error')
      setSession(null)
      sessionRef.current = null
      setError(normalizeUiMessage(startError instanceof Error ? startError.message : '', 'Failed to start the realtime session.'))
    }
  }, [
    cleanupMotionPlan,
    openEventStream,
    resetAudioAnalyser,
    selectedProfileId,
    startAudioAnalyser,
    status,
  ])

  const stopSession = useCallback(
    async (silent = false) => {
      cleanupMotionPlan()
      eventsAbortRef.current?.abort()
      eventsAbortRef.current = null
      resetAudioAnalyser()
      if (sessionRef.current) {
        if (!silent) {
          await stopAvatarSession(sessionRef.current.session_id).catch(() => undefined)
        }
        await rtcClientRef.current.disconnect().catch(() => undefined)
      }
      sessionRef.current = null
      setSession(null)
      setConnectionState('disconnected')
      setAssistantState('idle')
    },
    [cleanupMotionPlan, resetAudioAnalyser],
  )

  const sendText = useCallback(async (text: string) => {
    const currentSession = sessionRef.current
    if (!currentSession) {
      throw new Error('The realtime session is not connected.')
    }

    const content = text.trim()
    if (!content) {
      return
    }

    await sendAvatarSessionText(currentSession.session_id, content)
    notifyHistoryUpdated(currentSession.conversation_id)
  }, [notifyHistoryUpdated])

  const interrupt = useCallback(async () => {
    if (!sessionRef.current) {
      return
    }
    await interruptAvatarSession(sessionRef.current.session_id)
  }, [])

  const handleRtcMessage = useCallback(
    async (message: VolcRtcIncomingMessage) => {
      const currentSession = sessionRef.current
      if (!currentSession) {
        return
      }

      let candidates: ReturnType<typeof extractTranscriptCandidates> = []
      if (message.kind === 'binary') {
        const parsed = tlvToString(message.message)
        if (parsed.type === RTC_MESSAGE_TYPE.subtitle || parsed.value) {
          candidates = extractTranscriptCandidates(parsed.value, message.userId, message.source, parsed.type)
        }
      } else {
        candidates = extractTranscriptCandidates(message.payload, '', message.source, RTC_MESSAGE_TYPE.subtitle)
      }

      const now = Date.now()
      for (const [key, expiresAt] of dedupeRef.current.entries()) {
        if (expiresAt <= now) {
          dedupeRef.current.delete(key)
        }
      }

      for (const candidate of candidates) {
        const resolved = resolveCandidateRole(candidate, currentSession, assistantStateRef.current)
        if (resolved.role !== 'user') {
          continue
        }

        const isFinal = resolved.definite || resolved.paragraph
        if (!resolved.text.trim() || !isFinal) {
          continue
        }

        const dedupeKey = buildTranscriptDedupeKey(resolved)
        if (dedupeRef.current.has(dedupeKey)) {
          continue
        }
        dedupeRef.current.set(dedupeKey, now + 5000)

        await ingestAvatarEvent(currentSession.session_id, {
          type: 'user_transcript',
          dedupe_key: `user_transcript:${dedupeKey}`,
          payload: {
            text: resolved.text,
            user_id: resolved.user_id,
            source: resolved.source,
            definite: resolved.definite,
            paragraph: resolved.paragraph,
          },
        })
      }
    },
    [],
  )

  useEffect(() => {
    const togglePanel = () => setPanelLayout((current) => ({ ...current, open: !current.open }))
    const conversationChanged = (event: Event) => {
      const detail = (event as CustomEvent<{ conversationId?: string }>).detail
      if (sessionRef.current && detail?.conversationId && detail.conversationId !== sessionRef.current.conversation_id) {
        void stopSession()
      }
    }

    window.addEventListener('avatar-panel-toggle', togglePanel)
    window.addEventListener('chat-conversation-changed', conversationChanged)

    window.live2DAvatarBridge = {
      isConnected: () => Boolean(sessionRef.current),
      sendText: async (text: string) => {
        setPanelLayout((current) => ({ ...current, open: true, minimized: false }))
        await sendText(text)
      },
      stopSession: async () => {
        await stopSession()
      },
      togglePanel: () => setPanelLayout((current) => ({ ...current, open: !current.open })),
      openPanel: () => setPanelLayout((current) => ({ ...current, open: true, minimized: false })),
      closePanel: () => setPanelLayout((current) => ({ ...current, open: false })),
    }

    return () => {
      window.removeEventListener('avatar-panel-toggle', togglePanel)
      window.removeEventListener('chat-conversation-changed', conversationChanged)
      delete window.live2DAvatarBridge
    }
  }, [sendText, stopSession])

  useEffect(() => {
    return () => {
      void stopSession(true)
    }
  }, [stopSession])

  return (
    <div
      className={`avatar-shell ${open ? '' : 'is-hidden'}`.trim()}
      aria-hidden={open ? 'false' : 'true'}
    >
      <div className="avatar-header">
        <div className="avatar-header-text">
          <h3>CompanionAI Live2D</h3>
          <p>{statusLabel(connectionState)} · {assistantStateLabel(assistantState)}</p>
        </div>
        <div className="avatar-header-actions">
          <button
              className="avatar-close-btn"
              type="button"
              aria-label="Close avatar panel"
              onClick={() => setPanelLayout((current) => ({ ...current, open: false }))}
            >
              ×
          </button>
        </div>
      </div>

      <div className="avatar-body">
        <div className="avatar-stage">
          <div className="avatar-stage-canvas">
            {activeProfile ? (
              <Live2DViewer
                modelUrl={activeProfile.model_url}
                textureUrl={activeProfile.texture_url}
                emotion={emotion}
                action={action}
                parameterOverrides={parameterOverrides}
                frameToken={frameToken}
                speakingLevel={speakingLevel}
                emotionMap={activeProfile.avatar_config?.live2d?.emotion_map}
                actionMap={activeProfile.avatar_config?.live2d?.action_map}
                mouthOpenParam={activeProfile.avatar_config?.live2d?.lip_sync?.mouth_open_param}
                className="avatar-stage-canvas"
              />
            ) : (
              <div className="avatar-empty">Loading the Live2D avatar...</div>
            )}
          </div>
          <div className="avatar-stage-overlay">
            <div className="avatar-stage-pill">
              <span className={`avatar-dot ${connectionState === 'connected' ? 'online' : ''}`} />
              {statusLabel(connectionState)}
            </div>
            <div className="avatar-stage-pill">{assistantStateLabel(assistantState)}</div>
          </div>
        </div>

        <div className="avatar-meta">
          <div className="avatar-field">
            <label htmlFor="avatar-profile-select">Live2D experience</label>
            <select
              id="avatar-profile-select"
              className="avatar-select"
              value={selectedProfileId}
              onChange={(event) => setSelectedProfileId(event.target.value)}
              disabled={Boolean(session)}
            >
              {profiles.map((profile) => (
                <option key={profile.id} value={profile.id}>
                  {profiles.length > 1 ? `CompanionAI Live2D ${profile.id}` : 'CompanionAI Live2D'}
                </option>
              ))}
            </select>
          </div>
          <div className="avatar-field">
            <label>Current status</label>
            <div className="avatar-status-box">
              {error || normalizeUiMessage(status?.message, 'Checking realtime avatar availability...')}
            </div>
          </div>
        </div>

        <div className="avatar-control-row">
          <button
            type="button"
            className="avatar-btn avatar-btn-primary"
            onClick={() => void startSession()}
            disabled={connectionState === 'connecting' || Boolean(session) || Boolean(status && !status.available)}
          >
            Start
          </button>
          <button
            type="button"
            className="avatar-btn avatar-btn-secondary"
            onClick={() => void interrupt()}
            disabled={!session}
          >
            Interrupt
          </button>
          <button
            type="button"
            className="avatar-btn avatar-btn-danger"
            onClick={() => void stopSession()}
            disabled={!session}
          >
            Stop
          </button>
        </div>

        <div className="avatar-live-summary">
          <div className="avatar-live-card">
            <div className="avatar-live-card-title">Detected user transcript</div>
            <div className="avatar-live-card-text">
              {latestUserTranscript?.text || 'Once the session starts, microphone recognition appears here.'}
            </div>
          </div>
          <div className="avatar-live-card assistant">
            <div className="avatar-live-card-title">Avatar reply transcript</div>
            <div className="avatar-live-card-text">
              {latestAssistantTranscript?.text || 'Once the conversation begins, the avatar response appears here.'}
            </div>
          </div>
        </div>

        <div className="avatar-transcript">
          <div className="avatar-transcript-header">
            <span>Realtime transcript</span>
            <span>{session ? `Session ${session.session_id.slice(0, 8)}` : 'Offline'}</span>
          </div>
          <div className="avatar-transcript-list">
            {transcripts.length === 0 ? (
              <div className="avatar-empty">Speech recognition and avatar replies will appear here after the session starts.</div>
            ) : (
              transcripts.map((entry) => (
                <div key={entry.id} className={`avatar-transcript-item ${entry.role}`}>
                  <div className="avatar-transcript-role">{transcriptRoleLabel(entry.role)}</div>
                  <div className="avatar-transcript-text">{entry.text}</div>
                </div>
              ))
            )}
          </div>
        </div>

        <div className="avatar-helper">
          <strong>Note:</strong> Once the realtime session starts, microphone speech and text input both run through the current knowledge base first, then the backend writes the generated answer back into this chat history. If VolcRTC is missing, the drawer degrades gracefully and standard chat plus retrieval remain available.
        </div>
      </div>
    </div>
  )
}

function controllerAborted(error: unknown) {
  return error instanceof DOMException && error.name === 'AbortError'
}
