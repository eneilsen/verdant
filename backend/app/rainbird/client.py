"""Async wrapper around pyrainbird for talking to the ESP-TM2 over the LAN.

Design notes baked in from the Rain Bird local-API behavior:

  * The controller talks to ONE client at a time and returns HTTP 503 (busy)
    under load. The ESP-TM2 does NOT get pyrainbird's automatic retry wrapper,
    so we serialize every call with a lock and retry-on-busy ourselves.
  * The controller physically runs ONE zone at a time. Switching zones means
    stop -> start; there is no reliable on-device queue. Verdant's scheduler
    owns the run-queue instead (see app/scheduler/).
  * `min_delay=0.1` enables pyrainbird's built-in 100 ms request pacing.

This wrapper exposes a small, intention-revealing surface to the rest of the
app and keeps pyrainbird's dataclasses from leaking upward.

Requires: pyrainbird >= 6.5.0  (Python >= 3.13).
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

import aiohttp
from pyrainbird import async_client
from pyrainbird.exceptions import (
    RainbirdApiException,
    RainbirdAuthException,
    RainbirdDeviceBusyException,
    RainbirdDeviceNackError,
)

_LOGGER = logging.getLogger(__name__)

# pyrainbird's own inter-request pacing (seconds). 100 ms is the library default
# for local controllers; keep it on for a polling app.
_MIN_DELAY = 0.1

# Our own retry-on-busy policy, since the TM2 doesn't get the library's retry.
_BUSY_ATTEMPTS = 5
_BUSY_BACKOFF_BASE = 0.75  # seconds; grows linearly per attempt


class ControllerError(Exception):
    """Base class for controller problems surfaced to the app layer."""


class ControllerAuthError(ControllerError):
    """Bad device password / 403."""


class ControllerUnavailableError(ControllerError):
    """Network problem, or busy after all retries."""


class ControllerNackError(ControllerError):
    """The device NACK'd a command (often: command unsupported on this firmware)."""


@dataclass(frozen=True)
class ControllerInfo:
    model_name: str
    model_code: str
    max_zones: int
    max_programs: int
    supports_water_budget: bool


@dataclass(frozen=True)
class BuiltinZoneDuration:
    zone: int  # 1-based, matches Verdant's own zone numbering
    minutes: int


@dataclass(frozen=True)
class BuiltinProgram:
    """One of the controller's own on-board programs (A/B/C on the ESP-TM2)."""

    program: int  # 0-based index as pyrainbird reports it
    name: str  # "Program A"
    configured: bool  # has at least one start time and one zone duration
    frequency: str  # "custom" | "cyclic" | "odd" | "even"
    days_of_week: list[str]  # ["mon","wed","fri"] -- only set for "custom"
    interval_days: int | None  # only set for "cyclic"
    starts: list[str]  # ["06:00", "18:30"]
    zone_durations: list[BuiltinZoneDuration]
    total_minutes: int


@dataclass(frozen=True)
class ControllerStatus:
    """A snapshot of 'what is happening right now'."""

    is_irrigating: bool
    active_zone: int | None          # 1-based zone number, or None if idle
    remaining_seconds: int           # remaining runtime for the active zone
    rain_sensor_active: bool
    rain_delay_days: int
    seasonal_adjust: int             # water-budget %, 0-based per firmware


