"""`roastloop start --attach`: reference material for a run, from a file or an https address.

Roastloop fetches it, never an agent. Both agents get the same copy, marked as material and not as instructions. The copy is
kept with the run, and its source and hash are in the log.

What is refused: files in your private folders, anything with something like a secret in it, addresses that lead into
your own network, and what is not text or too long. Every call to an agent holds this text, so long material costs a lot.
"""
import base64
import hashlib
import http.client
import ipaddress
import os
import re
import socket
import ssl
import stat
import time
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

from . import gitops, leaks, private
from .config import ALWAYS_FORBIDDEN, Project
from .store import RunError

MOST = 5                    # things attached to one run
EACH, TOGETHER = 50_000, 100_000        # bytes of text
THIN = 500                  # characters: a web page with less is often only a "please switch on JavaScript"
PAGE = 3_000_000            # bytes of a web page, before its text is taken out
MOVES, SECONDS = 5, 60


def fetch(sources: list[str], project: Project) -> list[dict]:
    """[{"source", "name", "text", "sha256", and for the screen "begins" and "thin"}], or an error that says what is wrong. Nothing is written here."""
    if len(sources) > MOST:
        raise RunError(f"at most {MOST} attachments for one run")
    out = []
    for source in sources:
        web = re.match(r"[A-Za-z][A-Za-z0-9+.-]*://", source)
        label, data, kind = _web(source) if web else _file(source, project)
        text = _text(data, kind, label)
        if len(text.encode()) > EACH:
            raise RunError(f"{label} has {len(text.encode()):,} bytes of text, and {EACH:,} are allowed: attach the part that matters")
        for n, line in enumerate(text.split("\n"), 1):
            if found := leaks.kind(line):
                raise RunError(f"{label} line {n} looks like it holds {found}: not attached")
        name = re.sub(r"[^A-Za-z0-9._-]+", "-", label.split(" (moved to ")[0].removesuffix("?...").rstrip("/").rsplit("/", 1)[-1]).strip("-.")[-60:] or "page"
        out.append({"source": label, "name": name, "text": text, "sha256": hashlib.sha256(text.encode()).hexdigest(),
                    "begins": " ".join(text.split())[:90], "thin": kind == "html" and len(text) < THIN})
    if (size := sum(len(a["text"].encode()) for a in out)) > TOGETHER:
        raise RunError(f"the attachments have {size:,} bytes of text together, and {TOGETHER:,} are allowed")
    return out


def _text(data: bytes, kind: str, label: str) -> str:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise RunError(f"{label} is not text in UTF-8: only text can be attached") from None
    if "\0" in text:
        raise RunError(f"{label} is not text: only text can be attached")
    text = _page_text(text) if kind == "html" else text
    text = "".join(c for c in text.replace("\r\n", "\n").replace("\xa0", " ") if c in "\n\t" or c.isprintable()).strip() + "\n"
    if not text.strip():
        raise RunError(f"{label} has no text in it")
    return text


# ---- a file --------------------------------------------------------------------------------------------------------
def _same(a: Path, b: str) -> bool:
    """The same place on the disk: this also sees through links, and through capitals on a Mac."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _file(source: str, project: Project) -> tuple[str, bytes, str]:
    path = Path(source).expanduser().absolute()
    try:
        real = path.resolve(strict=True)
        with open(real, "rb", opener=lambda p, flags: os.open(p, flags | os.O_NONBLOCK)) as f:      # a pipe must not hang it
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                raise RunError(f"{source} is not a file")
            for closed in private.paths(project):
                if any(str(p) == closed or _same(p, closed) for p in (path, *path.parents, real, *real.parents)):
                    raise RunError(f"{source} is in a folder that no agent may read ({closed}). If it may be shown to them, copy it somewhere else first")
            if any(gitops.matches(str(p).lstrip("/"), ALWAYS_FORBIDDEN) or gitops.matches(p.name, ALWAYS_FORBIDDEN) for p in (path, real)):
                raise RunError(f"{source} is a kind of file that usually holds secrets: not attached")
            data = f.read(EACH + 4)
    except OSError as e:
        raise RunError(f"{source} cannot be read ({e.strerror or type(e).__name__})") from None
    if len(data) > EACH + 3:
        raise RunError(f"{source} is longer than {EACH:,} bytes: attach the part that matters")
    return str(path), data, "html" if real.suffix.lower() in (".html", ".htm") else "text"


# ---- an address ----------------------------------------------------------------------------------------------------
def _public(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%")[0])
    if ip.version == 6:
        inner = ip.ipv4_mapped or (ipaddress.ip_address(int(ip) & 0xFFFFFFFF) if ip in ipaddress.ip_network("64:ff9b::/96") else None)
        ip = inner or ip
    return ip.is_global and not ip.is_multicast


def _addresses(host: str, port: int) -> list[str]:
    """Where this host is. All of it must be on the internet: a router, a server at home or a cloud's own address is not."""
    try:
        found = list(dict.fromkeys(x[4][0] for x in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)))
    except OSError:
        return []
    if not all(map(_public, found)):
        raise RunError(f"{host} is inside your own network or computer: only addresses on the internet can be attached")
    return found


