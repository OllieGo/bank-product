"""页面字段抽取与口径解析。

设计原则：
1. 标签驱动，而不是硬编码 DOM 路径 —— 表格按表头文字映射列，键值按中文标签映射字段。
2. 缺失即 None，绝不用默认值、插值或同类产品推断填补。
3. 每次抓取都把页面原始结构（表格/键值/文本块）落成快照，便于页面改版时离线校准。
"""

import re
import unicodedata
from datetime import date, datetime
from typing import Any

# ---------------------------------------------------------------- 归一化

_WS_RE = re.compile(r"\s+")


def normalize(text: Any) -> str:
    if text is None:
        return ""
    value = unicodedata.normalize("NFKC", str(text)).replace("\u00a0", " ")
    return _WS_RE.sub(" ", value).strip()


def normalize_label(text: Any) -> str:
    return re.sub(r"[\s:：·]+", "", normalize(text))


def clean_value(text: Any) -> str | None:
    """空字符串/占位符统一成 None，保证“未披露”落到 NULL。"""
    value = normalize(text)
    if not value:
        return None
    if value in {"-", "--", "—", "/", "无", "暂无", "暂无数据", "未披露", "N/A", "n/a"}:
        return None
    return value


_COLON_SEGMENT_RE = re.compile(r"[^:：\s]{2,20}[:：]")


def looks_like_label_container(text: Any) -> bool:
    """识别「登记编码: 起始日期: 结束日期: 投资性质: 运作模式:」这类标签容器文本。

    站点把一整行标签塞在同一个文本节点里，按“标签: 值”规则切分会把剩下的标签串当成值；
    这类文本不是任何字段的值，必须过滤掉。
    """
    value = normalize(text)
    if not value:
        return False
    if value.endswith(("：", ":")):
        return True
    return len(_COLON_SEGMENT_RE.findall(value)) >= 2


# ---------------------------------------------------------------- 日期

_DATE_PATTERNS = ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d", "%Y年%m月%d日")


def parse_date(text: Any) -> date | None:
    value = normalize(text)
    if not value:
        return None
    match = re.search(r"(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})", value)
    if match:
        year, month, day = (int(part) for part in match.groups())
        try:
            return date(year, month, day)
        except ValueError:
            return None
    match = re.search(r"(\d{8})", value)
    if match:
        try:
            return datetime.strptime(match.group(1), "%Y%m%d").date()
        except ValueError:
            return None
    for pattern in _DATE_PATTERNS:
        try:
            return datetime.strptime(value, pattern).date()
        except ValueError:
            continue
    return None


# ---------------------------------------------------------------- 业绩比较基准

_NUM = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_RANGE_RE = re.compile(
    rf"({_NUM})\s*%\s*(?:[(（]\s*年化\s*[)）])?\s*(?:-|~|—|–|－|至|到)\s*({_NUM})\s*%"
)
_SINGLE_RE = re.compile(rf"({_NUM})\s*%")
_RATE_RE = re.compile(r"^({_NUM})\s*%$")

# 计算公式/挂钩类基准里的百分数是权重或比例，不是基准水平本身
_FORMULA_MARKERS = ("×", "*", "+", "挂钩", "指数", "利率", "汇率", "加权", "联动")


def _to_float(raw: str) -> float:
    return float(raw.replace(",", ""))


def parse_benchmark(text: Any) -> tuple[float | None, float | None, float | None]:
    """把业绩比较基准原文解析成 (下限, 上限, 中值)。

    - 区间文本 → 解析出上下限
    - 单一数值 → 上下限相同（该值即披露的唯一基准值）
    - 计算公式/指数挂钩（如 30%×活期利率+70%×中债指数）→ 三者均为 None，只保留原文
    - 解析不出数值 → 三者均为 None，仅保留原文
    """
    value = normalize(text)
    if not value:
        return None, None, None

    match = _RANGE_RE.search(value)
    if match:
        low, high = _to_float(match.group(1)), _to_float(match.group(2))
        if low > high:
            low, high = high, low
        return low, high, round((low + high) / 2, 4)

    # 公式里的百分数是权重/比例，不是基准水平本身，不能当成单一数值
    if any(marker in value for marker in _FORMULA_MARKERS):
        return None, None, None

    match = _SINGLE_RE.search(value)
    if match:
        single = _to_float(match.group(1))
        return single, single, round(single, 4)

    return None, None, None


def parse_rate(text: Any) -> float | None:
    """解析单一百分比数值（如费率），无则 None。"""
    value = normalize(text)
    match = _RATE_RE.match(value) or _SINGLE_RE.search(value)
    if not match:
        return None
    return _to_float(match.group(1))


def normalize_risk_level(text: Any) -> str | None:
    """仅做格式归一（如“中低风险(二级)”→ R2），原文另存快照，不臆造等级。"""
    value = clean_value(text)
    if not value:
        return None
    match = re.search(r"[Rr]\s*([1-5])", value)
    if match:
        return f"R{match.group(1)}"
    match = re.search(r"[（(]?\s*([一二三四五1-5])\s*级", value)
    if match:
        mapping = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5}
        raw = match.group(1)
        level = mapping.get(raw) or int(raw)
        return f"R{level}"
    return value


