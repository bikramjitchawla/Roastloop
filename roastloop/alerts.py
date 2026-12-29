"""A message on your phone when a run is done or needs you, through ntfy or a Telegram bot of your own.

Only this leaves the computer: the project's name, the title you gave the run, what happened in one sentence of
ours, and the run's id. No code, no file names, nothing that an agent wrote. An alert can never change or stop a run.
"""
import getpass
import http.client
import json
import re
import secrets
import time
import urllib.error
import urllib.request

from . import leaks, qr, report, store
from .store import RunError

FILE = "alerts.json"            # in roastloop's own folder, readable by you only; no agent may read it (see private.py)
NTFY, TELEGRAM = "https://ntfy.sh/", "https://api.telegram.org/bot"
TOKEN, TOPIC = r"[0-9]{6,12}:[A-Za-z0-9_-]{30,50}", r"[A-Za-z0-9_-]{16,64}"
NEEDS = {"questions": "Claude has a question for you.", "disagree": "Claude and Codex disagree. You decide.",
         "size": "The change is bigger than your limit.", "calls": "The limit of agent calls is used up.", "budget": "The Claude budget is used up.",
         "tests": "Claude could not write a test that fails today.",
         "rounds": "There is still a problem after the last allowed round.", "secret": "A change seemed to add a secret, so it was thrown away.",
         "forbidden": "A change touched files it must not, so it was thrown away."}


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None                 # the token goes to the address above and nowhere else


_web = urllib.request.build_opener(_Stay)


def load() -> dict | None:
    path = store.home() / FILE
    if not path.exists():
        return None
    try:
        s = json.loads(path.read_text(encoding="utf-8"))
        good = (s["to"] == "ntfy" and re.fullmatch(TOPIC, s["topic"])
                or s["to"] == "telegram" and re.fullmatch(TOKEN, s["token"]) and re.fullmatch(r"-?[0-9]{1,20}", str(s["chat"])))
    except (OSError, ValueError, KeyError, TypeError):
        good = None
    if not good:
        raise RunError(f"{path} cannot be used: set the alerts up again with `roastloop alerts`")
    return s


def _call(address: str, body: dict) -> dict:
    """Errors never show the address, because Telegram's holds the token."""
    ask = urllib.request.Request(address, json.dumps(body).encode(), {"Content-Type": "application/json", "User-Agent": "roastloop"})
    for last in (False, True):
        try:
            with _web.open(ask, timeout=10) as r:
                said = json.loads(r.read(1_000_000))
                return said if isinstance(said, dict) else {}
        except urllib.error.HTTPError as e:
            why = {401: "the token is wrong", 404: "the token is wrong", 403: "the bot may not write to you: send it a message first",
                   409: "another program is already reading this bot's messages", 429: "too many messages"}.get(e.code, "it was refused")
            raise RunError(f"{why} (code {e.code})") from None
        except (OSError, ValueError, http.client.HTTPException) as e:
            reason = str(getattr(e, "reason", ""))
            if "CERTIFICATE_VERIFY" in reason:
                raise RunError("Python has no certificates here. On a Mac, run `Install Certificates.command` from Python's folder in Applications") from None
            if last:
                raise RunError(f"no connection ({type(e).__name__})") from None
            time.sleep(2)
    return {}


def send(title: str, text: str, to: dict) -> None:
    if to["to"] == "ntfy":
        _call(NTFY, {"topic": to["topic"], "title": title, "message": text})
    else:
        _call(f"{TELEGRAM}{to['token']}/sendMessage", {"chat_id": to["chat"], "text": f"{title}\n{text}"})


def words(run) -> tuple[str, str]:
    """What is sent about this run. Nothing, if it is not at a point that concerns you."""
    s = run.state
    ship, by_rules = s.get("ship") or {}, (s.get("approval") or {}).get("by") == "rules"
    if s["status"] == "approved":
        what = ("shipping stopped", "It is approved, but the push or the deploy did not finish.") if ship.get("problem") else \
               ("deployed", "Approved, pushed and deployed.") if ship.get("deployed") else \
               ("pushed", "Approved and pushed.") if ship.get("pushed") else ("approved", "Approved.")
        what = (what[0], what[1] + (" Your rules let it pass without you." if by_rules else ""))
    else:
        what = {"ready": ("ready for you", "Tested and reviewed. It waits for your approval."),
                "needs_you": ("needs you", NEEDS.get(s["reason_code"], "It waits for your decision.")),
                "failed": ("failed", "The run stopped with an error.")}.get(s["status"])
    if not what:
        return "", ""
    name = " ".join(report.clean(s["title"]).split())[:100]
    if leaks.kind(name):
        name = "(title left out: it looks like it holds a secret)"
    return f"{s['project']['name']}: {what[0]}", f"{name}\n{what[1]}\nroastloop status {s['id'][:15]}"


def tell(run, say=print) -> None:
    """Send the alert for where this run is now."""
    _send(lambda: words(run), say)


def note(project: str, what: str, text: str, say=print) -> None:
    """Something about a whole project, in words of ours."""
    _send(lambda: (f"{project}: {what}", text), say)


def _send(message, say) -> None:
    """Whatever goes wrong here is said, and is not the run's problem."""
    try:
        to = load()
        title, text = message() if to else ("", "")
        if title:
            send(title, text, to)
    except RunError as e:
        say(f"- The alert to your phone was not sent: {e}")
    except Exception as e:
        say(f"- The alert to your phone was not sent ({type(e).__name__})")


# ---- setting it up -------------------------------------------------------------------------------------------------
def set_up() -> None:
    kind = input("- Where do you want them? Type `ntfy` (an app, no account) or `telegram` (a bot of your own): ").strip().lower()
    if kind == "ntfy":
        to = {"to": "ntfy", "topic": f"roastloop-{secrets.token_urlsafe(18)}"}
        address = NTFY + to["topic"]
        print(f"- Install the ntfy app on your phone, tap +, and subscribe to this topic:\n\n  {to['topic']}\n")
        if code := qr.text(address):
            print(f"- Or scan this and subscribe on that page:\n\n{code}\n")
        print("- The name is the password: whoever knows it can read your alerts.")
        input("- Press Enter when you have subscribed: ")
    elif kind == "telegram":
        print("- In Telegram, write to @BotFather, send /newbot, and copy the token it gives you.\n"
              "- Use a new bot. One that another program of yours reads messages from can get in its way.")
        token = getpass.getpass("- Paste the token (it is not shown): ").strip()
        if not re.fullmatch(TOKEN, token):
            raise RunError("that is not a bot token: it looks like 123456789:AbC...")
        code = secrets.token_hex(3)
        input(f"- Now open your new bot in Telegram and send it this message: {code}\n- Then press Enter here: ")
        to = {"to": "telegram", "token": token, "chat": _chat(token, code)}
    else:
        raise RunError("nothing was changed: type ntfy or telegram")
    send("roastloop", "Alerts work. You get one when a run is done or needs you.", to)
    store.write_private(store.home() / FILE, json.dumps(to) + "\n")
    print("- Sent a test message. If it arrived, you are done.")


def _chat(token: str, code: str) -> int:
    """Whoever sent the code from this screen is you. Anybody can write to a bot, so the first message proves nothing."""
    for update in _call(f"{TELEGRAM}{token}/getUpdates", {"timeout": 0}).get("result") or []:
        message = update.get("message") or {}
        chat = message.get("chat") or {}
        if str(message.get("text", "")).strip() == code and chat.get("type") == "private" and isinstance(chat.get("id"), int):
            return chat["id"]
    raise RunError("the bot has not received that code: send exactly that to your bot in a private chat, and try again")
