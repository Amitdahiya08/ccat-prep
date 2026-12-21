"""Start CCAT Prep: `uv run python -m ccatprep` (the start scripts do this).

Serves on http://127.0.0.1:4500 (CCATPREP_PORT overrides) and opens the browser
once the server answers, unless CCATPREP_NO_BROWSER=1.
"""
from __future__ import annotations

import json
import logging
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from . import __version__, config


def say(message: str) -> None:
    print(f"[ccat-prep] {message}", flush=True)


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        return sock.connect_ex(("127.0.0.1", port)) != 0


def is_ccatprep(url: str) -> bool:
    try:
        with urllib.request.urlopen(url + "/api/health", timeout=1.5) as r:
            return "version" in json.loads(r.read().decode("utf-8"))
    except (OSError, ValueError):
        return False


def open_browser_when_up(server: uvicorn.Server, url: str) -> None:
    for _ in range(300):
        if server.started:
            say(f"Opening {url} in your browser.")
            try:
                webbrowser.open(url)
            except Exception:  # noqa: BLE001
                say(f"Could not open a browser. Open {url} yourself.")
            return
        if server.should_exit:
            return
        time.sleep(0.1)


def main() -> int:
    port = config.port()
    url = f"http://127.0.0.1:{port}"
    no_browser = os.environ.get("CCATPREP_NO_BROWSER", "") not in ("", "0", "false", "no")

    if not port_free(port):
        if is_ccatprep(url):
            say(f"CCAT Prep is already running at {url}")
            if not no_browser:
                webbrowser.open(url)
            return 0
        say(f"Port {port} is already in use by another program, so CCAT Prep cannot start.")
        say(f"Close the other program, or use another port:  CCATPREP_PORT={port + 1} ./start.sh")
        return 1

    logging.basicConfig(level=logging.INFO, format="[ccat-prep] %(message)s")

    from .server import create_app

    server = uvicorn.Server(
        uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning", access_log=False, lifespan="on")
    )
    say(f"CCAT Prep {__version__} is starting at {url}")
    say(f"Your progress is saved in {config.db_path()}")
    if not no_browser:
        threading.Thread(target=open_browser_when_up, args=(server, url), daemon=True).start()
    say("Leave this window open while you study. Press Ctrl+C here to stop.")
    try:
        server.run()
    except KeyboardInterrupt:
        pass
    say("CCAT Prep stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
