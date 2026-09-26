"""LAN discovery for the Rain Bird controller.

The controller's IP can drift (DHCP, no router reservation) without warning,
so this scans the server's own /24 for a device that actually speaks the
Rain Bird local API, instead of making the user hunt for a new IP by hand.

Three complementary signals feed into one candidate set:
  1. A quick concurrent TCP port probe (80/443) across the subnet. Tuned
     deliberately gentle (see _PORT_CONCURRENCY) -- verified empirically
     that a genuinely reachable host got filtered by something (most
     likely endpoint-security software reacting to many-hosts-in-a-short-
     window traffic) at higher concurrency, and that pushing *harder*
     (more retries, more passes) made it measurably worse, not better.
  2. The OS's ARP/neighbor table, filtered for Rain Bird's own registered
     MAC vendor prefix (see _RAINBIRD_OUI_PREFIXES). This is read-only --
     zero new network connections -- so it cannot look like a scan to
     anything monitoring for one. It also benefits from phase 1's own
     connection attempts: ARP resolution is a basic layer-2 operation
     needed just to route a packet at all, which very likely still
     succeeds even when a security layer filters the TCP connection
     itself, so this can catch a host phase 1 misses.
  3. A real Rain Bird handshake attempt against the union of hosts phases
     1 and 2 found. Run concurrently *across hosts* -- the "one connection
     at a time" rule is per-device (enforced by RainbirdClient's own
     lock), so probing several different candidate hosts in parallel is
     fine.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import re
import socket
import subprocess
from dataclasses import dataclass

from pyrainbird.exceptions import RainbirdCertificateError, RainbirdConnectionError

from app.rainbird.client import (
    ControllerAuthError,
    ControllerError,
    ControllerUnavailableError,
    RainbirdClient,
)

_LOGGER = logging.getLogger(__name__)

_PORT_PROBE_TIMEOUT = 1.5  # generous enough that a momentarily-busy device
                            # (e.g. mid-request with another client) isn't
                            # falsely excluded -- was 0.4s, too tight for a
                            # single-connection-at-a-time embedded device
_PORT_PROBE_RETRIES = 2     # verified empirically that a host can be found
                            # on one full scan and missed on the next at
                            # identical settings -- non-deterministic
                            # interference (most likely endpoint-security
                            # software on a managed machine reacting to
                            # scan-like traffic). Important, counter-
                            # intuitive finding: pushing harder (4 retries +
                            # 2 full passes) measured *worse* (0/3 vs 2/3
                            # successful runs) than this more moderate
                            # setting -- consistent with adaptive detection
                            # escalating against sustained scanning rather
                            # than simple packet loss, where more retries
                            # would only help. Moderate + gentle (low
                            # concurrency, staggered starts) measurably
                            # outperformed aggressive here; leave it be
                            # rather than "fixing" it into a worse state.
_PORT_PROBE_RETRY_DELAY = 0.3
_HANDSHAKE_TIMEOUT = 20.0  # connect() now retries on "busy" (up to ~11s of backoff)
# Kept deliberately conservative. Verified empirically: at concurrency=128, a
# real, reachable host was missed on every single scan, no matter how
# generous the per-connection timeout/retries were -- but a fully serialized
# (concurrency=1) scan of the same subnet found it every time. The most
# likely cause is endpoint-security software (common on managed machines)
# throttling or silently dropping connections that match a "many hosts in a
# short window" port-scan pattern, while leaving normal single-target
# traffic untouched. 32 is the fastest value that still reliably found the
# host that concurrency=128 was consistently dropping (~40s for a /24 vs
# ~2-3s at 128, but correctness matters more than speed for an occasional,
# manually-triggered scan).
_PORT_CONCURRENCY = 32
_SCAN_START_STAGGER = 0.05  # stagger each connection's start by 50ms, so
                            # the actual initiation rate is smoothed too,
                            # not just the in-flight count (see _scan_ports)
_HANDSHAKE_CONCURRENCY = 4

# Interface name prefixes to exclude when guessing the LAN subnet: VPNs
# (Tailscale, generic tunnels), containers, loopback. A VPN can hijack the
# OS's notion of the "default route" (e.g. an exit node), which is exactly
# why we enumerate real interfaces instead of asking "what's my route to the
# internet".
_VIRTUAL_IFACE_PREFIXES = (
    "lo", "utun", "tailscale", "ts", "docker", "veth", "br-", "bridge",
    "tun", "tap", "zt", "ppp", "awdl", "llw", "anpi", "wg",
)
# Preferred physical-LAN interface name prefixes, in priority order, for
# picking among multiple real candidates (macOS: en*; Linux/Pi: eth*/wlan*).
_PREFERRED_IFACE_PREFIXES = ("en", "eth", "wlan", "wl", "eno", "enp")

# Rain Bird's own registered IEEE OUI (organizationally unique identifier) --
# any device with a MAC starting this way is genuine Rain Bird hardware,
# confirmed against a public vendor registry. There may be others; add here
# if a different Rain Bird model/module turns up with a different prefix.
_RAINBIRD_OUI_PREFIXES = ("4c:a1:61",)


def _normalize_mac(mac: str) -> str:
    """"4c:a1:61:3:cb:fc" -> "4c:a1:61:03:cb:fc" -- some tools omit the
    leading zero on single-digit octets, so prefix comparisons need this."""
    return ":".join(part.zfill(2) for part in mac.lower().split(":"))


def _read_arp_table() -> list[tuple[str, str]]:
    """Best-effort [(ip, normalized_mac), ...] from the OS's already-
    populated ARP/neighbor cache. Purely read-only -- issues no network
    traffic of its own, so it cannot look like scanning to anything
    watching for that pattern. Tries `ip neigh` (Linux/Pi) then `arp -a`
    (macOS/BSD); returns [] if neither is usable.
    """
    try:
        out = subprocess.run(
            ["ip", "neigh", "show"], capture_output=True, text=True, timeout=2
        )
        if out.returncode == 0 and out.stdout.strip():
            results = []
            for line in out.stdout.splitlines():
                # e.g. "192.168.1.222 dev eth0 lladdr 4c:a1:61:3:cb:fc REACHABLE"
                m = re.match(r"(\d+\.\d+\.\d+\.\d+)\s+.*lladdr\s+([0-9a-fA-F:]+)", line)
                if m:
                    results.append((m.group(1), _normalize_mac(m.group(2))))
            if results:
                return results
    except (OSError, subprocess.SubprocessError):
        pass

    try:
        # -n: numeric only, skip reverse-DNS hostname lookups. Without it,
        # `arp -a` tries to resolve a hostname for every cached entry and
        # can hang for seconds per entry with no local DNS for them --
        # verified directly: it *timed out* at 2s with a fuller ARP table,
        # then returned in 0.01s with -n added.
        out = subprocess.run(["arp", "-a", "-n"], capture_output=True, text=True, timeout=5)
        if out.returncode == 0:
            results = []
            for line in out.stdout.splitlines():
                # e.g. "? (192.168.1.222) at 4c:a1:61:3:cb:fc on en0 ifscope [ethernet]"
                m = re.match(r".*\((\d+\.\d+\.\d+\.\d+)\)\s+at\s+([0-9a-fA-F:]+)", line)
                if m:
                    results.append((m.group(1), _normalize_mac(m.group(2))))
            if results:
                return results
    except (OSError, subprocess.SubprocessError):
        pass

    return []


def _rainbird_arp_candidates() -> list[str]:
    """IPs whose ARP-cached MAC matches a known Rain Bird vendor prefix."""
    return [
        ip
        for ip, mac in _read_arp_table()
        if any(mac.startswith(prefix) for prefix in _RAINBIRD_OUI_PREFIXES)
    ]


@dataclass(frozen=True)
class DiscoveredController:
    host: str
    password_ok: bool
    # "connected"  -- password_ok, we're fully talking to it right now
    # "confirmed"  -- definitely Rain Bird (clean 403, or matched its MAC
    #                 vendor ID), even though this attempt didn't connect
    # "unlikely"   -- just some other device that answered on 80/443
    confidence: str = "unlikely"
    model_name: str | None = None
    max_zones: int | None = None
    error: str | None = None


def _hex_netmask_to_prefixlen(hexmask: str) -> int:
    return bin(int(hexmask, 16)).count("1")


def _iface_addresses() -> list[tuple[str, str]]:
    """Best-effort [(iface_name, "ip/prefixlen"), ...] for this host.

    Tries `ip` (Linux / Raspberry Pi OS) first, then `ifconfig` (macOS/BSD).
    Never raises — returns [] if neither command is usable, so the caller can
    fall back to something simpler.
    """
    try:
        out = subprocess.run(
            ["ip", "-4", "-o", "addr", "show"],
            capture_output=True, text=True, timeout=2,
        )
        if out.returncode == 0 and out.stdout.strip():
            results = []
            for line in out.stdout.splitlines():
                # e.g. "2: eth0    inet 192.168.1.32/24 brd ... scope global"
                m = re.match(r"\d+:\s+(\S+)\s+inet\s+(\d+\.\d+\.\d+\.\d+/\d+)", line)
                if m:
                    results.append((m.group(1), m.group(2)))
            if results:
                return results
    except (OSError, subprocess.SubprocessError):
        pass

    try:
        out = subprocess.run(["ifconfig"], capture_output=True, text=True, timeout=2)
        if out.returncode == 0:
            results = []
            iface: str | None = None
            for line in out.stdout.splitlines():
                if line and not line[0].isspace():
                    iface = line.split(":")[0].strip()
                elif iface and "inet " in line:
                    m = re.search(
                        r"inet (\d+\.\d+\.\d+\.\d+)(?:\s+netmask (0x[0-9a-fA-F]+))?", line
                    )
                    if m:
                        ip, hexmask = m.group(1), m.group(2)
                        prefixlen = _hex_netmask_to_prefixlen(hexmask) if hexmask else 24
                        results.append((iface, f"{ip}/{prefixlen}"))
            if results:
                return results
    except (OSError, subprocess.SubprocessError):
        pass

    return []


def _guess_via_socket() -> str:
    """Fallback when interface enumeration fails entirely: ask the OS which
    address it would use to reach the internet, and assume a /24 around it.
    Can be fooled by a VPN set as the default route — last resort only.
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    finally:
        s.close()
    return str(ipaddress.ip_network(f"{ip}/24", strict=False))


