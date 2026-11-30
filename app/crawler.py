"""爬虫模块：巨潮资讯 / 定向企业 / Google News RSS / 国复咨询 / 印尼媒体。"""
import hashlib
import os
import re
import time
from datetime import datetime
from urllib.parse import quote

import requests

try:
    import yaml
except ImportError:
    yaml = None

TODAY = datetime.now().strftime('%Y-%m-%d')

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
                  '(KHTML, like Gecko) Chrome/120.0 Safari/537.36',
    'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8,id;q=0.7',
}


def load_config():
    cfg_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'config.yaml')
    if yaml and os.path.exists(cfg_path):
        with open(cfg_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    return {'keywords': {'primary': ['印尼']}, 'target_companies': [],
            'crawl': {'delay_seconds': 2, 'max_pages_per_source': 3}}


def fetch(url, **kw):
    r = requests.get(url, headers=HEADERS, timeout=kw.pop('timeout', 25), **kw)
    r.raise_for_status()
    return r


def _mk(title, url, source, dt='', summary='', company=''):
    return {'title': title.strip(), 'source_url': url, 'source_name': source,
            'event_date': dt, 'summary': summary or title, 'company': company,
            'raw_title': title.strip()}


# ============ 巨潮资讯：关键词泛搜 ============
def crawl_cninfo_keywords(keywords, max_pages=3, delay=2, start='2022-01-01', end=None):
    out = []
    for kw in keywords:
        for page in range(1, max_pages + 1):
            try:
                url = ('http://www.cninfo.com.cn/new/fulltextSearch/full?'
                       f'searchkey={quote(kw)}&sdate={start}&edate={end or TODAY}'
                       f'&isfulltext=true&sortName=nothing&sortType=desc'
                       f'&pageNum={page}&pageSize=30')
                data = fetch(url).json()
                anns = data.get('announcements') or []
                if not anns:
                    break
                for a in anns:
                    t = re.sub(r'<[^>]+>', '', a.get('announcementTitle', ''))
                    if not t:
                        continue
                    p = a.get('adjunctUrl', '')
                    link = f'http://static.cninfo.com.cn/{p}' if p else ''
                    ts = a.get('announcementTime', 0)
                    dt = datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d') if ts else ''
                    out.append(_mk(t, link, '巨潮资讯', dt,
                                   f'{a.get("secName","")}｜{t}'))
                time.sleep(delay)
            except Exception:
                break
    return out


# ============ 巨潮资讯：定向企业搜索（常驻） ============
def crawl_cninfo_companies(companies, pages=2, delay=1.6, start='2022-01-01', end=None):
    out = []
    for comp in companies:
        for page in range(1, pages + 1):
            try:
                url = ('http://www.cninfo.com.cn/new/fulltextSearch/full?'
                       f'searchkey={quote(comp)}&sdate={start}&edate={end or TODAY}'
                       f'&isfulltext=true&sortName=nothing&sortType=desc'
                       f'&pageNum={page}&pageSize=30')
                data = fetch(url).json()
                anns = data.get('announcements') or []
                if not anns:
                    break
                for a in anns:
                    t = re.sub(r'<[^>]+>', '', a.get('announcementTitle', ''))
                    if not t:
                        continue
                    p = a.get('adjunctUrl', '')
                    link = f'http://static.cninfo.com.cn/{p}' if p else ''
                    ts = a.get('announcementTime', 0)
                    dt = datetime.fromtimestamp(ts / 1000).strftime('%Y-%m-%d') if ts else ''
                    out.append(_mk(t, link, '巨潮资讯', dt,
                                   f'{a.get("secName","")}｜{t}', comp))
                time.sleep(delay)
            except Exception:
                break
    return out


# ============ Google News RSS ============
def crawl_google_news(queries, per_feed=20, delay=1.5, since=None):
    out = []
    try:
        import feedparser
    except ImportError:
        return out
    for q in queries:
        try:
            rss = ('https://news.google.com/rss/search?q=' + quote(q) +
                   '&hl=zh-CN&gl=ID&ceid=ID:zh-Hans')
            feed = feedparser.parse(rss)
            for e in feed.entries[:per_feed]:
                title = e.get('title', '')
                link = e.get('link', '')
                dt = ''
                if getattr(e, 'published_parsed', None):
                    from time import mktime
                    dt = datetime.fromtimestamp(mktime(e.published_parsed)).strftime('%Y-%m-%d')
                src = ''
                if hasattr(e, 'source') and hasattr(e.source, 'title'):
                    src = e.source.title
                # Google News 标题格式：「标题 - 来源」
                title = re.sub(r'\s*-\s*[^-]{2,30}$', '', title).strip()
                if since and dt and dt < since:
                    continue
                out.append(_mk(title, link, f'Google News·{src}'.strip('·'), dt))
            time.sleep(delay)
        except Exception:
            continue
    return out


# ============ 国复咨询 goalfore.cn ============
def crawl_goalfore(queries, max_items=40, delay=2):
    out = []
    seen = set()
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return out
    for q in queries:
        for pattern in [f'https://news.goalfore.cn/search?q={quote(q)}',
                        f'https://news.goalfore.cn/search/?keyword={quote(q)}']:
            try:
                r = fetch(pattern)
                soup = BeautifulSoup(r.text, 'html.parser')
                n = 0
                for a in soup.find_all('a', href=True):
                    href = a['href']
                    title = a.get_text(strip=True)
                    if len(title) < 12 or 'javascript' in href.lower():
                        continue
                    if '/detail/' not in href and '/news/' not in href and 'topstories' not in href:
                        continue
                    if not href.startswith('http'):
                        href = 'https://news.goalfore.cn' + ('' if href.startswith('/') else '/') + href
                    if href in seen:
                        continue
                    seen.add(href)
                    out.append(_mk(title, href, '国复咨询'))
                    n += 1
                    if n >= max_items:
                        break
                time.sleep(delay)
            except Exception:
                continue
    return out


# ============ 印尼主流媒体 RSS ============
def crawl_indonesian_rss(feeds, per_feed=30, delay=1.5, since=None):
    out = []
    try:
        import feedparser
    except ImportError:
        return out
    for f in feeds:
        try:
            feed = feedparser.parse(f)
            for e in feed.entries[:per_feed]:
                title = e.get('title', '')
                link = e.get('link', '')
                dt = ''
                if getattr(e, 'published_parsed', None):
                    from time import mktime
                    dt = datetime.fromtimestamp(mktime(e.published_parsed)).strftime('%Y-%m-%d')
                summ = re.sub(r'<[^>]+>', '', e.get('summary', ''))[:400]
                if since and dt and dt < since:
                    continue
                out.append(_mk(title, link, f'印尼媒体·{f.split("/")[2]}', dt, summ))
            time.sleep(delay)
        except Exception:
            continue
    return out


# ============ 统一入口 ============
def build_queries(cfg):
    """构造 Google News / 国复 的检索词（覆盖四类监控口径）。"""
    companies = cfg.get('target_companies', [])
    qs = []
    # 中文组合
    for c in companies[:20]:
        qs.append(f'{c} 印尼')
    for c in companies[:10]:
        qs.append(f'{c} Indonesia')
    # 印尼语 / 英文组合：签约落地、待选址、扩产、并购
    qs += ['pabrik Tiongkok Indonesia investasi',
           'investasi Tiongkok Indonesia pabrik baru',
           'Chinese factory Indonesia groundbreaking',
           '印尼 中资 工厂 投产',
           '印尼 中资 项目 开工',
           '印尼 中资 签约 投资',
           '印尼 中资 工厂 扩产',
           '印尼 中资 收购 工厂',
           'Chinese company acquire Indonesian factory',
           'Tiongkok akuisisi pabrik Indonesia',
           'pabrik Tiongkok Indonesia ekspansi']
    return list(dict.fromkeys(qs))


def crawl_all(cfg=None, since=None, full=False):
    """执行抓取。

    since: 增量起点（YYYY-MM-DD）；None 且 full=False 时自动取上次抓取日期
    full:  True 时忽略增量，从 2022-01-01 全量抓
    """
    cfg = cfg or load_config()
    start = '2022-01-01' if full else (since or '2022-01-01')
    kw = cfg.get('keywords', {})
    primary = kw.get('primary', ['印尼'])
    companies = cfg.get('target_companies', [])
    cc = cfg.get('crawl', {})
    max_pages = cc.get('max_pages_per_source', 3)
    delay = cc.get('delay_seconds', 2)
    src = cfg.get('sources', {})

    since_date = None if full else start
    items = []
    if src.get('cninfo', {}).get('enabled', True):
        items += crawl_cninfo_keywords(primary, max_pages, delay, start=start)
        items += crawl_cninfo_companies(companies, pages=2,
                                        delay=max(1.2, delay * .7), start=start)

    if src.get('goalfore', {}).get('enabled', True):
        items += crawl_goalfore(build_queries(cfg)[:8], delay=delay)

    if src.get('google_news_rss', {}).get('enabled', True):
        items += crawl_google_news(build_queries(cfg)[:15],
                                   delay=max(1.0, delay * .6), since=since_date)

    if src.get('indonesian_media', {}).get('enabled', False):
        items += crawl_indonesian_rss(src['indonesian_media'].get('feeds', []),
                                      delay=delay, since=since_date)

    return items
