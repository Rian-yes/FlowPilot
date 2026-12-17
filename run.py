#!/usr/bin/env python3
"""
FlowPilot Unified Application Runner
====================================
Launches the FastAPI backend and serves the integrated SPA frontend dashboard
with automatic virtual environment re-execution, directory initialization,
and browser launch.

Usage:
    python run.py [--port 8080] [--host 127.0.0.1] [--reload] [--no-browser]
"""

import argparse
import asyncio
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

# Resolve base directories
ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"
VENV_DIR = ROOT_DIR / ".venv"

# Ensure backend directory is in Python module search path
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
os.environ["PYTHONPATH"] = str(BACKEND_DIR)


def ensure_virtualenv():
    """If running in global python but local .venv exists, re-exec inside .venv."""
    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    venv_python = (
        VENV_DIR / "Scripts" / "python.exe"
        if os.name == "nt"
        else VENV_DIR / "bin" / "python"
    )

    if not in_venv and venv_python.is_file():
        # Avoid infinite re-exec loop
        if os.environ.get("_FLOWPILOT_REEXEC") != "1":
            os.environ["_FLOWPILOT_REEXEC"] = "1"
            import subprocess
            cmd = [str(venv_python), str(Path(__file__).resolve())] + sys.argv[1:]
            try:
                sys.exit(subprocess.call(cmd))
            except KeyboardInterrupt:
                sys.exit(0)


def check_port_available(host: str, port: int) -> bool:
    """Checks whether the specified port is open for binding."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def find_available_port(host: str, start_port: int, max_attempts: int = 10) -> int:
    """Finds an available port starting from start_port."""
    for p in range(start_port, start_port + max_attempts):
        if check_port_available(host, p):
            return p
    return start_port


def print_banner(host: str, port: int):
    """Displays a clean launch banner with active endpoints."""
    url = f"http://{host}:{port}"
    docs_url = f"{url}/docs"

    banner = f"""
================================================================================
  ______ _                 _____  _ _       _   
 |  ____| |               |  __ \\(_) |     | |  
 | |__  | | _____      __ | |__) |_| | ___ | |_ 
 |  __| | |/ _ \\ \\ /\\ / / |  ___/| | |/ _ \\| __|
 | |    | | (_) \\ V  V /  | |    | | | (_) | |_ 
 |_|    |_|\\___/ \\_/\\_/   |_|    |_|_|\\___/ \\__|
                                                
  Autonomous Web State Observer & Unified Notification Gateway
================================================================================

  [+] Web UI Dashboard : {url}/
  [+] Swagger API Docs : {docs_url}
  [+] Backend Engine   : FastAPI + Scrapling + Playwright
  [+] State Observer   : APScheduler + SQLite + DiffEngine
  [+] Form Autofiller  : Rule-Based Heuristic Matcher + Chrome Stealth
  [+] Notifications    : ntfy.sh, Discord, Telegram, Webhooks

  Press Ctrl+C to cleanly stop the server.
================================================================================
"""
    print(banner)


def open_browser_delayed(url: str, delay_seconds: float = 1.2):
    """Opens default browser after server initializes."""
    def _open():
        time.sleep(delay_seconds)
        try:
            webbrowser.open(url)
        except Exception:
            pass

    t = threading.Thread(target=_open, daemon=True)
    t.start()


def main():
    ensure_virtualenv()

    parser = argparse.ArgumentParser(description="FlowPilot Unified Launcher")
    parser.add_argument("--host", default="127.0.0.1", help="Host IP to bind (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8080, help="Port to bind (default: 8080)")
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload on code change")
    parser.add_argument("--no-browser", action="store_true", help="Do not automatically open browser")
    args = parser.parse_args()

    # Verify frontend static asset
    index_html = FRONTEND_DIR / "index.html"
    if not index_html.is_file():
        print(f"[!] Warning: Frontend index.html not found at: {index_html}")
    else:
        print(f"[*] Frontend dashboard verified at: {index_html}")

    # Check port availability
    target_port = args.port
    if not check_port_available(args.host, target_port):
        print(f"[!] Port {target_port} is currently in use or blocked.")
        alt_port = find_available_port(args.host, target_port + 1)
        print(f"[*] Auto-switching to available port: {alt_port}")
        target_port = alt_port

    # Update app configuration with active host and port
    try:
        from app.config import settings
        settings.HOST = args.host
        settings.PORT = target_port
        settings.init_directories()

        # Initialize database tables
        from app.state.database import init_db
        print("[*] Initializing SQLite database schema and storage directories...")
        asyncio.run(init_db())
    except Exception as e:
        print(f"[!] Pre-initialization notice: {e}")

    # Print dashboard banner
    print_banner(args.host, target_port)

    # Schedule browser launch
    if not args.no_browser:
        open_browser_delayed(f"http://{args.host}:{target_port}/")

    # Launch Uvicorn
    import uvicorn
    try:
        uvicorn.run(
            "app.main:app",
            host=args.host,
            port=target_port,
            reload=args.reload,
            app_dir=str(BACKEND_DIR),
            log_level="info",
        )
    except KeyboardInterrupt:
        print("\n[*] FlowPilot stopped cleanly. Goodbye!")


if __name__ == "__main__":
    main()
