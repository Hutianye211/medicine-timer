"""监控口径：中资制造业落地印尼。

四类监控对象（category）
  签约落地   已签约且已选址，含在建、投产、已入驻
  签约待选址 已签约但尚未确定省份 / 园区
  增资扩产   现有产能增资、扩产、扩建、技改、二三期
  收并购产能 收购 / 并购现有工厂、产线、产能（取得经营控制权）
  不纳入     财务投资、纯公告、EPC 中标、终止搁置、股权内部划转

明确不含财务投资：证券 / 基金 / 理财 / 定增 / 可转债 / 参股不控股 / 少数股权。

本模块是唯一口径实现，filter / extract / database / main 都从这里取，
避免同一条新闻在不同页面被判成不同类别。
"""
import re

CATEGORY_LANDED = '签约落地'
CATEGORY_UNSITED = '签约待选址'
CATEGORY_EXPAND = '增资扩产'
CATEGORY_MNA = '收并购产能'
CATEGORY_OUT = '不纳入'

CATEGORIES = [CATEGORY_LANDED, CATEGORY_UNSITED, CATEGORY_EXPAND, CATEGORY_MNA]
ALL_CATEGORIES = CATEGORIES + [CATEGORY_OUT]

STAGE_PRODUCING = '已投产'
STAGE_BUILDING = '在建'
STAGE_SIGNED = '已签约'
STAGES = [STAGE_PRODUCING, STAGE_BUILDING, STAGE_SIGNED]

# 地图上按省份兜底定位（细到省，园区坐标优先）
from app.regions import PROVINCE_CENTERS, province_center  # noqa: E402

# ============ 印尼信号 ============
IDN_PATTERNS = [
    r'印尼', r'印度尼西亚', r'Indonesia',
    r'雅加达|Jakarta', r'爪哇|Jawa|Java', r'苏拉威西|Sulawesi',
    r'加里曼丹|Kalimantan', r'马鲁古|Maluku', r'巴淡|Batam', r'宾坦|Bintan',
    r'JIIPE|KITB|Kendal|IMIP|IWIP',
]

# ============ 制造业信号（必须有，否则不是我们要监控的对象） ============
MANUFACTURING_PATTERNS = [
    r'工厂|厂区|厂房|生产基地|生产基地项目|产业园区|产业园|工业园|制造基地|基地',
    r'产线|生产线|产能|万吨|吨/年|扩产|扩建|扩能|技改',
    r'冶炼|精炼|烧结|轧制|熔炼|湿法|火法|电解|冷轧|热轧',
    r'加工|制造|装配|组装|注塑|挤出|涂布|纺纱|织造|印染',
    r'新能源|电池|光伏|组件|玻璃|造纸|轮胎|水泥|化肥|化工|钢铁|铝|铜|镍|钴',
    r'食品|饮料|医药|饲料|家电|电子|汽车|摩托车|装备',
]

# 实体产能信号：财务投资条款里出现这些，说明是真买产能，不能一刀切排掉
PHYSICAL_CAPACITY_PATTERNS = [
    r'工厂|厂区|厂房|生产基地|产线|生产线|产能|万吨|吨/年|冶炼|精炼|园区|工业园',
]

# ============ 财务投资 / 非落地信号（命中即不纳入） ============
FINANCIAL_PATTERNS = [
    r'财务投资|证券投资|证券简称|投资理财|委托理财|现金管理|闲置募集资金',
    r'私募基金|产业基金|并购基金|股权投资基金|投资基金|基金份额',
    r'定增|非公开发行|可转债|可交换债|配股|供股',
    r'参股|少数股权|财务性投资|不构成控制|不纳入合并报表',
    r'投资收益|公允价值变动|每股收益|净利润|营业收入',
]

TERMINATION_PATTERNS = [
    r'终止|放弃|搁置|退出|暂缓|取消|注销子公司|清算',
]

# EPC / 工程承包：中标是拿订单，不是中资在印尼形成产能
CONTRACTOR_PATTERNS = [
    r'中标|中标候选人|招标结果|工程承包|EPC|施工总承包|设计施工',
]

# 股权在企业内部划转，不产生新增产能
INTERNAL_TRANSFER_PATTERNS = [
    r'股权转让给.*(全资|控股)子公司|转让给全资子公司|内部转让|内部划转|股权无偿划转',
]

# ============ 落地事件 ============
SIGN_PATTERNS = [
    r'签约|签署|签订|协议|MOU|谅解备忘录|PPTI|合作框架|意向书|框架协议',
]

MNA_PATTERNS = [
    r'收购|并购|股权收购|资产收购|受让.*(股权|资产)|接手|接管|控股.*(工厂|产线|产能)',
]

EXPANSION_PATTERNS = [
    r'增资|扩产|扩建|扩能|技改|追加投资|产能翻倍|二期|三期|四期|续建|新增产线',
]

BUILD_PATTERNS = [
    r'奠基|开工|动工|groundbreaking|破土|打桩|在建|建设中|开工建设',
    r'施工|安装|调试|通电|封顶|厂房建设|主体工程|建设期',
]