class RainbirdClient:
    """Serialized, retry-aware client for a single ESP-TM2 controller.

    Owns its own aiohttp session. Use as an async context manager, or call
    `connect()` / `close()` explicitly. All public methods are safe to call
    from concurrent tasks: an internal lock guarantees one request in flight.
    """

    def __init__(self, host: str, password: str) -> None:
        self._host = host
        self._password = password
        self._session: aiohttp.ClientSession | None = None
        self._controller: async_client.AsyncRainbirdController | None = None
        self._lock = asyncio.Lock()
        self._info: ControllerInfo | None = None

    async def __aenter__(self) -> "RainbirdClient":
        await self.connect()
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    async def connect(self) -> ControllerInfo:
        """Open the session and probe the controller. Returns basic info.

        `create_controller` auto-discovers HTTPS (LNK2) then HTTP (LNK1) and
        validates the password by fetching model/version.
        """
        if self._session is None:
            self._session = aiohttp.ClientSession()

        model = None
        last_busy: Exception | None = None
        for attempt in range(1, _BUSY_ATTEMPTS + 1):
            try:
                self._controller = await async_client.create_controller(
                    self._session, self._host, self._password, min_delay=_MIN_DELAY
                )
                model = await self._controller.get_model_and_version()
                break
            except RainbirdDeviceBusyException as err:
                # Unlike _call(), nothing was retrying busy here before --
                # a real controller mid-request with another client (our own
                # poll loop, the Rain Bird app, a discovery scan) would get
                # misread as "not a Rain Bird device" and silently dropped.
                last_busy = err
                delay = _BUSY_BACKOFF_BASE * attempt
                _LOGGER.debug(
                    "Controller busy while connecting (attempt %d/%d), retrying in %.2fs",
                    attempt, _BUSY_ATTEMPTS, delay,
                )
                await asyncio.sleep(delay)
            except RainbirdAuthException as err:
                await self.close()
                raise ControllerAuthError("Bad device password") from err
            except (RainbirdApiException, aiohttp.ClientError, OSError) as err:
                await self.close()
                raise ControllerUnavailableError(str(err)) from err
            except Exception as err:
                # pyrainbird can raise raw, untyped errors (e.g. AES padding
                # ValueErrors) when whatever's at this host/port isn't
                # actually a Rain Bird device and returns a body it can't
                # decrypt/parse. connect() must never let anything escape
                # uncaught -- callers like discovery probe arbitrary hosts.
                await self.close()
                raise ControllerUnavailableError(f"Unexpected error: {err}") from err
        if model is None:
            await self.close()
            raise ControllerUnavailableError(
                f"Controller busy after {_BUSY_ATTEMPTS} attempts"
            ) from last_busy

        mi = model.model_info
        self._info = ControllerInfo(
            model_name=model.model_name,
            model_code=model.model_code,
            max_zones=mi.max_stations,
            max_programs=mi.max_programs,
            supports_water_budget=mi.supports_water_budget,
        )
        _LOGGER.info(
            "Connected to %s (%d zones, %d programs)",
            self._info.model_name, self._info.max_zones, self._info.max_programs,
        )
        return self._info

    async def close(self) -> None:
        if self._session is not None:
            await self._session.close()
        self._session = None
        self._controller = None

    @property
    def info(self) -> ControllerInfo:
        if self._info is None:
            raise ControllerError("Not connected; call connect() first")
        return self._info

    # -- request plumbing ---------------------------------------------------

    async def _call(self, coro_factory):
        """Run one controller coroutine under the lock, retrying on busy.

        `coro_factory` is a zero-arg callable returning a fresh coroutine, so
        we can re-invoke it on each retry.
        """
        if self._controller is None:
            raise ControllerError("Not connected; call connect() first")

        async with self._lock:
            last_err: Exception | None = None
            for attempt in range(1, _BUSY_ATTEMPTS + 1):
                try:
                    return await coro_factory()
                except RainbirdDeviceBusyException as err:
                    last_err = err
                    delay = _BUSY_BACKOFF_BASE * attempt
                    _LOGGER.debug(
                        "Controller busy (attempt %d/%d), retrying in %.2fs",
                        attempt, _BUSY_ATTEMPTS, delay,
                    )
                    await asyncio.sleep(delay)
                except RainbirdAuthException as err:
                    raise ControllerAuthError("Bad device password") from err
                except RainbirdDeviceNackError as err:
                    # Command not supported / rejected by this firmware. Not a
                    # connectivity problem, so callers can choose to fall back.
                    raise ControllerNackError(str(err)) from err
                except (RainbirdApiException, aiohttp.ClientError, OSError) as err:
                    raise ControllerUnavailableError(str(err)) from err
                except Exception as err:  # see connect() for why this exists
                    raise ControllerUnavailableError(f"Unexpected error: {err}") from err
            raise ControllerUnavailableError(
                f"Controller busy after {_BUSY_ATTEMPTS} attempts"
            ) from last_err

    # -- reads --------------------------------------------------------------

    async def available_zones(self) -> list[int]:
        stations = await self._call(lambda: self._controller.get_available_stations())
        return sorted(stations.active_set)

    async def status(self) -> ControllerStatus:
        """One consolidated snapshot for the live UI / scheduler.

        Prefers the rich combined-state call, but some ESP-TM2 firmwares NACK
        it, so we fall back to per-zone reads. `remaining_seconds` is only
        available from the combined call; when we fall back it's 0, and the
        app derives remaining time from its own run log instead.
        """
        active_zone: int | None = None
        is_irrigating = False
        remaining = 0
        seasonal = 0
        rain_delay = 0

        try:
            state = await self._call(
                lambda: self._controller.get_combined_controller_state()
            )
            active_zone = state.active_station or None
            is_irrigating = bool(state.irrigation_state)
            remaining = int(state.remaining_runtime or 0)
            seasonal = int(state.seasonal_adjust or 0)
            rain_delay = int(state.delay_setting or 0)
        except ControllerNackError:
            # Firmware doesn't support the combined call: compose from parts.
            states = await self._call(lambda: self._controller.get_zone_states())
            active = sorted(states.active_set)
            active_zone = active[0] if active else None
            is_irrigating = bool(active)
            rain_delay = await self._safe_int(
                lambda: self._controller.get_rain_delay()
            )

        rain_sensor = bool(
            await self._safe_int(lambda: self._controller.get_rain_sensor_state())
        )
        return ControllerStatus(
            is_irrigating=is_irrigating,
            active_zone=active_zone,
            remaining_seconds=remaining,
            rain_sensor_active=rain_sensor,
            rain_delay_days=rain_delay,
            seasonal_adjust=seasonal,
        )

    async def _safe_int(self, coro_factory) -> int:
        """Run a read that may be unsupported; return 0 on NACK instead of failing."""
        try:
            return int(await self._call(coro_factory) or 0)
        except ControllerNackError:
            return 0

    async def running_zones(self) -> list[int]:
        states = await self._call(lambda: self._controller.get_zone_states())
        return sorted(states.active_set)

    # -- writes / control ---------------------------------------------------

    async def start_zone(self, zone: int, minutes: int) -> None:
        """Manually run one zone for `minutes`. Whole-number minutes only."""
        if minutes <= 0:
            raise ValueError("minutes must be positive")
        await self._call(lambda: self._controller.irrigate_zone(zone, minutes))

    async def stop_all(self) -> None:
        await self._call(lambda: self._controller.stop_irrigation())

    async def set_rain_delay(self, days: int) -> None:
        await self._call(lambda: self._controller.set_rain_delay(max(0, days)))

    # -- importing existing on-controller schedules -------------------------

    async def read_builtin_schedule(self) -> list[BuiltinProgram]:
        """Read the controller's own A/B/C programs, straight off the device.

        Heavy call (many serial commands) -- only for on-demand viewing,
        never polled. Converts pyrainbird's `Schedule`/`Program` dataclasses
        into our own small shapes so they don't leak upward.
        """
        schedule = await self._call(lambda: self._controller.get_schedule())
        programs: list[BuiltinProgram] = []
        for p in schedule.programs:
            starts = sorted(p.starts)
            durations = [
                BuiltinZoneDuration(zone=zd.zone + 1, minutes=int(zd.duration.total_seconds() // 60))
                for zd in p.durations
                if zd.duration.total_seconds() > 0
            ]
            days = sorted(p.days_of_week, key=lambda d: (d.value - 1) % 7)
            programs.append(
                BuiltinProgram(
                    program=p.program,
                    name=f"Program {chr(ord('A') + p.program)}",
                    configured=bool(starts) and bool(durations),
                    frequency=p.frequency.name.lower(),
                    days_of_week=[d.name[:3].lower() for d in days],
                    interval_days=p.period,
                    starts=[t.strftime("%H:%M") for t in starts],
                    zone_durations=durations,
                    total_minutes=int(p.duration.total_seconds() // 60),
                )
            )
        return programs
