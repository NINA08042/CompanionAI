export interface AvatarStatus {
  enabled: boolean
  configured: boolean
  available: boolean
  rtc_configured?: boolean
  text_llm_configured?: boolean
  llm_model?: string
  profiles_count: number
  message: string
}

export interface AvatarConfig {
  live2d?: {
    emotion_map?: Record<string, string>
    action_map?: Record<string, string>
    lip_sync?: {
      mode?: string
      mouth_open_param?: string
      gain?: number
      smoothing?: number
    }
    supported_parameters?: Record<string, { description: string; min: number; max: number; default: number }>
    parameter_aliases?: Record<string, string[]>
  }
  expression_planner?: {
    tick_ms?: number
    exclude_params?: string[]
    reset_delay_ms?: number
  }
  rtc?: {
    enabled?: boolean
    tts_speaker?: string
  }
}

export interface AvatarProfile {
  id: string
  name: string
  description: string
  cover_url: string
  model_url: string
  texture_url?: string | null
  avatar_config: AvatarConfig
}

export interface StartAvatarSessionResponse {
  session_id: string
  conversation_id: string
  profile: AvatarProfile
  room_id: string
  rtc: {
    app_id: string
    user_id: string
    token: string
  }
  agent_user_id: string
  events_url: string
}

export interface SessionEventEnvelope<T = Record<string, unknown>> {
  sequence: number
  timestamp: number
  type: string
  payload: T
}

export interface TranscriptCandidate {
  text: string
  user_id: string
  definite: boolean
  paragraph: boolean
  source: string
  message_type: string
}

export interface MotionPlanFrame {
  frame_index: number
  frame_count: number
  start_ms: number
  duration: number
  emotion?: string
  action?: string
  parameters?: Record<string, number>
  source?: string
}

export interface TranscriptEntry {
  id: string
  role: 'user' | 'assistant' | 'system'
  text: string
  meta?: string
}

declare global {
  interface Window {
    PIXI?: {
      Application?: new (options: Record<string, unknown>) => unknown
      Ticker?: unknown
      settings?: { PREFER_ENV?: unknown }
      ENV?: { WEBGL_LEGACY?: unknown }
      live2d?: {
        Live2DModel?: {
          from: (url: string, options?: Record<string, unknown>) => Promise<unknown>
          registerTicker?: (ticker: unknown) => void
        }
      }
    }
    chatAppBridge?: {
      ensureConversation?: () => Promise<string | null | undefined>
      getCurrentConversationId?: () => string | null
      getCurrentConversationTitle?: () => string | null
      refreshConversationHistory?: () => Promise<void>
      renderConversationList?: () => Promise<void>
    }
    live2DAvatarBridge?: {
      isConnected: () => boolean
      sendText: (text: string) => Promise<void>
      stopSession: () => Promise<void>
      togglePanel: () => void
      openPanel: () => void
      closePanel: () => void
    }
    ragManager?: {
      closePanel?: () => void
    }
    appUi?: {
      normalizeMessage?: (message?: string, fallback?: string) => string
      closeTtsSettings?: () => void
    }
  }
}
