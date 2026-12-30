"""Formule 1 : OpenF1 (séances et résultats de chaque séance) + Jolpica (classements)."""
from __future__ import annotations

from .common import country_zone, http_get, log

OPENF1 = "https://api.openf1.org/v1"
JOLPICA = "https://api.jolpi.ca/ergast/f1"

KIND = {"Practice": "practice", "Qualifying": "qualifying", "Race": "race"}
NAMES_FR = {
    "Practice 1": "Essais libres 1", "Practice 2": "Essais libres 2", "Practice 3": "Essais libres 3",
    "Qualifying": "Qualifications", "Sprint Qualifying": "Qualifications sprint", "Sprint Shootout": "Qualifications sprint",
    "Sprint": "Course sprint", "Race": "Course",
}


def _results(session_key: int, cache: dict, top=10) -> list[dict]:
    key = f"openf1:{session_key}"
    if key in cache:
        return cache[key]
    res = http_get(f"{OPENF1}/session_result", params={"session_key": session_key}, as_json=True) or []
    if not res:
        return []
    drivers = http_get(f"{OPENF1}/drivers", params={"session_key": session_key}, as_json=True) or []
    names = {d["driver_number"]: (d.get("full_name", "").title(), d.get("team_name", "")) for d in drivers}
    rows = []
    ranked = [r for r in res if isinstance(r.get("position"), int)]
    for r in sorted(ranked, key=lambda r: r["position"])[:top]:
        name, team = names.get(r.get("driver_number"), (f"#{r.get('driver_number')}", ""))
        info = ""
        gap = r.get("gap_to_leader")
        if isinstance(gap, list):  # qualifications : un écart par partie (Q1, Q2, Q3)
            gap = next((g for g in reversed(gap) if g is not None), None)
        if isinstance(gap, (int, float)) and gap:
            info = f"+{gap:.3f} s"
        elif isinstance(gap, str) and gap not in ("0", ""):
            info = gap
        rows.append({"pos": r["position"], "name": name, "team": team, "info": info})
    cache[key] = rows
    return rows


def load(year: int, cache: dict, now: str) -> list[dict]:
    """Week-ends de F1 de l'année, avec séances et résultats (vide si OpenF1 n'a pas encore la saison)."""
    sessions = http_get(f"{OPENF1}/sessions", params={"year": year}, as_json=True) or []
    if not sessions:
        return []
    meetings: dict[int, list] = {}
    for s in sessions:
        meetings.setdefault(s["meeting_key"], []).append(s)
    meta = {m["meeting_key"]: m for m in (http_get(f"{OPENF1}/meetings", params={"year": year}, as_json=True) or [])}
    events = []
    for mk, ss in meetings.items():
        ss.sort(key=lambda s: s["date_start"])
        m = meta.get(mk, {})
        if "test" in (m.get("meeting_name", "") + m.get("meeting_official_name", "")).lower():
            continue
        cz = country_zone(ss[0].get("country_name")) or ("", "")
        out_sessions = []
        for s in ss:
            done = (s.get("date_end") or s["date_start"])[:19] < now
            out_sessions.append({
                "name": NAMES_FR.get(s["session_name"], s["session_name"]),
                "kind": "sprint" if "Sprint" in s["session_name"] and s["session_type"] == "Race" else
                        KIND.get(s["session_type"], "other"),
                "start": s["date_start"][:19] + "Z", "end": s.get("date_end", "")[:19] + "Z" if s.get("date_end") else "",
                "cancelled": bool(s.get("is_cancelled")),
                "results": _results(s["session_key"], cache) if done and not s.get("is_cancelled") else [],
            })
        events.append({
            "name": m.get("meeting_name") or f"GP {ss[0].get('country_name', '')}",
            "circuit": m.get("circuit_short_name") or ss[0].get("circuit_short_name", ""),
            "location": ss[0].get("location", ""),
            "country": cz[0], "zone": cz[1],
            "start": ss[0]["date_start"][:10], "end": ss[-1]["date_start"][:10],
            "sessions": out_sessions, "source": "OpenF1",
        })
    log(f"  OpenF1 {year} : {len(events)} week-ends")
    return events


def standings() -> list[dict]:
    out = []
    d = http_get(f"{JOLPICA}/current/driverStandings.json", as_json=True)
    try:
        lst = d["MRData"]["StandingsTable"]["StandingsLists"][0]
        rows = [{"pos": int(s["position"]), "name": f"{s['Driver']['givenName']} {s['Driver']['familyName']}",
                 "team": s["Constructors"][0]["name"] if s.get("Constructors") else "", "points": s["points"]}
                for s in lst["DriverStandings"][:20]]
        out.append({"title": f"Pilotes {lst['season']}", "column": "Pilote", "rows": rows})
    except (TypeError, KeyError, IndexError):
        pass
    d = http_get(f"{JOLPICA}/current/constructorStandings.json", as_json=True)
    try:
        lst = d["MRData"]["StandingsTable"]["StandingsLists"][0]
        rows = [{"pos": int(s["position"]), "name": s["Constructor"]["name"], "points": s["points"]}
                for s in lst["ConstructorStandings"]]
        out.append({"title": f"Constructeurs {lst['season']}", "column": "Écurie", "rows": rows})
    except (TypeError, KeyError, IndexError):
        pass
    return out
