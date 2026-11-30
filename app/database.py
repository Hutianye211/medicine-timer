"""SQLite 数据库操作。

监控口径字段：
  category  签约落地 / 签约待选址 / 增资扩产 / 收并购产能 / 不纳入
  stage     已投产 / 在建 / 已签约
  in_scope  1=在监控范围内，0=不纳入（财务投资、纯公告等，保留数据不删除）
"""
import os
import sqlite3

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "data", "monitor.db")

# 需要补列的老库迁移项：(表, 列, DDL)
MIGRATIONS = [
    ('landing_records', 'category', "TEXT DEFAULT ''"),
    ('landing_records', 'stage', "TEXT DEFAULT ''"),
    ('landing_records', 'in_scope', "INTEGER DEFAULT 1"),
    ('landing_records', 'lat', "REAL"),
    ('landing_records', 'lng', "REAL"),
    ('landing_records', 'is_ignored', "INTEGER DEFAULT 0"),
    ('news', 'category', "TEXT DEFAULT ''"),
    ('news', 'stage', "TEXT DEFAULT ''"),
    ('news', 'in_scope', "INTEGER DEFAULT 1"),
    ('projects', 'source_url', "TEXT DEFAULT ''"),
    ('projects', 'is_ignored', "INTEGER DEFAULT 0"),
    ('projects', 'holding', "TEXT DEFAULT ''"),
    ('projects', 'power_mode', "TEXT DEFAULT ''"),
    ('projects', 'mining_source', "TEXT DEFAULT ''"),
]


