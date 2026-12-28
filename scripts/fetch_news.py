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

NAVER_SECTIONS = {
    "society": "https://news.naver.com/section/102",
    "economy": "https://news.naver.com/section/101",
    "it": "https://news.naver.com/section/105",
}

RSS_FALLBACKS = {
    "society": [
        ("연합뉴스", "https://www.yna.co.kr/rss/society.xml"),
        ("SBS뉴스", "https://news.sbs.co.kr/news/SectionRssFeed.do?sectionId=03&plink=RSSREADER"),
    ],
    "economy": [
        ("한국경제", "https://www.hankyung.com/feed/economy"),
        ("연합뉴스", "https://www.yna.co.kr/rss/economy.xml"),
    ],
    "it": [
        ("지디넷코리아", "https://zdnet.co.kr/news/rss.xml"),
        ("블로터", "https://www.bloter.net/feed"),
        ("전자신문", "https://rss.etnews.com/Section901.xml"),
        ("연합뉴스 IT", "https://www.yna.co.kr/rss/it.xml"),
    ],
    "sports": [
        ("SBS스포츠", "https://news.sbs.co.kr/news/SectionRssFeed.do?sectionId=09&plink=RSSREADER"),
        ("연합뉴스", "https://www.yna.co.kr/rss/sports.xml"),
        ("한국경제", "https://www.hankyung.com/feed/sports"),
        ("매일경제", "https://www.mk.co.kr/rss/71000001/"),
        ("조선일보", "https://www.chosun.com/arc/outboundfeeds/rss/category/sports/?outputType=xml"),
        ("동아일보", "https://rss.donga.com/sports.xml"),
    ],
}

AI_KEYWORDS = ("ai", "gpt", "llm", "인공지능", "생성형", "챗봇", "제미나이", "클로드", "오픈ai")

def clean_text(text: str, max_len: int = 135) -> str:
    if not text:
        return "기사 본문에서 핵심 내용을 확인하실 수 있습니다."
    text = BeautifulSoup(text, "html.parser").get_text(" ", strip=True)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > max_len:
        return text[:max_len].rstrip() + "..."
    return text

def is_ai_article(title: str, summary: str) -> bool:
    combined = (title + " " + summary).lower()
    return any(kw in combined for kw in AI_KEYWORDS)

def get_next_issue_no() -> int:
    path = "data/briefing.json"
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                prev = json.load(f)
            return int(prev.get("issue_no", 1)) + 1
        except Exception:
            pass
    return 1

def fetch_rss_balanced(source_list, limit=15, is_it=False):
    buckets = []
    seen_titles = set()
    ai_count = 0
    for press, url in source_list:
        bucket = []
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries:
                title = clean_text(entry.get("title", ""), max_len=80)
                if not title or title in seen_titles:
                    continue
                summary = clean_text(entry.get("summary", entry.get("description", "")))
                if is_it and is_ai_article(title, summary):
                    if ai_count >= 4:
                        continue
                    ai_count += 1
                seen_titles.add(title)
                bucket.append({
                    "title": title,
                    "summary": summary,
                    "link": entry.get("link", ""),
                    "press": press,
                })
                if len(bucket) >= limit:
                    break
        except Exception:
            pass
        if bucket:
            buckets.append(bucket)

    items = []
    idx = 0
    while len(items) < limit:
        added = False
        for bucket in buckets:
            if idx < len(bucket):
                items.append(bucket[idx])
                added = True
                if len(items) >= limit:
                    break
        if not added:
            break
        idx += 1
    return items

def fetch_naver_section(url, fallback_key, limit=15, is_it=False):
    items = []
    seen_titles = set()
    press_count = {}
    ai_count = 0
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
            press = clean_text(press_el.get_text() if press_el else "네이버뉴스", max_len=20)
            if press_count.get(press, 0) >= 3:
                continue
            title = clean_text(title_el.get_text(), max_len=80)
            if title in seen_titles:
                continue
            summary = clean_text(desc_el.get_text() if desc_el else "")
            if is_it and is_ai_article(title, summary):
                if ai_count >= 4:
                    continue
                ai_count += 1
            seen_titles.add(title)
            press_count[press] = press_count.get(press, 0) + 1
            items.append({
                "title": title,
                "summary": summary,
                "link": link_el.get("href", ""),
                "press": press,
            })
            if len(items) >= limit:
                break
    except Exception:
        pass

    if len(items) < 4:
        return fetch_rss_balanced(RSS_FALLBACKS[fallback_key], limit=limit, is_it=is_it)
    return items

def main():
    now_kst = datetime.now(KST)
    issue_no = get_next_issue_no()
    edition = "조간 브리핑" if now_kst.hour < 12 else "오후 브리핑"
    data = {
        "issue_no": issue_no,
        "edition": edition,
        "updated_at": now_kst.strftime("%Y년 %m월 %d일 %H:%M 기준"),
        "categories": {
            "society": fetch_naver_section(NAVER_SECTIONS["society"], "society", limit=15),
            "it": fetch_naver_section(NAVER_SECTIONS["it"], "it", limit=15, is_it=True),
            "economy": fetch_naver_section(NAVER_SECTIONS["economy"], "economy", limit=15),
            "sports": fetch_rss_balanced(RSS_FALLBACKS["sports"], limit=15),
        }
    }
    os.makedirs("data", exist_ok=True)
    with open("data/briefing.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
