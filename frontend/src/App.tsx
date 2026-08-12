import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from './api'
import { useMemberSocket } from './hooks/useMemberSocket'
import type {
  DisruptionCase,
  Itinerary,
  Member,
  Metrics,
  Scenario,
} from './types'

const MEMBER_ID = import.meta.env.VITE_MEMBER_ID ?? 'mem_demo_001'

function fmtTime(iso: string) {
  return new Date(iso).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function statusLabel(caseItem: DisruptionCase | null, monitoring: boolean) {
  if (!caseItem) return monitoring ? 'Monitoring live' : 'On track'
  if (caseItem.status === 'RESOLVED') return 'Rebooking confirmed'
  return 'Disruption detected'
}

function statusClass(caseItem: DisruptionCase | null) {
  if (!caseItem) return ''
  if (caseItem.status === 'RESOLVED') return 'resolved'
  return 'alert'
}

export default function App() {
  const [member, setMember] = useState<Member | null>(null)
  const [itinerary, setItinerary] = useState<Itinerary | null>(null)
  const [cases, setCases] = useState<DisruptionCase[]>([])
  const [scenarios, setScenarios] = useState<Scenario[]>([])
  const [metrics, setMetrics] = useState<Metrics | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const { lastEvent, connected, clearEvents } = useMemberSocket(MEMBER_ID)

  const refresh = useCallback(async () => {
    try {
      const [m, itin, d, s, met] = await Promise.all([
        api.member(),
        api.itinerary(),
        api.disruptions(),
        api.scenarios(),
        api.metrics(),
      ])
      setMember(m)
      setItinerary(itin)
      setCases(d)
      setScenarios(s)
      setMetrics(met)
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load')
    }
  }, [])

  useEffect(() => {
    void refresh()
  }, [refresh])

  useEffect(() => {
    if (!lastEvent) return
    const refreshTypes = new Set([
      'disruption.detected',
      'agent.thinking',
      'flight.rebooked',
      'hotel.updated',
      'notify.sent',
      'case.resolved',
    ])
    if (refreshTypes.has(lastEvent.type)) {
      void refresh()
    }
  }, [lastEvent, refresh])

  const activeCase = useMemo(() => cases[0] ?? null, [cases])

  const selectedOption = useMemo(() => {
    if (!activeCase?.selected_option_json) return null
    try {
      return JSON.parse(activeCase.selected_option_json) as Record<string, string | number>
    } catch {
      return null
    }
  }, [activeCase])

  const activeSegments = useMemo(
    () => (itinerary?.segments ?? []).filter((s) => s.is_active),
    [itinerary],
  )

  const tripLabel = itinerary
    ? `${itinerary.origin} → ${itinerary.destination}`
    : 'Loading itinerary…'

  async function onTrigger(id: string) {
    setBusy(true)
    try {
      await api.trigger(id)
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Trigger failed')
    } finally {
      setBusy(false)
    }
  }

  async function onReset() {
    setBusy(true)
    try {
      clearEvents()
      const itin = await api.reset()
      setItinerary(itin)
      setCases([])
      await refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Reset failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">
            Way<span>point</span>
          </div>
          <div className="brand-sub">Travel Concierge · Card Benefit</div>
        </div>
        <div className="live-pill">
          <span className={`live-dot ${connected ? '' : 'off'}`} />
          {connected ? 'Live' : 'Reconnecting'}
        </div>
      </header>

      <section className="hero">
        <div className="hero-copy">
          <div className="brand-mark" style={{ fontSize: 'clamp(2.8rem, 7vw, 4.6rem)' }}>
            Way<span>point</span>
          </div>
          <h1>{tripLabel}</h1>
          <p>
            Your Platinum travel benefit watches every segment in real time—and acts the
            moment a disruption appears.
          </p>
          <span className={`status-word ${statusClass(activeCase)}`}>
            {statusLabel(activeCase, connected)}
          </span>
          {member && (
            <p className="member-chip" style={{ marginTop: '1.5rem' }}>
              Card member <b>{member.name}</b> · {member.card_tier}
            </p>
          )}
        </div>
        <div className="hero-visual" aria-hidden>
          <div className="route-map">
            <div className="route-airports">
              <span>{itinerary?.origin ?? '—'}</span>
              <span>{itinerary?.destination ?? '—'}</span>
            </div>
            <div>
              <div className="route-line" />
              <div className="route-meta">
                Continuous flight monitoring
                <br />
                Autonomous rebooking within policy
              </div>
            </div>
          </div>
        </div>
      </section>

      {activeCase && activeCase.status !== 'RESOLVED' && (
        <div className="alert-banner">
          <strong>{activeCase.disruption_type.replaceAll('_', ' ')}</strong>
          <p>{activeCase.reason}</p>
        </div>
      )}

      <section className="section">
        <div className="section-head">
          <h2>Itinerary</h2>
          <span>{itinerary?.title ?? '…'}</span>
        </div>
        {!itinerary ? (
          <p className="empty">Loading…</p>
        ) : (
          <>
            <div className="segment-list">
              {itinerary.segments
                .slice()
                .sort((a, b) => Number(b.is_active) - Number(a.is_active) || a.sequence - b.sequence)
                .map((seg) => (
                  <div
                    key={seg.id}
                    className={`segment-row ${seg.is_active ? '' : 'inactive'}`}
                  >
                    <div>
                      <div className="seg-flight">
                        {seg.airline} {seg.flight_number}
                      </div>
                      <div className="seg-muted">{seg.cabin}</div>
                    </div>
                    <div>
                      <div>
                        {seg.origin} → {seg.destination}
                      </div>
                      <div className="seg-muted">{fmtTime(seg.departure_at)}</div>
                    </div>
                    <div className="seg-muted">
                      Arr {fmtTime(seg.arrival_at)}
                      {seg.confirmation ? ` · ${seg.confirmation}` : ''}
                    </div>
                    <div
                      className={`badge ${
                        seg.status === 'CANCELLED'
                          ? 'danger'
                          : seg.status === 'SCHEDULED'
                            ? 'ok'
                            : ''
                      }`}
                    >
                      {seg.status}
                      {seg.delay_minutes ? ` +${seg.delay_minutes}m` : ''}
                    </div>
                  </div>
                ))}
            </div>
            {itinerary.hotel && (
              <div className="hotel-block">
                <div>
                  <h3>{itinerary.hotel.name}</h3>
                  <div className="seg-muted">{itinerary.hotel.city}</div>
                </div>
                <div className="seg-muted">
                  Check-in {fmtTime(itinerary.hotel.check_in)}
                  <br />
                  Check-out {fmtTime(itinerary.hotel.check_out)}
                  <br />
                  Conf {itinerary.hotel.confirmation}
                </div>
              </div>
            )}
          </>
        )}
      </section>

      <section className="section">
        <div className="section-head">
          <h2>Concierge activity</h2>
          <span>{activeCase ? activeCase.status : 'Standing by'}</span>
        </div>
        {!activeCase ? (
          <p className="empty">
            No open disruption. Trigger a demo scenario below to watch Waypoint rebook in
            real time.
          </p>
        ) : (
          <>
            <ul className="timeline">
              <li>
                <span className="when">{fmtTime(activeCase.detected_at)}</span>
                <p className="what">
                  Detected {activeCase.disruption_type.replaceAll('_', ' ').toLowerCase()}
                  {activeCase.detection_latency_ms != null
                    ? ` in ${activeCase.detection_latency_ms}ms`
                    : ''}
                  . {activeCase.reason}
                </p>
              </li>
              {activeCase.actions.map((a) => (
                <li key={a.id}>
                  <span className="when">
                    {a.event_type} · {fmtTime(a.created_at)}
                  </span>
                  <p className="what">{a.message}</p>
                </li>
              ))}
            </ul>

            {selectedOption && selectedOption.flight_number && (
              <div className="rebook-summary">
                <h3>
                  {String(selectedOption.airline)} {String(selectedOption.flight_number)}
                </h3>
                <p className="seg-muted">
                  {String(selectedOption.origin)} → {String(selectedOption.destination)} ·{' '}
                  {fmtTime(String(selectedOption.departure_at))} · $
                  {Number(selectedOption.price).toFixed(0)}
                </p>
              </div>
            )}

            {activeCase.notifications.length > 0 && (
              <div className="section" style={{ marginTop: '1.75rem' }}>
                <div className="section-head">
                  <h2>Notifications</h2>
                  <span>App · Email · SMS</span>
                </div>
                <div className="notif-stack">
                  {activeCase.notifications.map((n) => (
                    <div key={n.id} className="notif-item">
                      <div className="channel">{n.channel}</div>
                      <strong>{n.title}</strong>
                      <p>{n.body}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </section>

      <section className="demo-panel">
        <h2>Demo controls</h2>
        <p>Presenter tools — inject a live disruption into the monitored itinerary.</p>
        <div className="demo-grid">
          {scenarios.map((s) => (
            <button
              key={s.id}
              className="demo-btn"
              disabled={busy || (activeCase != null && activeCase.status !== 'RESOLVED')}
              onClick={() => void onTrigger(s.id)}
            >
              <strong>{s.title}</strong>
              <span>{s.description}</span>
            </button>
          ))}
        </div>
        <div className="reset-row">
          <button className="reset-btn" disabled={busy} onClick={() => void onReset()}>
            Reset demo
          </button>
          <div className="metrics">
            {metrics && (
              <>
                Avg detect{' '}
                {metrics.detection_latency_ms_avg != null
                  ? `${Math.round(metrics.detection_latency_ms_avg)}ms`
                  : '—'}
                {' · '}
                Rebook rate{' '}
                {metrics.rebook_success_rate != null
                  ? `${Math.round(metrics.rebook_success_rate * 100)}%`
                  : '—'}
                {' · '}
                Steps{' '}
                {metrics.steps_to_confirm_avg != null
                  ? metrics.steps_to_confirm_avg.toFixed(1)
                  : '—'}
              </>
            )}
            {activeSegments.length > 0 && (
              <span>
                {' '}
                · {activeSegments.length} active segment
                {activeSegments.length === 1 ? '' : 's'}
              </span>
            )}
          </div>
        </div>
        {error && (
          <p className="empty" style={{ color: 'var(--danger)', marginTop: '1rem' }}>
            {error}
          </p>
        )}
      </section>
    </div>
  )
}
