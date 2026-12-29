"""The board on your phone (who gets in is in test_guardrails.py), the code to open it with, and the alerts."""
import hashlib
import http.client
import http.server
import io
import json
import os
import re
import stat
import sys
import threading
import urllib.error

import pytest

from roastloop import alerts, board, cli, phone, qr, store
from roastloop.store import RunError

HOST, ME = "mac.tail1.ts.net", "me@example.com"
STATUS = {"BackendState": "Running", "Self": {"DNSName": "Mac.tail1.ts.net.", "UserID": 7}, "User": {"7": {"LoginName": ME}}}
OPEN = "Available within your tailnet:\n\nhttps://mac.tail1.ts.net/"


@pytest.fixture
def tailscale(tmp_path, monkeypatch):
    """A stand-in for the `tailscale` command."""
    monkeypatch.setenv("ROASTLOOP_HOME", str(tmp_path / "home"))

    def put(status=STATUS, says=OPEN, stays=True):
        (tmp_path / "bin").mkdir(exist_ok=True)
        path = tmp_path / "bin" / "tailscale"
        path.write_text(f"#!{sys.executable}\nimport sys, time\nopen({str(tmp_path / 'asked')!r}, 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
                        f"if sys.argv[1] == 'status': print({json.dumps(status)!r}); sys.exit()\n"
                        f"print({says!r}, flush=True)\n" + ("time.sleep(60)\n" if stays else "sys.exit(1)\n"))
        path.chmod(0o755)
        monkeypatch.setenv("PATH", f"{path.parent}:{os.environ['PATH']}")
        return tmp_path / "asked"
    return put


# ---- the way in ----------------------------------------------------------------------------------------------------
def test_the_board_itself_still_listens_on_this_computer_only(tailscale):
    asked = tailscale()
    with phone.door(5299, lambda text: None) as way:
        assert way == (f"{HOST}:5299", ME)
    assert asked.read_text().splitlines()[-1] == "serve --https=5299 http://127.0.0.1:5299"      # no --bg: it ends with the board
    s = board.server(0)
    assert s.server_address[0] == "127.0.0.1" and all(name.startswith(("127.0.0.1:", "localhost:")) for name in s.doors)
    s.server_close()


def test_tailscale_is_stopped_when_the_board_ends(tailscale, monkeypatch):
    tailscale()
    started, real = [], phone.subprocess.Popen
    monkeypatch.setattr(phone.subprocess, "Popen", lambda *a, **k: started.append(real(*a, **k)) or started[-1])
    with pytest.raises(KeyboardInterrupt):
        with phone.door(5299, lambda text: None):
            assert started[-1].poll() is None
            raise KeyboardInterrupt
    assert started[-1].poll() is not None


@pytest.mark.parametrize("status, says, stays, why", [
    ({**STATUS, "BackendState": "Stopped"}, OPEN, True, "not connected"),
    ({**STATUS, "User": {"7": {"LoginName": "tagged-devices"}}}, OPEN, True, "not signed in to Tailscale as a person"),
    ({**STATUS, "Self": {"DNSName": "", "UserID": 7}}, OPEN, True, "MagicDNS"),
    ({"BackendState": "Running"}, OPEN, True, "no usable answer"),
    (STATUS, "Available on the internet:\n\nhttps://mac.tail1.ts.net/", True, "whole internet"),
    (STATUS, "port is taken", False, "port is taken")])
def test_when_the_way_in_is_not_safe_or_not_there(tailscale, status, says, stays, why):
    tailscale(status, says, stays)
    with pytest.raises(RunError, match=why):
        with phone.door(5299, lambda text: None):
            pytest.fail("it was opened")


def test_the_first_time_it_passes_on_what_tailscale_asks_for(tailscale):
    tailscale(says=f"To enable, visit:\nhttps://login.tailscale.com/f/serve?node=x\n{OPEN}")
    said = []
    with phone.door(5299, said.append):
        pass
    assert "- Tailscale: https://login.tailscale.com/f/serve?node=x" in said


