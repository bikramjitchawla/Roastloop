"""Bounded recovery helpers. The controller owns limits and state transitions."""
import hashlib
import re
from time import sleep

from .process import Stopped


def delay(error, attempt):
    """Back off only for recognizable transient provider or transport errors."""
    if re.search(r"\b(?:429|502|503|504)\b|rate limit|temporarily unavailable|connection (?:reset|timed out)|"
                 r"no answer within|too many requests", error, re.I):
        return 2 ** min(attempt, 4)
    return 0


def wait(seconds, stopped):
    for _ in range(seconds * 5):
        if stopped():
            raise Stopped
        sleep(.2)
    if stopped():
        raise Stopped


def signature(log):
    """Ignore volatile test timings while retaining assertion values and exit codes."""
    stable = re.sub(r"\b\d+(?:\.\d+)?\s*(?:ms|s|seconds?)\b", "<time>", log)
    stable = re.sub(r"/steps/\d+-verify/export/", "/steps/verify/export/", stable)
    stable = re.sub(r"0x[0-9a-fA-F]{6,}", "<address>", stable)
    return hashlib.sha256(stable.encode()).hexdigest()