def get_conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    conn = get_conn()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS news (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        company TEXT DEFAULT '',
        event_type TEXT DEFAULT '其他',
        event_date TEXT DEFAULT '',
        location TEXT DEFAULT '',
        investment TEXT DEFAULT '',
        summary TEXT DEFAULT '',
        source_url TEXT DEFAULT '',
        source_name TEXT DEFAULT '',
        raw_title TEXT DEFAULT '',
        score INTEGER DEFAULT 0,
        is_relevant INTEGER DEFAULT 0,
        is_read INTEGER DEFAULT 0,
        is_starred INTEGER DEFAULT 0,
        crawled_at TEXT DEFAULT (datetime('now','localtime')),
        UNIQUE(raw_title, source_url)
    );

    -- 落地记录：从相关新闻抽取出的结构化项目条目
    CREATE TABLE IF NOT EXISTS landing_records (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        news_id INTEGER DEFAULT 0,
        title TEXT DEFAULT '',
        company TEXT DEFAULT '',
        pt TEXT DEFAULT '',
        product TEXT DEFAULT '',
        province TEXT DEFAULT '',
        park TEXT DEFAULT '',
        investment TEXT DEFAULT '',
        event_type TEXT DEFAULT '其他',
        event_date TEXT DEFAULT '',
        summary TEXT DEFAULT '',
        source_url TEXT DEFAULT '',
        source_name TEXT DEFAULT '',
        origin TEXT DEFAULT 'auto',
        is_verified INTEGER DEFAULT 0,
        verified_at TEXT DEFAULT '',
        is_starred INTEGER DEFAULT 0,
        created_at TEXT DEFAULT (datetime('now','localtime')),
        UNIQUE(title, source_url)
    );

    CREATE TABLE IF NOT EXISTS crawl_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        crawl_time TEXT DEFAULT (datetime('now','localtime')),
        source TEXT,
        status TEXT,
        new_count INTEGER DEFAULT 0,
        relevant_count INTEGER DEFAULT 0,
        record_count INTEGER DEFAULT 0,
        error_msg TEXT DEFAULT ''
    );

    -- 项目库：本网页自有主数据，不再依赖 Excel / JSON
    CREATE TABLE IF NOT EXISTS projects (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ref_id TEXT UNIQUE,
        company TEXT DEFAULT '',
        pt TEXT DEFAULT '',
        name TEXT DEFAULT '',
        province TEXT DEFAULT '',
        park TEXT DEFAULT '',
        industry TEXT DEFAULT '',
        invest TEXT DEFAULT '',
        status TEXT DEFAULT '',
        year INTEGER,
        lat REAL,
        lng REAL,
        start_date TEXT DEFAULT '',
        earliest_date TEXT DEFAULT '',
        first_project TEXT DEFAULT '',
        confidence TEXT DEFAULT '',
        category TEXT DEFAULT '',
        stage TEXT DEFAULT '',
        note TEXT DEFAULT '',
        holding TEXT DEFAULT '',
        power_mode TEXT DEFAULT '',
        mining_source TEXT DEFAULT '',
        created_at TEXT DEFAULT (datetime('now','localtime')),
        updated_at TEXT DEFAULT (datetime('now','localtime'))
    );

    -- 园区台账：二级菜单 + 粗略坐标
    CREATE TABLE IF NOT EXISTS parks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT UNIQUE NOT NULL,
        label TEXT DEFAULT '',
        province TEXT NOT NULL,
        lat REAL,
        lng REAL,
        aliases TEXT DEFAULT '',
        note TEXT DEFAULT ''
    );

    CREATE INDEX IF NOT EXISTS idx_news_date ON news(event_date DESC);
    CREATE INDEX IF NOT EXISTS idx_rec_date ON landing_records(event_date DESC);
    CREATE INDEX IF NOT EXISTS idx_rec_company ON landing_records(company);
    """)

    # 迁移：老库补列
    for table, col, ddl in MIGRATIONS:
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})")]
        if col not in cols:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")

    conn.execute("CREATE INDEX IF NOT EXISTS idx_news_rel ON news(is_relevant)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_news_cat ON news(category)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_rec_cat ON landing_records(category)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_rec_scope ON landing_records(in_scope)")
    conn.commit()
    conn.close()
    seed_parks()
    changed = backfill_scope()
    backfill_park_coords()
    return changed


def seed_parks():
    """把园区台账写入数据库（只补缺失项，不覆盖已有坐标）。"""
    from app.parks import SEED_PARKS

    conn = get_conn()
    for p in SEED_PARKS:
        conn.execute(
            """INSERT INTO parks (name,label,province,lat,lng,aliases)
               VALUES (?,?,?,?,?,?)
               ON CONFLICT(name) DO UPDATE SET
                 label=excluded.label, province=excluded.province,
                 aliases=excluded.aliases""",
            (p['name'], p['label'], p['province'], p['lat'], p['lng'],
             '|'.join(p['aliases'])))
    conn.commit()
    conn.close()


def get_parks(province=''):
    conn = get_conn()
    if province:
        rows = conn.execute(
            "SELECT * FROM parks WHERE province=? ORDER BY name", (province,)).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM parks ORDER BY province, name").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_park_groups():
    """{省份: [{name,label,lat,lng}, ...]}，供二级菜单。"""
    groups = {}
    for p in get_parks():
        groups.setdefault(p['province'], []).append({
            'name': p['name'], 'label': p['label'],
            'lat': p['lat'], 'lng': p['lng'],
        })
    return groups


def resolve_coords(province='', park=''):
    """园区坐标优先，其次省份中心，都没有则返回 (None, None)。"""
    from app.classify import province_center
    from app.parks import park_info

    info = park_info(park)
    if info:
        conn = get_conn()
        row = conn.execute("SELECT lat,lng FROM parks WHERE name=?",
                           (info['name'],)).fetchone()
        conn.close()
        if row and row['lat'] is not None:
            return row['lat'], row['lng']
    center = province_center(province)
    if center:
        return center[0], center[1]
    return None, None


def backfill_park_coords():
    """给还没有坐标的落地记录补园区坐标；标题里能认出园区就顺手补上园区名。"""
    from app.parks import match_park

    conn = get_conn()
    rows = conn.execute(
        """SELECT id,title,summary,province,park FROM landing_records
           WHERE lat IS NULL OR lng IS NULL""").fetchall()
    n = 0
    for r in rows:
        park = r['park'] or match_park(f"{r['title'] or ''} {r['summary'] or ''}")
        lat, lng = resolve_coords(r['province'] or '', park)
        if lat is None or lng is None:
            continue
        conn.execute(
            "UPDATE landing_records SET park=?, lat=?, lng=? WHERE id=?",
            (park, lat, lng, r['id']))
        n += 1
    conn.commit()
    conn.close()
    return n


def backfill_scope():
    """幂等回填：只处理还没分类的行，重启不会重复改动。"""
    from app.classify import classify

    conn = get_conn()
    news_rows = conn.execute(
        "SELECT id,title,summary FROM news WHERE category IS NULL OR category=''").fetchall()
    for r in news_rows:
        category, stage, in_scope = classify(
            f"{r['title'] or ''} {r['summary'] or ''}")
        conn.execute("UPDATE news SET category=?, stage=?, in_scope=? WHERE id=?",
                     (category, stage, in_scope, r['id']))

    rec_rows = conn.execute(
        """SELECT id,title,summary,province,park FROM landing_records
           WHERE category IS NULL OR category=''""").fetchall()
    for r in rec_rows:
        category, stage, in_scope = classify(
            f"{r['title'] or ''} {r['summary'] or ''}",
            r['province'] or '', r['park'] or '')
        conn.execute(
            "UPDATE landing_records SET category=?, stage=?, in_scope=? WHERE id=?",
            (category, stage, in_scope, r['id']))

    conn.commit()
    conn.close()
    return len(news_rows) + len(rec_rows)


def reclassify_all():
    """口径调整后重算全部自动记录（手动录入不改）。

        python3 reclassify.py
    """
    from app.classify import classify
    from app.filter import is_relevant

    conn = get_conn()
    n = 0
    for r in conn.execute("SELECT id,title,summary FROM news").fetchall():
        text = f"{r['title'] or ''} {r['summary'] or ''}"
        category, stage, in_scope = classify(text)
        ok, sc = is_relevant(r['title'] or '', r['summary'] or '')
        conn.execute(
            """UPDATE news SET category=?, stage=?, in_scope=?, is_relevant=?, score=?
               WHERE id=?""",
            (category, stage, in_scope, 1 if ok else 0, sc, r['id']))
        n += 1
    for r in conn.execute(
            """SELECT id,title,summary,province,park FROM landing_records
               WHERE origin != 'manual'""").fetchall():
        category, stage, in_scope = classify(
            f"{r['title'] or ''} {r['summary'] or ''}",
            r['province'] or '', r['park'] or '')
        conn.execute(
            "UPDATE landing_records SET category=?, stage=?, in_scope=? WHERE id=?",
            (category, stage, in_scope, r['id']))
        n += 1
    conn.commit()
    conn.close()
    return n


def insert_news(items):
    """插入新闻，返回 (new_count, total, relevant_count)。"""
    from app.filter import is_relevant, detect_event_type
    from app.classify import classify

    conn = get_conn()
    new_count = relevant = 0
    for it in items:
        title = it.get('title', '')
        summary = it.get('summary', '')
        if not title:
            continue
        ok, sc = is_relevant(title, summary)
        etype = it.get('event_type') or detect_event_type(title, summary)
        category, stage, in_scope = classify(f'{title} {summary}')
        try:
            cur = conn.execute(
                """INSERT OR IGNORE INTO news
                   (title, company, event_type, event_date, location, investment,
                    summary, source_url, source_name, raw_title, score, is_relevant,
                    category, stage, in_scope)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (title, it.get('company', ''), etype, it.get('event_date', ''),
                 it.get('location', ''), it.get('investment', ''), summary,
                 it.get('source_url', ''), it.get('source_name', ''),
                 it.get('raw_title', title), sc, 1 if ok else 0,
                 category, stage, in_scope))
            if cur.rowcount > 0:
                new_count += 1
                if ok:
                    relevant += 1
        except Exception:
            pass
    conn.commit()
    total = conn.execute("SELECT COUNT(*) FROM news").fetchone()[0]
    conn.close()
    return new_count, total, relevant


