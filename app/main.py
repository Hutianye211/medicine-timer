"""印尼中资制造业落地监控 · 单服务主应用

一个进程同时提供两个页面：
  GET /       地图大屏
  GET /news   新闻信号与落地记录
以及全部 /api/* 接口（同源，无需 CORS）。
"""
import os
import sys
from contextlib import asynccontextmanager

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.classify import classify_base_project, CATEGORY_OUT, CATEGORY_UNSITED
from app.regions import UI_PROVINCES, PROVINCE_GROUPS
from app.amounts import parse_amount_usd
from app.database import (init_db, query_records, query_news,
                          toggle_record_star, delete_record, get_stats,
                          get_event_types, get_provinces, insert_news,
                          build_records_from_news, log_crawl, get_last_crawl_date,
                          set_verified, unset_verified, get_map_points,
                          get_unlocated_records, get_categories, get_stages,
                          query_projects, add_project, update_project, delete_project,
                          get_parks, get_park_groups, set_ignored,
                          set_project_ignored)
from app.crawler import crawl_all, load_config

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC_DIR = os.path.join(BASE_DIR, 'static')


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    from app.scheduler import start_scheduler
    cfg = load_config()
    sc = cfg.get('schedule', {})
    start_scheduler(sc.get('day_of_week', 'mon'),
                    sc.get('hour', 6), sc.get('minute', 0))
    yield


app = FastAPI(title='印尼中资制造业落地监控', lifespan=lifespan)
app.mount('/static', StaticFiles(directory=STATIC_DIR), name='static')


# ---------- 页面 ----------
def _page(name):
    with open(os.path.join(STATIC_DIR, name), 'r', encoding='utf-8') as f:
        return HTMLResponse(f.read())


@app.get('/', response_class=HTMLResponse)
def index():
    return _page('index.html')


@app.get('/news', response_class=HTMLResponse)
def news_page():
    return _page('news.html')


@app.get('/favicon.ico')
def favicon():
    return JSONResponse({}, status_code=204)


# ---------- 地图数据：主库 + 已核实新闻 ----------
def _year_of(date_str):
    if date_str and len(date_str) >= 4 and date_str[:4].isdigit():
        return int(date_str[:4])
    return None


def _base_items():
    out = []
    for p in query_projects():
        if p.get('is_ignored'):
            continue
        category, stage = p.get('category') or '', p.get('stage') or ''
        if not category:
            category, stage = classify_base_project(p)
        if category == CATEGORY_OUT:
            continue
        lat, lng = p.get('lat'), p.get('lng')
        located = lat is not None and lng is not None
        start = p.get('start_date') or ''
        out.append({
            'id': 'base:' + str(p.get('ref_id') or p['id']),
            'seq': p['id'],
            'ref_id': p.get('ref_id') or '',
            'origin': 'base',
            'company': p.get('company') or '',
            'pt': p.get('pt') or '',
            'name': p.get('name') or '',
            'province': p.get('province') or '',
            'park': p.get('park') or '',
            'industry': p.get('industry') or '',
            'category': category,
            'stage': stage,
            'invest': p.get('invest') or '',
            'invest_usd': parse_amount_usd(p.get('invest')),
            'status': p.get('status') or '',
            'year': p.get('year'),
            'event_date': start if _year_of(start) else '',
            'lat': lat,
            'lng': lng,
            'located': located,
            'reason': '位置待补',
            'source_url': p.get('source_url') or '',
            'source_name': '项目库',
            'is_new': False,
            'confidence': p.get('confidence') or '',
            'summary': p.get('first_project') or '',
            'holding': p.get('holding') or '',
            'power_mode': p.get('power_mode') or '',
            'mining_source': p.get('mining_source') or '',
        })
    return out


def _news_items():
    out = []
    for r in get_map_points():
        out.append({
            'id': 'news:' + str(r['id']),
            'ref_id': r['id'],
            'origin': 'news',
            'company': r.get('company') or '未查到企业',
            'pt': r.get('pt', ''),
            'name': r.get('title', ''),
            'province': r.get('province', ''),
            'park': r.get('park', ''),
            'industry': '',
            'category': r.get('category') or '',
            'stage': r.get('stage') or '',
            'invest': r.get('investment', ''),
            'invest_usd': parse_amount_usd(r.get('investment')),
            'status': r.get('event_type', ''),
            'year': _year_of(r.get('event_date', '')),
            'event_date': r.get('event_date', ''),
            'lat': r.get('lat'),
            'lng': r.get('lng'),
            'located': True,
            'source_url': r.get('source_url', ''),
            'source_name': r.get('source_name', ''),
            'is_new': bool(r.get('is_new')),
            'confidence': '',
            'summary': r.get('product', ''),
        })
    return out


