"""Keeps wallet secrets out of the controller log and the emulator log.

The firmware emulator is a debug build and dumps every decoded message, so a
passphrase or a mnemonic that reaches the device is printed in plain text and in
hex; the controller echoes requests and display reads that carry them too.
"""

from __future__ import annotations

import os
import re
import threading
from typing import Any, TextIO

REDACTED = "<redacted>"

# Request fields that carry a wallet secret: emulator-setup mnemonic, emulator-input value.
SECRET_REQUEST_KEYS = frozenset({"mnemonic", "passphrase", "value"})
# Response fields that carry one: DebugLinkState.mnemonic_secret.
SECRET_RESPONSE_KEYS = frozenset({"mnemonic_secret"})

# Protobuf dump fields printed by the firmware as `    passphrase: '...'`.
_DUMP_FIELD = re.compile(rb"^(\s*(?:passphrase|mnemonics|mnemonic_secret|input): ).*$")
_SESSION_LINE = re.compile(rb"(New session with sid \d+ and passphrase ).*( created\.)")
_PARSED_BUFFER = re.compile(rb"(Buffer to be parsed to a LoadedMessage: )[0-9a-fA-F]+")


def redact_request(request: dict[str, Any]) -> dict[str, Any]:
    return {
        key: REDACTED if key in SECRET_REQUEST_KEYS else value
        for key, value in request.items()
    }


def redact_response(response: Any) -> Any:
    if isinstance(response, dict):
        if _is_passphrase_screen(response):
            return {**response, "body": REDACTED}
        hide_layout = _is_passphrase_layout(response)
        return {
            key: (
                REDACTED
                if key in SECRET_RESPONSE_KEYS
                or (key == "layout_lines" and hide_layout)
                else redact_response(value)
            )
            for key, value in response.items()
        }
    if isinstance(response, list):
        return [redact_response(item) for item in response]
    return response


def _is_passphrase_screen(response: dict[str, Any]) -> bool:
    return (
        "body" in response
        and isinstance(response.get("title"), str)
        and "passphrase" in response["title"].lower()
    )


# DebugLinkState.layout_lines holds the whole screen, passphrase included on its screens.
def _is_passphrase_layout(response: dict[str, Any]) -> bool:
    lines = response.get("layout_lines")
    return isinstance(lines, list) and any(
        isinstance(line, str) and "passphrase" in line.lower() for line in lines
    )


def redact_emulator_log_line(line: bytes) -> bytes:
    line = (
        _DUMP_FIELD.sub(rb"\g<1>" + REDACTED.encode(), line.rstrip(b"\r\n"), count=1)
        + b"\n"
    )
    line = _SESSION_LINE.sub(rb"\g<1>" + REDACTED.encode() + rb"\g<2>", line, count=1)
    return _PARSED_BUFFER.sub(rb"\g<1>" + REDACTED.encode(), line, count=1)


def open_redacting_logfile(path: str) -> TextIO:
    """Returns a handle a subprocess can write to; every line lands in `path` redacted."""
    read_fd, write_fd = os.pipe()
    target = open(path, "ab")

    def pump() -> None:
        with os.fdopen(read_fd, "rb") as source:
            for line in source:
                target.write(redact_emulator_log_line(line))
                target.flush()
        target.close()

    threading.Thread(target=pump, name="log-redaction", daemon=True).start()
    return os.fdopen(write_fd, "w")
