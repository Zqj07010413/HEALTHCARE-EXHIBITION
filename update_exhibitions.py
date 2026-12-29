
import json
import re
import hashlib
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urljoin

import requests
import feedparser
from bs4 import BeautifulSoup
from deep_translator import GoogleTranslator

BASE_DIR = Path(__file__).parent
SOURCE_FILE = BASE_DIR / "sources.json"
OUTPUT_FILE = BASE_DIR / "exhibitions.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 ExhibitionInfoBot/2.0"
}
TIMEOUT = 30


def clean(value):
    if isinstance(value, list):
        return ", ".join(clean(x) for x in value)

    if isinstance(value, dict):
        return clean(value.get("name", ""))

    return BeautifulSoup(
        str(value or ""), "html.parser"
    ).get_text(" ", strip=True)


def translate_zh(text):
    text = clean(text)

    if not text:
        return ""

    try:
        return GoogleTranslator(
            source="auto",
            target="zh-TW"
        ).translate(text) or text
    except Exception as error:
        print("翻譯失敗，保留原文：", error)
        return text


def get_date(value):
    if not value:
        return ""

    match = re.search(r"\d{4}-\d{2}-\d{2}", str(value))
    return match.group(0) if match else ""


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


def make_event(data, source):
    venue, city, country = get_location(data)

    title = clean(data.get("name"))
    if not title:
        return None

    url = clean(data.get("url"))
    if not url:
        url = source["url"]

    description = clean(data.get("description"))

    event = {
        "title": title,
        "title_zh": translate_zh(title),
        "start_date": get_date(data.get("startDate")),
        "end_date": get_date(data.get("endDate")),
        "country": country or source.get("country", ""),
        "city": city,
        "venue": venue,
        "description": description,
        "description_zh": translate_zh(description),
        "category": source.get("category", "其他"),
        "organizer": clean(data.get("organizer", {})),
        "url": urljoin(source["url"], url)
    }

    return event


def extract_events(data, source):
    results = []

    if isinstance(data, list):
        for item in data:
            results.extend(extract_events(item, source))
        return results

    if not isinstance(data, dict):
        return results

    event_type = data.get("@type", [])
    if isinstance(event_type, str):
        event_type = [event_type]

    if any("Event" in str(x) for x in event_type):
        event = make_event(data, source)
        if event:
            results.append(event)

    for value in data.values():
        if isinstance(value, (dict, list)):
            results.extend(extract_events(value, source))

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
        if not title:
            continue

        description = clean(
            item.get("summary") or item.get("description")
        )

        link = item.get("link", source["url"])

        published = (
            item.get("published")
            or item.get("updated")
            or ""
        )

        results.append({
            "title": title,
            "title_zh": translate_zh(title),
            "start_date": get_date(published),
            "end_date": "",
            "country": source.get("country", ""),
            "city": "",
            "venue": "",
            "description": description,
            "description_zh": translate_zh(description),
            "category": source.get("category", "其他"),
            "organizer": source.get("name", ""),
            "url": urljoin(source["url"], link)
        })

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
            data = json.loads(
                script.string or script.get_text()
            )
            results.extend(extract_events(data, source))
        except Exception as error:
            print("JSON-LD 解析略過：", error)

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

    with open(SOURCE_FILE, encoding="utf-8") as file:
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

    if not final_events:
        raise RuntimeError(
            "本次沒有取得任何展覽資料，"
            "為避免清空原有資料，停止更新。"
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

