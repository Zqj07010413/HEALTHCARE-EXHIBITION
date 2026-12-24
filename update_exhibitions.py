import json, re, hashlib, time
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlparse
import requests
import feedparser
from bs4 import BeautifulSoup
from dateutil import parser as dateparser

BASE = Path(__file__).resolve().parent
SOURCES = json.loads((BASE / "sources.json").read_text(encoding="utf-8"))
OUT = BASE / "exhibitions.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; ExhibitionCalendarBot/1.0; +https://github.com/)"}
CATEGORIES = {
    "輔具": ["assistive technology","assistive device","rehabilitation","rehab","mobility","prosthetic","orthotic","輔具","復健","無障礙"],
    "長照": ["long-term care","elderly care","senior care","nursing care","caregiving","ageing","aging","長照","長期照顧","老人照護","照護"],
    "遠距醫療": ["telemedicine","telehealth","remote patient","virtual care","digital consultation","遠距醫療","遠距照護","遠距診療"],
    "智慧醫療": ["smart healthcare","medical technology","healthcare technology","digital health","health IT","AI healthcare","medical device","智慧醫療","醫療科技","數位健康"]
}
TRANSLATION_CACHE = {}
def clean(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()
def as_date(value):
    if not value: return ""
    try: return dateparser.parse(str(value), fuzzy=True).date().isoformat()
    except Exception: return ""
def classify(text):
    t = text.lower()
    return [cat for cat, words in CATEGORIES.items() if any(w.lower() in t for w in words)]
def translate(text):
    text = clean(text)
    if not text or re.search(r"[\u4e00-\u9fff]", text): return text
    if text in TRANSLATION_CACHE: return TRANSLATION_CACHE[text]
    try:
        from deep_translator import GoogleTranslator
        result = GoogleTranslator(source="auto", target="zh-TW").translate(text[:4500]) or text
    except Exception:
        result = text
    TRANSLATION_CACHE[text] = result
    time.sleep(0.25)
    return result
def event_record(title, start="", end="", country="", city="", venue="", url="", description="", categories=None, source=""):
    title = clean(title)
    if not title: return None
    cats = categories or classify(" ".join([title, description, venue]))
    if not cats: return None
    original = title
    translated = translate(title)
    # 描述僅做短摘要翻譯，避免大量翻譯造成來源端限流
    desc = translate(description[:500]) if description else ""
    start, end = as_date(start), as_date(end)
    return {
        "title": translated, "originalTitle": original if translated != original else "",
        "startDate": start, "endDate": end, "year": start[:4] if start else "",
        "country": clean(country), "city": clean(city), "venue": clean(venue),
        "url": clean(url), "description": desc, "categories": cats, "source": source
    }
def walk_jsonld(obj):
    if isinstance(obj, list):
        for x in obj: yield from walk_jsonld(x)
    elif isinstance(obj, dict):
        typ = obj.get("@type", [])
        if isinstance(typ, str): typ = [typ]
        if any("Event" in str(t) for t in typ): yield obj
        for v in obj.values():
            if isinstance(v, (dict, list)): yield from walk_jsonld(v)
def location_parts(loc):
    if isinstance(loc, list): loc = loc[0] if loc else {}
    if not isinstance(loc, dict): return "", "", ""
    addr = loc.get("address", {})
    if isinstance(addr, str): addr = {"streetAddress": addr}
    if not isinstance(addr, dict): addr = {}
    city = clean(addr.get("addressLocality"))
    country = clean(addr.get("addressCountry"))
    if isinstance(addr.get("addressCountry"), dict): country = clean(addr["addressCountry"].get("name"))
    venue = clean(loc.get("name"))
    return country, city, venue
def scrape_page(source):
    url = source["url"]
    try:
        resp = requests.get(url, headers=HEADERS, timeout=25)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        found = []
        for tag in soup.find_all("script", type="application/ld+json"):
            try:
                payload = json.loads(tag.string or tag.get_text())
                for ev in walk_jsonld(payload):
                    loc_country, city, venue = location_parts(ev.get("location"))
                    title = ev.get("name") or ev.get("alternateName")
                    link = ev.get("url") or url
                    if isinstance(link, dict): link = link.get("@id", url)
                    cats = classify(" ".join([clean(title), clean(ev.get("description"))]))
                    rec = event_record(title, ev.get("startDate"), ev.get("endDate"),
                        loc_country or source.get("country",""), city, venue, link,
                        clean(BeautifulSoup(str(ev.get("description","")), "html.parser").get_text(" ")),
                        cats, source.get("name", url))
                    if rec: found.append(rec)
            except Exception: continue
        print(f"[page] {source.get('name',url)}: {len(found)} event(s)")
        return found
    except Exception as e:
        print(f"[warning] page failed {url}: {e}")
        return []
def scrape_rss(url):
    try:
        feed = feedparser.parse(url)
        found=[]
        for item in feed.entries:
            title=clean(item.get("title"))
            summary=clean(BeautifulSoup(item.get("summary",""),"html.parser").get_text(" "))
            text=title+" "+summary
            cats=classify(text)
            if not cats: continue
            link=item.get("link","")
            published=item.get("published") or item.get("updated","")
            rec=event_record(title, published, "", "", "", "", link, summary, cats, url)
            # RSS 日期通常是文章發布日，不等於展覽日期；不把它冒充展期
            if rec: rec["startDate"]=""; rec["endDate"]=""; rec["year"]=""
            if rec: found.append(rec)
        print(f"[rss] {url}: {len(found)} item(s)")
        return found
    except Exception as e:
        print(f"[warning] RSS failed {url}: {e}")
        return []
def key(e):
    # 以標準化標題 + 開始日期 + 國家去重；無日期時使用官方網址
    title=re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", (e.get("originalTitle") or e.get("title","")).lower())
    identity="|".join([title, e.get("startDate",""), e.get("country","").lower()])
    if not e.get("startDate") and e.get("url"): identity += "|" + e["url"].split("?")[0].rstrip("/")
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()
def merge(old, new):
    by={}
    for e in old+new:
        if not e.get("title"): continue
        k=key(e)
        if k not in by: by[k]=e
        else:
            # 同筆資料以欄位較完整者補齊，不覆蓋已存在的可靠資訊
            for field,val in e.items():
                if val and not by[k].get(field): by[k][field]=val
            by[k]["categories"]=sorted(set(by[k].get("categories",[])+e.get("categories",[])))
    return sorted(by.values(), key=lambda x:(x.get("startDate") or "9999", x.get("title","")))
def main():
    old=[]
    if OUT.exists():
        try: old=json.loads(OUT.read_text(encoding="utf-8")).get("events",[])
        except Exception: pass
    fresh=[]
    for s in SOURCES.get("event_pages",[]): fresh += scrape_page(s)
    for u in SOURCES.get("rss",[]): fresh += scrape_rss(u)
    events=merge(old,fresh)
    payload={"updatedAt":datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M %Z"),"events":events}
    OUT.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"Done: {len(fresh)} newly collected candidate(s), {len(events)} unique record(s).")
if __name__=="__main__": main()
