"""页面结构校准工具（只读，仅供人工核对字段与选择器）。

用法（在 backend 目录执行）：

    .\\.venv\\Scripts\\python.exe scripts\\inspect_page.py --url "https://xinxipilu.chinawealth.com.cn/queryMenu/prodType?cpmc=&fxjg=浙银理财有限责任公司&cpdjbm="
    .\\.venv\\Scripts\\python.exe scripts\\inspect_page.py --reg-code Z7001234000001 --save-html

输出：页面标题、表格（表头 + 行数 + 首行）、键值对、正文片段；--save-html 会把原始 HTML 落到 data/snapshots。
"""

import asyncio
import json
import os
import sys
from argparse import ArgumentParser
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.crawler.browser import BrowserSession  # noqa: E402
from app.crawler.detail_page import build_detail_url  # noqa: E402
from app.crawler.list_page import build_list_url  # noqa: E402
from app.crawler.parser import dump_page  # noqa: E402


async def inspect(url: str, save_html: bool, wait_ms: int, print_blocks: bool) -> None:
    async with BrowserSession(settings) as browser:
        await browser.goto(url)
        if wait_ms:
            await browser.page.wait_for_timeout(wait_ms)
        dump = await dump_page(browser.page)

        print("实际 URL :", dump.get("url"))
        print("页面标题 :", dump.get("title"))
        print("表格数量 :", len(dump.get("tables") or []))
        for index, table in enumerate(dump.get("tables") or [], start=1):
            headers = table.get("headers") or []
            rows = table.get("rows") or []
            print(f"  表{index} 表头: {headers}")
            print(f"  表{index} 行数: {len(rows)}")
            if rows:
                print(f"  表{index} 首行: {rows[0].get('cells')}")

        print("键值对（前 40 项）:")
        pairs = dump.get("pairs") or {}
        keep = dict(list(pairs.items())[:40])
        print(json.dumps(keep, ensure_ascii=False, indent=2))
        if print_blocks:
            print("文本块:")
            print(json.dumps((dump.get("blocks") or [])[:120], ensure_ascii=False, indent=2))
        print("正文片段:")
        print((dump.get("bodyText") or "")[:1500])

        if save_html:
            os.makedirs(settings.snapshot_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d%H%M%S")
            path = os.path.join(settings.snapshot_dir, f"{stamp}_inspect.html")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(await browser.page.content())
            print("HTML 已保存:", path)


def main() -> None:
    parser = ArgumentParser(description="查看目标页面的真实结构，用于校准字段解析")
    parser.add_argument("--url", help="完整页面 URL")
    parser.add_argument("--issuer", help="发行机构，自动拼接列表页 URL")
    parser.add_argument("--reg-code", help="产品登记编码（自动拼详情页 URL）")
    parser.add_argument("--save-html", action="store_true", help="保存原始 HTML 以便比对")
    parser.add_argument("--wait-ms", type=int, default=0, help="页面打开后额外等待毫秒（等待前端渲染）")
    parser.add_argument("--print-blocks", action="store_true", help="输出文本块列表，便于找标签/值")
    args = parser.parse_args()

    if args.url:
        url = args.url
    elif args.issuer:
        url = build_list_url(args.issuer)
    elif args.reg_code:
        url = build_detail_url(args.reg_code)
    else:
        parser.error("需要 --url / --issuer / --reg-code 之一")
    print("请求 URL :", url)
    asyncio.run(inspect(url, args.save_html, args.wait_ms, args.print_blocks))


if __name__ == "__main__":
    main()