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


def detect_status(row: Tag) -> str:
    blob = " ".join(
        [
            " ".join(row.get("class", [])),
            " ".join(" ".join(el.get("class", [])) for el in row.find_all(True)),
            " ".join(
                el.get("alt", "") + " " + el.get("title", "") + " " + el.get("src", "")
                for el in row.find_all(["img", "span", "i", "svg"])
            ),
        ]
    ).lower()

    if any(k in blob for k in ("apert", "open", "green", "verde", "status-1", "icon-ok", "check")):
        if any(k in blob for k in ("parzial", "partial", "yellow", "giall", "orange", "pedon")):
            return "partial"
        return "open"
    if any(k in blob for k in ("parzial", "partial", "yellow", "giall", "orange", "pedon")):
        return "partial"
    if any(k in blob for k in ("chius", "closed", "red", "ross", "status-0", "icon-close")):
        return "closed"

    text = row.get_text(" ", strip=True).lower()
    if "chius" in text:
        return "closed"
    if "apert" in text:
        return "open"
    return "closed"


def detect_difficulty(row: Tag) -> str:
    blob = " ".join(
        [
            " ".join(" ".join(el.get("class", [])) for el in row.find_all(True)),
            " ".join(
                el.get("alt", "") + " " + el.get("title", "") + " " + el.get("src", "")
                for el in row.find_all(["img", "span", "i"])
            ),
        ]
    ).lower()

    if any(k in blob for k in ("ner", "black", "difficile", "hard", "diff-3")):
        return "black"
    if any(k in blob for k in ("ross", "red", "media", "medium", "diff-2")):
        return "red"
    if any(k in blob for k in ("blu", "blue", "facil", "easy", "azzurr", "diff-1")):
        return "blue"
    return "red"


def parse_length_m(text: str) -> int:
    m = re.search(r"Lunghezza\s*:\s*([\d\.]+)\s*m", text, flags=re.I)
    if not m:
        m = re.search(r"\b(\d{2,5})\s*m\b", text)
    if not m:
        return 0
    return int(m.group(1).replace(".", ""))


def clean_item_name(row: Tag) -> str:
    for sel in (".pista-name", ".impianto-name", ".name", ".title", "strong", "h4", "h5"):
        el = row.select_one(sel)
        if el and el.get_text(strip=True):
            return " ".join(el.get_text(" ", strip=True).split())

    text = " ".join(row.get_text(" ", strip=True).split())
    text = re.split(r"\b(?:Lunghezza|Dislivello|\d{2,5}\s*m)\b", text, maxsplit=1)[0].strip(" -|•")
    return text


def find_rows(soup: BeautifulSoup) -> list[Tag]:
    candidates = (
        soup.select("table tbody tr")
        or soup.select(".infoneve-list li, .piste-list li, .impianti-list li")
        or [li for li in soup.select("li") if re.search(r"Lunghezza:\s*\d+\s*m|\b\d{2,5}\s*m\b", li.get_text())]
    )
    return [r for r in candidates if r.get_text(strip=True)]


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
    piste_rows = find_rows(pistes_soup)

    if debug and piste_rows:
        print(f"\n[DEBUG {hub} - prva vrstica proge]:\n{piste_rows[0].prettify()[:800]}", file=sys.stderr)

    pistes = []
    seen_pistes: set[str] = set()
    for row in piste_rows:
        text = " ".join(row.get_text(" ", strip=True).split())
        name = clean_item_name(row)
        length_m = parse_length_m(text)
        if not name or name in seen_pistes:
            continue
        seen_pistes.add(name)
        pistes.append(
            {
                "name": name,
                "lengthM": length_m,
                "difficulty": detect_difficulty(row),
                "status": detect_status(row),
            }
        )

    lifts_url = f"{BASE_URL}?hub={hub}&day=today&type=2&LangSetCMS=it"
    lifts_soup = fetch_html(session, lifts_url)
    lift_rows = find_rows(lifts_soup)

    lifts = []
    seen_lifts: set[str] = set()
    for row in lift_rows:
        name = clean_item_name(row)
        if not name or name in seen_lifts:
            continue
        seen_lifts.add(name)
        lifts.append(
            {
                "name": name,
                "status": detect_status(row),
            }
        )

    return {
        "id": resort["id"],
        "name": resort["name"],
        "hub": hub,
        "sourceUrl": pistes_url,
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
