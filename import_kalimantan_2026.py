"""加里曼丹中资项目整理（2026-11）。

口径：
  - WHW 更新：宏桥 56% + 山东魏桥 5%，自备煤电，Harita/CITA 铝土矿
  - ABEB 新增：CNGR + Jhonlin 合资，2026-01 投产，PLN 150kV
  - PT KAI 新增：Adaro/Alamtri 65%，力勤为运营方（股权待核），自备煤电
  - SGAR（中铝 EPC）、东方希望（可研/规划）、锦江 PT BAP（口径不一）不入库

按 ref_id 幂等 upsert，可重复执行。
"""
from app.database import init_db, upsert_project

PROJECTS = [
    {
        'ref_id': 'IDN-APP-034',
        'company': '宏发韦立（魏桥/宏桥系）',
        'pt': 'PT Well Harvest Winning Alumina Refinery (WHW)',
        'name': '宏发韦立氧化铝项目（200 万吨/年）',
        'province': '西加里曼丹',
        'park': 'Ketapang',
        'industry': '金属冶炼加工',
        'invest': '约 13 亿美元（一期 100 万吨）',
        'status': '已投产（2016-05 首线投运，2022 扩至 200 万吨；2026-05 码头被查封，部分停工）',
        'year': 2013,
        'lat': -1.85,
        'lng': 109.98,
        'start_date': '2013-10-03',
        'earliest_date': '2013-10-03',
        'confidence': '高',
        'note': ('时间依据：签约 2013-10-03｜吉打邦 200 万吨氧化铝（一期 100 万吨），'
                 '2016-05-21 首线投运，2022 扩至 200 万吨；2026-05 印尼海事渔业部'
                 '查封 3 个码头泊位，部分停工。股权：中国宏桥 56%、CITA（Harita）30%、'
                 '韦立国际 9%、山东魏桥 5%。电力：Kendawangan 自备燃煤电厂（2×30MW）。'
                 '铝土矿：Harita/CITA 西加矿区。来源：Bloomberg Technoz 2025-09、GEM。'),
        'holding': '中国宏桥 56%；CITA/Harita 30%；韦立国际 9%；山东魏桥 5%',
        'power_mode': '自备燃煤电厂（Kendawangan，2×30MW）',
        'mining_source': 'Harita/CITA 西加铝土矿（Tayan 等矿区）',
        'source_url': 'https://www.chinania.org.cn/html/huiyuandongtai/2016/0825/34430.html',
        'is_ignored': 0,
    },
    {
        'ref_id': 'IDN-KAL-001',
        'company': '中伟股份（CNGR，300919.SZ）',
        'pt': 'PT Anugerah Barokah Energi Baru (ABEB)',
        'name': '中伟 ABEB 三元前驱体项目（2 万吨/年）',
        'province': '南加里曼丹',
        'park': 'Setangga',
        'industry': '新能源制造',
        'invest': '约 4.7 万亿印尼盾（约 3 亿美元）',
        'status': '已投产（2026-01-13 落成/投产）',
        'year': 2026,
        'lat': -3.45,
        'lng': 116.00,
        'start_date': '2026-01-13',
        'earliest_date': '2026-01-13',
        'confidence': '高',
        'note': ('中伟（CNGR）与 Jhonlin Group（Haji Isam）合资，2 万吨/年三元前驱体，'
                 '2026-01-13 在 KEK Setangga 落成投产，约 1000 个就业；'
                 'PLN 150kV 变电站（Batulicin Baru）供电。'
                 '来源：Republika 2026-01、InvestorTrust、PLN Kalselteng。'),
        'holding': 'CNGR 控股（具体比例待核）；Jhonlin/Haji Isam 参股',
        'power_mode': 'PLN 150kV 公网（Batulicin Baru 变电站）',
        'mining_source': '无矿权；镍原料外购（CNGR 印尼镍冶炼体系）',
        'source_url': ('https://investortrust.id/business/91284/'
                       'pt-abeb-operasikan-pabrik-baterai-nikel-20000-ton-di-kek-setangga-kalsel'),
        'is_ignored': 0,
    },
    {
        'ref_id': 'IDN-KAL-002',
        'company': '力勤资源（Lygend）+ Adaro/Alamtri + Harita',
        'pt': 'PT Kalimantan Aluminium Industry (KAI)',
        'name': '北加 KIPI 电解铝项目（一期 50 万吨）',
        'province': '北加里曼丹',
        'park': 'KIPI',
        'industry': '金属冶炼加工',
        'invest': '约 23–24 亿美元（一期）',
        'status': '已投产（2025-12 首期投产；2026 爬坡至 50 万吨并出口）',
        'year': 2025,
        'lat': 2.70,
        'lng': 117.80,
        'start_date': '2025-12',
        'earliest_date': '2025-12',
        'confidence': '中',
        'note': ('北加 KIPI（Tanah Kuning–Mangkupadi, Bulungan）；一期 50 万吨，'
                 '总规划 150 万吨；2025-12 首期投产，2026 爬坡，2026-07 起向美国/韩国'
                 '出口，目标 35 万吨。股权：Adaro/Alamtri 65%、Aumay Mining 22.5%、'
                 'CITA/Harita 12.5%；力勤负责运营，股权关系待核。电力：KPI 自备燃煤电站，'
                 '后续规划水电；氧化铝外购（待核）。'
                 '来源：AlamTri 公司结构、S&P Global、IDNFinancials 2026-07。'),
        'holding': 'Adaro/Alamtri 65%；Aumay Mining 22.5%；CITA/Harita 12.5%；力勤为运营方，股权待核',
        'power_mode': '自备燃煤电站（KPI）；后续规划水电',
        'mining_source': '无自有铝土矿；氧化铝外购（待核）',
        'source_url': 'https://alamtriminerals.id/page/company-structure',
        'is_ignored': 0,
    },
    {
        'ref_id': 'IDN-KAL-003',
        'company': '东方希望集团',
        'pt': 'PT Westerfield Alumina Indonesia (WAI)',
        'name': '东方希望印尼氧化铝及电解铝超大型循环产业基地（600 万吨氧化铝 + 240 万吨电解铝）',
        'province': '西加里曼丹',
        'park': 'Sanggau',
        'industry': '金属冶炼加工',
        'invest': '未披露',
        'status': '在建（早期施工/设备采购与安装招标；一期氧化铝目标 2027–2028 投产）',
        'year': 2025,
        'lat': 0.1167,
        'lng': 110.6000,
        'start_date': '2025',
        'earliest_date': '2025',
        'confidence': '中',
        'note': ('东方希望集团东南亚公司；铝土矿开采→氧化铝→电解铝及深加工一体化，'
                 '规划氧化铝 600 万吨/年（三期，每期约 200 万吨）、电解铝 240 万吨/年；'
                 '当前早期施工 + 设备采购/安装招标，尚未投产，首期氧化铝目标 2027–2028。'
                 '选址西加 Sanggau（Petromindo 2024-03 可研、2024-10 开工准备）；'
                 '总投资未披露；签约时间按用户口径记 2025 年。'),
        'holding': '东方希望集团全资（经东南亚公司；具体比例待核）',
        'power_mode': '自备电厂（配套自有码头，装机待核）',
        'mining_source': '自有铝土矿（西加矿区，矿权待核）',
        'source_url': ('https://www.petromindo.com/news/article/'
                       'westerfield-set-to-begin-civil-construction-for-alumina-project'),
        'is_ignored': 0,
    },
]


def main():
    init_db()
    for p in PROJECTS:
        pid = upsert_project(p)
        print(f"upsert {p['ref_id']}: id={pid} {p['company']}")


if __name__ == '__main__':
    main()
