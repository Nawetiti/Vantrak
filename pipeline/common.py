"""Outils partagés : HTTP, pays et zones, lecture des dates, identifiants."""
from __future__ import annotations

import datetime as dt
import hashlib
import os
import re
import time
import unicodedata

import requests

REPO = os.environ.get("GITHUB_REPOSITORY", "Nawetiti/Vantrak")
UA = f"Vantrak/1.0 (+https://github.com/{REPO})"

_session = requests.Session()
_session.headers.update({"User-Agent": UA, "Accept-Language": "en,fr;q=0.8"})


_last_call: dict[str, float] = {}


def _throttle(url: str, gap: float = 1.0) -> None:
    host = url.split("/")[2]
    if "wikipedia" in host:
        gap = 1.5  # l'API Wikipédia limite les requêtes trop rapprochées
    wait = _last_call.get(host, 0) + gap - time.time()
    if wait > 0:
        time.sleep(wait)
    _last_call[host] = time.time()


def http_get(url: str, *, params=None, timeout=30, retries=3, as_json=False):
    """GET poli (une requête par seconde et par site) avec nouvelles tentatives. Renvoie None en cas d'échec."""
    for attempt in range(retries + 1):
        try:
            _throttle(url)
            r = _session.get(url, params=params, timeout=timeout)
            if r.status_code == 429 and attempt < retries:
                time.sleep(min(int(r.headers.get("Retry-After", "0") or 0) or 10 * (attempt + 1), 60))
                continue
            if r.status_code == 404:
                return None
            r.raise_for_status()
            return r.json() if as_json else r.text
        except Exception as exc:  # noqa: BLE001 - une source en panne ne doit pas tout arrêter
            if attempt == retries:
                log(f"  ! {url} : {exc}")
                return None
            time.sleep(2 * (attempt + 1))
    return None


def log(msg: str) -> None:
    print(msg, flush=True)


def slug(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:60]


def event_id(series_id: str, start: str, title: str) -> str:
    h = hashlib.sha1(f"{series_id}|{start}|{title}".encode()).hexdigest()[:6]
    return f"{series_id}-{start}-{h}"


def today_utc() -> dt.date:
    return dt.datetime.now(dt.timezone.utc).date()


