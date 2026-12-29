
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
    "User-Agent": "Mozilla/5.0 ExhibitionInfoBot/3.0"
}

TIMEOUT = 30


# =====================================
# 1. 2027 官方已公布展覽
# =====================================

MANUAL_EVENTS = [
    {
        "title": "World Health Expo Dubai 2027",
        "title_zh": "2027 杜拜世界健康展",
        "start_date": "2027-01-25",
        "end_date": "2027-01-28",
        "country": "阿拉伯聯合大公國",
        "city": "杜拜",
        "venue": "Dubai Exhibition Centre、Dubai World Trade Centre",
        "description": "International healthcare exhibition covering medical technology, pharmaceuticals, biotechnology and healthcare services.",
        "description_zh": "國際醫療健康展覽，涵蓋醫療科技、製藥、生物科技及醫療服務等領域。",
        "category": "智慧醫療",
        "organizer": "Informa Markets",
        "url": "https://www.worldhealthexpo.com/events/healthcare/dubai/"
    },
    {
        "title": "ATLife 2027",
        "title_zh": "2027 臺灣輔具暨長期照護大展",
        "start_date": "2027-05-13",
        "end_date": "2027-05-16",
        "country": "台灣",
        "city": "台北",
        "venue": "台北南港展覽館一館 1 樓",
        "description": "Taiwan exhibition focused on assistive technology, rehabilitation equipment and long-term care services.",
        "description_zh": "以輔具科技、復健設備及長期照護服務為核心，展示智慧照護與高齡生活相關產品及技術。",
        "category": "長照",
        "organizer": "展昭國際企業股份有限公司",
        "url": "https://www.chanchao.com.tw/ATlife/"
    },
    {
        "title": "REHACARE INTERNATIONAL 2027",
        "title_zh": "2027 德國國際復健及照護展",
        "start_date": "2027-09-15",
        "end_date": "2027-09-18",
        "country": "德國",
        "city": "杜塞道夫",
        "venue": "Messe Düsseldorf",
        "description": "International trade fair for rehabilitation, care, assistive devices and independent living.",
        "description_zh": "國際復健與照護展覽，展示復健設備、輔具、照護科技及協助身心障礙者自主生活的相關產品。",
        "category": "輔具",
        "organizer": "Messe Düsseldorf",
        "url": "https://www.rehacare.com/"
    },
    {
        "title": "H.C.R. 2027",
        "title_zh": "2027 日本國際福祉機器展",
        "start_date": "2027-10-13",
        "end_date": "2027-10-15",
        "country": "日本",
        "city": "東京",
        "venue": "東京 Big Sight 東展示館 1 至 6 館",
        "description": "International welfare equipment exhibition featuring assistive devices, rehabilitation equipment and caregiving products.",
        "description_zh": "日本國際福祉設備展，展示高齡者及身心障礙者使用的輔具、復健設備與照護用品。",
        "category": "輔具",
        "organizer": "Health and Welfare Information Association",
        "url": "https://hcr.or.jp/"
    },
    {
        "title": "MEDICA 2027",
        "title_zh": "2027 德國杜塞道夫國際醫療器材展",
        "start_date": "2027-11-15",
        "end_date": "2027-11-18",
        "country": "德國",
        "city": "杜塞道夫",
        "venue": "Messe Düsseldorf",
        "description": "International medical trade fair covering medical devices, diagnostics, laboratory technology and healthcare IT.",
        "description_zh": "國際醫療器材展覽，涵蓋醫療設備、診斷技術、實驗室科技及醫療資訊系統。",
        "category": "智慧醫療",
        "organizer": "Messe Düsseldorf",
        "url": "https://www.medica-tradefair.com/"
    }
]


# =====================================
# 2. 文字處理
# =====================================

