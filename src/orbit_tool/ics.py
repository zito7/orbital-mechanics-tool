"""Export des passages au format iCalendar (.ics), lisible par tous les calendriers.

Chaque passage devient un événement avec un rappel 5 minutes avant. Format : RFC 5545.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from datetime import UTC, datetime

from .tracking import Pass


def _fmt(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def _escape(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\n", "\\n"))


def _fold(line: str) -> str:
    """Les lignes iCalendar ne doivent pas dépasser 75 octets : on les replie."""
    raw = line.encode()
    if len(raw) <= 75:
        return line
    parts, chunk = [], b""
    for ch in line:
        b = ch.encode()
        if len(chunk) + len(b) > (75 if not parts else 74):
            parts.append(chunk.decode())
            chunk = b""
        chunk += b
    parts.append(chunk.decode())
    return "\r\n ".join(parts)


def passes_to_ics(passes: Iterable[Pass], satellite: str, descriptions: Iterable[str],
                  place: str = "", now: datetime | None = None) -> str:
    stamp = _fmt(now or datetime.now(UTC))
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Lenz//Outil de mecanique orbitale//FR",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH"]
    for i, (p, desc) in enumerate(zip(passes, descriptions, strict=True)):
        lines += [
            "BEGIN:VEVENT",
            f"UID:{_fmt(p.rise)}-{i}-{hashlib.sha1(satellite.encode()).hexdigest()[:8]}"
            "@orbital-mechanics-tool",
            f"DTSTAMP:{stamp}",
            f"DTSTART:{_fmt(p.rise)}",
            f"DTEND:{_fmt(p.set)}",
            _fold(f"SUMMARY:{_escape(f'{satellite} passe au-dessus de toi')}"),
            _fold(f"DESCRIPTION:{_escape(desc)}"),
        ]
        if place:
            lines.append(_fold(f"LOCATION:{_escape(place)}"))
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:-PT5M",
                  _fold(f"DESCRIPTION:{_escape(satellite)} dans 5 minutes"), "END:VALARM",
                  "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
