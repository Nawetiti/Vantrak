"""Flux calendrier (.ics) à s'abonner sur iPhone : une alerte 30 min avant chaque séance."""
from __future__ import annotations

import datetime as dt


def _esc(t: str) -> str:
    return (t or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    out, b = [], line.encode()
    while len(b) > 74:
        cut = 74
        while (b[cut] & 0xC0) == 0x80:
            cut -= 1
        out.append(b[:cut].decode())
        b = b[cut:]
    out.append(b.decode())
    return "\r\n ".join(out)


def _utc(iso: str) -> str:
    return iso.replace("-", "").replace(":", "")[:15] + "Z"


def build(name: str, events: list[dict], site_url: str, alarm_min=30) -> str:
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    L = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Vantrak//FR", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
         f"X-WR-CALNAME:{_esc(name)}", "X-WR-TIMEZONE:Europe/Paris", "REFRESH-INTERVAL;VALUE=DURATION:PT6H",
         "X-PUBLISHED-TTL:PT6H"]
    for e in events:
        url = f"{site_url}#/course/{e['id']}"
        where = ", ".join(x for x in (e.get("circuit"), e.get("country")) if x)
        timed = [s for s in e.get("sessions", []) if s.get("start", "")[:4].isdigit() and not s.get("cancelled")]
        if timed:
            for i, s in enumerate(timed):
                start = s["start"]
                end = s.get("end") or (dt.datetime.fromisoformat(start.rstrip("Z")) + dt.timedelta(hours=1)).isoformat()
                L += ["BEGIN:VEVENT", f"UID:{e['id']}-{i}@vantrak", f"DTSTAMP:{now}",
                      f"DTSTART:{_utc(start)}", f"DTEND:{_utc(end)}",
                      _fold(f"SUMMARY:{_esc(e['series_name'] + ' · ' + s['name'] + ' · ' + e['title'])}"),
                      _fold(f"LOCATION:{_esc(where)}"), _fold(f"URL:{url}"),
                      "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_esc(s['name'])}",
                      f"TRIGGER:-PT{alarm_min}M", "END:VALARM", "END:VEVENT"]
        else:
            end = (dt.date.fromisoformat(e["end"]) + dt.timedelta(days=1)).strftime("%Y%m%d")
            L += ["BEGIN:VEVENT", f"UID:{e['id']}@vantrak", f"DTSTAMP:{now}",
                  f"DTSTART;VALUE=DATE:{e['start'].replace('-', '')}", f"DTEND;VALUE=DATE:{end}",
                  _fold(f"SUMMARY:{_esc(e['series_name'] + ' · ' + e['title'])}"),
                  _fold(f"LOCATION:{_esc(where)}"), _fold(f"URL:{url}"), "TRANSP:TRANSPARENT", "END:VEVENT"]
    L.append("END:VCALENDAR")
    return "\r\n".join(L) + "\r\n"
