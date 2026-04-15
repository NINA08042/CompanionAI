import { describe, expect, it } from 'vitest'

import { buildTranscriptDedupeKey, extractTranscriptCandidates, resolveCandidateRole } from '../subtitleParser'


const session = {
  session_id: 'session-1',
  conversation_id: 'conv-1',
  profile: {} as never,
  room_id: 'room-1',
  rtc: {
    app_id: 'app',
    user_id: 'user-1',
    token: 'token',
  },
  agent_user_id: 'voiceChat_aolan_001',
  events_url: '/events',
}

describe('subtitleParser', () => {
  it('extracts nested subtitle payloads from binary messages', () => {
    const candidates = extractTranscriptCandidates(
      JSON.stringify({
        data: [
          {
            text: '你好呀',
            definite: true,
            paragraph: true,
            userId: 'user-1',
          },
        ],
      }),
      'user-1',
      'user_binary',
      'subv',
    )

    expect(candidates).toEqual([
      {
        text: '你好呀',
        definite: true,
        paragraph: true,
        user_id: 'user-1',
        source: 'user_binary',
        message_type: 'subv',
      },
    ])
  })

  it('resolves subtitle_event without user id to current user while assistant is not speaking', () => {
    const resolved = resolveCandidateRole(
      {
        text: '帮我总结这份文档',
        definite: true,
        paragraph: true,
        user_id: '',
        source: 'subtitle_event',
        message_type: 'subv',
      },
      session,
      'idle',
    )

    expect(resolved.role).toBe('user')
    expect(resolved.user_id).toBe('user-1')
  })

  it('builds a stable dedupe key for final user transcripts', () => {
    const keyA = buildTranscriptDedupeKey({
      text: '你好呀',
      user_id: 'user-1',
      definite: true,
      paragraph: true,
      source: 'user_binary',
    })
    const keyB = buildTranscriptDedupeKey({
      text: '你好呀',
      user_id: 'user-1',
      definite: true,
      paragraph: true,
      source: 'user_binary',
    })

    expect(keyA).toBe(keyB)
  })
})
