"""解析器测试用例（无需 pytest，直接运行）：

    .\\.venv\\Scripts\\python.exe -m tests.test_parser

覆盖：基准区间/单一值/无法解析、日期、风险等级归一、列表页与详情页字段映射、
缺失字段为 NULL、标签驱动解析对表头顺序不敏感。
"""

from app.crawler.detail_page import parse_detail, parse_shares
from app.crawler.list_page import parse_list_rows
from app.crawler.parser import normalize_risk_level, parse_benchmark, parse_date

ISSUER = "浙银理财有限责任公司"


def test_parse_benchmark() -> None:
    assert parse_benchmark("2.60%(年化)—3.20%(年化)") == (2.6, 3.2, 2.9)
    assert parse_benchmark("2.6%-2.8%") == (2.6, 2.8, 2.7)
    assert parse_benchmark("3.00000%~3.50%") == (3.0, 3.5, 3.25)
    # 单一数值：上下限相同，中值等于该值
    assert parse_benchmark("3.00%") == (3.0, 3.0, 3.0)
    # 反序区间自动纠正
    assert parse_benchmark("3.20%-2.60%") == (2.6, 3.2, 2.9)
    # 无数字：三者均 None（保留原文由调用方负责）
    assert parse_benchmark("与中债综合财富指数挂钩") == (None, None, None)
    # 计算公式：百分数是权重/比例，不能当基准值
    assert parse_benchmark(
        "30%×中国人民银行公布的活期存款利率+70%×中债0-3个月国债财富(总值)指数(CBA07301.CS)收益率"
    ) == (None, None, None)
    assert parse_benchmark(None) == (None, None, None)


def test_parse_date() -> None:
    assert parse_date("2026-01-05").isoformat() == "2026-01-05"
    assert parse_date("2026年1月5日").isoformat() == "2026-01-05"
    assert parse_date("20260105").isoformat() == "2026-01-05"
    assert parse_date("未披露") is None
    assert parse_date(None) is None


def test_normalize_risk_level() -> None:
    assert normalize_risk_level("中低风险(二级)") == "R2"
    assert normalize_risk_level("R2") == "R2"
    assert normalize_risk_level("无") is None


def _list_dump() -> dict:
    return {
        "url": "https://xinxipilu.chinawealth.com.cn/queryMenu/prodType?fxjg=x",
        "tables": [
            {
                # 表头顺序故意打乱，验证“标签驱动”而非“按列号写死”
                "headers": ["登记编码", "产品名称", "风险等级", "发行机构", "投资性质", "运作模式", "期限类型", "产品状态"],
                "rows": [
                    {
                        "cells": [
                            "Z7001234000001",
                            "稳富固收1号",
                            "二级",
                            ISSUER,
                            "固定收益类",
                            "封闭式净值型",
                            "1-3年(含)",
                            "存续",
                        ],
                        "links": ["/queryMenu/prodType/prodTypeDetail?prodRegCode=Z7001234000001"],
                    },
                    {"cells": ["--", "无登记编码的行", "二级", ISSUER, "", "", "", ""], "links": []},
                ],
            }
        ],
    }


def test_parse_list_rows() -> None:
    rows = parse_list_rows(_list_dump(), ISSUER)
    assert len(rows) == 1, "缺少登记编码的行必须被跳过"
    row = rows[0]
    assert row["product_reg_code"] == "Z7001234000001"
    assert row["product_name"] == "稳富固收1号"
    assert row["risk_level"] == "R2"
    assert row["issuer"] == ISSUER
    assert row["investment_type"] == "固定收益类"


def _detail_dump() -> dict:
    return {
        "url": "https://xinxipilu.chinawealth.com.cn/queryMenu/prodType/prodTypeDetail?prodRegCode=Z7001234000001",
        "pairs": {
            "产品名称": "稳富固收1号",
            "产品代码": "Z7001234000001A",
            "起始日期": "2026年1月5日",
            "结束日期": "2028-01-05",
            # 投资性质、运作模式故意缺失 → 应回落到列表页值
        },
        "blocks": [],
        "tables": [
            {
                "headers": ["份额代码", "业绩比较基准", "测算依据"],
                "rows": [
                    {"cells": ["A", "2.60%(年化)—3.20%(年化)", "中债综合财富指数"], "links": []},
                    {"cells": ["B", "3.00%", ""], "links": []},
                ],
            }
        ],
    }


def test_parse_detail() -> None:
    list_row = parse_list_rows(_list_dump(), ISSUER)[0]
    fields, shares = parse_detail(_detail_dump(), list_row)

    assert fields["product_reg_code"] == "Z7001234000001"
    assert fields["product_code"] == "Z7001234000001A"
    assert fields["start_date"].isoformat() == "2026-01-05"
    assert fields["end_date"].isoformat() == "2028-01-05"
    # 详情页未披露时回落到列表页已披露的值，而不是编造
    assert fields["investment_type"] == "固定收益类"

    assert len(shares) == 2
    first, second = shares
    assert first["share_code"] == "A"
    assert first["benchmark_low"] == 2.6
    assert first["benchmark_high"] == 3.2
    assert first["benchmark_mid"] == 2.9
    assert first["benchmark_reason"] == "中债综合财富指数"
    assert second["share_code"] == "B"
    assert second["benchmark_mid"] == 3.0
    assert second["benchmark_reason"] is None


def test_detail_without_share_table() -> None:
    dump = {
        "pairs": {"产品名称": "稳富固收2号", "业绩比较基准": "2.80%"},
        "blocks": [],
        "tables": [],
    }
    list_row = {"product_reg_code": "Z7001234000002", "product_name": "稳富固收2号", "issuer": ISSUER}
    fields, shares = parse_detail(dump, list_row)
    assert fields["product_code"] is None, "未披露字段必须为 None"
    assert len(shares) == 1
    assert shares[0]["share_code"] == "DEFAULT"
    assert shares[0]["synthetic_share_code"] is True
    assert shares[0]["benchmark_mid"] == 2.8


def test_parse_shares_missing_benchmark_column() -> None:
    dump = {
        "tables": [
            {"headers": ["份额代码", "备注"], "rows": [{"cells": ["A", "占位"], "links": []}]}
        ]
    }
    assert parse_shares(dump) == [], "没有业绩比较基准列的表格不能当份额表"


def test_label_container_not_taken_as_value() -> None:
    """站点把整行标签塞在同一个文本节点里时，不能把标签串当成字段值。"""
    dump = {
        "pairs": {"发行机构": "登记编码: 起始日期: 结束日期: 投资性质: 运作模式:"},
        "blocks": ["发行机构: 登记编码: 起始日期: 结束日期: 投资性质: 运作模式:"],
        "tables": [],
    }
    list_row = {
        "product_reg_code": "Z7001234000003",
        "product_name": "招银理财某产品",
        "issuer": ISSUER,
    }
    fields, _ = parse_detail(dump, list_row)
    assert fields["issuer"] == ISSUER, "标签容器文本不能覆盖列表页的正确发行机构"


def main() -> None:
    tests = [
        test_parse_benchmark,
        test_parse_date,
        test_normalize_risk_level,
        test_parse_list_rows,
        test_parse_detail,
        test_detail_without_share_table,
        test_parse_shares_missing_benchmark_column,
        test_label_container_not_taken_as_value,
    ]
    for test in tests:
        test()
        print(f"PASS {test.__name__}")
    print(f"全部通过：{len(tests)} 个用例")


if __name__ == "__main__":
    main()