# ---------------------------------------------------------------- 页面原始结构导出

DUMP_JS = r"""
() => {
  const clean = (s) => {
    if (!s) return '';
    return s.replace(/\u00a0/g, ' ').replace(/\s+/g, ' ').trim();
  };

  const tables = [];
  // 站内部分表格的表头行用 <td> 渲染（不是 <th>），这里识别“纯中文标签行”并当作表头，避免把表头污染成数据
  const isLabelRow = (cells) => {
    const vals = cells.filter((c) => c);
    if (vals.length < 2) return false;
    return vals.every((c) => /^[\u4e00-\u9fa5()（）\/*、\s]{2,40}$/.test(c) && !/[0-9]/.test(c));
  };
  document.querySelectorAll('table').forEach((table) => {
    let headers = [];
    const rows = [];
    Array.from(table.querySelectorAll('tr')).forEach((tr) => {
      const cellEls = Array.from(tr.children);
      if (!cellEls.length) return;
      const cells = cellEls.map((c) => clean(c.innerText));
      if (!cells.join('')) return;
      if (cellEls.every((c) => c.tagName === 'TH')) {
        if (!headers.length) headers = cells;
        return;
      }
      if (!headers.length && isLabelRow(cells)) {
        headers = cells;
        return;
      }
      const links = Array.from(tr.querySelectorAll('a')).map((a) => a.getAttribute('href') || '');
      rows.push({ cells: cells, links: links });
    });
    if (rows.length) tables.push({ headers: headers, rows: rows });
  });

  // 部分页面把表头放在独立的 table 里（固定表头布局），这里单独收集所有 TH 表头行，
  // 由后端按“列数一致”回填给没有表头的数据表。
  const thHeaderGroups = [];
  document.querySelectorAll('table tr').forEach((tr) => {
    const cellEls = Array.from(tr.children);
    if (!cellEls.length) return;
    if (!cellEls.every((c) => c.tagName === 'TH')) return;
    const cells = cellEls.map((c) => clean(c.innerText));
    if (cells.join('')) thHeaderGroups.push(cells);
  });

  const isLabelish = (t) => {
    // 「登记编码: 起始日期: 结束日期:」这类多标签容器文本，不能当作值
    const v = clean(t);
    if (!v) return false;
    if (/[：:]$/.test(v)) return true;
    const segs = v.match(/[^:：\s]{2,20}[:：]/g);
    return segs ? segs.length >= 2 : false;
  };

  const pairs = {};
  const pushPair = (label, value) => {
    const key = clean(label).replace(/[：:]+$/, '');
    const val = clean(value);
    if (key && val && !isLabelish(val) && !pairs[key]) pairs[key] = val;
  };
  document.querySelectorAll('th').forEach((th) => {
    const td = th.nextElementSibling;
    if (td) pushPair(th.innerText, td.innerText);
  });
  document.querySelectorAll('dt').forEach((dt) => {
    const dd = dt.nextElementSibling;
    if (dd) pushPair(dt.innerText, dd.innerText);
  });
  document.querySelectorAll('div, span, li, p, label, td').forEach((el) => {
    const text = clean(el.innerText);
    if (!text || text.length > 40) return;
    const match = text.match(/^([^：:]{2,20})[：:]\s*(.+)$/);
    if (match) pushPair(match[1], match[2]);
  });

  const blocks = [];
  document.querySelectorAll('div, span, li, p, td, label, strong, b').forEach((el) => {
    const text = clean(el.innerText);
    if (!text || text.length > 80) return;
    if (blocks.length < 600 && blocks[blocks.length - 1] !== text) blocks.push(text);
  });

  const bodyText = clean(document.body ? document.body.innerText : '');

  return {
    title: document.title || '',
    url: location.href,
    tables: tables,
    thHeaderGroups: thHeaderGroups,
    pairs: pairs,
    blocks: blocks,
    bodyText: bodyText.slice(0, 8000)
  };
}
"""


async def dump_page(page) -> dict[str, Any]:
    """导出当前页面结构（表格/键值/文本块），供解析与快照使用。"""
    raw = await page.evaluate(DUMP_JS)
    raw["pairs"] = {normalize_label(k): v for k, v in (raw.get("pairs") or {}).items()}
    _fill_missing_headers(raw)
    return raw


def _fill_missing_headers(raw: dict[str, Any]) -> None:
    """表头与数据分属两个 table 时，用列数一致的 TH 表头行回填。"""
    groups = raw.get("thHeaderGroups") or []
    if not groups:
        return
    for table in raw.get("tables") or []:
        if table.get("headers"):
            continue
        rows = table.get("rows") or []
        if not rows:
            continue
        width = len(rows[0].get("cells") or [])
        if width == 0:
            continue
        for group in groups:
            if len(group) == width and any(group):
                table["headers"] = group
                break


# ---------------------------------------------------------------- 标签 → 字段 映射

