"""Lecture des pages de saison Wikipédia (en) : calendrier, vainqueurs, classements.

Les tableaux Wikipédia changent de forme d'une série à l'autre : on repère les colonnes par leurs titres
(Round, Date, Circuit, Location…) plutôt que par leur position, et une page illisible est simplement ignorée.
"""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from .common import country_zone, http_get, log, parse_date_range

API = "https://en.wikipedia.org/w/api.php"


def fetch_page(title: str) -> BeautifulSoup | None:
    data = http_get(API, params={
        "action": "parse", "page": title, "prop": "text", "format": "json",
        "redirects": 1, "formatversion": 2,
    }, as_json=True)
    if not data or "parse" not in data:
        return None
    soup = BeautifulSoup(data["parse"]["text"], "lxml")
    for s in soup.select("sup.reference, .mw-editsection, style, .sortkey, .noprint"):
        s.decompose()
    return soup


def _cell_text(cell) -> str:
    return re.sub(r"\s+", " ", cell.get_text(" ", strip=True)).strip()


def _cell_country(cell) -> str | None:
    for fl in cell.select("span.flagicon"):
        a = fl.find("a")
        if a and a.get("title"):
            return a["title"]
        img = fl.find("img")
        if img and img.get("alt"):
            return img["alt"]
    return None


def table_grid(table) -> tuple[list[str], list[list]]:
    """Convertit un tableau HTML en (en-têtes, lignes) en dépliant rowspan / colspan.
    Chaque case de ligne est un tuple (texte, pays_du_drapeau)."""
    rows = table.find_all("tr")
    grid: list[list] = []
    pending: dict[int, tuple[int, tuple]] = {}
    headers: list[str] = []
    for tr in rows:
        cells = tr.find_all(["th", "td"], recursive=False)
        if not cells:
            continue
        is_header = all(c.name == "th" for c in cells) and not grid
        out: list = []
        col = 0
        it = iter(cells)
        cell = next(it, None)
        while cell is not None or col in pending:
            if col in pending:
                left, val = pending[col]
                out.append(val)
                if left > 1:
                    pending[col] = (left - 1, val)
                else:
                    del pending[col]
                col += 1
                continue
            val = (_cell_text(cell), _cell_country(cell))
            span = int(re.sub(r"\D", "", cell.get("colspan", "1")) or 1)
            rspan = int(re.sub(r"\D", "", cell.get("rowspan", "1")) or 1)
            for _ in range(min(span, 30)):
                out.append(val)
                if rspan > 1 and not is_header:
                    pending[col] = (rspan - 1, val)
                col += 1
            cell = next(it, None)
        if is_header and not headers:
            headers = [v[0] for v in out]
        elif not is_header:
            grid.append(out)
    return headers, grid


def _find(headers, *needles, exclude=()):
    for i, h in enumerate(headers):
        hl = h.lower()
        if any(n in hl for n in needles) and not any(x in hl for x in exclude):
            return i
    return None


def _round_col(headers):
    for i, h in enumerate(headers):
        hl = h.lower().strip(". ")
        if hl in ("round", "rnd", "rd", "no", "r", "event no", "round no"):
            return i
    return None


def parse_calendar(soup: BeautifulSoup, year: int) -> list[dict]:
    """Renvoie la liste des manches du meilleur tableau calendrier de la page.
    On préfère un tableau sans vainqueurs ; sinon (saison finie, calendrier et résultats fusionnés) on prend
    le tableau des résultats."""
    return _parse_calendar(soup, year, strict=True) or _parse_calendar(soup, year, strict=False)


def _parse_calendar(soup: BeautifulSoup, year: int, strict: bool) -> list[dict]:
    best: list[dict] = []
    for table in soup.select("table.wikitable"):
        headers, grid = table_grid(table)
        if not headers:
            continue
        hl = " ".join(headers).lower()
        if any(w in hl for w in ("points", "pts")) or headers[0].lower().strip(". ") in ("pos", "position"):
            continue
        if strict and any(w in hl for w in ("winning", "winner", "pole position", "fastest lap")):
            continue
        i_date = _find(headers, "date")
        i_circ = _find(headers, "circuit", "track", "venue", "course")
        i_loc = _find(headers, "location", "city", "country", "place")
        i_name = _find(headers, "race", "event", "grand prix", "rally", "name", "e-prix", exclude=("date", "no."))
        i_name = _named(headers, grid, i_name)
        i_round = _round_col(headers)
        date_cols = [i_date] if i_date is not None else _date_columns(grid, year)
        if not date_cols or (i_circ is None and i_loc is None and i_name is None):
            continue
        if i_name in date_cols:
            i_name = None
        events: list[dict] = []
        seen = set()
        for row in grid:
            rngs = [parse_date_range(row[i][0], year) for i in date_cols if i < len(row)]
            rngs = [r for r in rngs if r]
            if not rngs:
                continue
            dtext = " ".join(row[i][0] for i in date_cols if i < len(row))
            start, end = min(r[0] for r in rngs), max(r[1] for r in rngs)

            def cell(i):
                return row[i] if i is not None and i < len(row) else ("", None)

            circ, loc, name, rnd = cell(i_circ), cell(i_loc), cell(i_name), cell(i_round)
            key = (start, circ[0] or loc[0] or name[0])
            if key in seen:
                continue
            seen.add(key)
            flag = circ[1] or loc[1] or name[1]
            cz = (country_zone(flag) if flag else None) or country_zone(loc[0]) or country_zone(circ[0]) \
                or country_zone(name[0])
            rowtext = " ".join(c[0] for c in row).lower()
            status = "Annulée" if "cancel" in rowtext else ("Reportée" if "postpon" in rowtext else "")
            if any(w in dtext.lower() for w in ("tba", "tbc")):
                status = status or "Provisoire"
            events.append({
                "round": (re.match(r"\d+", rnd[0]) or [None])[0] if rnd[0] else None,
                "start": start.isoformat(), "end": end.isoformat(),
                "name": name[0] if i_name is not None else "",
                "circuit": circ[0] or loc[0],
                "location": loc[0] if i_loc is not None else "",
                "country": cz[0] if cz else "", "zone": cz[1] if cz else "",
                "status": status,
            })
        if len(events) > len(best):
            best = events
    return best