def _unlocated_items():
    out = []
    for r in get_unlocated_records():
        out.append({
            'id': 'news:' + str(r['id']),
            'ref_id': r['id'],
            'origin': 'news',
            'company': r.get('company') or '未查到企业',
            'pt': r.get('pt', ''),
            'name': r.get('title', ''),
            'province': r.get('province', ''),
            'park': r.get('park', ''),
            'industry': '',
            'category': r.get('category') or '',
            'stage': r.get('stage') or '',
            'invest': r.get('investment', ''),
            'invest_usd': parse_amount_usd(r.get('investment')),
            'status': r.get('event_type', ''),
            'year': _year_of(r.get('event_date', '')),
            'event_date': r.get('event_date', ''),
            'lat': None,
            'lng': None,
            'located': False,
            'reason': '未选址' if r.get('category') == CATEGORY_UNSITED else '位置待补',
            'source_url': r.get('source_url', ''),
            'source_name': r.get('source_name', ''),
            'is_new': False,
            'confidence': '',
            'summary': r.get('product', ''),
        })
    return out


def _norm_title(t):
    import re
    t = re.sub(r'^海外监管公告\s*[-－—:：]\s*', '', t or '')
    t = re.sub(r'^[^：:]{2,24}[：:]\s*', '', t)
    return re.sub(r'[\s“”"\'（）()《》\-—_、，,。.！!？?]', '', t)


def _drop_duplicates(unlocated, located):
    """同一公告的不同来源（如 A 股 + 港股）只保留已定位的那条。"""
    keys = [(p.get('company', ''), _norm_title(p.get('name', ''))) for p in located]
    kept = []
    for u in unlocated:
        comp = u.get('company', '')
        nt = _norm_title(u.get('name', ''))
        dup = False
        for c, t in keys:
            if not c or c != comp or not t or not nt:
                continue
            if t == nt or t in nt or nt in t or t[:12] == nt[:12]:
                dup = True
                break
        if not dup:
            kept.append(u)
    return kept


@app.get('/api/projects')
def api_projects():
    base = _base_items()
    located = [p for p in base if p['located']] + _news_items()
    unlocated = _drop_duplicates([p for p in base if not p['located']] + _unlocated_items(),
                                 located)
    projects = located
    by_category = {}
    for p in projects + unlocated:
        cat = p.get('category') or CATEGORY_OUT
        by_category[cat] = by_category.get(cat, 0) + 1
    return {
        'projects': projects,
        'unlocated': unlocated,
        'stats': {
            'total': len(projects) + len(unlocated),
            'located': len(projects),
            'unlocated': len(unlocated),
            'unsited': sum(1 for p in unlocated if p.get('category') == CATEGORY_UNSITED),
            'by_category': by_category,
            'provinces': len({p.get('province') for p in projects if p.get('province')}),
        },
    }


# ---------- 落地记录 ----------
@app.get('/api/records')
def api_records(keyword: str = Query(''), event_type: str = Query('全部'),
                province: str = Query(''), company: str = Query(''),
                date_from: str = Query(''), date_to: str = Query(''),
                category: str = Query(''), stage: str = Query(''),
                scope: str = Query('in'),
                is_starred: int = Query(None),
                limit: int = Query(300), offset: int = Query(0)):
    rows, total = query_records(keyword, event_type, province, company,
                                date_from, date_to, is_starred, limit, offset,
                                category=category, stage=stage, scope=scope)
    return {'items': rows, 'total': total}


class ManualRecord(BaseModel):
    title: str
    company: str = ''
    pt: str = ''
    product: str = ''
    province: str = ''
    park: str = ''
    investment: str = ''
    event_type: str = '其他'
    event_date: str = ''
    summary: str = ''
    source_url: str = ''


@app.post('/api/records/manual')
def api_manual_record(rec: ManualRecord):
    """兼容旧接口：手动录入统一走项目库，这里转成项目。"""
    from app.database import add_project

    title = rec.title.strip()
    if not title:
        return {'status': 'error', 'message': '标题必填'}
    pid = add_project({
        'company': rec.company or title,
        'pt': rec.pt,
        'name': title,
        'province': rec.province,
        'park': rec.park,
        'invest': rec.investment,
        'status': f'{rec.event_type}（{rec.event_date}）' if rec.event_date else rec.event_type,
        'year': int(rec.event_date[:4]) if rec.event_date[:4].isdigit() else None,
        'start_date': rec.event_date,
        'earliest_date': rec.event_date,
        'note': rec.summary,
        'source_url': rec.source_url,
    })
    return {'status': 'ok', 'id': pid}


@app.post('/api/records/{rid}/star')
def api_star(rid: int):
    return {'is_starred': toggle_record_star(rid)}


@app.delete('/api/records/{rid}')
def api_delete(rid: int):
    delete_record(rid)
    return {'status': 'ok'}


