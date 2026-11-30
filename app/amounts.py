"""投资额文本 → 美元估算（用于地图圆点大小分档）。

只做量级估算，不追求精确汇率：
  美元 1 USD，人民币 7.2，印尼盾 16,000。
"""
import re

RMB_PER_USD = 7.2
IDR_PER_USD = 16000


def parse_amount_usd(text):
    """从「US$6 亿」「约 20 亿美元」「RMB 20.2 亿」「Rp 2.25 万亿」等文本估出美元金额。"""
    if not text:
        return None
    s = str(text).replace(',', '').replace('，', '').replace(' ', '')
    if not re.search(r'\d', s):
        return None
    # 「未披露（…合计 102 亿美元）」这类括号里的数字是批次总额，不是本项目投资
    if re.match(r'^(未披露|未公开|未单独披露|未公布|不详|待核)', s):
        return None

    def num(g):
        try:
            return float(g)
        except (TypeError, ValueError):
            return None

    # 1) 明确美元符号
    m = re.search(r'(?:US\$|USD|\$)([\d.]+)(亿|billion|bn|万|million|百万)?', s, re.I)
    if m:
        v = num(m.group(1))
        unit = (m.group(2) or '').lower()
        if v is not None:
            if unit == '亿':
                v *= 1e8
            elif unit in ('billion', 'bn'):
                v *= 1e9
            elif unit == '万':
                v *= 1e4
            elif unit in ('million', 'm', '百万'):
                v *= 1e6
            return v

    # 2) 中文「亿美元 / 万美元」
    m = re.search(r'([\d.]+)亿美元', s)
    if m:
        return num(m.group(1)) * 1e8
    m = re.search(r'([\d.]+)万美元', s)
    if m:
        return num(m.group(1)) * 1e4
    m = re.search(r'([\d.]+)亿美金', s)
    if m:
        return num(m.group(1)) * 1e8

    # 3) 印尼盾
    m = re.search(r'([\d.]+)万亿印尼盾|Rp([\d.]+)万亿', s, re.I)
    if m:
        v = num(m.group(1) or m.group(2))
        return v * 1e12 / IDR_PER_USD if v is not None else None
    m = re.search(r'Rp([\d.]+)亿', s, re.I)
    if m:
        v = num(m.group(1))
        return v * 1e8 / IDR_PER_USD if v is not None else None

    # 4) 人民币
    m = re.search(r'(?:RMB|人民币)([\d.]+)亿', s, re.I)
    if m:
        v = num(m.group(1))
        return v * 1e8 / RMB_PER_USD if v is not None else None
    m = re.search(r'([\d.]+)亿元人民币|([\d.]+)亿元', s)
    if m:
        v = num(m.group(1) or m.group(2))
        return v * 1e8 / RMB_PER_USD if v is not None else None

    return None