def build_records_from_news(limit=500):
    """把 is_relevant=1 且尚未生成记录的新闻转成落地记录。"""
    from app.extract import build_record
    from app.crawler import load_config

    cfg = load_config()
    companies = cfg.get('target_companies', [])
    conn = get_conn()
    rows = [dict(r) for r in conn.execute(
        """SELECT n.* FROM news n
           LEFT JOIN landing_records lr ON lr.news_id = n.id
           WHERE n.is_relevant = 1 AND lr.id IS NULL
           ORDER BY n.event_date DESC LIMIT ?""", (limit,))]
    added = 0
    for r in rows:
        rec = build_record(r, companies)
        lat, lng = resolve_coords(rec['province'], rec['park'])
        try:
            cur = conn.execute(
                """INSERT OR IGNORE INTO landing_records
                   (news_id,title,company,pt,product,province,park,investment,
                    event_type,event_date,summary,source_url,source_name,origin,
                    category,stage,in_scope,lat,lng)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'auto',?,?,?,?,?)""",
                (r['id'], rec['title'], rec['company'], rec['pt'], rec['product'],
                 rec['province'], rec['park'], rec['investment'], rec['event_type'],
                 rec['event_date'], rec['summary'], rec['source_url'], rec['source_name'],
                 rec['category'], rec['stage'], rec['in_scope'], lat, lng))
            if cur.rowcount > 0:
                added += 1
        except Exception:
            pass
    conn.commit()
    conn.close()
    return added