# ---------------------------------------------------------------- pays -> zone + nom français
COUNTRIES = {
    # Europe
    "France": ("France", "Europe"), "United Kingdom": ("Royaume-Uni", "Europe"), "UK": ("Royaume-Uni", "Europe"),
    "Great Britain": ("Royaume-Uni", "Europe"), "England": ("Royaume-Uni", "Europe"), "Scotland": ("Royaume-Uni", "Europe"),
    "Wales": ("Royaume-Uni", "Europe"), "Northern Ireland": ("Royaume-Uni", "Europe"), "Ireland": ("Irlande", "Europe"),
    "Germany": ("Allemagne", "Europe"), "Italy": ("Italie", "Europe"), "Spain": ("Espagne", "Europe"),
    "Portugal": ("Portugal", "Europe"), "Belgium": ("Belgique", "Europe"), "Netherlands": ("Pays-Bas", "Europe"),
    "Austria": ("Autriche", "Europe"), "Hungary": ("Hongrie", "Europe"), "Monaco": ("Monaco", "Europe"),
    "Switzerland": ("Suisse", "Europe"), "Sweden": ("Suède", "Europe"), "Norway": ("Norvège", "Europe"),
    "Finland": ("Finlande", "Europe"), "Estonia": ("Estonie", "Europe"), "Latvia": ("Lettonie", "Europe"),
    "Lithuania": ("Lituanie", "Europe"), "Poland": ("Pologne", "Europe"), "Czech Republic": ("Tchéquie", "Europe"),
    "Czechia": ("Tchéquie", "Europe"), "Slovakia": ("Slovaquie", "Europe"), "Croatia": ("Croatie", "Europe"),
    "Slovenia": ("Slovénie", "Europe"), "Greece": ("Grèce", "Europe"), "Turkey": ("Turquie", "Europe"),
    "Türkiye": ("Turquie", "Europe"), "Azerbaijan": ("Azerbaïdjan", "Europe"), "Denmark": ("Danemark", "Europe"),
    "Romania": ("Roumanie", "Europe"), "Serbia": ("Serbie", "Europe"), "Cyprus": ("Chypre", "Europe"),
    "Luxembourg": ("Luxembourg", "Europe"), "Canary Islands": ("Espagne", "Europe"), "Sardinia": ("Italie", "Europe"),
    "Sicily": ("Italie", "Europe"), "Russia": ("Russie", "Europe"), "Bulgaria": ("Bulgarie", "Europe"),
    "Albania": ("Albanie", "Europe"), "Montenegro": ("Monténégro", "Europe"), "Iceland": ("Islande", "Europe"),
    # Amérique du Nord
    "United States": ("États-Unis", "Amérique du Nord"), "USA": ("États-Unis", "Amérique du Nord"),
    "US": ("États-Unis", "Amérique du Nord"), "Canada": ("Canada", "Amérique du Nord"),
    "Mexico": ("Mexique", "Amérique du Nord"),
    # Amérique du Sud
    "Brazil": ("Brésil", "Amérique du Sud"), "Argentina": ("Argentine", "Amérique du Sud"),
    "Chile": ("Chili", "Amérique du Sud"), "Paraguay": ("Paraguay", "Amérique du Sud"),
    "Uruguay": ("Uruguay", "Amérique du Sud"), "Peru": ("Pérou", "Amérique du Sud"),
    "Colombia": ("Colombie", "Amérique du Sud"), "Bolivia": ("Bolivie", "Amérique du Sud"),
    # Asie
    "Japan": ("Japon", "Asie"), "China": ("Chine", "Asie"), "Malaysia": ("Malaisie", "Asie"),
    "Thailand": ("Thaïlande", "Asie"), "Singapore": ("Singapour", "Asie"), "Indonesia": ("Indonésie", "Asie"),
    "South Korea": ("Corée du Sud", "Asie"), "Korea": ("Corée du Sud", "Asie"), "India": ("Inde", "Asie"),
    "Macau": ("Macao", "Asie"), "Macao": ("Macao", "Asie"), "Hong Kong": ("Hong Kong", "Asie"),
    "Taiwan": ("Taïwan", "Asie"), "Vietnam": ("Vietnam", "Asie"), "Philippines": ("Philippines", "Asie"),
    "Kazakhstan": ("Kazakhstan", "Asie"),
    # Moyen-Orient
    "Bahrain": ("Bahreïn", "Moyen-Orient"), "Saudi Arabia": ("Arabie saoudite", "Moyen-Orient"),
    "Qatar": ("Qatar", "Moyen-Orient"), "United Arab Emirates": ("Émirats arabes unis", "Moyen-Orient"),
    "UAE": ("Émirats arabes unis", "Moyen-Orient"), "Abu Dhabi": ("Émirats arabes unis", "Moyen-Orient"),
    "Dubai": ("Émirats arabes unis", "Moyen-Orient"), "Oman": ("Oman", "Moyen-Orient"),
    "Kuwait": ("Koweït", "Moyen-Orient"), "Jordan": ("Jordanie", "Moyen-Orient"), "Israel": ("Israël", "Moyen-Orient"),
    # Océanie / Afrique
    "Australia": ("Australie", "Océanie"), "New Zealand": ("Nouvelle-Zélande", "Océanie"),
    "Kenya": ("Kenya", "Afrique"), "South Africa": ("Afrique du Sud", "Afrique"), "Morocco": ("Maroc", "Afrique"),
    "Egypt": ("Égypte", "Afrique"), "Senegal": ("Sénégal", "Afrique"), "Namibia": ("Namibie", "Afrique"),
}
# Noms français déjà normalisés -> zone (pour les données de départ)
FR_ZONE = {fr: zone for fr, zone in COUNTRIES.values()}

US_STATES = {
    "Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado", "Connecticut", "Delaware", "Florida",
    "Georgia", "Hawaii", "Idaho", "Illinois", "Indiana", "Iowa", "Kansas", "Kentucky", "Louisiana", "Maine",
    "Maryland", "Massachusetts", "Michigan", "Minnesota", "Mississippi", "Missouri", "Montana", "Nebraska",
    "Nevada", "New Hampshire", "New Jersey", "New Mexico", "New York", "North Carolina", "North Dakota", "Ohio",
    "Oklahoma", "Oregon", "Pennsylvania", "Rhode Island", "South Carolina", "South Dakota", "Tennessee", "Texas",
    "Utah", "Vermont", "Virginia", "Washington", "West Virginia", "Wisconsin", "Wyoming",
}
CA_PROVINCES = {"Ontario", "Quebec", "Québec", "British Columbia", "Alberta", "Manitoba", "Nova Scotia"}


