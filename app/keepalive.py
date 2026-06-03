"""
Internal keep-alive for Render free tier.

Once the service is running, a background thread pings the public URL
(RENDER_EXTERNAL_URL) every few minutes. That traffic counts as real HTTP
requests and resets Render's idle timer so the service stays warm.

Note: When fully asleep, the process is stopped — something external must
wake it once (UptimeRobot, cron-job.org, or a user visit). After that,
this thread prevents sleep from happening again.
"""

from __future__ import annotations

import logging
import os
import threading
import time
import urllib.error
import urllib.request

logger = logging.getLogger("keepalive")

_started = False
_lock = threading.Lock()
_last_user_ping = 0.0

DEFAULT_INTERVAL = 300  # 5 minutes — Render free tier sleeps after ~15 min idle


def _base_url() -> str | None:
    for key in ("RENDER_EXTERNAL_URL", "SITE_URL", "APP_URL"):
        val = (os.environ.get(key) or "").strip().rstrip("/")
        if val.startswith("http"):
            return val
    return None


def _ping_once(url: str, timeout: int = 60) -> bool:
    health = f"{url}/health"
    try:
        req = urllib.request.Request(health, method="GET", headers={"User-Agent": "SSC-PYQ-KeepAlive/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ok = resp.status == 200
            if ok:
                logger.info("Keep-alive ping OK → %s", health)
            return ok
    except urllib.error.HTTPError as exc:
        logger.warning("Keep-alive ping HTTP %s → %s", exc.code, health)
        return exc.code < 500
    except Exception as exc:
        logger.warning("Keep-alive ping failed → %s (%s)", health, exc)
        return False


def _ping_loop(base: str, interval: int) -> None:
    # Immediate ping on worker start (helps right after cold boot)
    time.sleep(5)
    while True:
        _ping_once(base)
        # Also hit homepage occasionally (some proxies only count root)
        if int(time.time()) % (interval * 2) < interval:
            try:
                req = urllib.request.Request(
                    base + "/",
                    method="GET",
                    headers={"User-Agent": "SSC-PYQ-KeepAlive/1.0"},
                )
                with urllib.request.urlopen(req, timeout=60):
                    pass
            except Exception:
                pass
        time.sleep(interval)


def start_keepalive() -> None:
    """Start background keep-alive thread once per process."""
    global _started

    if os.environ.get("KEEPALIVE_ENABLED", "true").lower() in ("0", "false", "no"):
        return

    base = _base_url()
    if not base:
        logger.info("Keep-alive disabled: set RENDER_EXTERNAL_URL or SITE_URL")
        return

    with _lock:
        if _started:
            return
        _started = True

    interval = int(os.environ.get("KEEPALIVE_INTERVAL_SECONDS", DEFAULT_INTERVAL))
    interval = max(120, min(interval, 600))  # clamp 2–10 min

    thread = threading.Thread(
        target=_ping_loop,
        args=(base, interval),
        name="render-keepalive",
        daemon=True,
    )
    thread.start()
    logger.info("Keep-alive started: ping %s every %ds", base, interval)


def ping_on_activity() -> None:
    """Debounced extra ping when users hit the site (belt and suspenders)."""
    global _last_user_ping

    base = _base_url()
    if not base:
        return

    now = time.time()
    if now - _last_user_ping < 120:
        return
    _last_user_ping = now

    threading.Thread(
        target=_ping_once,
        args=(base,),
        kwargs={"timeout": 30},
        daemon=True,
        name="keepalive-activity",
    ).start()