def _classify_manual(data):
    """手动录入视为人工确认：只要不是纯财务描述就纳入监控。"""
    from app.classify import (classify, CATEGORY_OUT, CATEGORY_LANDED,
                              CATEGORY_UNSITED, CATEGORY_EXPAND, CATEGORY_MNA,
                              STAGE_SIGNED)

    title = data.get('title', '')
    product = data.get('product', '')
    summary = data.get('summary', '')
    province = data.get('province', '')
    park = data.get('park', '')
    event_type = data.get('event_type', '其他')
    category, stage, in_scope = classify(f'{title} {product} {summary}', province, park)

    if category == CATEGORY_OUT:
        if event_type == '并购':
            category = CATEGORY_MNA
        elif event_type in ('扩产', '增资'):
            category = CATEGORY_EXPAND
        elif province or park:
            category = CATEGORY_LANDED
        else:
            category = CATEGORY_UNSITED
        in_scope = 1
    if category == CATEGORY_UNSITED:
        stage = STAGE_SIGNED
    return category, stage, in_scope


def add_manual_record(data):
    conn = get_conn()
    category, stage, in_scope = _classify_manual(data)
    park = data.get('park', '') or ''
    lat, lng = resolve_coords(data.get('province', ''), park)
    try:
        cur = conn.execute(
            """INSERT INTO landing_records
               (title,company,pt,product,province,park,investment,event_type,
                event_date,summary,source_url,source_name,origin,
                category,stage,in_scope,lat,lng)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'manual',?,?,?,?,?)""",
            (data.get('title', ''), data.get('company', ''), data.get('pt', ''),
             data.get('product', ''), data.get('province', ''), park,
             data.get('investment', ''), data.get('event_type', '其他'),
             data.get('event_date', ''), data.get('summary', ''),
             data.get('source_url', ''), data.get('source_name', '手动录入'),
             category, stage, in_scope, lat, lng))
        conn.commit()
        rid = cur.lastrowid
        conn.close()
        return rid
    except Exception as e:
        conn.rollback(); conn.close()
        raise e


