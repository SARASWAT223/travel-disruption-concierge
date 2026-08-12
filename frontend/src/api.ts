import type {
  DisruptionCase,
  Itinerary,
  Member,
  Metrics,
  Scenario,
} from './types'

const API_BASE = import.meta.env.VITE_API_BASE ?? 'http://127.0.0.1:8000/api'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  })
  if (!res.ok) {
    const text = await res.text()
    throw new Error(text || res.statusText)
  }
  return res.json() as Promise<T>
}

export const api = {
  member: () => request<Member>('/member/me'),
  itinerary: () => request<Itinerary>('/itinerary'),
  disruptions: () => request<DisruptionCase[]>('/disruptions'),
  case: (id: string) => request<DisruptionCase>(`/cases/${id}`),
  scenarios: () => request<Scenario[]>('/demo/scenarios'),
  trigger: (id: string) =>
    request<{ message: string }>(`/demo/scenarios/${id}/trigger`, { method: 'POST' }),
  reset: () => request<Itinerary>('/demo/reset', { method: 'POST' }),
  metrics: () => request<Metrics>('/metrics'),
}

export function wsUrl(memberId: string): string {
  const base = import.meta.env.VITE_WS_BASE ?? 'ws://127.0.0.1:8000'
  return `${base}/ws/member/${memberId}`
}