def country_zone(text: str | None) -> tuple[str, str] | None:  # noqa: C901
    """Trouve le pays (en français) et la zone à partir d'un texte libre en anglais."""
    if not text:
        return None
    t = text.strip()
    if t in COUNTRIES:
        return COUNTRIES[t]
    if t in FR_ZONE:
        return t, FR_ZONE[t]
    # les États australiens d'abord : « New South Wales » n'est pas le pays de Galles
    if re.search(r"New South Wales|Queensland|Tasmania|South Australia|Western Australia|Northern Territory|\bVictoria\b", t):
        return COUNTRIES["Australia"]
    # on cherche le nom le plus long contenu dans le texte
    for name in sorted(COUNTRIES, key=len, reverse=True):
        if len(name) > 3 and re.search(rf"\b{re.escape(name)}\b", t):
            return COUNTRIES[name]
    for st in US_STATES:
        if re.search(rf"\b{st}\b", t):
            return COUNTRIES["United States"]
    for pr in CA_PROVINCES:
        if pr in t:
            return COUNTRIES["Canada"]
    return circuit_country(t)


# ---------------------------------------------------------------- dates
MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
     "november", "december"], 1)}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})
MONTHS["sept"] = 9
_MON = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_DASH = r"\s*[–—\-−]\s*"


def _d(y, m, d):
    try:
        return dt.date(int(y), int(m), int(d))
    except ValueError:
        return None


def parse_date_range(text: str, year: int) -> tuple[dt.date, dt.date] | None:
    """Lit « 12–14 March », « March 12–14 », « 30 April – 2 May », « 14 March 2027 », « 2027-03-14 »…"""
    if not text:
        return None
    t = re.sub(r"\[[^\]]*\]", " ", text)           # notes [a]
    t = t.replace("\xa0", " ").replace(",", " ")
    t = re.sub(r"\s+", " ", t).strip().lower()
    ym = re.search(r"\b(20\d\d)\b", t)
    y = int(ym.group(1)) if ym else year

    m = re.search(r"(20\d\d)-(\d\d)-(\d\d)(?:" + _DASH + r"(20\d\d)-(\d\d)-(\d\d))?", t)
    if m:
        a = _d(*m.group(1, 2, 3))
        b = _d(*m.group(4, 5, 6)) if m.group(4) else a
        return (a, b) if a and b else None
    # 30 April – 2 May
    m = re.search(rf"(\d{{1,2}})\s+{_MON}(?:\s+20\d\d)?{_DASH}(\d{{1,2}})\s+{_MON}", t)
    if m:
        a = _d(y, MONTHS[m.group(2)[:3]], m.group(1))
        b = _d(y, MONTHS[m.group(4)[:3]], m.group(3))
        if a and b and b < a:
            b = _d(y + 1, b.month, b.day)
        return (a, b) if a and b else None
    # April 30 – May 2
    m = re.search(rf"{_MON}\s+(\d{{1,2}}){_DASH}{_MON}\s+(\d{{1,2}})", t)
    if m:
        a = _d(y, MONTHS[m.group(1)[:3]], m.group(2))
        b = _d(y, MONTHS[m.group(3)[:3]], m.group(4))
        if a and b and b < a:
            b = _d(y + 1, b.month, b.day)
        return (a, b) if a and b else None
    # 12–14 March
    m = re.search(rf"(\d{{1,2}}){_DASH}(\d{{1,2}})\s+{_MON}", t)
    if m:
        mo = MONTHS[m.group(3)[:3]]
        a, b = _d(y, mo, m.group(1)), _d(y, mo, m.group(2))
        return (a, b) if a and b else None
    # March 12–14
    m = re.search(rf"{_MON}\s+(\d{{1,2}}){_DASH}(\d{{1,2}})\b", t)
    if m:
        mo = MONTHS[m.group(1)[:3]]
        a, b = _d(y, mo, m.group(2)), _d(y, mo, m.group(3))
        return (a, b) if a and b else None
    # 14 March / March 14
    m = re.search(rf"(\d{{1,2}})\s+{_MON}", t) or re.search(rf"{_MON}\s+(\d{{1,2}})\b", t)
    if m:
        g = m.groups()
        day, mon = (g[0], g[1]) if g[0].isdigit() else (g[1], g[0])
        a = _d(y, MONTHS[mon[:3]], day)
        return (a, a) if a else None
    return None