def get_last_crawl_date(default='2022-01-01'):
    """返回上次成功抓取的日期（YYYY-MM-DD）。无记录则返回 default（首次全量）。"""
    conn = get_conn()
    row = conn.execute(
        "SELECT MAX(crawl_time) FROM crawl_log "
        "WHERE status='success' AND source IN ('manual','scheduler')").fetchone()
    conn.close()
    if row and row[0]:
        return row[0][:10]
    return default


def log_crawl(source, status, new_count=0, relevant_count=0, record_count=0, error_msg=''):
    conn = get_conn()
    conn.execute("""INSERT INTO crawl_log (source,status,new_count,relevant_count,record_count,error_msg)
                    VALUES (?,?,?,?,?,?)""",
                 (source, status, new_count, relevant_count, record_count, error_msg))
    conn.commit(); conn.close()


def _build_where(table, keyword, event_type, province, company, date_from, date_to,
                 category='', stage='', scope='in', province_field='province'):
    sql = f"SELECT * FROM {table} WHERE 1=1"
    params = []
    if keyword:
        sql += " AND (title LIKE ? OR summary LIKE ? OR company LIKE ?)"
        params += [f'%{keyword}%'] * 3
    if event_type and event_type != '全部':
        sql += " AND event_type = ?"
        params.append(event_type)
    if category and category != '全部':
        sql += " AND category = ?"
        params.append(category)
    if stage and stage != '全部':
        sql += " AND stage = ?"
        params.append(stage)
    if province:
        sql += f" AND {province_field} = ?"
        params.append(province)
    if company:
        sql += " AND (company LIKE ? OR pt LIKE ?)"
        params += [f'%{company}%'] * 2
    if date_from:
        sql += " AND event_date >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND event_date <= ?"
        params.append(date_to)
    if scope == 'in':
        sql += " AND in_scope = 1"
    elif scope == 'out':
        sql += " AND in_scope = 0"
    return sql, params


def query_records(keyword='', event_type='', province='', company='',
                  date_from='', date_to='', is_starred=None, limit=300, offset=0,
                  category='', stage='', scope='in'):
    conn = get_conn()
    sql, params = _build_where('landing_records', keyword, event_type, province,
                               company, date_from, date_to, category, stage, scope)
    if is_starred is not None:
        sql += " AND is_starred = ?"; params.append(is_starred)
    total = conn.execute("SELECT COUNT(*) FROM (" + sql + ")", params).fetchone()[0]
    sql += " ORDER BY event_date DESC, id DESC LIMIT ? OFFSET ?"
    rows = [dict(r) for r in conn.execute(sql, params + [limit, offset])]
    conn.close()
    return rows, total


def query_news(keyword='', event_type='', province='', company='',
               date_from='', date_to='', only_relevant=True, limit=200, offset=0,
               category='', stage='', scope='in'):
    conn = get_conn()
    sql, params = _build_where('news', keyword, event_type, province, company,
                               date_from, date_to, category, stage, scope,
                               province_field='location')
    if only_relevant:
        sql += " AND is_relevant = 1"
    total = conn.execute("SELECT COUNT(*) FROM (" + sql + ")", params).fetchone()[0]
    sql += " ORDER BY event_date DESC, id DESC LIMIT ? OFFSET ?"
    rows = [dict(r) for r in conn.execute(sql, params + [limit, offset])]
    conn.close()
    return rows, total


def toggle_record_star(rid):
    conn = get_conn()
    conn.execute("UPDATE landing_records SET is_starred = 1 - is_starred WHERE id=?", (rid,))
    conn.commit()
    v = conn.execute("SELECT is_starred FROM landing_records WHERE id=?", (rid,)).fetchone()
    conn.close()
    return v[0] if v else 0


def delete_record(rid):
    conn = get_conn()
    conn.execute("DELETE FROM landing_records WHERE id=?", (rid,))
    conn.commit(); conn.close()


