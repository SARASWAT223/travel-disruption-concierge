# Autonomous Travel-Disruption Concierge (Waypoint)

Hackathon demo of a card-member travel benefit that **detects flight disruptions in real time** and **autonomously rebooks flights + hotels**, then notifies the member—without waiting for manual action.

## Stack

- **Frontend:** React + Vite + TypeScript
- **Backend:** FastAPI + SQLAlchemy (SQLite) + WebSockets
- **Agent:** Tool-orchestrated concierge (search → score/policy → book → hotel → notify)
- **Travel data:** Mock providers by default; **Amadeus sandbox** when credentials are set

## Quick start

### Backend

```bash
cd backend
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS/Linux
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

API docs: http://127.0.0.1:8000/docs

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://127.0.0.1:5173

### Optional Amadeus sandbox

Copy `backend/.env.example` to `backend/.env` and set:

```
AMADEUS_CLIENT_ID=your_id
AMADEUS_CLIENT_SECRET=your_secret
```

Flight search will prefer Amadeus when auth succeeds; demo scenario injections still use the mock status channel so the live disruption story remains deterministic.

## Demo script (judges)

1. Open the Waypoint UI — itinerary JFK→LHR→CDG + Paris hotel, status **Monitoring live**.
2. Under **Demo controls**, click **Flight cancellation**.
3. Within a few seconds: disruption alert → agent evaluates alternatives → auto-rebooks within policy → hotel dates adjusted → app/email/SMS notifications.
4. Click **Reset demo**, then try **Missed connection** or **Long delay**.

## Key API routes

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/api/member/me` | Demo card member |
| GET | `/api/itinerary` | Active trip |
| GET | `/api/disruptions` | Disruption cases |
| POST | `/api/demo/scenarios/{id}/trigger` | `cancellation` \| `missed_connection` \| `long_delay` |
| POST | `/api/demo/reset` | Reseed clean itinerary |
| GET | `/api/metrics` | Detection latency, rebook rate, steps |
| WS | `/ws/member/{member_id}` | Live agent events |

Default member id: `mem_demo_001`

## How detection works

The monitor polls active segments (~2s). Rules:

- **CANCELLED** → critical case
- **DELAY ≥ 180m** → long delay case
- **Inbound delay** such that connection buffer &lt; MCT (60m) → missed connection
- **DIVERSION** → high severity case

## How rebooking works

1. Search alternatives (Amadeus or mock)
2. Score by arrival delay, duration, fare delta, connection risk, alliance preference
3. Enforce policy: max fare delta ($850), cabin floor (Business), max layover (6h)
4. Auto-book best in-policy option, shift hotel check-in to the new arrival day, notify on app/email/SMS

## Tests

```bash
cd backend
.venv\Scripts\activate
pytest -q
```

## Project layout

```
backend/app/
  agent/concierge.py      # Autonomous rebooking agent
  services/monitor.py     # Live disruption polling
  services/detection.py   # Detection rules
  services/policy.py      # Scoring + policy limits
  providers/              # Mock + Amadeus adapters
  demo/                   # Seed itinerary + scenarios
frontend/src/             # Waypoint member UI
```