PRODUCE_PATTERNS = [
    r'投产|正式运营|开始运营|resmi beroperasi|开业|下线|点火|试产|投料|出货|发货|量产',
    r'落成|竣工|建成投产|试运营|试生产|试运行',
]

# ============ 落地事件 ============
LANDING_EVENT_PATTERNS = (
    SIGN_PATTERNS + MNA_PATTERNS + EXPANSION_PATTERNS + BUILD_PATTERNS + PRODUCE_PATTERNS + [
        r'投资建设|对外投资|投资设立|拟投资|计划投资|备案|获批|拿地|入驻|合资',
        r'设立|新设|新建',
    ]
)


def _any(patterns, text):
    return any(re.search(p, text, re.I) for p in patterns)


def has_indonesia(text):
    return _any(IDN_PATTERNS, text)


def has_manufacturing(text):
    if _any(MANUFACTURING_PATTERNS, text):
        return True
    # 制造业企业「投资设立」印尼子公司/项目公司，属于早期落地信号
    return bool(re.search(r'投资设立.{0,12}(子公司|公司|项目公司)', text))


def has_landing_event(text):
    return _any(LANDING_EVENT_PATTERNS, text)


def has_physical_capacity(text):
    return _any(PHYSICAL_CAPACITY_PATTERNS, text)


def is_financial_investment(text):
    """是否财务投资：命中财务词且没有实体产能信号。"""
    if not _any(FINANCIAL_PATTERNS, text):
        return False
    return not has_physical_capacity(text)


def is_out_of_scope(text):
    """是否落在监控范围之外（财务投资、终止、EPC 中标、内部划转）。"""
    if is_financial_investment(text):
        return True
    # 终止类只有同时没有产能新增信号才算退出监控（避免"终止二期扩产"被整条丢掉）
    if _any(TERMINATION_PATTERNS, text) and not _any(EXPANSION_PATTERNS, text):
        return True
    if _any(INTERNAL_TRANSFER_PATTERNS, text):
        return True
    # 纯 EPC 中标：没有投资/建厂/收购语义
    if _any(CONTRACTOR_PATTERNS, text) and not re.search(
            r'投资|建厂|工厂|生产基地|收购|并购|设立子公司|合资', text, re.I):
        return True
    return False


def detect_stage(text, category=''):
    """阶段：已投产 > 在建 > 已签约。"""
    if _any(PRODUCE_PATTERNS, text):
        return STAGE_PRODUCING
    if _any(BUILD_PATTERNS, text):
        return STAGE_BUILDING
    return STAGE_SIGNED


def detect_category(text, province='', park='', stage=''):
    """按优先级判定监控类别。"""
    if not has_indonesia(text):
        return CATEGORY_OUT
    if is_out_of_scope(text):
        return CATEGORY_OUT
    # 必须存在落地事件，否则只是勘探、政策、财报类记录
    if not has_landing_event(text):
        return CATEGORY_OUT

    if _any(MNA_PATTERNS, text) and has_manufacturing(text):
        return CATEGORY_MNA
    if _any(EXPANSION_PATTERNS, text) and has_manufacturing(text):
        return CATEGORY_EXPAND
    if not has_manufacturing(text):
        return CATEGORY_OUT

    located = bool(province or park)
    if located:
        return CATEGORY_LANDED
    # 未定位：已在建/已投产说明项目真实存在，只是坐标待补；仍算已落地
    if stage in (STAGE_BUILDING, STAGE_PRODUCING):
        return CATEGORY_LANDED
    return CATEGORY_UNSITED


def classify(text, province='', park=''):
    """返回 (category, stage, in_scope)。"""
    stage = detect_stage(text)
    category = detect_category(text, province, park, stage)
    return category, stage, 1 if category != CATEGORY_OUT else 0


def classify_fields(title='', summary='', province='', park=''):
    return classify(f'{title} {summary or ""}', province, park)


def classify_base_project(p):
    """主库 53 条已落地项目：按 status 文本归类。"""
    status = str(p.get('status') or '')
    name = str(p.get('name') or '')
    industry = str(p.get('industry') or '')
    text = f'{status} {name} {industry}'

    if re.search(r'并购|收购', status):
        category = CATEGORY_MNA
    elif re.search(r'扩产|扩建|扩能|增资|技改|二期|三期|四期|新增产线', text):
        category = CATEGORY_EXPAND
    elif _any(TERMINATION_PATTERNS, text) or is_financial_investment(text):
        category = CATEGORY_OUT
    else:
        category = CATEGORY_LANDED

    s = status.strip()
    if re.search(r'^(计划|拟|筹备)', s):
        stage = STAGE_SIGNED
    elif re.search(r'^(在建|建设中|建设|奠基|开工|动工|一期在建|一期厂房|分期)', s):
        stage = STAGE_BUILDING
    elif _any(PRODUCE_PATTERNS, s):
        stage = STAGE_PRODUCING
    elif _any(BUILD_PATTERNS, s) or re.search(r'拿地|入驻', s):
        stage = STAGE_BUILDING
    else:
        stage = STAGE_SIGNED

    return category, stage
