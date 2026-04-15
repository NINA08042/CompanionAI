import type { AvatarProfile, AvatarStatus, StartAvatarSessionResponse } from './types'


async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    credentials: 'include',
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
  })

  const data = (await response.json().catch(() => ({}))) as T & { error?: string }
  if (!response.ok) {
    throw new Error((data as { error?: string }).error || `Request failed: ${response.status}`)
  }
  return data
}

export function getAvatarStatus() {
  return request<AvatarStatus>('/api/avatar/status')
}

export async function getAvatarProfiles() {
  const response = await request<{ profiles: AvatarProfile[] }>('/api/avatar/profiles')
  return response.profiles
}

export function startAvatarSession(conversationId: string, profileId: string) {
  return request<StartAvatarSessionResponse>('/api/avatar/sessions/start', {
    method: 'POST',
    body: JSON.stringify({
      conversation_id: conversationId,
      profile_id: profileId,
    }),
  })
}

export function sendAvatarSessionText(sessionId: string, text: string) {
  return request<{ ok: boolean; assistant_text?: string }>(`/api/avatar/sessions/${sessionId}/text`, {
    method: 'POST',
    body: JSON.stringify({ text }),
  })
}

export function interruptAvatarSession(sessionId: string) {
  return request<{ success: boolean }>(`/api/avatar/sessions/${sessionId}/interrupt`, {
    method: 'POST',
    body: JSON.stringify({}),
  })
}

export function stopAvatarSession(sessionId: string) {
  return request<{ success: boolean }>(`/api/avatar/sessions/${sessionId}/stop`, {
    method: 'POST',
    body: JSON.stringify({}),
  })
}

export function ingestAvatarEvent(
  sessionId: string,
  payload: {
    type: string
    dedupe_key?: string
    payload: Record<string, unknown>
  },
) {
  return request<{ success: boolean; sequence: number; deduped?: boolean }>(
    `/api/avatar/sessions/${sessionId}/events/ingest`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
  )
}
