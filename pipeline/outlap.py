"""Horaires des séances hors F1 et NASCAR : planning ouvert du projet Outlap (licence MIT, https://outlap.lol/api).

Il est reconstruit chaque heure depuis les sites officiels des championnats. Une épreuve sans horaire publié
y reste « toute la journée » : on n'invente donc jamais d'heure.
"""
from __future__ import annotations

import datetime as dt
import re

from .common import country_zone, http_get, log

URL = "https://raw.githubusercontent.com/fstabber/outlap/data/schedule.json"
# nos séries -> les leurs
SERIES = {
    "f2": "f2", "f3": "f3", "f1-academy": "f1academy", "freca": "freca", "indycar": "indycar", "indy-nxt": "indynxt",
    "super-formula": "superformula", "formula-e": "formulae", "wec": "wec", "elms": "elms", "alms": "alms",
    "le-mans-cup": "lemanscup", "imsa": "imsa", "igtc": "igtc", "24h-series": "h24", "nls": "nls",
    "super-taikyu": "supertaikyu", "gtwc-europe": "gtwce", "gtwc-america": "gtwca", "gtwc-asia": "gtwcasia",
    "gtwc-australia": "gtwcaus", "dtm": "dtm", "super-gt": "supergt", "british-gt": "britishgt",
    "adac-gt-masters": "gtmasters", "porsche-supercup": "supercup", "btcc": "btcc", "tcr-world": "tcr",
    "supercars": "supercars", "wrc": "wrc", "erc": "erc", "w2rc": "w2rc", "world-rx": "rallycross",
}
WORDS = [
    (r"\bfree practice\b|\bpractice\b", "Essais libres"), (r"\bqualifying session\b|\bqualifying\b|\bqualifications\b", "Qualifications"),
    (r"\bfeature race\b", "Course principale"), (r"\bsprint race\b|\bsprint\b", "Course sprint"), (r"\brace\s*(?=\d)", "Course "),
    (r"\brace\b", "Course"), (r"\bround (\d+)\b", r"Manche \1 ·"), (r"\bpart (\d)", r"partie \1"), (r"\bgroup\b", "groupe"),
    (r"\bdriver\b", "pilote"), (r"\bofficial tests?\b", "Essais officiels"), (r"\bmorning session\b", "matin"),
    (r"\bafternoon session\b", "après-midi"), (r"\bbronze drivers? (only|collective test)\b", "pilotes Bronze"),
    (r"\bwarm[ -]?up\b", "Warm-up"), (r"\bclasses\b\s*", ""), (r"\bsession\b", "séance"),
]


def _name(text: str) -> str:
    for pat, rep in WORDS:
        text = re.sub(pat, rep, text, flags=re.I)
    m = re.match(r"^(.*?)\s+-\s+(.+)$", text)  # « Qualifications 1 - GT3 » : la catégorie entre parenthèses
    text = f"{m.group(1)} ({m.group(2)})" if m else text
    text = re.sub(r"\s+", " ", text).strip()
    return text[:1].upper() + text[1:]


def load(cache: dict) -> dict[str, list[dict]]:
    """Épreuves par série (identifiant Vantrak). Si la source est en panne, on garde la dernière copie."""
    data = http_get(URL, as_json=True)
    if data and data.get("events"):
        theirs: dict[str, list[dict]] = {}
        for e in data["events"]:
            timed = [] if e.get("allDay") else [
                {"name": _name(x["name"]), "kind": x.get("kind") if x.get("kind") in ("practice", "qualifying", "sprint", "race") else "practice",
                 "start": x["start"][:19] + "Z", "end": (x.get("end") or "")[:19] + "Z" if x.get("end") else "",
                 "cancelled": False, "results": []}
                for x in e.get("sessions", []) if "T" in x.get("start", "")]
            theirs.setdefault(e["series"], []).append({
                "name": re.sub(r"\s+20\d\d(\s*-\s*20\d\d)?$", "", e["name"]), "location": e.get("location", ""),
                "start": e["start"][:10], "end": (e.get("end") or e["start"])[:10],
                "sessions": sorted(timed, key=lambda x: x["start"])})
        cache["outlap"] = {ours: theirs[t] for ours, t in SERIES.items() if theirs.get(t)}
        log(f"Outlap : {sum(bool(e['sessions']) for v in cache['outlap'].values() for e in v)} épreuves avec horaires")
    else:
        log("  ! Outlap injoignable : dernière copie gardée")
    return cache.get("outlap", {})


def attach(events: list[dict], theirs: list[dict], today: str) -> tuple[list[dict], list[dict]]:
    """Ajoute les séances aux épreuves connues. Renvoie (épreuves, épreuves en plus que nous n'avions pas)."""
    owner: dict[int, dict] = {}
    out = []
    used = set()
    for ev in events:
        if ev["sessions"]:
            out.append(ev)
            continue
        near = [(i, t) for i, t in enumerate(theirs) if t["start"] <= ev["end"] and t["end"] >= ev["start"]]
        if not near:  # course de nuit (déjà le lendemain en temps universel) ou date décalée d'un jour chez l'un des deux
            a, b = (dt.date.fromisoformat(ev[k]) + dt.timedelta(days=n) for k, n in (("start", -1), ("end", 1)))
            near = [(i, t) for i, t in enumerate(theirs) if i not in owner and t["start"] <= b.isoformat() and t["end"] >= a.isoformat()]
        used.update(i for i, _ in near)
        near = [(i, t) for i, t in near if t["sessions"]]
        # deux manches le même week-end : celle dont la course tombe pendant l'épreuve
        exact = [(i, t) for i, t in near if any(x["kind"] == "race" and ev["start"] <= x["start"][:10] <= ev["end"] for x in t["sessions"])]
        pick = exact or near
        if not pick:
            out.append(ev)
            continue
        first = owner.get(pick[0][0])
        if first and first["start"] <= ev["start"]:  # même meeting déjà rattaché (course 1 et course 2) : une seule épreuve
            first["end"] = max(first["end"], ev["end"])
            first["winners"] = first["winners"] + [w for w in ev["winners"] if w not in first["winners"]]
            continue
        ev["sessions"] = sorted((x for _, t in pick for x in t["sessions"]), key=lambda x: x["start"])
        for i, _ in pick:
            owner[i] = ev
        ev["start"] = min(ev["start"], ev["sessions"][0]["start"][:10])
        ev["end"] = max(ev["end"], ev["sessions"][-1]["start"][:10])
        ev["source"] = (ev["source"] + " · " if ev["source"] else "") + "horaires : Outlap"
        out.append(ev)
    has_next = any(e["end"] >= today for e in out)
    extra = []
    for i, t in enumerate(theirs):
        if i in used or not (t["sessions"] or (not has_next and t["end"] >= today)):
            continue
        cz = country_zone(t["location"]) or country_zone(t["name"])
        extra.append({"name": t["name"], "circuit": t["location"], "country": cz[0] if cz else "", "zone": cz[1] if cz else "",
                      "start": t["start"], "end": t["end"], "sessions": t["sessions"], "source": "Outlap"})
    return out, extra
