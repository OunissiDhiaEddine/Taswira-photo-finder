"""Taswira as a desktop app: runs the local server and shows it in a native window.

python desktop.py
"""

from __future__ import annotations

import multiprocessing
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

FROZEN = getattr(sys, "frozen", False)
SERVE_FLAG = "--serve"

SPLASH = """
<html><body style="margin:0;height:100vh;display:flex;flex-direction:column;align-items:center;
justify-content:center;background:#0c0e0f;color:#eef1f1;font-family:'New York',ui-serif,Georgia,serif">
<h1 style="margin:0;font-size:44px;font-weight:600;letter-spacing:-.02em">Taswira</h1>
<p style="color:#98a2a6;font-family:-apple-system,sans-serif">Starting…</p></body></html>
"""


def data_home() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Taswira"
    return Path.home() / ".taswira"


def serve(port: int) -> None:
    """Run the local web server in this process (blocks)."""
    import uvicorn

    from taswira.server import create_app

    uvicorn.run(create_app(), host="127.0.0.1", port=port, log_level="warning")


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_until_up(url: str, server: subprocess.Popen, timeout: float = 180) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and server.poll() is None:
        try:
            with urllib.request.urlopen(f"{url}/api/status", timeout=2) as response:
                if response.status == 200:
                    return True
        except OSError:
            time.sleep(0.3)
    return False


def main() -> None:
    if SERVE_FLAG in sys.argv:
        serve(int(sys.argv[sys.argv.index(SERVE_FLAG) + 1]))
        return

    import webview

    if FROZEN:
        home = data_home()
        home.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("TASWIRA_HOME", str(home))

    port = free_port()
    url = f"http://127.0.0.1:{port}"
    command = [sys.executable] if FROZEN else [sys.executable, str(Path(__file__).resolve())]
    server = subprocess.Popen([*command, SERVE_FLAG, str(port)])

    window = webview.create_window(
        "Taswira", html=SPLASH, width=1320, height=880, min_size=(420, 520), background_color="#0c0e0f"
    )

    def boot() -> None:
        if wait_until_up(url, server):
            window.load_url(url)
        else:
            window.load_html("<h2 style='font-family:sans-serif;padding:40px'>Taswira could not start.</h2>")

    try:
        webview.start(boot)
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
