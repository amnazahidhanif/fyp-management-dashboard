"""One click: start the FYP system and get a public link (Cloudflare quick tunnel: free, no account).

Started by start.bat. It
  1. checks that MySQL is running
  2. builds the website when it is missing or its source changed
  3. starts website + backend together on one local port
  4. gets a new public address from Cloudflare and connects it to that port
  5. shows the link, copies it, opens it, and keeps running until the window is closed or Ctrl+C

Why it asks Cloudflare for the address itself: cloudflared waits only 15 seconds for that answer and then stops with
"context deadline exceeded". On a slow route the answer takes longer. So this script asks with a longer wait and
passes the answer to cloudflared through a small local server (--quick-service).

Options:  --rebuild   build the website again       --no-browser   do not open the link
"""
import argparse
import atexit
import hashlib
import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND, FRONTEND, LOGS = ROOT / "backend", ROOT / "frontend", ROOT / "logs"
SPARE_SITE = ROOT / "scripts" / "site"          # a finished build of the website, used only if building fails
IS_WIN = os.name == "nt"
API = "https://api.trycloudflare.com/tunnel"
API_WAIT = 60            # seconds to wait for Cloudflare's answer
CONNECT_WAIT = 40        # seconds for cloudflared to connect
LIVE_WAIT = 60           # seconds for the new address to start answering
RETRY_EVERY = 60         # seconds between new attempts while there is no link
CHILDREN = []
START_MYSQL = ("Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList "
               "'-NoProfile -Command \"Get-Service MySQL* | Select-Object -First 1 | Start-Service\"'")


def say(text=""):
    print(text, flush=True)


class NoLink(Exception):
    """The public link could not be opened. The site itself keeps running on this PC."""


def fail(text):
    say("\nPROBLEM: " + text)
    sys.exit(1)


def stop(proc):
    if proc.poll() is None:
        if IS_WIN:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        else:
            proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()


@atexit.register
def stop_all():
    for proc in CHILDREN:
        stop(proc)


def spawn(cmd, **kw):
    if IS_WIN:
        kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP      # Ctrl+C reaches this script only; it then stops the others
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stderr=subprocess.STDOUT, **kw)
    CHILDREN.append(proc)
    return proc


def listening(port):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def answers(url, wait=5):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=wait) as r:
            return r.status == 200
    except Exception:
        return False


# ---------------------------------------------------------------- 1. MySQL
def check_mysql():
    from dotenv import dotenv_values
    cfg = {**dotenv_values(ROOT / "database" / ".env"), **dotenv_values(BACKEND / ".env"), **os.environ}
    port = int(cfg.get("DB_PORT") or 3306)
    if (cfg.get("DB_HOST") or "127.0.0.1") not in ("127.0.0.1", "localhost") or listening(port):
        return
    if IS_WIN:
        say("      MySQL is stopped. Starting it. Click YES if Windows asks for permission.")
        subprocess.run(["powershell", "-NoProfile", "-Command", START_MYSQL], capture_output=True)
        for _ in range(30):
            if listening(port):
                return
            time.sleep(1)
    fail("MySQL is not running. Press Win+R, type services.msc, start the MySQL80 service, then try again.")


# ---------------------------------------------------------------- 2. website
def source_hash():
    h = hashlib.sha256()
    files = [FRONTEND / "index.html", FRONTEND / "package.json", *(p for p in (FRONTEND / "src").rglob("*") if p.is_file())]
    for p in sorted(files, key=lambda f: f.relative_to(FRONTEND).as_posix()):
        h.update(p.relative_to(FRONTEND).as_posix().encode() + b"\0" + p.read_bytes())
    return h.hexdigest()


def build_site(force=False):
    stamp, now = FRONTEND / "dist" / ".source-hash", source_hash()
    if not force and stamp.exists() and stamp.read_text() == now:
        return
    say("      Building the website. This takes 1 to 2 minutes, and only happens when the code has changed.")
    env = dict(os.environ, VITE_API_URL="/api")
    ready = (FRONTEND / "node_modules").exists() or subprocess.run("npm install", cwd=FRONTEND, shell=True).returncode == 0
    if not ready or subprocess.run("npm run build", cwd=FRONTEND, env=env, shell=True).returncode:
        if not (SPARE_SITE / "index.html").exists():
            fail("The website could not be built. The message is above.")
        say("      It could not be built on this PC, so the ready-made copy of the website is used.")
        shutil.copytree(SPARE_SITE, FRONTEND / "dist", copy_function=shutil.copyfile, dirs_exist_ok=True)
    stamp.write_text(now)