class _Pinned(http.client.HTTPSConnection):
    """Connects to the address that was checked, so that the name cannot point somewhere else a moment later."""
    def __init__(self, host: str, port: int, address: str):
        super().__init__(host, port, timeout=20, context=ssl.create_default_context())
        self._address = address

    def connect(self) -> None:
        self.sock = self._context.wrap_socket(socket.create_connection((self._address, self.port), self.timeout), server_hostname=self.host)


def _connect(host: str, port: int):
    found, proxy = _addresses(host, port), urllib.request.getproxies().get("https")
    if proxy and not urllib.request.proxy_bypass(host):
        via = urlsplit(proxy)
        c = http.client.HTTPSConnection(via.hostname, via.port or 8080, timeout=20, context=ssl.create_default_context())
        sign_in = base64.b64encode(f"{unquote(via.username)}:{unquote(via.password or '')}".encode()).decode() if via.username else ""
        c.set_tunnel(host, port, {"Proxy-Authorization": f"Basic {sign_in}"} if sign_in else {})
        return c
    if not found:
        raise RunError(f"{host} was not found")
    return _Pinned(host, port, found[0])


def _shown(url: str) -> str:
    """For the log and the agents. What comes after `?` or `#` can hold a key, so it is left out."""
    u = urlsplit(url)
    return f"{u.scheme}://{u.netloc}{u.path}" + ("?..." if u.query else "")


def _web(url: str) -> tuple[str, bytes, str]:
    first, end = url, time.monotonic() + SECONDS
    for _ in range(MOVES + 1):
        try:
            u = urlsplit(url)
            host, port = u.hostname, u.port or 443
        except ValueError:
            raise RunError("that address cannot be read") from None
        if u.scheme.lower() != "https" or not host:
            raise RunError(f"only https addresses can be attached, not {u.scheme}")
        if u.username is not None or u.password is not None:
            raise RunError("the address holds a name or a password: not attached")
        shown = _shown(url)
        try:
            try:
                literal = not _public(host)
            except ValueError:
                literal = False
            if literal:
                raise RunError(f"{host} is inside your own network or computer: only addresses on the internet can be attached")
            c = _connect(host, port)
            try:
                c.request("GET", (u.path or "/") + (f"?{u.query}" if u.query else ""), headers={
                    "User-Agent": "roastloop", "Accept": "text/plain, text/markdown, text/html, application/json, */*;q=0.1", "Accept-Encoding": "identity"})
                r = c.getresponse()
                if r.status in (301, 302, 303, 307, 308) and r.getheader("Location"):
                    url = urljoin(url, r.getheader("Location"))
                    continue
                if r.status != 200:
                    raise RunError(f"{shown} answered with code {r.status}" + (": if it needs a sign-in, save the page as a file and attach that" if r.status in (401, 403, 404) else ""))
                data = b""
                while chunk := r.read(65536):
                    data += chunk
                    if len(data) > PAGE or time.monotonic() > end:
                        raise RunError(f"{shown} is too long or too slow: save the part that matters as a file and attach that")
                kind = (r.getheader("Content-Type") or "").lower()
                return _shown(first) + (f" (moved to {shown})" if url != first else ""), data, "html" if "html" in kind else "text"
            finally:
                c.close()
        except (OSError, http.client.HTTPException, ValueError) as e:
            raise RunError(f"{shown} cannot be fetched ({type(e).__name__})") from None
    raise RunError(f"{_shown(first)} moves on more than {MOVES} times")


class _Reader(HTMLParser):
    """The text a person would read."""
    BREAKS = {"p", "div", "br", "li", "tr", "table", "section", "article", "h1", "h2", "h3", "h4", "h5", "h6", "pre", "ul", "ol", "blockquote", "header", "footer", "title"}
    SKIP = {"script", "style", "noscript", "svg", "template"}

    def __init__(self):
        super().__init__()
        self.out, self.skip, self.pre = [], 0, 0

    def handle_starttag(self, tag, attrs):
        self.skip += tag in self.SKIP
        self.pre += tag == "pre"
        if tag in self.BREAKS:
            self.out.append("\n- " if tag == "li" else "\n")

    def handle_endtag(self, tag):
        self.skip = max(0, self.skip - (tag in self.SKIP))
        self.pre = max(0, self.pre - (tag == "pre"))
        if tag in self.BREAKS:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data if self.pre else re.sub(r"\s+", " ", data))


def _page_text(page: str) -> str:
    reader = _Reader()
    reader.feed(page)
    reader.close()
    lines = [x.rstrip() for x in "".join(reader.out).split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(x.strip() if x.strip() in ("", "-") else x for x in lines))
