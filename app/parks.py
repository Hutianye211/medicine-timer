"""印尼主要工业园区台账（粗略坐标）。

用途：
  1. 新闻选点弹窗的「省份 → 园区」二级菜单
  2. 按园区把落地记录落到地图上，比省份中心更准
  3. 从标题/摘要里识别园区名（别名匹配）

坐标是园区大致中心，用于看板定位，不做精确导航。
"""
import re

# name 用于入库与标签，label 用于下拉菜单展示
SEED_PARKS = [
    # ---- 东爪哇 ----
    {'name': 'JIIPE', 'label': 'JIIPE（锦石 Gresik）', 'province': '东爪哇',
     'lat': -7.1558, 'lng': 112.6551,
     'aliases': ['JIIPE', '吉配', 'Gresik', '锦石', '格雷西克']},
    {'name': 'PIER', 'label': 'PIER（岩望 Pasuruan）', 'province': '东爪哇',
     'lat': -7.6460, 'lng': 112.9150,
     'aliases': ['PIER', '岩望', 'Pasuruan']},
    {'name': 'SIER', 'label': 'SIER（泗水 Rungkut）', 'province': '东爪哇',
     'lat': -7.3200, 'lng': 112.7800,
     'aliases': ['SIER', 'Rungkut', '泗水', 'Surabaya']},
    {'name': 'Banyuwangi', 'label': 'Banyuwangi Muncar（外南梦）', 'province': '东爪哇',
     'lat': -8.4400, 'lng': 114.3300,
     'aliases': ['Banyuwangi', '外南梦', 'Muncar']},
    {'name': 'Sidoarjo', 'label': 'Sidoarjo（徐图利祖）', 'province': '东爪哇',
     'lat': -7.4470, 'lng': 112.7000,
     'aliases': ['Sidoarjo', '徐图利祖']},
    {'name': 'Malang', 'label': 'Malang（玛琅）', 'province': '东爪哇',
     'lat': -7.9800, 'lng': 112.6300,
     'aliases': ['Malang', '玛琅']},

    # ---- 中爪哇 ----
    {'name': 'KITB', 'label': 'KITB（巴塘 Batang）', 'province': '中爪哇',
     'lat': -6.9300, 'lng': 109.7300,
     'aliases': ['KITB', '巴塘', 'Batang']},
    {'name': 'Kendal', 'label': 'Kendal KIK（肯德尔）', 'province': '中爪哇',
     'lat': -6.9300, 'lng': 110.2000,
     'aliases': ['Kendal', '肯德尔', 'KEK Kendal']},
    {'name': 'JIPS', 'label': 'JIPS（哲帕拉 Jepara）', 'province': '中爪哇',
     'lat': -6.6000, 'lng': 110.6700,
     'aliases': ['JIPS', '哲帕拉', 'Jepara']},
    {'name': 'Semarang', 'label': 'Semarang / Grobogan（三宝垄）', 'province': '中爪哇',
     'lat': -6.9900, 'lng': 110.4200,
     'aliases': ['Semarang', '三宝垄', 'Grobogan', '格罗博甘']},
    {'name': 'Jateng', 'label': 'Jateng Industrial Park（德马克 Demak）', 'province': '中爪哇',
     'lat': -6.8900, 'lng': 110.6400,
     'aliases': ['Jateng', 'Demak', '德马克', '佳腾']},

    # ---- 西爪哇 ----
    {'name': 'Karawang', 'label': 'Karawang（卡拉旺 · Artha Hill/KNIC）', 'province': '西爪哇',
     'lat': -6.3018, 'lng': 107.2891,
     'aliases': ['Karawang', '卡拉旺', 'KNIC', 'Artha Hill']},
    {'name': 'Suryacipta', 'label': 'Suryacipta（卡拉旺）', 'province': '西爪哇',
     'lat': -6.3580, 'lng': 107.3710,
     'aliases': ['Suryacipta']},
    {'name': 'Jababeka', 'label': 'Jababeka（芝卡朗 Cikarang）', 'province': '西爪哇',
     'lat': -6.2711, 'lng': 107.1525,
     'aliases': ['Jababeka', 'Cikarang', '芝卡朗']},
    {'name': 'Deltamas', 'label': 'Deltamas（芝卡朗）', 'province': '西爪哇',
     'lat': -6.3247, 'lng': 107.1444,
     'aliases': ['Deltamas']},
    {'name': 'MM2100', 'label': 'MM2100（芝比东 Cibitung）', 'province': '西爪哇',
     'lat': -6.2800, 'lng': 107.0900,
     'aliases': ['MM2100', 'Cibitung', '芝比东']},
    {'name': 'Subang', 'label': 'Subang Smartpolitan（苏邦）', 'province': '西爪哇',
     'lat': -6.4500, 'lng': 107.7000,
     'aliases': ['Subang', '苏邦', 'Smartpolitan']},
    {'name': 'Bekasi', 'label': 'Bekasi（勿加泗）', 'province': '西爪哇',
     'lat': -6.2383, 'lng': 106.9756,
     'aliases': ['Bekasi', '勿加泗']},
    {'name': 'EJIP', 'label': 'EJIP（芝卡朗 Cikarang Barat）', 'province': '西爪哇',
     'lat': -6.3000, 'lng': 107.1200,
     'aliases': ['EJIP', 'East Jakarta Industrial Park']},
    {'name': 'GIIC', 'label': 'GIIC（芝卡朗 Cikarang）', 'province': '西爪哇',
     'lat': -6.3000, 'lng': 107.1600,
     'aliases': ['GIIC', 'Greenland International Industrial Center']},
    {'name': 'Purwakarta', 'label': 'Purwakarta（普哇加达）', 'province': '西爪哇',
     'lat': -6.5500, 'lng': 107.4400,
     'aliases': ['Purwakarta', '普哇加达']},
    {'name': 'Cikarang', 'label': 'Cikarang（芝卡朗）', 'province': '西爪哇',
     'lat': -6.3000, 'lng': 107.1500,
     'aliases': ['Cikarang', '芝卡朗']},

    # ---- 万丹 ----
    {'name': 'Krakatau', 'label': 'Krakatau / KSI（芝勒贡 Cilegon）', 'province': '万丹',
     'lat': -6.0299, 'lng': 106.0555,
     'aliases': ['Krakatau', '克拉卡陶', 'KSI', 'Cilegon', '芝勒贡']},
    {'name': 'Tangerang', 'label': 'Tangerang（坦格朗）', 'province': '万丹',
     'lat': -6.1800, 'lng': 106.6300,
     'aliases': ['Tangerang', '坦格朗']},
    {'name': 'Serang', 'label': 'Serang（西冷）', 'province': '万丹',
     'lat': -6.1200, 'lng': 106.1500,
     'aliases': ['Serang', '西冷']},

    # ---- 雅加达 ----
    {'name': 'JIEP', 'label': 'JIEP / Pulogadung（雅加达）', 'province': '雅加达',
     'lat': -6.1900, 'lng': 106.9000,
     'aliases': ['JIEP', 'Pulogadung', '普洛加东']},

    # ---- 巴淡 / 宾坦 ----
    {'name': 'Batamindo', 'label': 'Batamindo（巴淡 Batam）', 'province': '廖内群岛',
     'lat': 1.0600, 'lng': 104.0300,
     'aliases': ['Batamindo', 'Batam', '巴淡']},
    {'name': 'BIE', 'label': 'Bintan Industrial Estate（宾坦 Bintan）', 'province': '廖内群岛',
     'lat': 0.9500, 'lng': 104.5500,
     'aliases': ['Bintan', '宾坦', 'Lobam']},

    # ---- 苏拉威西 ----
    {'name': 'IMIP', 'label': 'IMIP（莫罗瓦利 Morowali）', 'province': '中苏拉威西',
     'lat': -2.6200, 'lng': 122.1000,
     'aliases': ['IMIP', '莫罗瓦利', 'Morowali', '青山园区']},
    {'name': '华宝', 'label': '华宝工业园（莫罗瓦利）', 'province': '中苏拉威西',
     'lat': -2.5500, 'lng': 122.0500,
     'aliases': ['华宝', 'Huabao']},
    {'name': 'Konawe', 'label': 'Konawe / Kendari（科纳韦）', 'province': '东南苏拉威西',
     'lat': -3.9500, 'lng': 122.0900,
     'aliases': ['Konawe', '科纳韦', '科纳威', '北科纳威', 'Kendari', '肯达里']},
    {'name': 'Pomalaa', 'label': 'Pomalaa（波马拉）', 'province': '东南苏拉威西',
     'lat': -4.1800, 'lng': 121.6000,
     'aliases': ['Pomalaa', '波马拉']},

    # ---- 北马鲁古 ----
    {'name': 'IWIP', 'label': 'IWIP（纬达贝 Weda Bay）', 'province': '北马鲁古',
     'lat': 0.4800, 'lng': 127.9500,
     'aliases': ['IWIP', '纬达贝', 'Weda Bay', 'Weda']},
    {'name': 'OBI', 'label': 'OBI（奥比岛）', 'province': '北马鲁古',
     'lat': -1.5500, 'lng': 127.6000,
     'aliases': ['OBI', '奥比', 'Halmahera', '哈马黑拉']},

    # ---- 加里曼丹 ----
    {'name': 'Mempawah', 'label': 'Mempawah（曼帕瓦）', 'province': '西加里曼丹',
     'lat': -0.3600, 'lng': 108.9600,
     'aliases': ['Mempawah', '曼帕瓦']},
    {'name': 'Bontang', 'label': 'Bontang（邦坦）', 'province': '东加里曼丹',
     'lat': 0.1300, 'lng': 117.4900,
     'aliases': ['Bontang', '邦坦']},
    {'name': 'Ketapang', 'label': 'Ketapang（吉打邦）', 'province': '西加里曼丹',
     'lat': -1.8500, 'lng': 109.9800,
     'aliases': ['Ketapang', '吉打邦']},
    {'name': 'Sanggau', 'label': 'Sanggau（西加 桑高）', 'province': '西加里曼丹',
     'lat': 0.1167, 'lng': 110.6000,
     'aliases': ['Sanggau', '桑高', '上侯']},
    {'name': 'Tabalong', 'label': 'Tabalong（南加里曼丹）', 'province': '南加里曼丹',
     'lat': -2.1000, 'lng': 115.5000,
     'aliases': ['Tabalong', '大巴隆']},
    {'name': 'KIPI', 'label': 'KIPI（北加 Tanah Kuning–Mangkupadi）', 'province': '北加里曼丹',
     'lat': 2.7000, 'lng': 117.8000,
     'aliases': ['KIPI', 'Kalimantan Industrial Park', '塔纳库宁',
                 'Tanah Kuning', 'Mangkupadi', 'Bulungan']},
    {'name': 'Setangga', 'label': 'KEK Setangga（南加 Tanah Bumbu）', 'province': '南加里曼丹',
     'lat': -3.4500, 'lng': 116.0000,
     'aliases': ['Setangga', 'KEK Setangga', 'Tanah Bumbu', 'Batulicin', '巴图利钦']},

    # ---- 苏门答腊 ----
    {'name': 'KualaTanjung', 'label': 'Kuala Tanjung / Medan（棉兰）', 'province': '北苏门答腊',
     'lat': 3.5000, 'lng': 99.1000,
     'aliases': ['Kuala Tanjung', 'Medan', '棉兰']},
    {'name': 'Jambi', 'label': 'Jambi（占碑）', 'province': '占碑',
     'lat': -1.6000, 'lng': 103.6000,
     'aliases': ['Jambi', '占碑']},

    # ---- 巴布亚 ----
    {'name': 'Merauke', 'label': 'Merauke（马老奇）', 'province': '巴布亚',
     'lat': -8.4900, 'lng': 140.4000,
     'aliases': ['Merauke', '马老奇']},
]