# ---- the keys ------------------------------------------------------------------------------------------------------
def test_the_key_stays_until_you_ask_for_a_new_one(lab):
    first = phone.key()
    assert len(first) == 32 and phone.key() == first
    assert phone.key(new=True) != first
    assert stat.S_IMODE((store.home() / phone.KEY_FILE).stat().st_mode) == 0o600


def test_a_private_file_is_closed_to_others_even_if_it_was_open(tmp_path):
    path = tmp_path / "x"
    path.write_text("something much longer")
    path.chmod(0o644)
    store.write_private(path, "short")
    assert path.read_text() == "short" and stat.S_IMODE(path.stat().st_mode) == 0o600


# ---- the code to scan ----------------------------------------------------------------------------------------------
def test_the_code_is_the_one_that_other_programs_read():
    """These were compared with another QR library and read back by a QR reader when they were written down."""
    assert _print("https://mac.tail1.ts.net:5299/#abc") == "6cb113436a3cac16"
    assert _print("x" * qr.LONGEST) == "ef6619a67a1805fe"
    assert qr.text("x" * (qr.LONGEST + 1)) == "" and "\x1b[30;107m" in qr.text("x")


def _print(text):
    return hashlib.sha256("\n".join("".join(map(str, row)) for row in qr.matrix(text)).encode()).hexdigest()[:16]


# ---- alerts --------------------------------------------------------------------------------------------------------
TOKEN = "123456789:" + "Ab3" * 11 + "xy"


@pytest.fixture
def post(lab, monkeypatch):
    """What would have been sent. Nothing leaves this computer in a test."""
    sent, answers = [], []

    def opened(request, timeout):
        sent.append((request.full_url, json.loads(request.data)))
        answer = answers.pop(0) if answers else {"ok": True}
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(json.dumps(answer).encode())
    monkeypatch.setattr(alerts._web, "open", opened)
    monkeypatch.setattr(alerts.time, "sleep", lambda s: None)
    sent_and = type("Post", (), {"sent": sent, "answers": answers})
    return sent_and


def switch_on(**to):
    store.write_private(store.home() / alerts.FILE, json.dumps(to or {"to": "ntfy", "topic": "roastloop-abcdefghijkl"}))


def test_nothing_is_sent_until_you_switch_it_on(lab, steps, post):
    lab.start(steps)
    assert cli.work(lab.run) == 0 and post.sent == []


def test_you_hear_about_a_finished_run(lab, steps, post, capsys):
    lab.start(steps)
    switch_on()
    cli.work(lab.run)
    ((address, message),) = post.sent
    assert address == "https://ntfy.sh/" and message["title"] == "demo: ready for you" and "waits for your approval" in message["message"]
    command = message["message"].splitlines()[-1]
    assert cli.main(command.split()[1:]) == 0 and lab.s["title"] in capsys.readouterr().out


@pytest.mark.parametrize("status, code, words", [("needs_you", "questions", "question"), ("needs_you", "secret", "thrown away"),
                                                 ("needs_you", "something new", "your decision"), ("failed", "agent", "error")])
def test_it_never_tells_what_the_agents_or_your_files_said(lab, steps, status, code, words):
    lab.start(steps)
    lab.s.update(status=status, reason_code=code, reason="app/pay.py:12 INTERNAL DETAIL")
    text = " ".join(alerts.words(lab.run))
    assert words in text and "INTERNAL" not in text and "pay.py" not in text and "Codex found" not in text


def test_a_title_with_a_secret_in_it_is_left_out(lab, steps):
    lab.start(steps)
    lab.s["title"] = f"Use {TOKEN} for the bot"
    assert TOKEN not in " ".join(alerts.words(lab.run))


