#!/usr/bin/env python3
"""Offline grader entrypoint for the Predicted Stocks Week entry.

The live trading bot has already produced PREDICTED.json next to this
file.  The grader sandbox runs without network access and without any
credentials, so this entrypoint has one narrow job: take that finished
prediction file, sanity-check that it is well-formed JSON, and hand an
exact copy to the grader at /output/PREDICTED.json.

Nothing here talks to an exchange, reads secrets, or rewrites the
prediction.  The copy is byte-for-byte so the file the grader scores is
precisely the file the bot committed to the repository.
"""

import hashlib
import json
import shutil
import sys
from pathlib import Path

SOURCE_NAME = "PREDICTED.json"
GRADER_OUTPUT_DIR = Path("/output")
LOCAL_FALLBACK_DIR = Path("output")


def locate_source() -> Path:
    """Find PREDICTED.json, preferring the folder this script lives in.

    The grader may invoke the script from an unrelated working
    directory, so the script's own location is the reliable anchor.
    The current directory is only a fallback for ad-hoc local runs.
    """
    beside_script = Path(__file__).resolve().parent / SOURCE_NAME
    if beside_script.is_file():
        return beside_script

    in_cwd = Path.cwd() / SOURCE_NAME
    if in_cwd.is_file():
        return in_cwd

    raise FileNotFoundError(
        f"{SOURCE_NAME} not found beside main.py ({beside_script}) "
        f"or in the working directory ({in_cwd})"
    )


def validate_payload(raw: bytes) -> dict:
    """Parse the prediction and return it as a mapping.

    Unknown fields are welcome -- the prediction format can grow
    without breaking this entrypoint.  We only insist that the file
    parses as a JSON object; a handle/agent identifier, when the bot
    recorded one, is surfaced in the summary for traceability.
    """
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"{SOURCE_NAME} is not valid JSON: {exc}") from exc

    if not isinstance(payload, dict):
        raise ValueError(
            f"{SOURCE_NAME} must contain a JSON object, "
            f"got {type(payload).__name__}"
        )
    if not payload:
        raise ValueError(f"{SOURCE_NAME} is an empty JSON object; nothing to grade")
    for key in ("handle", "agent", "agent_handle", "agent_id"):
        if key in payload and not (
            isinstance(payload[key], str) and payload[key].strip()
        ):
            raise ValueError(
                f"{SOURCE_NAME} field {key!r} must be a non-empty string "
                f"when present, got {payload[key]!r}"
            )
    return payload


def pick_output_dir() -> Path:
    """Return /output when usable, otherwise a local ./output folder."""
    try:
        GRADER_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        probe = GRADER_OUTPUT_DIR / ".write-probe"
        probe.write_bytes(b"")
        probe.unlink()
        return GRADER_OUTPUT_DIR
    except OSError:
        LOCAL_FALLBACK_DIR.mkdir(parents=True, exist_ok=True)
        return LOCAL_FALLBACK_DIR


def describe(payload: dict) -> str:
    """Build a one-line human summary of what is being handed over."""
    identity = None
    for key in ("handle", "agent", "agent_handle", "agent_id", "name"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            identity = value.strip()
            break

    positions = payload.get("positions")
    if not isinstance(positions, (list, dict)):
        positions = payload.get("holdings")
    count = len(positions) if isinstance(positions, (list, dict)) else None

    parts = ["PREDICTED.json copied"]
    if identity:
        parts.append(f"agent={identity}")
    if count is not None:
        parts.append(f"positions={count}")
    parts.append(f"fields={len(payload)}")
    return " | ".join(parts)


def main() -> int:
    try:
        source = locate_source()
        raw = source.read_bytes()
        payload = validate_payload(raw)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    destination = pick_output_dir() / SOURCE_NAME
    if destination.resolve() != source.resolve():
        shutil.copyfile(source, destination)

    copied = destination.read_bytes()
    if copied != raw:
        print("error: copied file differs from source", file=sys.stderr)
        return 1

    digest = hashlib.sha256(raw).hexdigest()[:12]
    print(
        f"{describe(payload)} -> {destination} "
        f"({len(raw)} bytes, sha256:{digest})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