# Circuits dont le nom seul ne dit pas le pays
CIRCUITS = {
    "Suzuka": "Japan", "Fuji": "Japan", "Motegi": "Japan", "Okayama": "Japan", "Autopolis": "Japan", "Sugo": "Japan",
    "Sepang": "Malaysia", "Buriram": "Thailand", "Chang International": "Thailand", "Shanghai": "China",
    "Zhuhai": "China", "Ningbo": "China", "Beijing": "China", "Mandalika": "Indonesia", "Inje": "South Korea",
    "Spa": "Belgium", "Zolder": "Belgium", "Monza": "Italy", "Imola": "Italy", "Mugello": "Italy", "Misano": "Italy",
    "Vallelunga": "Italy", "Silverstone": "United Kingdom", "Brands Hatch": "United Kingdom", "Donington": "United Kingdom",
    "Oulton Park": "United Kingdom", "Snetterton": "United Kingdom", "Thruxton": "United Kingdom", "Knockhill": "United Kingdom",
    "Croft": "United Kingdom", "Goodwood": "United Kingdom", "Le Mans": "France", "Sarthe": "France", "Paul Ricard": "France",
    "Le Castellet": "France", "Magny-Cours": "France", "Nogaro": "France", "Dijon": "France", "Lédenon": "France",
    "Pau": "France", "Albi": "France", "Lohéac": "France", "Nürburgring": "Germany", "Nurburgring": "Germany",
    "Hockenheim": "Germany", "Norisring": "Germany", "Lausitz": "Germany", "Sachsenring": "Germany",
    "Oschersleben": "Germany", "Red Bull Ring": "Austria", "Spielberg": "Austria", "Salzburgring": "Austria",
    "Hungaroring": "Hungary", "Balaton": "Hungary", "Zandvoort": "Netherlands", "Assen": "Netherlands",
    "Barcelona": "Spain", "Catalunya": "Spain", "Jerez": "Spain", "Valencia": "Spain", "Aragón": "Spain",
    "Motorland": "Spain", "Jarama": "Spain", "Navarra": "Spain", "Madrid": "Spain", "Portimão": "Portugal",
    "Portimao": "Portugal", "Algarve": "Portugal", "Estoril": "Portugal", "Brno": "Czech Republic", "Most": "Czech Republic",
    "Slovakia Ring": "Slovakia", "Istanbul": "Turkey", "Baku": "Azerbaijan", "Monte Carlo": "Monaco", "Monte-Carlo": "Monaco",
    "Daytona": "United States", "Sebring": "United States", "Laguna Seca": "United States", "Road America": "United States",
    "Road Atlanta": "United States", "Watkins Glen": "United States", "Lime Rock": "United States", "VIR": "United States",
    "Indianapolis": "United States", "Long Beach": "United States", "Circuit of the Americas": "United States",
    "COTA": "United States", "Sonoma": "United States", "Barber": "United States", "Mid-Ohio": "United States",
    "Homestead": "United States", "Talladega": "United States", "Charlotte": "United States", "Bristol": "United States",
    "Martinsville": "United States", "Darlington": "United States", "Phoenix": "United States", "Las Vegas": "United States",
    "Miami": "United States", "Detroit": "United States", "Portland": "United States", "Pocono": "United States",
    "Mosport": "Canada", "Canadian Tire": "Canada", "Gilles Villeneuve": "Canada", "Montreal": "Canada",
    "Toronto": "Canada", "Markham": "Canada", "Trois-Rivières": "Canada", "Hermanos Rodríguez": "Mexico",
    "Interlagos": "Brazil", "São Paulo": "Brazil", "Sao Paulo": "Brazil", "Goiânia": "Brazil", "Termas de Río Hondo": "Argentina",
    "Bathurst": "Australia", "Mount Panorama": "Australia", "Phillip Island": "Australia", "Albert Park": "Australia",
    "Sandown": "Australia", "The Bend": "Australia", "Hampton Downs": "New Zealand", "Taupo": "New Zealand",
    "Kyalami": "South Africa", "Lusail": "Qatar", "Losail": "Qatar", "Yas Marina": "United Arab Emirates",
    "Dubai Autodrome": "United Arab Emirates", "Jeddah": "Saudi Arabia", "Bahrain International": "Bahrain",
    "Sakhir": "Bahrain", "Marina Bay": "Singapore", "Macau": "Macau", "Guia": "Macau",
}


def circuit_country(text: str | None):
    if not text:
        return None
    for k in sorted(CIRCUITS, key=len, reverse=True):
        if k.lower() in text.lower():
            return COUNTRIES[CIRCUITS[k]]
    return None