def test_shipping_is_told_too(lab, steps):
    lab.start(steps)
    for ship, words in (({"pushed": "c", "deployed": "", "problem": ""}, "pushed"), ({"pushed": "c", "deployed": "c", "problem": ""}, "deployed"),
                        ({"pushed": "c", "deployed": "", "problem": "server said /etc/x"}, "shipping stopped")):
        lab.s.update(status="approved", ship=ship, approval={"by": "rules"})
        title, text = alerts.words(lab.run)
        assert title == f"demo: {words}" and "Your rules" in text and "/etc/x" not in text
    lab.s["status"] = "stopped"
    assert alerts.words(lab.run) == ("", "")


@pytest.mark.parametrize("trouble", [urllib.error.URLError("down"), http.client.BadStatusLine("x"), TimeoutError(), ZeroDivisionError(),
                                     urllib.error.HTTPError(f"{alerts.TELEGRAM}{TOKEN}/sendMessage", 401, "no", {}, None)])
def test_a_failed_alert_is_not_the_runs_problem_and_never_shows_the_token(lab, steps, post, capsys, trouble):
    lab.start(steps)
    switch_on(to="telegram", token=TOKEN, chat=5)
    post.answers += [trouble, trouble]
    assert cli.work(lab.run) == 0
    said = capsys.readouterr()
    assert "was not sent" in said.out and TOKEN not in said.out + said.err and lab.s["status"] == "ready"


def test_the_token_is_not_passed_on_to_another_address():
    """A server that answers "look over there" is refused, not followed."""
    asked = []

    class Moves(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            asked.append(self.path)
            self.send_response(302)
            self.send_header("Location", "/elsewhere")
            self.end_headers()
        do_GET = do_POST

        def log_message(self, *a):
            pass
    s = http.server.HTTPServer(("127.0.0.1", 0), Moves)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    try:
        with pytest.raises(RunError, match="302"):
            alerts._call(f"http://127.0.0.1:{s.server_address[1]}/first", {})
    finally:
        s.shutdown()
        s.server_close()
    assert asked == ["/first"]


def test_setting_up_ntfy_and_switching_it_off(lab, post, person, capsys):
    person("ntfy", "")
    assert cli.main(["alerts"]) == 0
    to = alerts.load()
    assert to["topic"] in capsys.readouterr().out and post.sent[0][1]["topic"] == to["topic"]
    assert stat.S_IMODE((store.home() / alerts.FILE).stat().st_mode) == 0o600
    assert cli.main(["alerts", "--test"]) == 0 and len(post.sent) == 2
    assert cli.main(["alerts", "--off"]) == 0 and alerts.load() is None and cli.main(["alerts", "--test"]) == 2


def test_the_telegram_chat_is_the_one_that_sent_the_code(lab, post, person, monkeypatch, capsys):
    """Anybody can write to a bot. Only you can see the code on your screen."""
    person("telegram", "")
    monkeypatch.setattr(alerts.getpass, "getpass", lambda prompt: TOKEN)
    monkeypatch.setattr(alerts.secrets, "token_hex", lambda n: "c0de12")
    said = lambda text, chat, kind="private": {"message": {"text": text, "chat": {"id": chat, "type": kind}}}
    post.answers.append({"ok": True, "result": [said("/start", 1), said("c0de12", 2, "group"), {"edited_message": {}}, said("c0de12", 3)]})
    assert cli.main(["alerts"]) == 0
    assert alerts.load()["chat"] == 3 and post.sent[-1][1]["chat_id"] == 3 and TOKEN not in capsys.readouterr().out
    cli.main(["alerts", "--off"])
    person("telegram", "")
    post.answers.append({"ok": True, "result": [said("hello", 1)]})
    assert cli.main(["alerts"]) == 2 and alerts.load() is None


@pytest.mark.parametrize("text", ["", "[]", '{"to": "ntfy", "topic": "x/../y"}', '{"to": "telegram", "token": "a/b", "chat": 1}', '{"to": "mail"}'])
def test_a_damaged_settings_file_is_said_and_not_used(lab, steps, post, capsys, text):
    lab.start(steps)
    store.write_private(store.home() / alerts.FILE, text)
    assert cli.work(lab.run) == 0 and post.sent == [] and re.search("set the alerts up again", capsys.readouterr().out)