def _named(headers, grid, i_name):
    """Écarte une colonne « Race » qui ne contient que des numéros (« 4 », « R3 ») au profit d'une vraie colonne de noms."""
    def codes(i):
        cells = [r[i][0].strip() for r in grid if i < len(r) and r[i][0].strip()]
        return bool(cells) and sum(1 for c in cells if re.fullmatch(r"(?i)(r|race)?\s*\d+", c)) / len(cells) > 0.6
    if i_name is None or not codes(i_name):
        return i_name
    for i, h in enumerate(headers):
        if i != i_name and re.search(r"(?i)event|grand prix|rally|name|e-prix", h) and not re.search(r"(?i)date|no\.", h) and not codes(i):
            return i
    return None


def _date_columns(grid, year) -> list[int]:
    """Colonnes dont la plupart des cases sont des dates (ex. « Sprint race », « Feature race » en F2)."""
    if not grid:
        return []
    width = max(len(r) for r in grid)
    cols = []
    for i in range(width):
        cells = [r[i][0] for r in grid if i < len(r) and r[i][0]]
        if len(cells) >= 3 and sum(1 for c in cells if parse_date_range(c, year) and not c.strip().isdigit()) / len(cells) > 0.6:
            cols.append(i)
    return cols


def parse_winners(soup: BeautifulSoup) -> dict[str, list[dict]]:
    """Vainqueurs par manche : {"3": [{"label": "Winning driver", "value": "..."}]}."""
    out: dict[str, list[dict]] = {}
    for table in soup.select("table.wikitable"):
        headers, grid = table_grid(table)
        win_cols = [i for i, h in enumerate(headers) if "winn" in h.lower() or h.lower().startswith("winner")]
        i_round = _round_col(headers)
        if not win_cols or i_round is None:
            continue
        for row in grid:
            if i_round >= len(row):
                continue
            m = re.match(r"\d+", row[i_round][0])
            if not m:
                continue
            lst = out.setdefault(m.group(0), [])
            for i in win_cols:
                if i >= len(row) or not row[i][0] or row[i][0] in ("—", "-", "–"):
                    continue
                label = re.sub(r"(?i)\s*winn(ing|er)s?\b", "", headers[i]).strip() or "Vainqueur"
                same = next((v for v in lst if v["label"] == label), None)
                if same is None:
                    lst.append({"label": label, "value": row[i][0]})
                elif row[i][0] not in same["value"]:
                    same["value"] += " · " + row[i][0]
        if out:
            break
    return out


def parse_standings(soup: BeautifulSoup, max_tables=6, top=15) -> list[dict]:
    tables = []
    for table in soup.select("table.wikitable"):
        headers, grid = table_grid(table)
        if not headers or len(headers) < 3:
            continue
        h0 = headers[0].lower().strip(". ")
        last = headers[-1].lower()
        if h0 not in ("pos", "position", "p") or not ("point" in last or "pts" in last):
            continue
        i_name = _find(headers, "driver", "team", "manufacturer", "entrant", "crew", "car", "rider", "constructor")
        if i_name is None:
            i_name = 1
        rows = []
        for row in grid:
            if not row or not re.match(r"^\d+$", row[0][0]):
                continue
            pts = row[-1][0]
            if not re.search(r"\d", pts):
                continue
            name = row[i_name][0] if i_name < len(row) else ""
            pos = int(row[0][0])
            if rows and rows[-1]["pos"] == pos and rows[-1]["points"] == pts:
                if name and name not in rows[-1]["name"]:
                    rows[-1]["name"] += " / " + name  # équipage d'endurance : même place, mêmes points
                continue
            if len(rows) >= top:
                break
            rows.append({"pos": pos, "name": name, "points": pts})
        if len(rows) < 3:
            continue
        head = table.find_previous(["h2", "h3", "h4"])
        title = _cell_text(head) if head else "Classement"
        tables.append({"title": title, "column": headers[i_name] if i_name < len(headers) else "",
                       "rows": rows})
        if len(tables) >= max_tables:
            break
    return tables


def season_titles(pattern: str | list, year: int) -> list[str]:
    """Titres de page possibles pour la saison qui contient l'année `year`."""
    if isinstance(pattern, list):  # la page a changé de nom d'une année à l'autre
        return [t for p in pattern for t in season_titles(p, year)]
    if "{y0}" in pattern:
        return [pattern.format(y0=year - 1, y2=str(year)[2:]), pattern.format(y0=year, y2=str(year + 1)[2:])]
    return [pattern.format(y=year)]


def load_season(title: str, year: int) -> dict | None:
    soup = fetch_page(title)
    if soup is None:
        return None
    cal = parse_calendar(soup, year)
    log(f"  wiki « {title} » : {len(cal)} manches")
    return {"title": title, "calendar": cal, "winners": parse_winners(soup), "standings": parse_standings(soup)}
