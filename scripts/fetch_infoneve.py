#!/usr/bin/env python3
"""
Zajem stanja prog in naprav s PromoTurismoFVG Infoneve -> data.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urljoin, urlparse

import requests
from bs4 import BeautifulSoup, Tag

try:
    import lxml  # noqa: F401
    PARSER = "lxml"
except ImportError:  # npr. telefon brez lxml -> vgrajeni razčlenjevalnik
    PARSER = "html.parser"

BASE_URL = "https://www.turismofvg.it/montagna/infoneve"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "it-IT,it;q=0.9,en;q=0.8",
}

DEFAULT_RESORTS = [
    {"id": "tarvisio", "name": "Tarvisio", "hub": "tarvisio"},
    {"id": "zoncolan", "name": "Ravascletto / Zoncolan", "hub": "zoncolan"},
    {"id": "sellanevea", "name": "Sella Nevea", "hub": "sellanevea"},
    {"id": "fornidisopra", "name": "Forni di Sopra", "hub": "fornidisopra"},
    {"id": "sappada", "name": "Sappada / Forni Avoltri", "hub": "sappada"},
    {"id": "piancavallo", "name": "Piancavallo", "hub": "piancavallo"},
    {"id": "sauris", "name": "Sauris", "hub": "sauris"},
]


DUMP_DIR: Path | None = None


def fetch_html(session: requests.Session, url: str) -> BeautifulSoup:
    resp = session.get(url, headers=HEADERS, timeout=25)
    resp.raise_for_status()
    if DUMP_DIR is not None:
        qs = parse_qs(urlparse(url).query)
        hub = qs.get("hub", ["index"])[0]
        typ = qs.get("type", [""])[0]
        name = re.sub(r"[^A-Za-z0-9_-]", "_", f"{hub}_type{typ}") + ".html"
        DUMP_DIR.mkdir(parents=True, exist_ok=True)
        (DUMP_DIR / name).write_text(resp.text, encoding="utf-8")
        print(f"  shranjeno: {DUMP_DIR / name} ({len(resp.text)} znakov)", file=sys.stderr)
    return BeautifulSoup(resp.text, PARSER)


def discover_hubs(session: requests.Session) -> list[dict[str, str]]:
    soup = fetch_html(session, f"{BASE_URL}?day=today&type=1&LangSetCMS=it")
    found: dict[str, str] = {}

    for a in soup.select("a[href*='hub=']"):
        href = a.get("href", "")
        qs = parse_qs(urlparse(urljoin(BASE_URL, href)).query)
        hub = qs.get("hub", [None])[0]
        if hub:
            label = " ".join(a.get_text(" ", strip=True).split())
            if hub not in found and label:
                found[hub] = label

    if len(found) >= 5:
        resorts = []
        for hub, label in found.items():
            clean_name = re.split(r"\s+(?:meteo|neve|orari)\b", label, flags=re.I)[0].strip()
            resorts.append({"id": re.sub(r"[^a-z0-9]", "", hub.lower()), "name": clean_name or hub, "hub": hub})
        return resorts

    return DEFAULT_RESORTS


# Struktura strani Infoneve (preverjeno na HTML z dne 2026-12-13):
#   .c-snowreportdetail__tablerow                       ena proga / naprava
#     [class*=tablerowname] span                        "4 Pista B"
#     .o-status.o-status--open | --close                stanje
#     .o-difficulty.o-difficulty--N  title="medium|high|expert"
#     [class*=tablerowaccordion] > div                  "Lunghezza: 2030 m", "Dislivello: 640 m"
# Zavihki: type=1 piste, type=4 impianti/tappeti, type=2 fondo, type=3 strutture.
ROW_SELECTOR = ".c-snowreportdetail__tablerow"

DIFFICULTY_MAP = {
    # title / številka v razredu -> barva proge
    "easy": "blue", "facile": "blue", "1": "blue",
    "medium": "blue", "media": "blue", "2": "blue",
    "high": "red", "difficile": "red", "3": "red",
    "expert": "black", "esperto": "black", "4": "black",
}

CODE_RE = re.compile(r"^([0-9]{1,3}[a-z]?[0-9]?|[a-z][0-9]?)\s+(.+)$", re.I)


def split_code(full_name: str) -> tuple[str, str]:
    """'4a Variante "B"' -> ('4a', 'Variante "B"')
    'Pradibosco|1a-Skiweg Lavadin' -> ('P1a', 'Skiweg Lavadin (Pradibosco)')
    'Pradibosco|Skilift' -> ('', 'Skilift (Pradibosco)')"""
    if "|" in full_name:
        area, rest = (x.strip() for x in full_name.split("|", 1))
        m = re.match(r"^([0-9]{1,3}[a-z]?)\s*-\s*(.+)$", rest, re.I)
        if m:
            return f"{area[:1].upper()}{m.group(1)}", f"{m.group(2).strip()} ({area})"
        return "", f"{rest} ({area})"
    m = CODE_RE.match(full_name)
    if m:
        return m.group(1), m.group(2).strip()
    return "", full_name


def detect_status(row: Tag) -> str:
    el = row.select_one(".o-status")
    classes = " ".join(el.get("class", [])).lower() if el else ""
    if "--open" in classes:
        return "open"
    if "--close" in classes:
        return "closed"
    if any(k in classes for k in ("partial", "parzial", "warning", "--mid")):
        return "partial"
    return "closed"


def detect_difficulty(row: Tag) -> str:
    el = row.select_one(".o-difficulty")
    if not el:
        return ""
    title = (el.get("title") or "").strip().lower()
    if title in DIFFICULTY_MAP:
        return DIFFICULTY_MAP[title]
    m = re.search(r"o-difficulty--(\d)", " ".join(el.get("class", [])))
    return DIFFICULTY_MAP.get(m.group(1), "red") if m else "red"


def row_details(row: Tag) -> dict[str, str]:
    """Podrobnosti iz harmonike, npr. {'lunghezza': '2030 m', 'dislivello': '640 m'}."""
    out: dict[str, str] = {}
    for div in row.select("[class*='tablerowaccordion'] > div"):
        spans = div.find_all("span")
        if len(spans) >= 2:
            key = spans[0].get_text(" ", strip=True).rstrip(":").strip().lower()
            out[key] = spans[1].get_text(" ", strip=True)
    return out


def to_meters(text: str) -> int:
    m = re.search(r"([\d\.]+)\s*m\b", text or "")
    return int(m.group(1).replace(".", "")) if m else 0


def row_name(row: Tag) -> str:
    el = row.select_one("[class*='tablerowname'] span")
    return " ".join(el.get_text(" ", strip=True).split()) if el else ""


def parse_rows(soup: BeautifulSoup, with_difficulty: bool) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in soup.select(ROW_SELECTOR):
        full = row_name(row)
        if not full or full in seen:
            continue
        seen.add(full)
        code, name = split_code(full)
        det = row_details(row)
        item: dict[str, Any] = {"code": code, "name": name, "fullName": full, "status": detect_status(row)}
        length = to_meters(det.get("lunghezza", ""))
        if length:
            item["lengthM"] = length
        drop = to_meters(det.get("dislivello", ""))
        if drop:
            item["verticalM"] = drop
        if with_difficulty:
            item["difficulty"] = detect_difficulty(row) or "red"
            item.setdefault("lengthM", 0)
        extra = {k: v for k, v in det.items() if k not in ("lunghezza", "dislivello")}
        if extra:
            item["details"] = extra
        items.append(item)
    return items


def parse_summaries(soup: BeautifulSoup) -> dict[str, dict[str, str]]:
    """Povzetek vseh smučišč iz izbirnika na vrhu strani (meteo, neve, orari, ...)."""
    out: dict[str, dict[str, str]] = {}
    for a in soup.select("a.c-snowreportselector"):
        hub = parse_qs(urlparse(urljoin(BASE_URL, a.get("href", ""))).query).get("hub", [""])[0]
        if not hub:
            continue
        info: dict[str, str] = {}
        for el in a.select(".c-snowreportselector__infoelement"):
            icon = el.select_one("[class*='__icon--']")
            m = re.search(r"__icon--([a-z]+)", " ".join(icon.get("class", []))) if icon else None
            key = m.group(1) if m else "meteo"
            spans = el.select(".c-snowreportselector__infoelementlabels span")
            val = " ".join(spans[1].get_text(" ", strip=True).split()) if len(spans) >= 2 else ""
            if val and not re.fullmatch(r"-+", val):
                info[key] = val
        out[hub] = info
    return out


def parse_alert(soup: BeautifulSoup) -> str:
    el = soup.select_one(".c-snowreportdetail__headeralert")
    return " ".join(el.get_text(" ", strip=True).split()) if el else ""


def summarize_pistes(pistes: list[dict[str, Any]]) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "totalCount": len(pistes),
        "openCount": sum(1 for p in pistes if p["status"] == "open"),
        "totalM": 0,
        "openM": 0,
        "openPct": 0.0,
        "byDifficulty": {
            "blue": {"totalM": 0, "openM": 0, "openPct": 0.0, "totalCount": 0, "openCount": 0},
            "red": {"totalM": 0, "openM": 0, "openPct": 0.0, "totalCount": 0, "openCount": 0},
            "black": {"totalM": 0, "openM": 0, "openPct": 0.0, "totalCount": 0, "openCount": 0},
        },
    }

    for p in pistes:
        length = p["lengthM"]
        diff = p["difficulty"] if p["difficulty"] in ("blue", "red", "black") else "red"
        is_open = p["status"] == "open"

        summary["totalM"] += length
        summary["byDifficulty"][diff]["totalM"] += length
        summary["byDifficulty"][diff]["totalCount"] += 1

        if is_open:
            summary["openM"] += length
            summary["byDifficulty"][diff]["openM"] += length
            summary["byDifficulty"][diff]["openCount"] += 1

    if summary["totalM"] > 0:
        summary["openPct"] = round(summary["openM"] / summary["totalM"] * 100, 1)

    for d in ("blue", "red", "black"):
        bucket = summary["byDifficulty"][d]
        if bucket["totalM"] > 0:
            bucket["openPct"] = round(bucket["openM"] / bucket["totalM"] * 100, 1)

    return summary


def scrape_resort(session: requests.Session, resort: dict[str, str], debug: bool = False) -> dict[str, Any]:
    hub = resort["hub"]

    pistes_url = f"{BASE_URL}?hub={hub}&day=today&type=1&LangSetCMS=it"
    pistes_soup = fetch_html(session, pistes_url)
    pistes = parse_rows(pistes_soup, with_difficulty=True)

    lifts_url = f"{BASE_URL}?hub={hub}&day=today&type=4&LangSetCMS=it"
    lifts_soup = fetch_html(session, lifts_url)
    lifts = parse_rows(lifts_soup, with_difficulty=False)

    if debug:
        for label, items in (("proge", pistes), ("naprave", lifts)):
            print(f"\n[DEBUG {hub} - {label}: {len(items)}]", file=sys.stderr)
            for it in items:
                print(
                    f"   {it['status']:7} {it.get('difficulty', ''):6} {it['code']:>4}  {it['name']}"
                    f"  {it.get('lengthM', '')}",
                    file=sys.stderr,
                )

    return {
        "id": resort["id"],
        "name": resort["name"],
        "hub": hub,
        "sourceUrl": pistes_url,
        "alert": parse_alert(pistes_soup),
        "info": parse_summaries(pistes_soup).get(hub, {}),
        "summary": summarize_pistes(pistes),
        "liftsSummary": {
            "totalCount": len(lifts),
            "openCount": sum(1 for l in lifts if l["status"] == "open"),
        },
        "pistes": pistes,
        "lifts": lifts,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Zajem podatkov PromoTurismoFVG Infoneve.")
    parser.add_argument("-o", "--output", default="data.json", help="Pot do izhodne JSON datoteke")
    parser.add_argument("--debug", action="store_true", help="Izpiše surovi HTML prve vrstice")
    parser.add_argument("--dump", metavar="MAPA", help="Shrani surovi HTML vseh prenesenih strani v MAPO")
    args = parser.parse_args()

    global DUMP_DIR
    if args.dump:
        DUMP_DIR = Path(args.dump).expanduser()

    session = requests.Session()
    resorts_meta = discover_hubs(session)

    resorts_data = []
    all_pistes: list[dict[str, Any]] = []

    for r in resorts_meta:
        try:
            data = scrape_resort(session, r, debug=args.debug)
            resorts_data.append(data)
            all_pistes.extend(data["pistes"])
            print(
                f"OK {data['name']}: {data['summary']['openM']/1000:.1f}/{data['summary']['totalM']/1000:.1f} km "
                f"({data['summary']['openPct']}%), naprave {data['liftsSummary']['openCount']}/{data['liftsSummary']['totalCount']}"
            )
        except Exception as exc:
            print(f"NAPAKA pri {r['name']}: {exc}", file=sys.stderr)

    if not resorts_data:
        sys.exit("Ni bilo mogoče pridobiti podatkov za nobeno smučišče.")

    payload = {
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "source": BASE_URL,
        "totals": summarize_pistes(all_pistes),
        "resorts": resorts_data,
    }

    out_path = Path(args.output)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Zapisano v {out_path} ({len(resorts_data)} smučišč).")


if __name__ == "__main__":
    main()
