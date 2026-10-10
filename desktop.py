"""Taswira as a desktop app: runs the Streamlit server and shows it in a native window.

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
RESOURCES = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
SERVE_FLAG = "--serve"

SPLASH = """
<html><body style="margin:0;height:100vh;display:flex;flex-direction:column;align-items:center;
justify-content:center;background:#0f766e;color:#fff;font-family:-apple-system,sans-serif">
<h1 style="margin:0;font-size:44px">Taswira</h1>
<p style="opacity:.85">Starting the photo finder…</p></body></html>
"""


def data_home() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Taswira"
    return Path.home() / ".taswira"


def serve(port: int) -> None:
    """Run the Streamlit server in this process (blocks)."""
    from streamlit.web import bootstrap

    flags = {
        "global.developmentMode": False,
        "server.headless": True,
        "server.address": "127.0.0.1",
        "server.port": port,
        "server.enableStaticServing": True,
        "server.fileWatcherType": "none",
        "server.maxUploadSize": 50,
        "browser.gatherUsageStats": False,
        "client.toolbarMode": "minimal",
        "theme.primaryColor": "#0f766e",
    }
    bootstrap.load_config_options(flags)
    bootstrap.run(str(RESOURCES / "app.py"), False, [], flags)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_until_up(url: str, server: subprocess.Popen, timeout: float = 180) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and server.poll() is None:
        try:
            with urllib.request.urlopen(f"{url}/_stcore/health", timeout=2) as response:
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
    server = subprocess.Popen([*command, SERVE_FLAG, str(port)], cwd=str(RESOURCES))

    window = webview.create_window("Taswira", html=SPLASH, width=1280, height=860, min_size=(720, 520))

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
