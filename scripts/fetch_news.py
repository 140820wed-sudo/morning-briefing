import json
import os
import re
from datetime import datetime, timezone, timedelta
import requests
from bs4 import BeautifulSoup
import feedparser

KST = timezone(timedelta(hours=9))
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
}

RSS_SOURCES = {
    "society": [
        ("연합뉴스", "https://www.yna.co.kr/rss/society.xml"),
        ("SBS뉴스", "https://news.sbs.co.kr/news/SectionRssFeed.do?sectionId=03&plink=RSSREADER"),
    ],
    "economy": [
        ("연합뉴스", "https://www.yna.co.kr/rss/economy.xml"),
        ("한국경제", "https://www.hankyung.com/feed/economy"),
    ],
    "sports": [
        ("연합뉴스", "https://www.yna.co.kr/rss/sports.xml"),
        ("SBS스포츠", "https://news.sbs.co.kr/news/SectionRssFeed.do?sectionId=09&plink=RSSREADER"),
    ],
    "it_fallback": [
        ("연합뉴스 IT", "https://www.yna.co.kr/rss/it.xml"),
        ("지디넷코리아", "https://zdnet.co.kr/news/rss.xml"),
    ],
}

def clean_text(text: str, max_len: int = 135) -> str:
    if not text:
        return "기사 본문에서 핵심 내용을 확인하실 수 있습니다."
    text = BeautifulSoup(text, "html.parser").get_text(" ", strip=True)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_len:
        return text[:max_len].rstrip() + "..."
    return text

def fetch_rss_items(source_list, limit=10):
    items = []
    seen_titles = set()
    for press, url in source_list:
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries:
                title = clean_text(entry.get("title", ""), max_len=80)
                if not title or title in seen_titles:
                    continue
                seen_titles.add(title)
                summary = clean_text(entry.get("summary", entry.get("description", "")))
                items.append({
                    "title": title,
                    "summary": summary,
                    "link": entry.get("link", ""),
                    "press": press,
                })
                if len(items) >= limit:
                    return items
        except Exception:
            continue
    return items

def fetch_naver_it(limit=10):
    url = "https://news.naver.com/section/105"
    items = []
    seen_titles = set()
    try:
        res = requests.get(url, headers=HEADERS, timeout=10)
        res.raise_for_status()
        soup = BeautifulSoup(res.text, "html.parser")
        for article in soup.select(".sa_item"):
            title_el = article.select_one(".sa_text_strong")
            link_el = article.select_one("a.sa_text_title")
            desc_el = article.select_one(".sa_text_lede")
            press_el = article.select_one(".sa_text_press")
            if not title_el or not link_el:
                continue
            title = clean_text(title_el.get_text(), max_len=80)
            if title in seen_titles:
                continue
            seen_titles.add(title)
            items.append({
                "title": title,
                "summary": clean_text(desc_el.get_text() if desc_el else ""),
                "link": link_el.get("href", ""),
                "press": clean_text(press_el.get_text() if press_el else "네이버뉴스", max_len=20),
            })
            if len(items) >= limit:
                break
    except Exception:
        pass

    if len(items) < 4:
        return fetch_rss_items(RSS_SOURCES["it_fallback"], limit=limit)
    return items

def main():
    now_kst = datetime.now(KST)
    data = {
        "updated_at": now_kst.strftime("%Y년 %m월 %d일 %H:%M 기준"),
        "categories": {
            "society": fetch_rss_items(RSS_SOURCES["society"], limit=10),
            "it": fetch_naver_it(limit=10),
            "economy": fetch_rss_items(RSS_SOURCES["economy"], limit=10),
            "sports": fetch_rss_items(RSS_SOURCES["sports"], limit=10),
        }
    }
    os.makedirs("data", exist_ok=True)
    with open("data/briefing.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