# ---------- 原始新闻（相关信号） ----------
@app.get('/api/news')
def api_news(keyword: str = Query(''), event_type: str = Query('全部'),
             province: str = Query(''), company: str = Query(''),
             date_from: str = Query(''), date_to: str = Query(''),
             category: str = Query(''), stage: str = Query(''),
             scope: str = Query('in'),
             limit: int = Query(200), offset: int = Query(0)):
    rows, total = query_news(keyword, event_type, province, company,
                             date_from, date_to, True, limit, offset,
                             category=category, stage=stage, scope=scope)
    return {'items': rows, 'total': total}


# ---------- 抓取 ----------
@app.post('/api/crawl')
def api_crawl(full: int = Query(0)):
    """full=1 全量重抓（2022 至今）；默认增量（上次抓取至今）。"""
    try:
        since = '2022-01-01' if full else get_last_crawl_date()
        items = crawl_all(since=since, full=bool(full))
        new_count, total, relevant = insert_news(items)
        rec_count = build_records_from_news()
        log_crawl('manual', 'success', new_count, relevant, rec_count)
        return {'status': 'ok', 'since': since, 'full': bool(full),
                'crawled': len(items), 'new': new_count, 'relevant': relevant,
                'records': rec_count, 'total': total}
    except Exception as e:
        log_crawl('manual', 'error', 0, 0, 0, str(e)[:200])
        return {'status': 'error', 'message': str(e)}


@app.get('/api/status')
def api_status():
    s = get_stats()
    from app.database import get_conn
    conn = get_conn()
    logs = [dict(r) for r in conn.execute(
        'SELECT * FROM crawl_log ORDER BY crawl_time DESC LIMIT 5')]
    conn.close()
    return {**s, 'next_crawl': '每周一 06:00（增量）', 'logs': logs}


@app.get('/api/meta')
def api_meta():
    return {'event_types': get_event_types(), 'provinces': get_provinces(),
            'categories': get_categories(), 'stages': get_stages()}


@app.get('/api/config')
def api_config():
    cfg = load_config()
    return {'keywords': cfg.get('keywords', {}),
            'target_companies': cfg.get('target_companies', []),
            'interval_hours': cfg.get('crawl', {}).get('interval_hours', 6)}


# ---------- 项目库（本网页自有主数据，不再依赖 Excel） ----------
class ProjectIn(BaseModel):
    ref_id: str = ''
    company: str = ''
    pt: str = ''
    name: str = ''
    province: str = ''
    park: str = ''
    industry: str = ''
    invest: str = ''
    status: str = ''
    year: int = None
    lat: float = None
    lng: float = None
    start_date: str = ''
    earliest_date: str = ''
    first_project: str = ''
    confidence: str = ''
    note: str = ''
    source_url: str = ''
    holding: str = ''
    power_mode: str = ''
    mining_source: str = ''


@app.get('/api/library')
def api_library():
    items = query_projects()
    return {'items': items, 'total': len(items)}


@app.post('/api/library')
def api_library_add(p: ProjectIn):
    if not p.company.strip():
        return {'status': 'error', 'message': '企业名称必填'}
    pid = add_project(p.model_dump())
    return {'status': 'ok', 'id': pid}


@app.put('/api/library/{pid}')
def api_library_update(pid: int, p: ProjectIn):
    rid = update_project(pid, p.model_dump(exclude_unset=True))
    if rid is None:
        return {'status': 'error', 'message': '项目不存在'}
    return {'status': 'ok', 'id': rid}


@app.delete('/api/library/{pid}')
def api_library_delete(pid: int):
    delete_project(pid)
    return {'status': 'ok'}


@app.post('/api/library/{pid}/ignore')
def api_library_ignore(pid: int):
    set_project_ignored(pid, 1)
    return {'status': 'ok'}


@app.post('/api/library/{pid}/unignore')
def api_library_unignore(pid: int):
    set_project_ignored(pid, 0)
    return {'status': 'ok'}


@app.get('/api/parks')
def api_parks():
    return {'groups': get_park_groups(), 'parks': get_parks(),
            'provinces': UI_PROVINCES, 'province_groups': PROVINCE_GROUPS}


# ---------- 地图联动 ----------
@app.get('/api/map-points')
def api_map_points():
    """已核实的落地记录（兼容旧接口；地图页现在用 /api/projects）。"""
    return {'points': get_map_points()}


@app.post('/api/records/{rid}/verify')
def api_verify(rid: int, province: str = Query(''), park: str = Query('')):
    set_verified(rid, province or None, park or None)
    return {'status': 'ok'}


@app.post('/api/records/{rid}/unverify')
def api_unverify(rid: int):
    unset_verified(rid)
    return {'status': 'ok'}


@app.post('/api/records/{rid}/ignore')
def api_ignore(rid: int):
    return {'status': 'ok', 'changed': set_ignored(rid, 1)}


@app.post('/api/records/{rid}/unignore')
def api_unignore(rid: int):
    return {'status': 'ok', 'changed': set_ignored(rid, 0)}
