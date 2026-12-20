#!/usr/bin/env python3
"""Loopback-only desktop application. Run with the workspace as the current directory."""

import argparse
import fcntl
import json
import mimetypes
import secrets
import subprocess
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from catalog import ALGORITHMS, CLASSIC, ROUTES, WORLDS, obstacles
from studio_data import FILES, history, load_run, run_folder
from studio_jobs import CACHE, Jobs

STATIC = Path(__file__).with_name("studio")
JOBS = Jobs()
TOKEN = secrets.token_urlsafe(28)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data, kind="application/json", status=200, download=None):
        if kind == "application/json":
            data = json.dumps(data, allow_nan=False, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            f"script-src 'self' 'nonce-{TOKEN}'; default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'",
        )
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="{download}"')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.route(False)

    def do_POST(self):
        self.route(True)

    def route(self, post):
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        if self.headers.get("Host") != self.server.authority:
            return self.reply({"error": "Invalid host."}, status=403)
        if url.path == "/" and not post:
            html = (STATIC / "index.html").read_text().replace("__SESSION__", TOKEN)
            return self.reply(html.encode(), "text/html; charset=utf-8")
        if (
            url.path
            in ("/inter.woff2", "/style.css", "/app.js", "/charts.js", "/mark.svg", "/icons.js")
            and not post
        ):
            return self.reply(
                (STATIC / url.path[1:]).read_bytes(), mimetypes.guess_type(url.path)[0]
            )
        if not secrets.compare_digest(self.headers.get("X-Session", ""), TOKEN):
            return self.reply({"error": "Reopen the workspace."}, status=403)
        self.server.last_seen = time.monotonic()
        try:
            if post:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size < 8192:
                    raise ValueError("Invalid form.")
                body = json.loads(self.rfile.read(size))
                if url.path == "/start":
                    return self.reply(JOBS.start(body))
                if url.path == "/drive":
                    return self.reply(JOBS.drive(body))
                if url.path == "/cancel":
                    return self.reply(JOBS.cancel(body["id"]))
                if url.path == "/browse":
                    from_picker = subprocess.check_output(
                        [
                            sys.executable,
                            "-c",
                            "from tkinter import Tk,filedialog;w=Tk();w.withdraw();w.attributes('-topmost',True);print(filedialog.askdirectory(title='Select recording folder',initialdir='results'))",
                        ],
                        text=True,
                    )
                    return self.reply({"path": from_picker.strip()})
            elif url.path == "/catalog":
                return self.reply(
                    dict(
                        algorithms=ALGORITHMS,
                        shapes={k: obstacles(k) for k in WORLDS},
                        worlds=WORLDS,
                        classic=CLASSIC,
                        presets=list(ROUTES),
                    )
                )
            elif url.path == "/runs":
                return self.reply(history())
            elif url.path == "/run":
                return self.reply(load_run(query["id"][0]))
            elif url.path == "/status":
                with JOBS.lock:
                    state = dict(JOBS.state)
                return self.reply(state)
            elif url.path == "/export":
                folder = run_folder(query["id"][0])
                filename = query["file"][0]
                if filename not in FILES:
                    raise ValueError("Choose an available export.")
                path = (folder / filename).resolve()
                if not path.is_relative_to(folder.resolve()):
                    raise ValueError("Invalid export.")
                return self.reply(
                    path.read_bytes(),
                    "application/octet-stream",
                    download=filename.replace("/", "-"),
                )
            return self.reply({"error": "Unknown request."}, status=404)
        except (
            OSError,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            subprocess.SubprocessError,
        ) as ex:
            self.reply({"error": str(ex)}, status=400)


def open_window(url):
    for browser in (
        "Google/Chrome/Application/chrome.exe",
        "Microsoft/Edge/Application/msedge.exe",
    ):
        for root in ("/mnt/c/Program Files", "/mnt/c/Program Files (x86)"):
            exe = Path(root) / browser
            if exe.exists():
                subprocess.Popen(
                    [str(exe), "--app=" + url, "--window-size=1440,960"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return
    webbrowser.open(url)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument(
        "--serve", action="store_true", help="Keep running without opening a window"
    )
    args = parser.parse_args()
    if not args.serve:
        # A second shortcut click must not launch a competing ROS graph.
        CACHE.mkdir(parents=True, exist_ok=True)
        lock = (CACHE / "studio.lock").open("a+")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock.seek(0)
            port = int(lock.read() or args.port)
            open_window(f"http://127.0.0.1:{port}/")
            return
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError:
        if args.serve:
            raise
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    with server:
        server.authority = "127.0.0.1:" + str(server.server_port)
        url = "http://" + server.authority + "/"
        server.last_seen = time.monotonic()
        server.timeout = 2
        print(url, flush=True)
        if not args.serve:
            lock.truncate(0)
            lock.write(str(server.server_port))
            lock.flush()
            open_window(url)
        while args.serve or JOBS.process or time.monotonic() - server.last_seen < 900:
            server.handle_request()


if __name__ == "__main__":
    main()