# ---------------------------------------------------------------- 3. backend + website on one port
def start_system():
    port = next((p for p in range(8000, 8020) if not listening(p)), None)          # an older backend may still be on 8000
    if port is None:
        fail("Ports 8000 to 8019 are all in use. Close old PowerShell windows and try again.")
    log = LOGS / "backend.log"
    with open(log, "w", encoding="utf-8") as out:
        proc = spawn([sys.executable, "-m", "uvicorn", "app.web:site", "--host", "127.0.0.1", "--port", str(port)], cwd=BACKEND, stdout=out)
    for _ in range(60):
        if answers(f"http://127.0.0.1:{port}/api/health"):
            return proc, port
        if proc.poll() is not None:
            break
        time.sleep(1)
    fail("The backend did not start. The end of logs\\backend.log says:\n" + "\n".join(log.read_text("utf-8", "replace").splitlines()[-12:]))


# ---------------------------------------------------------------- 4. Cloudflare
def find_cloudflared():
    places = [ROOT / "cloudflared.exe"]
    if os.getenv("LOCALAPPDATA"):
        places.append(Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "WinGet" / "Links" / "cloudflared.exe")
    for var in ("ProgramFiles", "ProgramFiles(x86)"):
        if os.getenv(var):
            places.append(Path(os.environ[var]) / "cloudflared" / "cloudflared.exe")
    return shutil.which("cloudflared") or next((str(p) for p in places if p.exists()), None)


def ask_python():
    req = urllib.request.Request(API, data=b"", method="POST", headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=API_WAIT) as r:
        return r.read()


def ask_curl():
    curl = shutil.which("curl")
    if not curl:
        raise RuntimeError("curl was not found")
    r = subprocess.run([curl, "-sS", "-X", "POST", "--max-time", str(API_WAIT), API], capture_output=True)
    if r.returncode:
        raise RuntimeError(r.stderr.decode("utf-8", "replace").strip())
    return r.stdout


def request_tunnel():
    """Ask Cloudflare for a new address. Returns (its raw answer, the address)."""
    error = ""
    for n in range(1, 3):
        say(f"      Asking Cloudflare for a new link (try {n} of 2, up to {API_WAIT} seconds) ...")
        try:
            raw = (ask_curl if n % 2 else ask_python)()
            data = json.loads(raw)
            if data.get("success") and data["result"].get("hostname"):
                return raw, "https://" + data["result"]["hostname"]
            error = str(data.get("errors"))
        except Exception as exc:
            error = str(exc)
        say("      No link yet: " + error[:150])
        time.sleep(3)
    raise NoLink("Cloudflare gave no link: " + error[:300])