def guess_local_subnet() -> str:
    """Best-effort subnet for this machine's real LAN interface.

    Enumerates actual network interfaces and excludes VPN/tunnel/container
    ones (a VPN like Tailscale can otherwise hijack the OS's "default route"
    and get mistaken for the LAN — see _VIRTUAL_IFACE_PREFIXES).
    """
    candidates = [
        (name, cidr)
        for name, cidr in _iface_addresses()
        if not name.lower().startswith(_VIRTUAL_IFACE_PREFIXES)
    ]
    if not candidates:
        return _guess_via_socket()

    def rank(item: tuple[str, str]) -> int:
        name = item[0].lower()
        for i, prefix in enumerate(_PREFERRED_IFACE_PREFIXES):
            if name.startswith(prefix):
                return i
        return len(_PREFERRED_IFACE_PREFIXES)

    candidates.sort(key=rank)
    _, cidr = candidates[0]
    return str(ipaddress.ip_network(cidr, strict=False))


async def _port_open(host: str, port: int) -> bool:
    for attempt in range(_PORT_PROBE_RETRIES):
        try:
            _, writer = await asyncio.wait_for(
                asyncio.open_connection(host, port), _PORT_PROBE_TIMEOUT
            )
            writer.close()
            return True
        except Exception:
            if attempt < _PORT_PROBE_RETRIES - 1:
                await asyncio.sleep(_PORT_PROBE_RETRY_DELAY)
    return False


