import json
import re
import hashlib
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urljoin

import requests
import feedparser
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).parent
SOURCE_FILE = BASE_DIR / "sources.json"
OUTPUT_FILE = BASE_DIR / "exhibitions.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; ExhibitionInfoBot/1.0)"
}

TIMEOUT = 25


def clean(value):
    if isinstance(value, list):
        return ", ".join(str(x) for x in value)

    if isinstance(value, dict):
        return str(value.get("name", ""))

    return str(value or "").strip()


def get_date(value):
    if not value:
        return ""

    return str(value)[:10]


def get_location(event):
    location = event.get("location", {})

    if isinstance(location, list):
        location = location[0] if location else {}

    if not isinstance(location, dict):
        return "", "", ""

    venue = clean(location.get("name"))
    address = location.get("address", {})

    if isinstance(address, dict):
        city = clean(address.get("addressLocality"))
        country = clean(address.get("addressCountry"))
    else:
        city = clean(address)
        country = ""

    return venue, city, country


def extract_events(data, source):
    results = []

    if isinstance(data, list):
        for item in data:
            results.extend(extract_events(item, source))
        return results

    if not isinstance(data, dict):
        return results

    event_type = data.get("@type", "")

    if isinstance(event_type, list):
        is_event = "Event" in event_type
    else:
        is_event = "Event" in event_type

    if is_event:
        venue, city, country = get_location(data)

        title = clean(data.get("name"))
        start = get_date(data.get("startDate"))
        end = get_date(data.get("endDate"))

        organizer = data.get("organizer", {})
        if isinstance(organizer, dict):
            organizer_name = clean(organizer.get("name"))
        else:
            organizer_name = ""

        url = clean(data.get("url"))

        if not url:
            url = source["url"]

        results.append({
            "title": title,
            "title_zh": title,
            "start_date": start,
            "end_date": end,
            "country": country or source.get("country", ""),
            "city": city,
            "venue": venue,
            "description": clean(data.get("description")),
            "description_zh": clean(data.get("description")),
            "category": source.get("category", "其他"),
            "organizer": organizer_name,
            "url": url
        })

    for key, value in data.items():
        if key == "@graph":
            results.extend(extract_events(value, source))

    return results


def fetch_html(source):
    response = requests.get(
        source["url"],
        headers=HEADERS,
        timeout=TIMEOUT
    )

    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    results = []

    for script in soup.find_all(
        "script",
        type="application/ld+json"
    ):
        try:
            data = json.loads(script.string or script.get_text())
            results.extend(extract_events(data, source))
        except Exception:
            continue

    return results


def fetch_feed(source):
    response = requests.get(
        source["url"],
        headers=HEADERS,
        timeout=TIMEOUT
    )

    response.raise_for_status()

    feed = feedparser.parse(response.content)
    results = []

    for item in feed.entries:
        title = clean(item.get("title"))
        description = clean(
            item.get("summary") or item.get("description")
        )

        link = clean(item.get("link"))

        published = (
            item.get("published")
            or item.get("updated")
            or ""
        )

        date_match = re.search(
            r"\d{4}-\d{2}-\d{2}",
            published
        )

        start_date = date_match.group(0) if date_match else ""

        if not title:
            continue

        results.append({
            "title": title,
            "title_zh": title,
            "start_date": start_date,
            "end_date": "",
            "country": source.get("country", ""),
            "city": "",
            "venue": "",
            "description": description,
            "description_zh": description,
            "category": source.get("category", "其他"),
            "organizer": source.get("name", ""),
            "url": link or source["url"]
        })

    return results


def make_id(event):
    raw = (
        event.get("title", "")
        + event.get("start_date", "")
        + event.get("url", "")
    )

    return hashlib.sha256(
        raw.encode("utf-8")
    ).hexdigest()


def main():
    if not SOURCE_FILE.exists():
        raise FileNotFoundError("找不到 sources.json")

    with open(SOURCE_FILE, "r", encoding="utf-8") as file:
        config = json.load(file)

    sources = config.get("feeds", [])
    all_events = []

    for source in sources:
        print("正在讀取：", source.get("name", source["url"]))

        try:
            events = fetch_feed(source)

            if not events:
                events = fetch_html(source)

            print("取得資料：", len(events), "筆")
            all_events.extend(events)

        except Exception as error:
            print("來源讀取失敗：", error)

    unique = {}

    for event in all_events:
        if not event.get("title"):
            continue

        event["id"] = make_id(event)
        unique[event["id"]] = event

    final_events = sorted(
        unique.values(),
        key=lambda x: x.get("start_date") or "9999-99-99"
    )

    output = {
        "updatedAt": datetime.now(
            timezone.utc
        ).isoformat(),
        "events": final_events
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
        json.dump(
            output,
            file,
            ensure_ascii=False,
            indent=2
        )

    print("更新完成！")
    print("展覽總數：", len(final_events))


if __name__ == "__main__":
    main()