LIST_HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "product_name": ("产品名称", "理财产品名称", "产品简称"),
    "product_reg_code": ("登记编码", "产品登记编码", "登记代码", "产品登记号"),
    "issuer": ("发行机构", "理财公司", "管理人", "发行机构名称"),
    "risk_level": ("风险等级", "产品风险等级", "风险级别"),
    "investment_type": ("投资性质", "产品类型"),
    "operation_mode": ("运作模式", "产品运作模式"),
    "term_type": ("期限类型", "产品期限类型"),
    "status": ("产品状态", "运作状态", "状态"),
}

DETAIL_LABEL_ALIASES: dict[str, tuple[str, ...]] = {
    "product_name": ("产品名称", "理财产品名称"),
    "product_code": ("产品代码", "理财产品代码"),
    "issuer": ("发行机构", "管理人", "发行机构名称"),
    "risk_level": ("风险等级", "产品风险等级"),
    "investment_type": ("投资性质",),
    "operation_mode": ("运作模式",),
    "term_type": ("期限类型",),
    "status": ("产品状态", "运作状态"),
    "start_date": ("起始日期", "成立日", "成立日期", "产品起始日期", "起始日"),
    "end_date": ("结束日期", "终止日", "终止日期", "到期日", "产品结束日期"),
    "benchmark_text": ("业绩比较基准", "最新业绩比较基准", "业绩比较基准说明"),
    "benchmark_reason": ("测算依据", "业绩比较基准测算依据", "基准说明", "选择原因"),
}

SHARE_HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "share_code": ("份额代码", "产品份额代码", "份额类别代码", "份额"),
    "benchmark_text": ("业绩比较基准", "业绩比较基准说明", "比较基准"),
    "benchmark_reason": ("测算依据", "业绩比较基准测算依据", "基准说明"),
}

REG_CODE_RE = re.compile(r"[A-Za-z0-9]{8,32}")

# 已知标签集合：用于“标签块 + 值块相邻”布局里判断何时停止向邻居取值
_KNOWN_LABELS: set[str] = set()
for _alias_group in (LIST_HEADER_ALIASES, DETAIL_LABEL_ALIASES, SHARE_HEADER_ALIASES):
    for _names in _alias_group.values():
        _KNOWN_LABELS.update(normalize_label(name) for name in _names)
_KNOWN_LABELS.update({"募集方式", "募集币种", "产品状态", "公告类型", "标题", "披露时间", "序号", "产品详情"})


def _is_label_block(text: str) -> bool:
    normalized = normalize_label(text)
    if not normalized:
        return True
    if normalized in _KNOWN_LABELS or normalize(text).endswith(("：", ":")):
        return True
    # 形如“份额代码 业绩比较基准 选择原因…”的容器块：命中多个已知标签，视为表头/标签块而非字段值
    hits = sum(1 for label in _KNOWN_LABELS if label and label in normalized)
    return hits >= 2


def match_headers(headers: list[str], aliases: dict[str, tuple[str, ...]]) -> dict[str, int]:
    """按“表头文字命中别名”建立字段 → 列号映射。"""
    normalized = [normalize_label(h) for h in headers]
    mapping: dict[str, int] = {}
    for field, names in aliases.items():
        wanted = [normalize_label(n) for n in names]
        for index, header in enumerate(normalized):
            if not header or index in mapping.values():
                continue
            if any(header == name or name in header for name in wanted):
                mapping[field] = index
                break
    return mapping


def find_value(dump: dict[str, Any], aliases: tuple[str, ...]) -> str | None:
    """在键值对 / 文本块里按标签找值；找不到返回 None（不猜）。"""
    pairs = dump.get("pairs") or {}
    wanted = [normalize_label(a) for a in aliases]

    for name in wanted:
        if name in pairs:
            value = clean_value(pairs[name])
            if value and not looks_like_label_container(value):
                return value

    for name in wanted:
        for key, raw in pairs.items():
            if key and name in key:
                value = clean_value(raw)
                if value and not looks_like_label_container(value):
                    return value

    # 兜底 1：形如「产品代码：Z7001234」的整段文本块
    for block in dump.get("blocks") or []:
        parts = re.split(r"[:：]", normalize(block), maxsplit=1)
        if len(parts) != 2:
            continue
        if normalize_label(parts[0]) in wanted:
            value = clean_value(parts[1])
            if value and not looks_like_label_container(value):
                return value

    # 兜底 2：标签块与值块相邻（站点常见布局：<label>产品代码</label><span>ZYFCG03370</span>）
    blocks = dump.get("blocks") or []
    for index, block in enumerate(blocks):
        if normalize_label(block) not in wanted:
            continue
        for candidate in blocks[index + 1 : index + 4]:
            value = clean_value(candidate)
            if not value:
                continue
            if _is_label_block(candidate) or looks_like_label_container(candidate):
                break
            # 说明性括号（如业绩比较基准的免责说明）表示该字段没有直接值，不再向邻居扩散
            if normalize(candidate).startswith(("（", "(")):
                break
            return value

    return None