def clean(value):

    if isinstance(value, list):
        return ", ".join(clean(x) for x in value)

    if isinstance(value, dict):
        return clean(value.get("name", ""))

    return BeautifulSoup(
        str(value or ""),
        "html.parser"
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

    match = re.search(
        r"\d{4}-\d{2}-\d{2}",
        str(value)
    )

    return match.group(0) if match else ""


# =====================================
# 3. 取得展覽地點
# =====================================

def get_location(event):

    location = event.get("location", {})

    if isinstance(location, list):
        location = location[0] if location else {}

    if not isinstance(location, dict):
        return "", "", ""

    venue = clean(location.get("name"))

    address = location.get("address", {})

    if isinstance(address, dict):

        city = clean(
            address.get("addressLocality")
        )

        country = clean(
            address.get("addressCountry")
        )

    else:

        city = clean(address)
        country = ""

    return venue, city, country


# =====================================
# 4. 整理 JSON-LD 展覽資料
# =====================================

def make_event(data, source):

    venue, city, country = get_location(data)

    title = clean(data.get("name"))

    if not title:
        return None

    url = data.get("url") or source["url"]

    description = clean(
        data.get("description")
    )

    return {

        "title": title,

        "title_zh": translate_zh(title),

        "start_date": get_date(
            data.get("startDate")
        ),

        "end_date": get_date(
            data.get("endDate")
        ),

        "country": country or source.get("country", ""),

        "city": city,

        "venue": venue,

        "description": description,

        "description_zh": translate_zh(description),

        "category": source.get("category", "其他"),

        "organizer": clean(
            data.get("organizer", {})
        ),

        "url": urljoin(source["url"], url)

    }


def extract_events(data, source):

    results = []

    if isinstance(data, list):

        for item in data:
            results.extend(
                extract_events(item, source)
            )

        return results

    if not isinstance(data, dict):
        return results

    event_type = data.get("@type", [])

    if isinstance(event_type, str):
        event_type = [event_type]

    if any(
        "Event" in str(x)
        for x in event_type
    ):

        event = make_event(data, source)

        if event:
            results.append(event)

    for value in data.values():

        if isinstance(value, (dict, list)):

            results.extend(
                extract_events(value, source)
            )

    return results


# =====================================
# 5. 讀取 RSS 資料
# =====================================

def fetch_feed(source):

    response = requests.get(
        source["url"],
        headers=HEADERS,
        timeout=TIMEOUT
    )

    response.raise_for_status()

    feed = feedparser.parse(
        response.content
    )

    results = []

    for item in feed.entries:

        title = clean(
            item.get("title")
        )

        if not title:
            continue

        description = clean(
            item.get("summary")
            or item.get("description")
        )

        link = item.get(
            "link",
            source["url"]
        )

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


# =====================================
# 6. 讀取網站 JSON-LD
# =====================================

def fetch_html(source):

    response = requests.get(
        source["url"],
        headers=HEADERS,
        timeout=TIMEOUT
    )

    response.raise_for_status()

    soup = BeautifulSoup(
        response.text,
        "html.parser"
    )

    results = []

    scripts = soup.find_all(
        "script",
        type="application/ld+json"
    )

    for script in scripts:

        try:

            data = json.loads(
                script.string or script.get_text()
            )

            results.extend(
                extract_events(data, source)
            )

        except Exception as error:

            print(
                "JSON-LD 解析略過：",
                error
            )

    return results


# =====================================
# 7. 建立資料識別碼
# =====================================

def make_id(event):

    raw = (
        event.get("title", "")
        + event.get("start_date", "")
        + event.get("url", "")
    )

    return hashlib.sha256(
        raw.encode("utf-8")
    ).hexdigest()


# =====================================
# 8. 主程式
# =====================================

def main():

    print("開始更新醫療與長照展覽資料")

    # 先加入官方確認的 2027 展覽
    all_events = list(MANUAL_EVENTS)

    print(
        "已加入官方確認展覽：",
        len(MANUAL_EVENTS),
        "筆"
    )

    # 讀取來源設定
    if not SOURCE_FILE.exists():

        raise FileNotFoundError(
            "找不到 sources.json"
        )

    with open(
        SOURCE_FILE,
        encoding="utf-8"
    ) as file:

        config = json.load(file)

    sources = config.get("feeds", [])

    # 自動搜尋其他展覽資料
    for source in sources:

        print(
            "正在讀取：",
            source.get("name", source["url"])
        )

        try:

            events = fetch_feed(source)

            if not events:

                events = fetch_html(source)

            print(
                "取得資料：",
                len(events),
                "筆"
            )

            all_events.extend(events)

        except Exception as error:

            print(
                "來源讀取失敗：",
                error
            )

    # 去除重複資料
    unique = {}

    for event in all_events:

        if not event.get("title"):
            continue

        event["id"] = make_id(event)

        unique[event["id"]] = event

    final_events = sorted(
        unique.values(),
        key=lambda x: (
            x.get("start_date") or "9999-99-99"
        )
    )

    # 安全檢查
    if not final_events:

        raise RuntimeError(
            "沒有取得展覽資料，停止更新。"
        )

    # 寫入 JSON
    output = {

        "updatedAt": datetime.now(
            timezone.utc
        ).isoformat(),

        "events": final_events

    }

    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            output,
            file,
            ensure_ascii=False,
            indent=2
        )

    print("--------------------------------")

    print("展覽資料更新成功")

    print(
        "官方確認展覽：",
        len(MANUAL_EVENTS)
    )

    print(
        "展覽資料總數：",
        len(final_events)
    )

    print("--------------------------------")


if __name__ == "__main__":
    main()


