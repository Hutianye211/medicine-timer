"""从新闻里抽取结构化落地记录字段。"""
import re

PROVINCE = [
    # 爪哇
    ('东爪哇', r'东爪哇|泗水|Surabaya|徐图利祖|Sidoarjo|锦石|Gresik|JIIPE|吉配|岩望|Pasuruan|外南梦|Banyuwangi|玛琅|Malang'),
    ('中爪哇', r'中爪哇|三宝垄|Semarang|肯德尔|Kendal|巴塘|Batang|KITB|JIPS|哲帕拉|Jepara|格罗博甘|Grobogan'),
    ('西爪哇', r'西爪哇|卡拉旺|Karawang|苏邦|Subang|芝卡朗|Cikarang|勿加泗|Bekasi|Jababeka|普哇加达|Deltamas'),
    ('万丹', r'万丹|Banten|芝勒贡|Cilegon|坦格朗|Tangerang|Serang'),
    ('雅加达', r'雅加达|Jakarta'),
    ('日惹', r'日惹|Yogyakarta|Jogja'),
    # 苏门答腊（具体省优先）
    ('廖内群岛', r'廖内群岛|Kepulauan Riau|巴淡|Batam|宾坦|Bintan'),
    ('北苏门答腊', r'北苏门答腊|Sumatera Utara|棉兰|Medan|Kuala Tanjung'),
    ('西苏门答腊', r'西苏门答腊|Sumatera Barat|巴东|Padang'),
    ('南苏门答腊', r'南苏门答腊|Sumatera Selatan|巨港|Palembang'),
    ('廖内', r'廖内|Riau|北干巴鲁|Pekanbaru'),
    ('占碑', r'占碑|Jambi'),
    ('楠榜', r'楠榜|Lampung'),
    ('亚齐', r'亚齐|Aceh'),
    ('邦加勿里洞', r'邦加勿里洞|Bangka Belitung'),
    ('明古鲁', r'明古鲁|Bengkulu'),
    # 苏拉威西（具体省优先）
    ('中苏拉威西', r'中苏拉威西|Sulawesi Tengah|莫罗瓦利|Morowali|波索|Poso'),
    ('东南苏拉威西', r'东南苏拉威西|Sulawesi Tenggara|肯达里|Kendari|科纳韦|科纳威|Konawe|波马拉|Pomalaa'),
    ('北苏拉威西', r'北苏拉威西|Sulawesi Utara|万鸦老|Manado|比通|Bitung'),
    ('南苏拉威西', r'南苏拉威西|Sulawesi Selatan|望加锡|Makassar'),
    ('西苏拉威西', r'西苏拉威西|Sulawesi Barat|马穆朱|Mamuju'),
    ('哥伦打洛', r'哥伦打洛|Gorontalo'),
    # 马鲁古
    ('北马鲁古', r'北马鲁古|Maluku Utara|奥比|OBI|哈马黑拉|Halmahera|纬达贝|Weda'),
    ('马鲁古', r'马鲁古|Maluku'),
    # 加里曼丹（具体省优先）
    ('西加里曼丹', r'西加里曼丹|Kalimantan Barat|坤甸|Pontianak|曼帕瓦|Mempawah|吉打邦|Ketapang'),
    ('东加里曼丹', r'东加里曼丹|Kalimantan Timur|邦坦|Bontang|三马林达|Samarinda|巴厘巴板|Balikpapan'),
    ('北加里曼丹', r'北加里曼丹|Kalimantan Utara|打拉根|Tarakan'),
    ('中加里曼丹', r'中加里曼丹|Kalimantan Tengah'),
    ('南加里曼丹', r'南加里曼丹|Kalimantan Selatan|马辰|Banjarmasin'),
    # 努沙登加拉
    ('巴厘', r'巴厘|Bali'),
    ('西努沙登加拉', r'西努沙登加拉|Nusa Tenggara Barat|松巴哇|Sumbawa'),
    ('东努沙登加拉', r'东努沙登加拉|Nusa Tenggara Timur'),
    # 巴布亚
    ('西巴布亚', r'西巴布亚|Papua Barat'),
    ('巴布亚', r'巴布亚|Papua|马老奇|Merauke|查亚普拉|Jayapura'),
    # 大区兜底（只在无法判断具体省时使用）
    ('苏拉威西', r'苏拉威西|Sulawesi'),
    ('加里曼丹', r'加里曼丹|Kalimantan'),
    ('苏门答腊', r'苏门答腊|Sumatera|Sumatra'),
]

