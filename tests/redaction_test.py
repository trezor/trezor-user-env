import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import redaction  # noqa: E402

SECRET = "taxation is theft"
SECRET_HEX = SECRET.encode().hex()


def test_request_secrets_are_redacted():
    request = {
        "type": "emulator-setup",
        "mnemonic": SECRET,
        "pin": "1234",
        "passphrase_protection": True,
        "label": "QA",
        "id": "7",
    }
    assert redaction.redact_request(request) == {**request, "mnemonic": "<redacted>"}
    assert redaction.redact_request({"type": "emulator-input", "value": SECRET}) == {
        "type": "emulator-input",
        "value": "<redacted>",
    }
    assert redaction.redact_request({"type": "emulator-input-pin", "pin": "1234"}) == {
        "type": "emulator-input-pin",
        "pin": "1234",
    }


def test_passphrase_screen_body_is_redacted():
    response = {
        "response": {"title": "Passphrase wallet", "body": SECRET},
        "id": "16",
        "success": True,
    }
    assert redaction.redact_response(response) == {
        **response,
        "response": {"title": "Passphrase wallet", "body": "<redacted>"},
    }


def test_other_screens_and_fields_are_kept():
    response = {
        "response": {"title": "Confirm address", "body": "bc1q…"},
        "id": "1",
        "success": True,
    }
    assert redaction.redact_response(response) == response
    assert redaction.redact_response({"response": "Pressed YES"}) == {
        "response": "Pressed YES"
    }


def test_debug_state_mnemonic_secret_is_redacted():
    response = {"response": {"mnemonic_secret": SECRET_HEX, "layout_lines": ["Home"]}}
    assert redaction.redact_response(response) == {
        "response": {"mnemonic_secret": "<redacted>", "layout_lines": ["Home"]}
    }


def test_debug_state_passphrase_screen_lines_are_redacted():
    response = {
        "response": {
            "mnemonic_secret": SECRET_HEX,
            "layout_lines": ["Passphrase wallet", SECRET, "Continue"],
            "pin": None,
        }
    }
    assert redaction.redact_response(response) == {
        "response": {
            "mnemonic_secret": "<redacted>",
            "layout_lines": "<redacted>",
            "pin": None,
        }
    }


def test_emulator_log_lines():
    cases = {
        f"    passphrase: '{SECRET}'\n": "    passphrase: <redacted>\n",
        f"    mnemonics: ['{SECRET}']\n": "    mnemonics: <redacted>\n",
        f"    input: '{SECRET}'\n": "    input: <redacted>\n",
        f"50.934 \x1b[35mapps.base\x1b[0m \x1b[32mDBG\x1b[0m New session with sid 3 and passphrase {SECRET} created.\n": "50.934 \x1b[35mapps.base\x1b[0m \x1b[32mDBG\x1b[0m New session with sid 3 and passphrase <redacted> created.\n",
        f"47.480 \x1b[35mtrezor.wire.message_handler\x1b[0m \x1b[32mDBG\x1b[0m Buffer to be parsed to a LoadedMessage: 0a12{SECRET_HEX}1800\n": "47.480 \x1b[35mtrezor.wire.message_handler\x1b[0m \x1b[32mDBG\x1b[0m Buffer to be parsed to a LoadedMessage: <redacted>\n",
        "    on_device: False\n": "    on_device: False\n",
        "received message contents:\n": "received message contents:\n",
        "no newline at end": "no newline at end\n",
    }
    for line, expected in cases.items():
        assert redaction.redact_emulator_log_line(line.encode()) == expected.encode()


def test_redacting_logfile_round_trip(tmp_path):
    log_path = tmp_path / "emulator.log"
    handle = redaction.open_redacting_logfile(str(log_path))
    handle.write(f"    passphrase: '{SECRET}'\n")
    handle.write("plain line\n")
    handle.close()

    for _ in range(50):
        content = log_path.read_text()
        if "plain line" in content:
            break
        time.sleep(0.05)
    assert content == "    passphrase: <redacted>\nplain line\n"
    assert SECRET not in content