PARK_BY_NAME = {p['name']: p for p in SEED_PARKS}
PARK_BY_LABEL = {p['label']: p for p in SEED_PARKS}


def _alias_pattern(alias):
    a = re.escape(alias)
    if re.fullmatch(r'[A-Za-z0-9 .]+', alias):
        return r'(?<![A-Za-z])' + a + r'(?![A-Za-z])'
    return a


def match_park(text):
    """从文本中识别园区名（取最长命中的别名），返回 name 或 ''。"""
    if not text:
        return ''
    best, best_len = '', 0
    for p in SEED_PARKS:
        for a in p['aliases']:
            if len(a) <= best_len:
                continue
            if re.search(_alias_pattern(a), text, re.I):
                best, best_len = p['name'], len(a)
    return best


def park_info(name_or_label):
    """按 name 或 label 查园区，返回 dict 或 None。"""
    if not name_or_label:
        return None
    if name_or_label in PARK_BY_NAME:
        return PARK_BY_NAME[name_or_label]
    if name_or_label in PARK_BY_LABEL:
        return PARK_BY_LABEL[name_or_label]
    return PARK_BY_NAME.get(match_park(name_or_label))


def parks_grouped():
    """按省份分组，供二级菜单使用。"""
    groups = {}
    for p in SEED_PARKS:
        groups.setdefault(p['province'], []).append(p)
    return groups