def get_stats():
    from app.classify import CATEGORY_UNSITED

    conn = get_conn()
    in_scope = conn.execute(
        "SELECT COUNT(*) FROM landing_records WHERE in_scope=1").fetchone()[0]
    all_rec = conn.execute("SELECT COUNT(*) FROM landing_records").fetchone()[0]
    rel = conn.execute("SELECT COUNT(*) FROM news WHERE is_relevant=1").fetchone()[0]
    total = conn.execute("SELECT COUNT(*) FROM news").fetchone()[0]
    manual = conn.execute(
        "SELECT COUNT(*) FROM landing_records WHERE origin='manual' AND in_scope=1").fetchone()[0]
    unsited = conn.execute(
        "SELECT COUNT(*) FROM landing_records WHERE category=? AND in_scope=1 AND is_ignored=0",
        (CATEGORY_UNSITED,)).fetchone()[0]
    last = conn.execute("SELECT MAX(crawl_time) FROM crawl_log WHERE status='success'").fetchone()[0]
    cats = {r[0]: r[1] for r in conn.execute(
        """SELECT category, COUNT(*) FROM landing_records
           WHERE in_scope=1 GROUP BY category""")}
    projects = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
    parks = conn.execute("SELECT COUNT(*) FROM parks").fetchone()[0]
    conn.close()
    return {'records': in_scope, 'records_all': all_rec,
            'out_of_scope': all_rec - in_scope,
            'manual': manual, 'relevant_news': rel, 'total_news': total,
            'unsited': unsited, 'by_category': cats,
            'projects': projects, 'parks': parks,
            'last_crawl': last or '从未抓取'}


def get_event_types():
    conn = get_conn()
    rows = [r[0] for r in conn.execute(
        "SELECT DISTINCT event_type FROM landing_records WHERE event_type!='' ORDER BY event_type")]
    conn.close()
    return rows


def get_provinces():
    conn = get_conn()
    rows = [r[0] for r in conn.execute(
        "SELECT DISTINCT province FROM landing_records WHERE province!='' ORDER BY province")]
    conn.close()
    return rows


def get_categories():
    from app.classify import CATEGORIES, CATEGORY_OUT
    return CATEGORIES + [CATEGORY_OUT]


def get_stages():
    from app.classify import STAGES
    return STAGES


def set_verified(rid, province=None, park=None):
    """标记记录为已核实（可同时补省份 / 园区），并按园区坐标定位。"""
    from app.classify import classify
    from app.parks import match_park

    conn = get_conn()
    row = conn.execute(
        "SELECT title,summary,province,park FROM landing_records WHERE id=?", (rid,)).fetchone()
    prov = province or (row['province'] if row else '')
    pk = park or (row['park'] if row else '')
    if not pk and row:
        pk = match_park(f"{(row['title'] or '')} {(row['summary'] or '')}")
    lat, lng = resolve_coords(prov or '', pk or '')
    category, stage, in_scope = classify(
        f"{(row['title'] if row else '') or ''} {(row['summary'] if row else '') or ''}",
        prov or '', pk or '')
    conn.execute(
        """UPDATE landing_records
           SET is_verified=1, province=?, park=?, lat=?, lng=?,
               category=?, stage=?, in_scope=?, is_ignored=0,
               verified_at=datetime('now','localtime')
           WHERE id=?""",
        (prov, pk, lat, lng, category, stage, in_scope, rid))
    conn.commit(); conn.close()


def set_ignored(rid, ignored=1):
    """忽略 / 恢复。

    未上图的记录按企业整体忽略（同公司未核实记录一起隐藏），
    已上图的记录只处理单条，避免误删已定位项目。
    """
    conn = get_conn()
    row = conn.execute(
        "SELECT company, is_verified FROM landing_records WHERE id=?", (rid,)).fetchone()
    if not row:
        conn.close()
        return 0
    company = (row['company'] or '').strip()
    if company and not row['is_verified']:
        cur = conn.execute(
            "UPDATE landing_records SET is_ignored=? WHERE company=? AND is_verified=0",
            (ignored, company))
    else:
        cur = conn.execute(
            "UPDATE landing_records SET is_ignored=? WHERE id=?", (ignored, rid))
    conn.commit()
    changed = cur.rowcount
    conn.close()
    return changed


