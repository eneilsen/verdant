# Verdant 🌱

Self-hosted control for Rain Bird irrigation controllers — with **unlimited schedules**,
manual zone control, and water-usage analytics. Runs on a Raspberry Pi (or any small
always-on machine) on your home network and talks to the controller over its local LNK
WiFi API. No cloud dependency, no account required to use your own instance.

Working name: **Verdant** (rename freely).

---

## Why this exists

Rain Bird controllers (ESP-TM2 and friends) only store **3 built-in programs** in firmware.
Verdant sidesteps that by driving the controller with **manual run commands** from a
scheduler that runs 24/7. Schedules live in Verdant's own database, not on the controller,
so you can have as many as you want.

## Architecture

```
┌────────────────────────────── Raspberry Pi (home LAN) ───────────────────────────────┐
│                                                                                       │
│   React UI  ──same-origin──▶  FastAPI backend  ──▶  Scheduler (run-queue, asyncio)    │
│  (eye candy)     /api/*         (REST API)              │                            │
│                                      │                    ▼                          │
│                                      ▼               Rainbird client                  │
│                                  SQLite DB           (pyrainbird, AES)                │
│                            (zones, schedules,               │                        │
│                             run history, usage)              ▼                        │
└───────────────────────────────────────────────────────┼─────────────────────────────┘
                                                          ▼
                                              ESP-TM2 controller (LAN)
```

- **Backend:** Python 3.13+ (required by `pyrainbird`), FastAPI, SQLModel + SQLite, plain
  `asyncio` tasks for polling/scheduling (no external job-queue dependency).
- **Controller comms:** `pyrainbird` (the library Home Assistant's Rain Bird integration
  uses) — plus a LAN discovery scanner for when the controller's IP drifts (DHCP).
- **Frontend:** React + Vite + Tailwind v4. In production the backend serves the built
  assets directly (same-origin, no separate frontend server, no CORS to configure).
- **Auth:** none yet. Since each instance is self-hosted per household (not shared
  multi-tenant), the plan is a single simple admin password rather than full OAuth —
  see Roadmap.
- **Access away from home:** Tailscale / VPN (no ports exposed to the internet).

### The one-zone-at-a-time constraint
The controller physically runs **one zone at a time** — sending a second start command
while one is running has undefined behavior across firmware, so Verdant never does it.
The scheduler owns an app-level **run-queue** instead: overlapping schedules queue up and
run sequentially, always explicitly stopping the current run before starting the next.

### The local-API zone-name gap
The controller's local LNK API reports **zone count**, not custom names or types — those
only exist in Rain Bird's cloud app, which Verdant deliberately doesn't talk to (keeping
everything local-only). Zones sync in as "Zone 1".."Zone N"; naming and typing them is a
manual (one-time) step.

---

## Roadmap

### Phase 1 — Foundation & manual control ✅
- [x] Connect to ESP-TM2, discover zones, read live irrigation state
- [x] Manual zone start (N minutes) / stop-all, with live countdown
- [x] Zone config: name, type, head count / drip line builder, flow rate
- [x] Persist run history (every actual run) — powers analytics + calibration
- [x] Settings page: connect, test, LAN discovery (survives DHCP drift)
- [ ] Simple local admin password (single-instance auth; see note above)

### Phase 2 — Scheduler ✅
- [x] Unlimited schedules (per-zone run times, run order)
- [x] Run-queue engine honoring one-zone-at-a-time
- [x] Recurrence: days-of-week, intervals, odd/even
- [x] Rain sensor / rain delay awareness (skip + log); seasonal adjust

### Phase 3 — Analytics & water usage ✅
- [x] Runtime → gallons estimation per zone/day, with a per-tree/line drip builder
- [x] Dashboard: totals, daily trend, per-zone breakdown
- [x] **Utility-bill calibration** — one global correction factor (single meter, so a
      per-zone factor isn't statistically meaningful); reinterprets history retroactively
- [x] Optional/toggleable (usage tracking is opt-in)

### Phase 4 — Distribution (in progress)
- [x] Production build served by the backend directly (no dev-server dependency)
- [x] Dockerfile + docker-compose for `docker compose up` deploys
- [ ] First-run onboarding wizard (connect → name zones → preferences)
- [ ] Simple local auth (see Phase 1 note)

---

## Water-usage model

```
gallons(zone, run) = flow_rate_gpm(zone) * runtime_minutes(run)
flow_rate_gpm(zone) = head_count * per_head_gpm      # spray / rotor
                    = zone_total_gph / 60            # drip -- built from a per-tree/
                                                      # line builder, or one manual number
```

Defaults come from zone type (`app/core/irrigation_defaults.py`), always overridable.

**Calibration:** every run stores its *raw* (uncalibrated) estimate. Given a utility bill's
metered gallons `G` for a period, we fit one global factor `k = G / sum(raw estimates in
that period)` and apply it to every zone. Because calibration is applied at read time, not
baked into stored history, recalibrating instantly reinterprets past numbers too — not just
future runs.

---

## Dev setup

Requires Python **3.13+** (pyrainbird's constraint) and Node 20+.

```bash
# backend
cd backend && python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt   # or requirements.txt for prod-only deps
cp env.example .env                    # fill in controller host/password, or leave
                                        # blank and use Settings' Discover button later
uvicorn app.main:app --reload

# frontend (separate terminal; proxies /api to the backend above)
cd frontend && npm install && npm run dev
```

Set `DEMO_MODE=true` in `.env` (or `DEMO_MODE=true` env var) to run against an in-memory
12-zone fake controller instead of real hardware.

## Deploy (Raspberry Pi, or any Docker host)

```bash
git clone <this repo> && cd verdant
cp env.example .env    # fill in SECRET_KEY, and controller host/password if known
docker compose up -d --build
```

Then open `http://<pi-ip>:8000`. If the controller's host/password weren't set in `.env`,
use Settings → **Discover on network** once the app is running.

The SQLite database persists in a named Docker volume (`verdant-data`), so `docker compose
up -d --build` to pick up updates never loses your zones, schedules, or run history.

**Why `network_mode: host` (not the default bridge networking):** this app's entire job
is finding and reaching devices on the LAN — the controller-discovery port scan, and
critically, reading the ARP table for Rain Bird's registered MAC vendor prefix (see
`app/rainbird/discovery.py`). Docker's default bridge mode puts the container on its own
isolated virtual network segment; outbound LAN connections mostly still work through
Docker's NAT, but the ARP table *inside* the container reflects that virtual segment, not
the Pi's real WiFi/Ethernet interface — so ARP-based detection would silently find
nothing. Host networking shares the Pi's real network stack directly. Linux only (the Pi
is Linux) — not needed on Docker Desktop for Mac/Windows, since dev doesn't run in Docker
there anyway.