def hand_over(raw):
    """A local server that gives cloudflared the answer we already have. Returns its address."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("content-length") or 0))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def connect(cloudflared, port, raw):
    """Start cloudflared and wait until it says it is connected. Tries the normal way, then plain HTTPS for strict networks."""
    log = LOGS / "tunnel.log"
    for protocol in ("auto", "http2"):
        server = hand_over(raw)
        with open(log, "w", encoding="utf-8") as out:
            proc = spawn([cloudflared, "tunnel", "--no-autoupdate", "--protocol", protocol, "--quick-service",
                          f"http://127.0.0.1:{server.server_port}", "--url", f"http://127.0.0.1:{port}"], stdout=out)
        end = time.time() + CONNECT_WAIT
        while time.time() < end and proc.poll() is None:
            if "Registered tunnel connection" in log.read_text("utf-8", "replace"):
                server.shutdown()
                return proc
            time.sleep(0.5)
        stop(proc)
        server.shutdown()
        if protocol == "auto":
            say("      The normal connection did not go through. Trying again over plain HTTPS ...")
    return None


def open_tunnel(port):
    cloudflared = find_cloudflared()
    if not cloudflared:
        raise NoLink("cloudflared is not installed. Run this once in PowerShell:  winget install --id Cloudflare.cloudflared")
    raw, url = request_tunnel()
    say("      Connecting " + url + " ...")
    proc = connect(cloudflared, port, raw)
    if proc is None:
        errors = [x for x in (LOGS / "tunnel.log").read_text("utf-8", "replace").splitlines() if " ERR " in x][-4:]
        raise NoLink("Cloudflare gave a link, but this network stopped the connection behind it (usually port 7844 or DNS).\n"
             "Try a phone hotspot. Details from logs\\tunnel.log:\n" + "\n".join(x[:200] for x in errors))
    say("      Connected. Waiting for the link to answer ...")
    time.sleep(4)                                                   # asking too early makes Windows remember "not found"
    end = time.time() + LIVE_WAIT
    while time.time() < end:
        if answers(url + "/api/health", 10):
            return proc, url, True
        time.sleep(3)
    return proc, url, False


# ---------------------------------------------------------------- 5. show it
def show(url, live, browser):
    (LOGS / "share-link.txt").write_text(url + "\n")
    copied = IS_WIN and subprocess.run("clip", input=url.encode(), shell=True, capture_output=True).returncode == 0
    line = "=" * 70
    say(f"\n{line}\n  YOUR LINK:   {url}\n{line}")
    say("  " + ("Checked: the link is live." if live else
               "NOT CHECKED: the link did not answer from this PC yet. Open it on your phone's mobile data to test."))
    say("  " + ("It is copied, so just paste it. " if copied else "") + "It is also saved in logs\\share-link.txt.")
    say("  Login:  coordinator@fyp.test   Password123!")
    say("\n  KEEP THIS WINDOW OPEN and the PC on. Closing it (or Ctrl+C) ends the link.\n")
    if browser:
        webbrowser.open(url)


def desktop_icon():
    """Put an 'FYP Share' icon on the desktop the first time."""
    if not IS_WIN:
        return
    script = ("$d=[Environment]::GetFolderPath('Desktop'); $f=Join-Path $d 'FYP Share.lnk'; Write-Output $d; if (-not (Test-Path $f)) {"
              "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($f); $s.TargetPath=$env:FYP_ROOT+'\\start.bat';"
              "$s.WorkingDirectory=$env:FYP_ROOT; $s.IconLocation=$env:FYP_ROOT+'\\scripts\\fyp.ico'; $s.Save()}")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True, env=dict(os.environ, FYP_ROOT=str(ROOT)))
    lines = r.stdout.strip().splitlines()
    if not lines:
        return
    desktop = Path(lines[0].strip())
    if desktop.is_dir() and not (desktop / "FYP Share.lnk").exists():          # shortcuts can be blocked by policy: use a small .bat
        (desktop / "FYP Share.bat").write_text(f'@call "{ROOT}\\start.bat"\r\n')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild", action="store_true")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    LOGS.mkdir(exist_ok=True)
    (LOGS / ".gitignore").write_text("*\n")                         # logs and links never go into Git

    say("\n  FYP Management System: share a link\n")
    say("[1/4] Checking MySQL")
    check_mysql()
    try:
        desktop_icon()
    except Exception:
        pass                                                        # the icon is a convenience; never stop sharing because of it
    say("[2/4] Checking the website")
    build_site(a.rebuild)
    say("[3/4] Starting the system")
    backend, port = start_system()
    say(f"      Running on this PC at http://127.0.0.1:{port}")
    say("[4/4] Opening the public link")
    if IS_WIN:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # no automatic sleep while sharing; ends with this window
    tunnel, next_try, opened = None, 0.0, a.no_browser
    while True:
        if backend.poll() is not None:
            fail("The backend stopped. See logs\\backend.log.")
        if tunnel is not None and tunnel.poll() is not None:
            say("\nThe tunnel closed. Getting a NEW link ...")
            tunnel, next_try = None, 0.0
        if tunnel is None and time.time() >= next_try:
            try:
                tunnel, url, live = open_tunnel(port)
                show(url, live, not opened)
            except NoLink as exc:
                next_try = time.time() + RETRY_EVERY
                say(f"\nNO PUBLIC LINK YET. {exc}")
                say(f"\nThe system works on this PC:   http://127.0.0.1:{port}")
                say(f"Leave this window open. It tries again for a link in {RETRY_EVERY} seconds.\n")
                if not opened:
                    webbrowser.open(f"http://127.0.0.1:{port}")
            opened = True
        time.sleep(2)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        say("\nStopped. Start it again for a new link.")