async def _scan_ports(subnet: str) -> list[str]:
    network = ipaddress.ip_network(subnet, strict=False)
    hosts = [str(h) for h in network.hosts()]
    sem = asyncio.Semaphore(_PORT_CONCURRENCY)

    async def check(h: str, start_delay: float) -> str | None:
        # Capping in-flight connections alone doesn't cap the *rate* new ones
        # start at: if a batch of hosts fails near-instantly (most closed
        # ports do), the next batch can still launch in the same tight burst
        # -- staggering each connection's start smooths that out too.
        await asyncio.sleep(start_delay)
        async with sem:
            if await _port_open(h, 443) or await _port_open(h, 80):
                return h
        return None

    tasks = [check(h, i * _SCAN_START_STAGGER) for i, h in enumerate(hosts)]
    results = await asyncio.gather(*tasks)
    return [h for h in results if h]


async def _try_handshake(
    host: str, password: str, *, known_rainbird: bool = False
) -> DiscoveredController | None:
    """Attempt the real Rain Bird protocol against one host.

    A clean auth rejection (wrong password, right device) still counts as
    "found a Rain Bird controller here" — it's the single most useful signal
    for pinpointing the IP even when the saved password is stale too.

    pyrainbird only special-cases two HTTP statuses: 403 (wrong password) and
    503 (busy). Any *other* status it gets back -- which some firmware uses
    even for a bad password, and which is also what a busy device can look
    like if its "busy" signal isn't literally 503 -- collapses into one
    generic exception indistinguishable, by type alone, from "nothing is
    there at all". Since phase 1 already proved a web server is listening on
    this host, getting *any* response back here is itself a real signal, so
    it's surfaced as a low-confidence candidate instead of silently dropped
    -- silent dropping is exactly how a real controller can go "missing"
    from results with zero diagnostic clue.

    `known_rainbird=True` (this host's MAC matched Rain Bird's own OUI in the
    ARP table -- see _rainbird_arp_candidates) means we already have
    independent, definitive proof of what this device is. Verified directly
    that this matters: a host phase 1's port probe *did* find got excluded
    right here anyway because phase 2's longer-lived handshake attempt hit a
    transient connection failure at that exact moment -- the same
    flakiness, just showing up at a different stage. A confirmed-by-MAC
    host is never excluded for that; only genuinely unidentified hosts are.
    """
    client = RainbirdClient(host, password)
    busy_msg = (
        "This is your Rain Bird controller, but it didn't respond in time -- "
        "likely busy with another request. Try again."
    )
    try:
        info = await asyncio.wait_for(client.connect(), _HANDSHAKE_TIMEOUT)
        return DiscoveredController(
            host=host,
            password_ok=True,
            confidence="connected",
            model_name=info.model_name,
            max_zones=info.max_zones,
        )
    except ControllerAuthError:
        return DiscoveredController(
            host=host,
            password_ok=False,
            confidence="confirmed",
            error="This is a Rain Bird controller, but the password didn't match.",
        )
    except ControllerUnavailableError as err:
        if isinstance(err.__cause__, (RainbirdConnectionError, RainbirdCertificateError)):
            if known_rainbird:
                return DiscoveredController(
                    host=host, password_ok=False, confidence="confirmed", error=busy_msg
                )
            return None  # genuinely couldn't connect/negotiate -- not Rain Bird, or offline
        if known_rainbird:
            return DiscoveredController(
                host=host, password_ok=False, confidence="confirmed", error=busy_msg
            )
        return DiscoveredController(
            host=host,
            password_ok=False,
            confidence="unlikely",
            error=f"Responded, but doesn't look like a Rain Bird controller ({err})",
        )
    except (ControllerError, asyncio.TimeoutError) as err:
        # e.g. a NACK, or our own timeout budget exhausted -- still a real
        # response/near-response worth showing, not a hard exclusion.
        if known_rainbird:
            return DiscoveredController(
                host=host, password_ok=False, confidence="confirmed", error=busy_msg
            )
        return DiscoveredController(
            host=host,
            password_ok=False,
            confidence="unlikely",
            error=f"Responded, but doesn't look like a Rain Bird controller ({err})",
        )
    finally:
        await client.close()


