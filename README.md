# Verdant 🌱

Self-hosted control for Rain Bird irrigation controllers — with **unlimited schedules**,
manual zone control, and water-usage analytics. Runs on a Raspberry Pi on your home network
and talks to the controller over its local LNK WiFi API.

Working name: **Verdant** (rename freely).

---

## Why this exists

Rain Bird controllers (ESP-TM2 and friends) only store **3 built-in programs** in firmware.
Verdant sidesteps that by disabling the controller's programs entirely and driving it with
**manual run commands** from a scheduler that runs 24/7 on the Pi. Schedules live in Verdant's
database, not on the controller, so you can have as many as you want.

## Architecture

```
┌─────────────────────────────── Raspberry Pi (home LAN) ───────────────────────────────┐
│                                                                                        │
│   React UI  ──HTTP──▶  FastAPI backend  ──▶  Scheduler (run-queue)  ──▶  Rainbird       │
│  (eye candy)          (auth, REST API)       (APScheduler)              client          │
│                              │                                            │             │
│                              ▼                                            ▼             │
│                          SQLite DB                              LNK WiFi local API      │
│                    (zones, schedules,                            (pyrainbird, AES)      │
│                     run history, usage)                                   │             │
└───────────────────────────────────────────────────────────────────────┼──────────────┘
                                                                          ▼
                                                              ESP-TM2 controller (LAN)
```

- **Backend:** Python 3.11+, FastAPI, SQLModel/SQLAlchemy + SQLite, APScheduler.
- **Controller comms:** `pyrainbird` (the library Home Assistant's Rain Bird integration uses).
- **Frontend:** React + Vite + Tailwind. Polished, animated, mobile-friendly.
- **Auth:** Google & Apple OAuth (OpenID Connect).
- **Access away from home:** Tailscale / VPN (no ports exposed to the internet).

### The one-zone-at-a-time constraint
The controller physically runs **one zone at a time**. The scheduler therefore owns a
**run-queue**: overlapping schedules queue up and run sequentially. This is central to the
design, not an afterthought.

---

## Roadmap

### Phase 1 — Foundation & manual control  ◀ current
- [ ] Connect to ESP-TM2, discover zones, read live irrigation state
- [ ] Manual zone start (N minutes) / stop-all, with live countdown
- [ ] Zone config: name, type, head count (industry-standard defaults), flow rate
- [ ] Persist run history (every actual run) — needed for analytics + calibration
- [ ] Google / Apple sign-in

### Phase 2 — Scheduler
- [ ] Unlimited schedules (per-zone run times)
- [ ] Run-queue engine honoring one-zone-at-a-time
- [ ] Recurrence: days-of-week, intervals, odd/even
- [ ] Rain sensor / rain delay awareness; seasonal adjust
- [ ] Disable controller's built-in programs on setup

### Phase 3 — Analytics & water usage
- [ ] Runtime → gallons estimation per zone/day/month
- [ ] Dashboards with charts
- [ ] **Utility-bill calibration** — solve per-zone correction factor from a bill period
- [ ] Optional/toggleable (usage tracking is opt-in)

---

## Water-usage model

```
gallons(zone, run) = flow_rate_gpm(zone) * runtime_minutes(run)
flow_rate_gpm(zone) = head_count * per_head_gpm      # spray / rotor
                    = zone_total_gph / 60            # drip (garden/orchard)
```

Defaults come from zone type (see `app/core/irrigation_defaults.py`) and are always overridable.

**Calibration:** given a bill period's metered gallons `G` and Verdant's logged runtime per zone
in that window, we fit a correction factor `k` so `sum(estimated) * k ≈ G` (globally, or
per-zone if multiple bills give enough signal). Estimates then track your real meter.

---

## Dev setup (filled in as we build)

```bash
# backend
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload

# frontend
cd frontend && npm install && npm run dev
```

## Deploy (Raspberry Pi) — Phase 1 wrap-up
Docker Compose (backend + frontend + SQLite volume), auto-start on boot. TBD.
