import type { StartAvatarSessionResponse, TranscriptCandidate } from './types'


type RtcMessageSource = 'user_binary' | 'room_binary' | 'subtitle_event'

function toRecord(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    return null
  }
  return value as Record<string, unknown>
}

function parseMaybeJson(value: unknown) {
  if (typeof value !== 'string') {
    return value
  }
  const trimmed = value.trim()
  if (!trimmed.startsWith('{') && !trimmed.startsWith('[')) {
    return value
  }
  try {
    return JSON.parse(trimmed)
  } catch {
    return value
  }
}

export function extractTranscriptCandidates(
  raw: unknown,
  fallbackUserId: string,
  source: RtcMessageSource,
  messageType: string,
  depth = 0,
): TranscriptCandidate[] {
  if (depth > 4 || raw == null) {
    return []
  }

  const parsed = parseMaybeJson(raw)
  if (Array.isArray(parsed)) {
    return parsed.flatMap((item) =>
      extractTranscriptCandidates(item, fallbackUserId, source, messageType, depth + 1),
    )
  }

  const record = toRecord(parsed)
  if (!record) {
    if (typeof parsed === 'string' && parsed.trim()) {
      return [
        {
          text: parsed.trim(),
          user_id: fallbackUserId,
          definite: true,
          paragraph: true,
          source,
          message_type: messageType,
        },
      ]
    }
    return []
  }

  const text =
    typeof record.text === 'string'
      ? record.text
      : typeof record.content === 'string'
        ? record.content
        : typeof record.message === 'string'
          ? record.message
          : ''
  if (text.trim()) {
    const userId =
      typeof record.userId === 'string'
        ? record.userId
        : typeof record.user_id === 'string'
          ? record.user_id
          : typeof record.uid === 'string'
            ? record.uid
            : fallbackUserId
    return [
      {
        text: text.trim(),
        user_id: userId,
        definite: Boolean(record.definite ?? record.isFinal ?? record.final ?? record.is_final),
        paragraph: Boolean(record.paragraph ?? record.paragraphEnd ?? record.isParagraph),
        source,
        message_type: messageType,
      },
    ]
  }

  const nestedKeys = ['data', 'payload', 'message', 'messages', 'infos', 'items', 'subtitleInfo', 'subtitles']
  for (const key of nestedKeys) {
    if (key in record) {
      const nested = extractTranscriptCandidates(record[key], fallbackUserId, source, messageType, depth + 1)
      if (nested.length > 0) {
        return nested
      }
    }
  }

  return []
}

export function resolveCandidateRole(
  candidate: TranscriptCandidate,
  session: StartAvatarSessionResponse,
  assistantState: string,
) {
  const rawUserId = candidate.user_id || ''
  let role: 'user' | 'assistant' | 'unknown' = 'unknown'
  let resolvedUserId = rawUserId

  if (rawUserId && rawUserId === session.agent_user_id) {
    role = 'assistant'
  } else if (rawUserId && rawUserId === session.rtc.user_id) {
    role = 'user'
  } else if (!rawUserId && candidate.source === 'subtitle_event' && assistantState !== 'speaking') {
    role = 'user'
    resolvedUserId = session.rtc.user_id
  } else if (rawUserId.startsWith('voiceChat_')) {
    role = 'assistant'
  } else if (rawUserId) {
    role = 'user'
  }

  return {
    ...candidate,
    user_id: resolvedUserId,
    role,
  }
}

export function buildTranscriptDedupeKey(candidate: Pick<TranscriptCandidate, 'text' | 'user_id' | 'definite' | 'paragraph' | 'source'>) {
  return [
    candidate.user_id || 'unknown',
    candidate.source,
    candidate.text.trim(),
    candidate.definite ? '1' : '0',
    candidate.paragraph ? '1' : '0',
  ].join('::')
}
