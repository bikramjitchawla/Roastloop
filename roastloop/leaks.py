"""Find passwords, keys and tokens in the lines a change adds.

It knows common formats and will miss others, so it is a net under the other rules, not a replacement for them.
What it finds is named by file, line and kind. The value itself is never returned, shown or logged.
"""
import math
import re

KINDS = (
    ("a private key", r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY"),
    ("an AWS key", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("a GitHub token", r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{50,})"),
    ("a GitLab token", r"\bglpat-[A-Za-z0-9_-]{20,}"),
    ("an Anthropic or OpenAI key", r"\bsk-(?=[A-Za-z0-9_-]*[0-9])(?=[A-Za-z0-9_-]*[A-Z])[A-Za-z0-9_-]{32,}"),
    ("a Google key", r"\bAIza[0-9A-Za-z_-]{35}"),
    ("a Slack token", r"\bxox[abeprs]-[0-9A-Za-z-]{20,}"),
    ("a Stripe key", r"\b[rs]k_live_[0-9A-Za-z]{20,}"),
    ("a Telegram bot token", r"\b[0-9]{8,10}:[A-Za-z0-9_-]{35}(?![A-Za-z0-9_-])"),
    ("a signed web token", r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{16,}"),
    ("a password in a URL", r"\b[a-z][a-z0-9+.-]*://[^\s:/@{}$<>]+:[^\s:/@{}$<>]{8,}@"),
)
_KINDS = [(name, re.compile(rule)) for name, rule in KINDS]
# NAME = "value", where the name says secret and the value looks random.
_NAMED = re.compile(r"""(?i)(?:secret|token|passw(?:or)?d|api_?key|private_?key|access_?key|credential)s?["']?\s*[:=]\s*["']?([A-Za-z0-9+/=_-]{16,})""")


def _random(value: str) -> bool:
    counts = [value.count(c) for c in set(value)]
    bits = -sum(n / len(value) * math.log2(n / len(value)) for n in counts)
    return bits >= 3.5 and bool(re.search(r"[0-9]", value)) and bool(re.search(r"[A-Za-z]", value))


def kind(line: str) -> str:
    """What this line seems to hold, or ''."""
    found = next((name for name, rule in _KINDS if rule.search(line)), "")
    if not found and any(_random(m.group(1)) for m in _NAMED.finditer(line)):
        found = "a password, key or token"
    return found


def in_diff(diff: str) -> list[str]:
    """`diff` is git's own output with -U0, so every line in a hunk is an added or a removed one."""
    out, path, line, left = [], "", 0, 0
    for text in diff.split("\n"):
        if left:
            if text.startswith("+"):
                left -= 1
                if found := kind(text[1:]):
                    out.append(f"{path}:{line} looks like {found}")
                line += 1
        elif text.startswith("+++ "):
            path = text[4:].rstrip("\t").strip('"').removeprefix("b/")
        elif m := re.match(r"@@ -\S+ \+(\d+)(?:,(\d+))? @@", text):
            line, left = int(m[1]), int(m[2] or 1)
    return out