def unset_verified(rid):
    conn = get_conn()
    conn.execute("UPDATE landing_records SET is_verified=0, verified_at='' WHERE id=?", (rid,))
    conn.commit(); conn.close()


def get_map_points():
    """返回已核实、可定位且在监控范围内的落地记录（供地图渲染）。"""
    conn = get_conn()
    rows = [dict(r) for r in conn.execute(
        """SELECT id,company,pt,product,province,park,investment,event_type,
                  event_date,title,source_url,source_name,origin,verified_at,
                  category,stage,lat,lng
           FROM landing_records
           WHERE is_verified=1 AND in_scope=1 AND is_ignored=0
             AND lat IS NOT NULL AND lng IS NOT NULL
           ORDER BY COALESCE(NULLIF(event_date,''), verified_at) DESC, id DESC""")]
    conn.close()
    for i, r in enumerate(rows):
        r['is_new'] = (i == 0)
    return rows


def get_unlocated_records():
    """未上图且在监控范围内的记录：签约未选址、位置待补、待定位的落地记录。"""
    conn = get_conn()
    rows = [dict(r) for r in conn.execute(
        """SELECT id,company,pt,product,province,park,investment,event_type,
                  event_date,title,source_url,source_name,origin,verified_at,
                  category,stage
           FROM landing_records
           WHERE in_scope=1 AND is_ignored=0
             AND NOT (is_verified=1 AND lat IS NOT NULL AND lng IS NOT NULL)
           ORDER BY event_date DESC, id DESC""")]
    conn.close()
    return rows


# ==================== 项目库（本网页自有主数据） ====================

PROJECT_KEYS = ['ref_id', 'company', 'pt', 'name', 'province', 'park', 'industry',
                'invest', 'status', 'year', 'lat', 'lng', 'start_date',
                'earliest_date', 'first_project', 'confidence', 'note',
                'source_url', 'is_ignored', 'holding', 'power_mode',
                'mining_source']


def query_projects():
    conn = get_conn()
    rows = [dict(r) for r in conn.execute(
        """SELECT * FROM projects
           ORDER BY (year IS NULL), year, id""")]
    conn.close()
    return rows


def _project_rank(data):
    from app.classify import classify_base_project
    return classify_base_project(data)


def next_ref_id():
    conn = get_conn()
    rows = conn.execute(
        "SELECT ref_id FROM projects WHERE ref_id LIKE 'IDN-APP-%'").fetchall()
    conn.close()
    nums = []
    for r in rows:
        try:
            nums.append(int(str(r[0]).rsplit('-', 1)[1]))
        except (ValueError, IndexError):
            pass
    return f'IDN-APP-{(max(nums) if nums else 0) + 1:03d}'


def _prepare_project(data):
    """补齐 ref_id、园区坐标、类别/阶段。"""
    from app.classify import province_center

    ref = (data.get('ref_id') or '').strip() or next_ref_id()
    park = (data.get('park') or '').strip()
    province = (data.get('province') or '').strip()
    lat, lng = data.get('lat'), data.get('lng')
    if lat in (None, '') or lng in (None, ''):
        lat, lng = resolve_coords(province, park)
        if lat is None and province:
            center = province_center(province)
            if center:
                lat, lng = center
    category, stage = _project_rank({
        'status': data.get('status') or '',
        'name': data.get('name') or '',
        'industry': data.get('industry') or '',
        'province': province,
        'park': park,
    })
    return {
        'ref_id': ref, 'company': data.get('company') or '',
        'pt': data.get('pt') or '', 'name': data.get('name') or '',
        'province': province, 'park': park,
        'industry': data.get('industry') or '',
        'invest': data.get('invest') or '', 'status': data.get('status') or '',
        'year': data.get('year'), 'lat': lat, 'lng': lng,
        'start_date': data.get('start_date') or '',
        'earliest_date': data.get('earliest_date') or '',
        'first_project': data.get('first_project') or '',
        'confidence': data.get('confidence') or '',
        'category': category, 'stage': stage,
        'note': data.get('note') or '',
        'source_url': data.get('source_url') or '',
        'is_ignored': data.get('is_ignored') or 0,
        'holding': data.get('holding') or '',
        'power_mode': data.get('power_mode') or '',
        'mining_source': data.get('mining_source') or '',
    }


