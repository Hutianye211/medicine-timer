"""相关性过滤器：只保留「中资制造业落地印尼」信号。

口径（与 app/classify.py 一致）：
  1. 必须是「印尼」+「制造业实体」+「落地事件」三者齐备，缺一不可
  2. 财务投资（证券/基金/理财/定增/可转债/参股不控股）一律淘汰
  3. 终止/放弃、EPC 中标、股权内部划转不算落地
  4. 命中公告噪音（债券、股东会、激励、担保等）淘汰
"""
import re

from app.classify import (has_indonesia, has_manufacturing, is_out_of_scope,
                          SIGN_PATTERNS, MNA_PATTERNS, EXPANSION_PATTERNS,
                          BUILD_PATTERNS, PRODUCE_PATTERNS)

# ============ 公告噪音（命中即淘汰） ============
NOISE_PATTERNS = [
    r'债券|付息|兑付|票面利率|信用评级|评级报告',
    r'股东会|股东大会|法律意见书|公司章程|章程修正案',
    r'限制性股票|股票激励|激励计划|解除限售|限售流通|解禁',
    r'保证担保|提供担保|股权质押|质押公告',
    r'业绩承诺|业绩预告|业绩快报|业绩说明会',
    r'招股说明书|上市公告书|募集说明书|发行保荐',
    r'翌日披露|月报表|翌日披露报表|股份发行人的证券变动',
    r'回购|减持|增持|权益变动|简式权益',
    r'董事会决议|监事会决议|独立董事|审计报告',
    r'关联交易|日常关联|关联方',
    r'诉讼|仲裁|处罚|监管措施|问询函|警示函',
    r'分红|利润分配|派息|年度权益',
    r'停牌|复牌|风险提示|澄清公告',
    r'人事变动|辞职|聘任|选举',
    r'变更会计师事务所|审计机构',
    r'外汇|套期保值|远期结售汇',
    r'闲置募集资金|募集资金存放|现金管理',
    r'法院|裁定|判决|开庭|执行通知|仲裁裁决',
    r'注册证|获得认证|通过认证|批准上市|产品注册',
    r'记账本位币|会计政策|会计估计',
    r'入选.*名单|供应商名单|中标候选人|招标结果',
    r'终止参与|放弃.*项目|注销子公司|清算',
    r'股价|股票交易|异常波动',
]

# ============ 项目落地信号 ============
PROJECT_PATTERNS = [
    r'工厂|厂区|厂房|生产基地|产业园区|产业园|工业园|基地',
    r'产线|生产线|产能|万吨|万吨/年|扩产|扩建',
    r'项目|工程|建设',
]

def _any(patterns, text):
    return any(re.search(p, text, re.I) for p in patterns)


def _has_landing_event(text):
    return (_any(SIGN_PATTERNS, text) or _any(MNA_PATTERNS, text)
            or _any(EXPANSION_PATTERNS, text) or _any(BUILD_PATTERNS, text)
            or _any(PRODUCE_PATTERNS, text)
            or bool(re.search(r'投资建设|对外投资|设立', text, re.I)))


def is_noise(title, summary=''):
    """命中噪音或超出监控口径 → True"""
    text = title + ' ' + (summary or '')
    if is_out_of_scope(text):
        return True
    # 标题本身是明确落地事件的，放过公告套话噪音（如"董事会决议：印尼工厂奠基"）
    strong_project = (re.search(r'印尼|印度尼西亚|Indonesia', title, re.I)
                      and re.search(r'投产|开工|奠基|签约|设立|投资建设|收购|并购|扩产', title, re.I))
    if strong_project:
        return False
    return _any(NOISE_PATTERNS, text)


def score(title, summary=''):
    """相关性评分，>=5 视为有效落地信号。"""
    text = title + ' ' + (summary or '')
    if not has_indonesia(text):
        return 0
    if is_out_of_scope(text):
        return 0
    # 制造业实体是硬门槛：政策、财报、纯贸易类一律不进库
    if not has_manufacturing(text):
        return 0

    s = 4 if re.search(r'印尼|印度尼西亚|Indonesia', title, re.I) else 2
    if _any(PROJECT_PATTERNS, text):
        s += 3
    if _has_landing_event(text):
        s += 2
    if re.search(r'印尼|印度尼西亚', title, re.I) and \
       re.search(r'投产|开工|奠基|签约|设立|投资|收购|并购|扩产', title, re.I):
        s += 3
    if re.search(r'万吨|亿|万美元|亿美元|万亿印尼盾|Rp\s?[\d.,]+', text):
        s += 2
    return s


def is_relevant(title, summary='', threshold=5):
    if is_noise(title, summary):
        return False, 0
    sc = score(title, summary)
    return sc >= threshold, sc


def detect_event_type(title, summary=''):
    text = (title + ' ' + (summary or '')).lower()
    rules = [
        (r'投产|正式运营|开始运营|resmi beroperasi|开业|下线|点火|试产|投料', '投产'),
        (r'奠基|开工|动工|groundbreaking|破土|打桩', '开工'),
        (r'收购|并购|股权收购|资产收购|受让.{0,6}(股权|资产)', '并购'),
        (r'增资|扩产|扩建|扩能|技改|追加投资|产能翻倍', '扩产'),
        (r'签约|签署|ppti|谅解备忘录|mou', '签约'),
        (r'设立|注册成立|新设|incorporated', '设立'),
        (r'投资建设|拟投资|计划投资|对外投资|项目投资|进行.{0,8}投资|备案|获批|拿地', '投资公告'),
    ]
    for p, e in rules:
        if re.search(p, text):
            return e
    return '其他'
