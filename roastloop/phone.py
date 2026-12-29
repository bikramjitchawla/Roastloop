"""`roastloop board --phone`: the same board on your own phone, through Tailscale. It still only shows.

The board goes on listening on this computer only. Tailscale runs on the computer and on the phone, and brings the
phone's requests here over an encrypted connection. Nothing is opened on your router or on the internet. A request
from there is answered only if both of these are true:

- Tailscale says that it comes from a device signed in as you. It removes any such claim that a visitor makes itself.
- It knows the phone's key, which is in the code you scan.
"""
import json
import queue
import re
import secrets
import shutil
import subprocess
import threading
from contextlib import contextmanager
from pathlib import Path

from . import process, store
from .store import RunError

MAC_APP = "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
KEY_FILE = "phone-key"          # in roastloop's own folder; no agent may read it (see private.py)
WHO = "Tailscale-User-Login"


def key(new: bool = False) -> str:
    """The phone's key. It stays the same, so that the page on your phone works again tomorrow."""
    path = store.home() / KEY_FILE
    try:
        old = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        old = ""
    if new or not re.fullmatch(r"[A-Za-z0-9_-]{32}", old):
        old = secrets.token_urlsafe(24)
        store.write_private(path, old + "\n")
    return old


def _program() -> str:
    found = shutil.which("tailscale") or (MAC_APP if Path(MAC_APP).exists() else "")
    if not found:
        raise RunError("Tailscale is not installed. Install it on this computer and on your phone (https://tailscale.com/download), and sign in to the same account on both")
    return found


def _env() -> dict:
    return {**process.clean_env(), "TAILSCALE_BE_CLI": "1"}        # the Mac app is also the command


def me(program: str) -> tuple[str, str]:
    """This computer's name in your private network, and the account it is signed in to."""
    try:
        p = subprocess.run([program, "status", "--json"], capture_output=True, text=True, timeout=20, env=_env())
        said = json.loads(p.stdout)
        if said["BackendState"] != "Running":
            raise RunError("Tailscale is not connected on this computer: open it and sign in")
        name = said["Self"]["DNSName"].rstrip(".").lower()
        login = said["User"][str(said["Self"]["UserID"])]["LoginName"]
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        raise RunError("Tailscale gave no usable answer: open it on this computer and check that it is signed in") from None
    if not name:
        raise RunError("this computer has no name in Tailscale: switch on MagicDNS at https://login.tailscale.com/admin/dns")
    if "@" not in login:
        raise RunError("this computer is not signed in to Tailscale as a person, so it cannot tell which phone is yours")
    return name, login


@contextmanager
def door(port: int, say=print):
    """Tailscale brings requests for this computer's name to `port` for as long as this is open. Gives the host and your login."""
    program = _program()
    name, login = me(program)
    say("- Asking Tailscale to let your phone in")
    # Without --bg, Tailscale forgets this as soon as the command ends, even if it is killed.
    p = subprocess.Popen([program, "serve", f"--https={port}", f"http://127.0.0.1:{port}"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, errors="replace", env=_env())
    lines: queue.Queue = queue.Queue()
    done = threading.Event()

    def listen():
        for line in p.stdout:
            lines.put(line.strip())
        lines.put(None)
        if done.is_set():
            say("- Tailscale has closed the way in for your phone. Start the board again to open it.")
    threading.Thread(target=listen, daemon=True).start()
    try:
        heard = []
        while True:
            line = lines.get()
            if line is None:
                raise RunError(f"Tailscale could not open the board to your phone: {' '.join(heard)[-300:] or 'it gave no reason'}")
            if "on the internet" in line:
                raise RunError("Tailscale would show the board to the whole internet, so it was not opened")
            if line.startswith("Available within your tailnet"):
                break
            if line:                    # the first time, it asks you to switch on HTTPS and gives an address for that
                heard.append(line)
                say(f"- Tailscale: {line}")
        done.set()
        yield f"{name}:{port}", login
    finally:
        done.clear()
        p.terminate()
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