_SCAN_PASSES = 1  # deliberately NOT auto-multi-pass: doubling passes (plus
                  # more per-port retries) measured *worse* results in
                  # testing (0/3 successful runs vs 2/3 at this single-pass,
                  # moderate setting) -- consistent with adaptive detection
                  # escalating the more sustained scanning it sees.
                  # Repeatedly hammering the network from inside the app is
                  # also simply not a polite default. If a scan doesn't find
                  # the controller, the UI should let the user try again
                  # (a fresh manual click, spaced out) rather than the app
                  # silently retrying harder on its own.


async def discover(
    password: str, subnet: str | None = None
) -> tuple[str, list[DiscoveredController]]:
    """Scan for Rain Bird controllers. Returns (subnet_scanned, candidates)."""
    subnet = subnet or guess_local_subnet()
    network = ipaddress.ip_network(subnet, strict=False)

    web_hosts: set[str] = set()
    for pass_num in range(1, _SCAN_PASSES + 1):
        found = await _scan_ports(subnet)
        new = set(found) - web_hosts
        web_hosts |= new
        _LOGGER.info(
            "Discovery pass %d/%d: %d host(s) with 80/443 open (%d new)",
            pass_num, _SCAN_PASSES, len(found), len(new),
        )

    # Read-only ARP-vendor check, independent of the active probe above --
    # catches a host the TCP scan missed, at zero extra network-scan risk.
    arp_hits = [
        ip for ip in _rainbird_arp_candidates()
        if ipaddress.ip_address(ip) in network
    ]
    new_from_arp = set(arp_hits) - web_hosts
    if new_from_arp:
        _LOGGER.info(
            "Discovery: %d host(s) found via Rain Bird MAC vendor match in "
            "ARP table, missed by the port scan: %s",
            len(new_from_arp), sorted(new_from_arp),
        )
    web_hosts |= new_from_arp
    arp_confirmed = set(arp_hits)

    sem = asyncio.Semaphore(_HANDSHAKE_CONCURRENCY)

    async def attempt(h: str) -> DiscoveredController | None:
        async with sem:
            return await _try_handshake(h, password, known_rainbird=h in arp_confirmed)

    results = await asyncio.gather(*(attempt(h) for h in web_hosts))
    candidates = [r for r in results if r is not None]
    return subnet, candidates
