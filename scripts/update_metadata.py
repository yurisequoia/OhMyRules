#!/usr/bin/env python3
"""Keep the published file when the generated rule body is unchanged."""

from pathlib import Path

LAST_UPDATE = b"# Last Update: "
TOTAL_RULES = b"# Total Rules: "


def update_metadata(staged_file: Path, published_file: Path, timestamp: bytes) -> None:
    body = staged_file.read_bytes().replace(b"\r\n", b"\n")
    rule_count = body.count(b"\n") + int(bool(body) and not body.endswith(b"\n"))
    try:
        published = published_file.read_bytes()
    except FileNotFoundError:
        published = b""

    old_parts = published.replace(b"\r\n", b"\n").split(b"\n", 2)
    if (
        len(old_parts) == 3
        and old_parts[0].startswith(LAST_UPDATE)
        and old_parts[0][len(LAST_UPDATE):]
        and old_parts[1] == TOTAL_RULES + str(rule_count).encode()
        and old_parts[2] == body
    ):
        staged_file.write_bytes(published)
        return

    header = LAST_UPDATE + timestamp + b"\n" + TOTAL_RULES + str(rule_count).encode() + b"\n"
    staged_file.write_bytes(header + body)
