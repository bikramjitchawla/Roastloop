"""Run one program with a time limit, a stop check and a small, known set of environment variables."""
import os
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

# Everything else stays out: no SSH agent, no broker keys, no cloud credentials.
BASE_ENV = ("PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "LC_ALL", "LC_CTYPE", "TERM", "TMPDIR", "TZ",
            "HTTPS_PROXY", "https_proxy", "NO_PROXY", "no_proxy", "SSL_CERT_FILE", "SSL_CERT_DIR",
            "NODE_EXTRA_CA_CERTS")


class Stopped(Exception):
    pass


@dataclass
class Result:
    code: int
    out: str
    err: str
    seconds: float
    timed_out: bool = False


def clean_env(extra=()) -> dict:
    return {k: os.environ[k] for k in (*BASE_ENV, *extra) if k in os.environ}


def run(cmd: list[str], cwd: Path, env: dict, minutes: float, log: Path, stdin: str = "", should_stop=lambda: False,
        on_kill=lambda: None) -> Result:
    """Output goes to `log`.out and `log`.err, so it survives a crash of this script."""
    out, err, inp = (log.with_name(log.name + s) for s in (".out", ".err", ".in"))
    inp.write_text(stdin, encoding="utf-8")
    start = time.monotonic()
    timed_out = False
    with open(inp, "rb") as i, open(out, "wb") as o, open(err, "wb") as e:
        try:
            p = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=i, stdout=o, stderr=e, start_new_session=True)
        except OSError as x:
            return Result(127, "", f"could not start {cmd[0]}: {x.strerror}", 0.0)
        try:
            while p.poll() is None:
                if should_stop():
                    raise Stopped
                if time.monotonic() - start > minutes * 60:
                    timed_out = True
                    break
                time.sleep(0.05 if time.monotonic() - start < 2 else 0.5)
        finally:
            _kill_group(p)
            if timed_out or p.returncode is None or p.returncode < 0:
                on_kill()
    inp.unlink()
    read = lambda f: f.read_text(encoding="utf-8", errors="replace")
    return Result(p.returncode, read(out), read(err), round(time.monotonic() - start, 1), timed_out)


def _kill_group(p: subprocess.Popen) -> None:
    """Also after a normal exit: whatever the program left running in the background ends with it."""
    for sig, wait in ((signal.SIGTERM, 3), (signal.SIGKILL, 3)):
        try:
            os.killpg(p.pid, sig)
        except (ProcessLookupError, PermissionError):
            break
        try:
            p.wait(wait)
            if sig == signal.SIGTERM:
                continue
        except subprocess.TimeoutExpired:
            pass
    p.wait()
