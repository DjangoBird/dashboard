import fnmatch
import ipaddress
import logging
import re
import socket
import time
import urllib.parse
import urllib.request

import psutil

_LOG = logging.getLogger(__name__)
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_USER_AGENT = "station-hud/0.1"


def is_excluded_interface(name: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(name, pat) for pat in patterns)


def extract_ip_from_text(text: str) -> str | None:
    stripped = text.strip()
    if stripped:
        try:
            return str(ipaddress.ip_address(stripped))
        except ValueError:
            pass
    for match in _IPV4_RE.findall(text):
        try:
            return str(ipaddress.ip_address(match))
        except ValueError:
            continue
    return None


class NetworkSpeedCollector:
    def __init__(self, exclude_patterns: list[str]) -> None:
        self._exclude = list(exclude_patterns)
        self._prev_rx: int | None = None
        self._prev_tx: int | None = None
        self._prev_ts: float | None = None
        self._prev_ifaces: tuple[str, ...] | None = None

    def _active_physical_ifaces(self) -> list[str]:
        try:
            stats = psutil.net_if_stats()
        except Exception:
            return []
        return [
            name for name, st in stats.items()
            if st.isup and not is_excluded_interface(name, self._exclude)
        ]

    def collect_lan_ip(self) -> tuple[str | None, str | None]:
        active = self._active_physical_ifaces()
        if not active:
            return None, None
        try:
            addrs = psutil.net_if_addrs()
        except Exception:
            return active[0], None
        for iface in active:
            for addr in addrs.get(iface, ()):
                if addr.family == socket.AF_INET and not addr.address.startswith("169.254."):
                    return iface, addr.address
        return active[0], None

    def collect_speed(self) -> dict:
        active = self._active_physical_ifaces()
        iface = active[0] if active else None
        try:
            counters = psutil.net_io_counters(pernic=True) or {}
        except Exception:
            return {"interface": iface, "rx_bps": 0.0, "tx_bps": 0.0}

        rx_total = sum(counters[n].bytes_recv for n in active if n in counters)
        tx_total = sum(counters[n].bytes_sent for n in active if n in counters)
        now = time.monotonic()

        cur_ifaces = tuple(sorted(active))
        rx_bps = 0.0
        tx_bps = 0.0
        if (
            self._prev_ts is not None
            and self._prev_rx is not None
            and self._prev_tx is not None
            and self._prev_ifaces == cur_ifaces
        ):
            dt = now - self._prev_ts
            if dt > 0:
                drx = rx_total - self._prev_rx
                dtx = tx_total - self._prev_tx
                rx_bps = round(drx / dt, 1) if drx >= 0 else 0.0
                tx_bps = round(dtx / dt, 1) if dtx >= 0 else 0.0

        self._prev_rx = rx_total
        self._prev_tx = tx_total
        self._prev_ts = now
        self._prev_ifaces = cur_ifaces
        return {"interface": iface, "rx_bps": rx_bps, "tx_bps": tx_bps}


def _fetch_url_text(url: str, timeout_s: float, opener: urllib.request.OpenerDirector) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with opener.open(req, timeout=timeout_s) as resp:
        return resp.read(2048).decode("utf-8", errors="ignore")


def _probe_urls(urls: list[str], timeout_s: float, opener: urllib.request.OpenerDirector) -> str | None:
    for url in urls:
        try:
            ip = extract_ip_from_text(_fetch_url_text(url, timeout_s, opener))
            if ip:
                return ip
        except Exception:
            continue
    return None


def collect_public_ips(
    direct_urls: list[str],
    proxy_urls: list[str],
    timeout_s: float = 3.0,
    proxy_url: str | None = None,
) -> dict:
    # shortcut: stdlib urllib only supports http/https proxies; upgrade to PySocks if socks5 is ever needed
    direct_opener = urllib.request.build_opener()
    proxy_opener = direct_opener
    if proxy_url:
        if proxy_url.startswith(("http://", "https://")):
            direct_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            proxy_opener = urllib.request.build_opener(
                urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url})
            )
        else:
            scheme = urllib.parse.urlsplit(proxy_url).scheme or "unknown"
            _LOG.warning("Unsupported proxy_url scheme %r (expected http or https)", scheme)

    return {
        "direct_ip": _probe_urls(direct_urls, timeout_s, direct_opener),
        "proxy_ip": _probe_urls(proxy_urls, timeout_s, proxy_opener),
        "ip_updated_at": time.time(),
    }