def add_project(data):
    p = _prepare_project(data)
    conn = get_conn()
    cur = conn.execute(
        """INSERT INTO projects
           (ref_id,company,pt,name,province,park,industry,invest,status,year,
            lat,lng,start_date,earliest_date,first_project,confidence,
            category,stage,note,source_url,is_ignored,holding,power_mode,
            mining_source)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (p['ref_id'], p['company'], p['pt'], p['name'], p['province'], p['park'],
         p['industry'], p['invest'], p['status'], p['year'], p['lat'], p['lng'],
         p['start_date'], p['earliest_date'], p['first_project'], p['confidence'],
         p['category'], p['stage'], p['note'], p['source_url'], p['is_ignored'],
         p['holding'], p['power_mode'], p['mining_source']))
    conn.commit()
    pid = cur.lastrowid
    conn.close()
    return pid


def update_project(pid, data):
    conn = get_conn()
    row = conn.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    if not row:
        conn.close()
        return None
    merged = dict(row)
    for k in PROJECT_KEYS:
        if k in data and data[k] is not None:
            merged[k] = data[k]
    # 未显式给坐标时，按（可能已变更的）省份/园区重算
    if data.get('lat') is None or data.get('lng') is None:
        merged['lat'] = None
        merged['lng'] = None
    # 一旦补了位置，就从忽略状态恢复
    if data.get('province') or data.get('park'):
        merged['is_ignored'] = 0
    p = _prepare_project(merged)
    conn.execute(
        """UPDATE projects SET
             ref_id=?, company=?, pt=?, name=?, province=?, park=?, industry=?,
             invest=?, status=?, year=?, lat=?, lng=?, start_date=?,
             earliest_date=?, first_project=?, confidence=?, category=?, stage=?,
             note=?, source_url=?, is_ignored=?, holding=?, power_mode=?,
             mining_source=?, updated_at=datetime('now','localtime')
           WHERE id=?""",
        (p['ref_id'], p['company'], p['pt'], p['name'], p['province'], p['park'],
         p['industry'], p['invest'], p['status'], p['year'], p['lat'], p['lng'],
         p['start_date'], p['earliest_date'], p['first_project'], p['confidence'],
         p['category'], p['stage'], p['note'], p['source_url'], p['is_ignored'],
         p['holding'], p['power_mode'], p['mining_source'], pid))
    conn.commit()
    conn.close()
    return pid


def delete_project(pid):
    conn = get_conn()
    conn.execute("DELETE FROM projects WHERE id=?", (pid,))
    conn.commit(); conn.close()


def set_project_ignored(pid, ignored=1):
    """项目库条目的忽略/恢复（与新闻记录的忽略分开）。"""
    conn = get_conn()
    conn.execute("UPDATE projects SET is_ignored=? WHERE id=?", (ignored, pid))
    conn.commit(); conn.close()


def upsert_project(data):
    """按 ref_id 导入 / 更新（供迁移脚本使用）。"""
    conn = get_conn()
    row = None
    if data.get('ref_id'):
        row = conn.execute("SELECT id FROM projects WHERE ref_id=?",
                           (data['ref_id'],)).fetchone()
    conn.close()
    if row:
        return update_project(row['id'], data)
    return add_project(data)
