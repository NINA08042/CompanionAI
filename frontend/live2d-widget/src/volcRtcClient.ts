import { RTC_AGENT_COMMAND, RTC_MESSAGE_TYPE, stringToTlv } from './rtcMessages'
import type { StartAvatarSessionResponse } from './types'


type VolcRtcSdk = typeof import('@volcengine/rtc')

export type VolcRtcIncomingMessage =
  | {
      kind: 'binary'
      source: 'user_binary' | 'room_binary'
      userId: string
      message: ArrayBuffer
    }
  | {
      kind: 'subtitle'
      source: 'subtitle_event'
      payload: unknown
    }

export interface VolcRtcHandlers {
  onMessage?: (event: VolcRtcIncomingMessage) => void
  onConnectionStateChange?: (state: 'connecting' | 'connected' | 'disconnected' | 'error', error?: Error) => void
  onRemoteAudioTrack?: (track: MediaStreamTrack | null) => void
}

export class BrowserVolcRtcClient {
  private sdk: VolcRtcSdk | null = null
  private engine: import('@volcengine/rtc').IRTCEngine | null = null
  private handlers: VolcRtcHandlers = {}
  private agentUserId = ''

  async connect(session: StartAvatarSessionResponse, handlers: VolcRtcHandlers) {
    this.handlers = handlers
    this.agentUserId = session.agent_user_id
    handlers.onConnectionStateChange?.('connecting')

    const sdk = (await import('@volcengine/rtc')) as VolcRtcSdk
    this.sdk = sdk
    const engine = sdk.default.createEngine(session.rtc.app_id)
    this.engine = engine

    engine.on(sdk.default.events.onUserBinaryMessageReceived, (event: { userId: string; message: ArrayBuffer }) => {
      this.handlers.onMessage?.({
        kind: 'binary',
        source: 'user_binary',
        userId: String(event.userId || ''),
        message: event.message,
      })
    })
    engine.on(
      sdk.default.events.onRoomBinaryMessageReceived,
      (event: { userId?: string; uid?: string; message: ArrayBuffer }) => {
        this.handlers.onMessage?.({
          kind: 'binary',
          source: 'room_binary',
          userId: String(event.userId || event.uid || ''),
          message: event.message,
        })
      },
    )
    engine.on(sdk.default.events.onSubtitleMessageReceived, (event: unknown) => {
      this.handlers.onMessage?.({
        kind: 'subtitle',
        source: 'subtitle_event',
        payload: event,
      })
    })
    engine.on(
      sdk.default.events.onUserPublishStream,
      async (event: { userId: string; mediaType: import('@volcengine/rtc').MediaType }) => {
        if (event.userId !== this.agentUserId) {
          return
        }
        await engine.subscribeStream(event.userId, sdk.MediaType.AUDIO)
        const track = engine.getRemoteStreamTrack(event.userId, sdk.StreamIndex.STREAM_INDEX_MAIN, 'audio')
        this.handlers.onRemoteAudioTrack?.(track ?? null)
      },
    )
    engine.on(sdk.default.events.onUserUnpublishStream, (event: { userId: string }) => {
      if (event.userId === this.agentUserId) {
        this.handlers.onRemoteAudioTrack?.(null)
      }
    })
    engine.on(sdk.default.events.onError, (event: { errorCode: number | string; message?: string }) => {
      this.handlers.onConnectionStateChange?.(
        'error',
        new Error(event.message || `VolcRTC error ${String(event.errorCode)}`),
      )
    })

    await engine.joinRoom(
      session.rtc.token,
      session.room_id,
      {
        userId: session.rtc.user_id,
        extraInfo: JSON.stringify({
          call_scene: 'PersonaLive-RTC',
          user_name: session.rtc.user_id,
          user_id: session.rtc.user_id,
        }),
      },
      {
        isAutoPublish: false,
        isAutoSubscribeAudio: false,
        roomProfileType: sdk.RoomProfileType.chat,
      },
    )
    await engine.startAudioCapture()
    await engine.publishStream(sdk.MediaType.AUDIO)
    handlers.onConnectionStateChange?.('connected')
  }

  async disconnect() {
    if (!this.engine) {
      this.handlers.onConnectionStateChange?.('disconnected')
      return
    }

    const engine = this.engine
    const sdk = this.sdk
    this.engine = null
    this.sdk = null
    this.handlers.onRemoteAudioTrack?.(null)

    try {
      await engine.unpublishStream(sdk?.MediaType.AUDIO ?? 1)
    } catch {
      // ignore
    }
    try {
      await engine.stopAudioCapture()
    } catch {
      // ignore
    }
    try {
      await engine.leaveRoom()
    } catch {
      // ignore
    }
    sdk?.default.destroyEngine(engine)
    this.handlers.onConnectionStateChange?.('disconnected')
  }

  async speakText(agentUserId: string, message: string, interruptMode = 1) {
    if (!this.engine) {
      return
    }

    this.engine.sendUserBinaryMessage(
      agentUserId,
      stringToTlv(
        JSON.stringify({
          Command: RTC_AGENT_COMMAND.externalTextToSpeech,
          InterruptMode: interruptMode,
          Message: message,
          Text: message,
        }),
        RTC_MESSAGE_TYPE.control,
      ),
    )
  }
}