PARK = []  # 园区识别统一走 app.parks.match_park

AMOUNT = [
    r'([\d.]+)\s*亿元人民币',
    r'([\d.]+)\s*亿元',
    r'([\d.]+)\s*亿美元',
    r'([\d.]+)\s*万美元',
    r'([\d.]+)\s*万亿印尼盾',
    r'Rp\s*([\d.,]+)\s*万亿',
    r'USD\s*([\d.]+)\s*(?:亿|billion)',
]

PRODUCT = [
    r'(?:投资建设|建设|新建|设立)[^，。；]{0,20}?(年产[\d.]+万吨[^，。；]{0,20})',
    r'(年产[\d.]+万吨[^，。；]{0,18})',
    r'((?:锂电池|光伏|铝|铜|镍|不锈钢|化工|肥料|玻璃|造纸|轮胎|纺织|食品)[^，。；]{0,14}(?:工厂|产线|基地|项目))',
]

PT_RX = r'(PT\.?\s*[A-Z][A-Za-z]*(?:\s+[A-Z][A-Za-z]+){0,5})'


def extract_province(text):
    for name, p in PROVINCE:
        if re.search(p, text, re.I):
            return name
    return ''


def extract_park(text):
    from app.parks import match_park
    return match_park(text)


def extract_amount(text):
    for p in AMOUNT:
        m = re.search(p, text)
        if m:
            return m.group(0).strip()
    return ''


def extract_product(text):
    for p in PRODUCT:
        m = re.search(p, text)
        if m:
            return m.group(1).strip()
    return ''


def extract_pt(text):
    m = re.search(PT_RX, text)
    return m.group(1).strip() if m else ''


def extract_company(title, target_companies=()):
    for c in target_companies:
        if c.lower() in title.lower():
            return c
    # 公告标题常见格式："公司名：标题"
    m = re.match(r'^([\u4e00-\u9fa5A-Za-z（）()]{2,20})[：:]', title)
    if m:
        return m.group(1).strip()
    m = re.search(r'([\u4e00-\u9fa5]{2,12}(?:集团|股份|科技|工业|材料|生物|化工|橡胶|铝业|食品|医药|新能源|轮胎|纸业))', title)
    return m.group(1) if m else ''


def clean_title(title):
    """去掉公告前缀「公司名：」"""
    return re.sub(r'^[\u4e00-\u9fa5A-Za-z（）()]{2,24}[：:]\s*', '', title).strip()


def build_record(news, target_companies=()):
    """把一条新闻转成落地记录 dict（含监控类别与阶段）。"""
    from app.classify import classify

    raw = news.get('title', '')
    summary = news.get('summary', '')
    text = raw + ' ' + summary
    company = extract_company(raw, target_companies) or news.get('company', '')
    province = extract_province(text)
    park = extract_park(text)
    category, stage, in_scope = classify(text, province, park)
    return {
        'title': clean_title(raw),
        'company': company,
        'pt': extract_pt(text),
        'province': province,
        'park': park,
        'product': extract_product(text),
        'investment': extract_amount(text),
        'event_type': news.get('event_type', '其他'),
        'event_date': news.get('event_date', ''),
        'summary': summary[:300],
        'source_url': news.get('source_url', ''),
        'source_name': news.get('source_name', ''),
        'raw_title': raw,
        'category': category,
        'stage': stage,
        'in_scope': in_scope,
    }
