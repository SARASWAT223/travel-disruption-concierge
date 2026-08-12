export type Member = {
  id: string
  name: string
  email: string
  phone: string
  card_tier: string
}

export type FlightSegment = {
  id: string
  sequence: number
  airline: string
  flight_number: string
  origin: string
  destination: string
  departure_at: string
  arrival_at: string
  cabin: string
  status: string
  delay_minutes: number
  fare: number
  confirmation: string
  is_active: boolean
}

export type Hotel = {
  id: string
  name: string
  city: string
  check_in: string
  check_out: string
  confirmation: string
  nightly_rate: number
  notes: string
}

export type Itinerary = {
  id: string
  title: string
  origin: string
  destination: string
  status: string
  segments: FlightSegment[]
  hotel: Hotel | null
}

export type AgentAction = {
  id: number
  event_type: string
  message: string
  payload_json?: string | null
  created_at: string
}

export type AppNotification = {
  id: number
  channel: string
  title: string
  body: string
  created_at: string
  case_id?: string | null
}

export type DisruptionCase = {
  id: string
  itinerary_id: string
  disruption_type: string
  severity: string
  reason: string
  status: string
  affected_segment_id?: string | null
  selected_option_json?: string | null
  detected_at: string
  resolved_at?: string | null
  detection_latency_ms?: number | null
  actions: AgentAction[]
  notifications: AppNotification[]
}

export type Scenario = {
  id: string
  title: string
  description: string
  flight_number: string
}

export type WsEvent = {
  type: string
  payload: Record<string, unknown>
  ts: string
}

export type Metrics = {
  detection_latency_ms_avg: number | null
  rebook_success_rate: number | null
  steps_to_confirm_avg: number | null
  totals: Record<string, unknown>
}
