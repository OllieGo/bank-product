# 银行理财产品查询（本地研究版）

本地部署的小型系统：用 Python 爬虫采集**中国理财网信息披露平台**（<https://xinxipilu.chinawealth.com.cn/>）**公开披露页面**的银行理财产品信息，存入本地 MySQL 8，并提供 Vue3 网站做筛选、排序、详情查看与爬虫任务管理。

> **合规声明（务必先读）**
> 1. 仅采集公开披露页面，不登录、不破解接口加密/签名、不绕过验证码或任何反爬机制。
> 2. 请求限速 1–2 请求/秒（服务端强制夹在 0.5–2.0），失败指数退避；命中验证码 / 人机验证（点选、滑块）/ 403 / 429 / 访问频繁提示时**立即停止任务、截图存证并记录原因**，不做任何自动通过或绕过。
> 3. 页面未披露的字段一律写入 `NULL`，界面显示“未披露”，不编造、不插值、不用同类产品推断。
> 4. 数据仅用于本地个人研究，不对外提供公开 API 或数据下载服务。
> 5. 所有页面均展示数据来源与最后抓取时间，并标注“业绩比较基准不是预期收益率，不构成收益承诺”。
> 6. **本工具不提供投资建议。**“业绩比较基准中值排序”不是实际收益，也不代表未来表现。

---

## 1. 功能范围

- **爬虫**：按发行机构抓列表页 → 按登记编码抓详情页 → 入库；支持单机构全量/增量、多机构轮询（SWEEP）、抓前校验机构名称、原始快照留存。
- **数据**：产品级信息（名称/登记编码/产品代码/发行机构/风险等级/投资性质/运作模式/期限类型/状态/起止日期）+ 份额级业绩比较基准（原文/上下限/中值/测算依据）。
- **网站**：`/products` 列表（筛选 + 排序 + 分页）、`/products/{prodRegCode}` 详情、`/crawl` 任务管理与日志。
- **不包含（V2）**：实际净值、年化收益、最大回撤。需要时另建 `product_metric` 表并明确数据来源与频率，本期不编造。

## 2. 技术栈

| 层 | 技术 |
| --- | --- |
| 后端 | Python 3.11+、FastAPI、SQLAlchemy 2.0（async）、Alembic、MySQL 8、APScheduler |
| 爬虫 | Playwright（Chromium，可复用本机 Chrome/Edge）+ 标签驱动解析 + 原始 JSON 快照 |
| 前端 | Vue 3 + Vite + Element Plus |

## 3. 目录结构

```
bank-product/
├─ README.md
├─ .env.example                     # 环境变量样例（真实 .env 放在 backend/，不入仓）
├─ scripts/init_db.sql              # 全新建库脚本（含 issuer 表与索引）
├─ backend/
│  ├─ requirements.txt
│  ├─ alembic.ini / alembic/        # 迁移：0001_init → 0002_issuer → 0003_issuer_verify
│  ├─ scripts/inspect_page.py       # 只读的页面结构校准工具
│  ├─ tests/test_parser.py          # 解析器用例（无需 pytest）
│  └─ app/
│     ├─ main.py                    # FastAPI 装配、异常、CORS、前端静态托管
│     ├─ core/                      # 配置、日志、异常、限速器、合规文案
│     ├─ db/                        # 异步引擎与会话
│     ├─ models/                    # issuer / product / product_share / crawl_task / crawl_snapshot
│     ├─ schemas/                   # 请求模型
│     ├─ api/routes/                # products / crawl / meta / health
│     ├─ services/                  # 查询、筛选项、任务队列与调度
│     ├─ crawler/                   # 浏览器会话、列表页、详情页、解析、入库、任务编排
│     └─ scheduler/jobs.py          # 定时多机构轮询（默认关闭）
└─ frontend/
   ├─ vite.config.js                # dev 代理 /api → 127.0.0.1:8000
   └─ src/
      ├─ views/                     # ProductList / ProductDetail / CrawlTasks
      ├─ components/                # DataCell（未披露）、DisclaimerBar（页脚合规提示）
      └─ api/                       # axios 封装
```

## 4. 数据库

5 张表（MySQL 8，`utf8mb4`）：

| 表 | 说明 | 关键点 |
| --- | --- | --- |
| `issuer` | 发行机构 | `name` 唯一；`platform_name` 平台披露主体；`verify_status`（UNVERIFIED/OK/NO_DATA/MISMATCH）、`verified_at`、`is_active`、`last_crawled_at`、`note` |
| `product` | 产品级信息 | 主键 `product_reg_code`；`issuer_id` 外键关联 `issuer`，`issuer` 保留机构全称冗余文本；索引 `issuer`、`issuer_id`、`risk_level`、`investment_type`、`status` |
| `product_share` | 份额级业绩比较基准 | 唯一键 `(product_reg_code, share_code)`；`benchmark_text` 原文 + `benchmark_low/high/mid` 数值；索引 `benchmark_mid` |
| `crawl_task` | 抓取任务 | `PENDING/RUNNING/SUCCESS/PARTIAL/FAILED` + `started_at`、`finished_at`、`total/success/fail_count`、`error_msg` |
| `crawl_snapshot` | 原始快照 | 每次抓取的页面结构 JSON（表格/键值/文本块/正文）；`task_id` 记录由哪个任务产生，便于按任务回溯 |

初始化二选一：

```powershell
# A. 直接执行 SQL
mysql -u root -p < scripts/init_db.sql
# B. 用 Alembic 逐步迁移（已有库推荐）
cd backend; .\.venv\Scripts\python.exe -m alembic upgrade head
```

## 5. 快速开始

### 5.1 准备环境

- Python 3.11+、Node 18+、MySQL 8（本地）
- `.env` 固定放在 `backend/`（后端与 Alembic 都从该目录读取，已在 `.gitignore`）

```powershell
cd backend
Copy-Item ..\.env.example .env      # 填 DB_USER / DB_PASSWORD
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# 浏览器二选一：
.\.venv\Scripts\python.exe -m playwright install chromium   # 下载自带 Chromium
# 或在 .env 设 CRAWL_BROWSER_CHANNEL=chrome / msedge 复用本机浏览器
```

> 内网/下载慢时可用镜像：`pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt`、
> `$env:PLAYWRIGHT_DOWNLOAD_HOST="https://cdn.npmmirror.com/binaries/playwright"`。

### 5.2 配置项（`.env`）

| 变量 | 说明 |
| --- | --- |
| `DB_HOST` / `DB_PORT` / `DB_USER` / `DB_PASSWORD` / `DB_NAME` | 数据库连接，**密码只放环境变量**，不硬编码 |
| `CRAWL_RATE_PER_SEC` | 请求速率，服务端夹在 0.5–2.0；站点敏感，建议 0.5 |
| `CRAWL_MAX_RETRY` | 单请求重试次数，指数退避 2^n 秒 |
| `CRAWL_TIMEOUT_MS` | 单页超时（毫秒） |
| `CRAWL_PAGE_DELAY_MS` | 页面渲染后额外等待（详情页是前端异步渲染），建议 1500–2000 |
| `CRAWL_HEADLESS` | `false` 时可见浏览器，便于首次校准 |
| `CRAWL_BROWSER_CHANNEL` | 留空用自带 Chromium；可填 `chrome` / `msedge` |
| `CRAWL_MAX_PAGES` | 单任务列表页上限（防误触发大规模抓取） |
| `CRAWL_INCREMENTAL_HOURS` | 增量窗口：该小时数内已抓取的产品跳过 |
| `CRAWL_ISSUER_COOLDOWN_SEC` | SWEEP 机构之间的冷却秒数（默认 45） |
| `CRAWL_ISSUER_INTERVAL_HOURS` | 同一机构的最小轮询间隔（默认 24 小时） |
| `SNAPSHOT_DIR` / `SAVE_HTML` | 快照目录；是否额外落盘原始 HTML（默认关）。命中拦截的现场截图固定存到 `SNAPSHOT_DIR/blocked/` |
| `LOG_LEVEL` / `LOG_FILE` | 日志级别与滚动日志路径 |
| `CORS_ORIGINS` | 允许的前端来源（dev server） |
| `ENABLE_SCHEDULER` / `SCHEDULER_INTERVAL_HOURS` / `SCHEDULER_ISSUERS_PER_TICK` / `SCHEDULER_MAX_PRODUCTS` | 定时多机构轮询（默认关闭）。每隔 N 小时入队 1 个 `SWEEP`，每轮只抓 M 家机构、每家最多 K 个产品详情（默认 12 小时 / 1 家 / 8 个） |
| `SCHEDULER_HOURS` | 非空时改为只在指定整点触发（如 `2,14` = 2:05、14:05），用于错峰，优先于 `SCHEDULER_INTERVAL_HOURS` |

### 5.3 启动

```powershell
# 后端（API + 前端托管，单端口）
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
# 健康检查 /api/health，接口文档 /docs

# 前端（开发模式，热更新）
cd frontend
npm install
npm run dev        # http://127.0.0.1:5173，/api 已代理到 8000

# 前端（生产构建，由后端托管）
npm run build      # 产物落在 frontend/dist，之后只需跑后端即可
```

## 6. 爬虫使用

### 6.1 任务类型

| 类型 | 行为 |
| --- | --- |
| `LIST_DETAIL` | 只抓列表页（先验证页面结构、机构名称是否正确） |
| `FULL` | 列表 + 详情全量覆盖，**不做时间窗跳过**（补数据用这个） |
| `INCREMENT` | 列表 + 详情，跳过 `CRAWL_INCREMENTAL_HOURS` 内已抓取的产品；整页都新近则停止翻页 |
| `SWEEP` | 按 `issuer` 表轮询多个机构：最久未抓优先、机构间冷却、抓前校验披露主体、单机构每日最多 1 轮 |

### 6.2 触发方式

页面：<http://127.0.0.1:8000/crawl>（发行机构、任务类型、风险等级/投资性质过滤、页数上限、产品数上限；SWEEP 额外有机构数上限）。

接口：

```powershell
# 单机构小批量（推荐先这样验证）
$p = @{ issuer='浙银理财有限责任公司'; task_type='FULL'; filters=@{ risk_level='R2'; max_pages=1; max_products=5 } } | ConvertTo-Json -Depth 5
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/crawl/tasks -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($p))

# 多机构轮询（SWEEP，issuer 可留空）
$p = @{ task_type='SWEEP'; filters=@{ risk_level='R2'; max_issuers=2; max_pages=1; max_products=3 } } | ConvertTo-Json -Depth 5
```

### 6.3 发行机构（issuer 表）

- 下拉项与轮询对象都来自 `issuer` 表；名称必须是**平台的披露主体全称**。
- 典型坑：招商银行的产品披露在「招银理财有限责任公司」名下；用「招商银行股份有限公司」查不到任何产品。
- `SWEEP` 会先做 1 次列表请求校验：有结果 → `verify_status=OK` 并复用该页继续抓；连续两次无结果 → `NO_DATA`（写备注、后续跳过），不再反复空跑。
- 新机构：向 `issuer` 插一行（`is_active=1`）即可，无需改代码。

### 6.4 缺基准怎么补

- 只有**进过详情页**的产品才有份额级基准；只跑过 `LIST_DETAIL` 的产品不会有。
- 补齐用 `FULL` 小批量（`INCREMENT` 会跳过 24h 内抓过的产品）：`max_products` 设 5–10，跑完隔几分钟再跑下一批。
- 基准原文为公式/指数挂钩（如 `30%×活期利率+70%×中债指数收益率`）时，`low/high/mid` 一律 `NULL`（公式里的百分数是权重，不是基准水平），只保留原文。
- 「待售」产品详情页常为“暂无数据”，等其进入募集/存续后重抓才有基准。

## 7. API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/products` | `issuer`、`risk_level`、`investment_type`、`term_type`、`status`、`keyword`、`sort`、`page`、`page_size`（≤100） |
| GET | `/api/products/{product_reg_code}` | 产品 + 全部份额 + 最近详情快照 + 来源与时间 |
| POST | `/api/crawl/tasks` | `issuer`（SWEEP 可空）、`task_type`、`filters{risk_level,investment_type,max_pages,max_products,max_issuers}` → `202 {task_id,status}`；已有进行中任务 → `409` |
| GET | `/api/crawl/tasks` | 任务列表（分页） |
| GET | `/api/crawl/tasks/{id}` | 任务状态与统计 |
| GET | `/api/meta/filters` | 发行机构/风险等级/投资性质/期限类型/状态去重值 + 排序项 + 合规提示文案 |
| GET | `/api/health` | 服务与数据库健康检查 |

`sort` 取值：`benchmark_mid_desc`（默认）、`benchmark_mid_asc`、`start_date_desc/asc`、`end_date_desc/asc`、`last_fetched_at_desc/asc`。

错误统一格式：

```json
{ "code": "CONFLICT", "message": "已有进行中的任务 #7，请等待其结束后再触发", "detail": { "task_id": 7 } }
```

## 8. 数据口径

- **主键**：`product.product_reg_code`；`product_code`（产品代码）与 `product_share.share_code`（份额代码）分开建模，互不覆盖。
- **业绩比较基准**：`benchmark_text` 存原文；`benchmark_low/high` 由原文解析；`benchmark_mid = (low+high)/2`。
  - 区间（`2.60%(年化)—3.20%(年化)`）→ `low=2.6, high=3.2, mid=2.9`
  - 单一数值（`3.00%`）→ `low=high=3.00`
  - 公式/挂钩类 → 三个数值字段为 `NULL`，原文保留
  - 解析失败 → `NULL`，原文保留
- **排序口径**：按“该产品所有份额 `benchmark_mid` 的最大值”降序（升序用最小值），`NULL` 恒置后；前端在排序处标注“按业绩比较基准中值排序，非实际收益，不代表未来表现”，并在页脚统一展示数据来源、最后抓取时间与免责声明。
- **更新规则**：页面未披露（NULL）不覆盖库中已有值；基准原文变化才重算数值；之前解析失败、之后能解析则补齐数值。
- **时间字段**：统一 `DATETIME`，展示为服务器本地时间（Asia/Shanghai）。
- **发行机构**：名称按 `issuer.name` 规范化，抓取时 get-or-create 并回填 `product.issuer_id`。

## 9. 解析实现与校准

页面结构可能改版，解析器按**中文标签**匹配而非写死 DOM 路径，抽取结果同时存入 `crawl_snapshot`。别名表位于 [parser.py](backend/app/crawler/parser.py)：`LIST_HEADER_ALIASES`、`DETAIL_LABEL_ALIASES`、`SHARE_HEADER_ALIASES`；出现新写法时补别名即可。

已适配的站点渲染特点：

1. 列表页表头与数据分属两个 `<table>`（固定表头布局）→ 按列数一致回填表头。
2. 详情页部分表头用 `<td>` 渲染 → 识别“纯中文标签行”作表头，避免把表头当数据。
3. 详情页基本信息是“标签块 + 值块”相邻布局 → 按标签取邻居值，并跳过免责括号与容器块。
4. 详情页没有份额表但有单一基准 → 用占位份额代码 `DEFAULT` 承载，并在 `raw_json.synthetic_share_code=true` 标注（不虚构份额数量）。
5. 部分详情页把整行标签塞在同一个文本节点里（`发行机构: 登记编码: 起始日期: …`）→ 按“标签: 值”切分会把剩余标签串当值，已用 `looks_like_label_container()` 统一过滤，且详情页取不到发行机构时回落到列表页值，不覆盖正确机构名。

只读校准工具：

```powershell
cd backend
# 列表页
.\.venv\Scripts\python.exe scripts\inspect_page.py --issuer "浙银理财有限责任公司"
# 详情页（等异步渲染后导出，并保存原始 HTML）
.\.venv\Scripts\python.exe scripts\inspect_page.py --reg-code Z7011826000516 --wait-ms 8000 --print-blocks --save-html
```

## 10. 验收步骤

1. **抓取入库**：`/crawl` 填 `浙银理财有限责任公司`、`FULL`、风险 `R2`、页数上限 1、产品数上限 5 → 任务变为 `SUCCESS/PARTIAL`，`product` 有数据。
   `SELECT COUNT(*) FROM product WHERE issuer='浙银理财有限责任公司';`
2. **详情多份额**：进入任一产品详情 → 展示基本信息、份额表（份额代码/原文/下限/上限/中值/测算依据）、来源 URL、最后抓取时间。
   `SELECT share_code, benchmark_low, benchmark_high, benchmark_mid FROM product_share WHERE product_reg_code='<编码>';`
3. **排序与提示**：`/products` 选“业绩比较基准中值 从高到低（非实际收益）”→ 中值降序、`未披露` 集中在最后；排序处有“非实际收益”说明，页脚有数据来源与免责声明。
4. **缺失不编造**：`product_code`、`benchmark_mid` 等未披露字段在库中为 `NULL`，页面显示灰色“未披露”。
5. **任务可追踪**：`GET /api/crawl/tasks/{id}` 含 `started_at`、`finished_at`、`success_count`、`fail_count`、`error_msg`。
6. **合规自检**：全局搜索无 `sign/encrypt/decrypt/captcha/verify` 相关破解逻辑；命中站点限制时任务 `FAILED` 且提示“未尝试绕过”。

## 11. 测试用例

```powershell
cd backend
.\.venv\Scripts\python.exe -m tests.test_parser     # 7 个用例
```

| 编号 | 场景 | 预期 |
| --- | --- | --- |
| T1 | 限速生效 | 相邻请求间隔 ≥ 1/`CRAWL_RATE_PER_SEC` 秒 |
| T2 | 命中拦截 | 任务 `FAILED`，`error_msg` 含“已按合规策略停止任务，未尝试绕过” |
| T3 | 区间解析 `2.60%(年化)—3.20%(年化)` | `(2.6, 3.2, 2.9)` |
| T4 | 单一基准 `3.00%` | `(3.0, 3.0, 3.0)` |
| T5 | 公式基准 `30%×活期利率+70%×中债指数` | `(None, None, None)`，原文保留 |
| T6 | 无法解析的文本 | `(None, None, None)`，原文保留 |
| T7 | 缺失不覆盖 | 页面未披露时库中已有值不被 NULL 覆盖 |
| T8 | 并发任务互斥 | 第二次触发返回 `409 CONFLICT` |
| T9 | 重启自愈 | 重启后遗留任务标记为 `FAILED`（“服务重启，任务被中断”） |
| T10 | 排序 NULL 置后 | 无基准产品在降序时位于末尾 |
| T11 | 机构名称校验 | `SWEEP` 校验失败机构标记 `NO_DATA` 并跳过 |
| T12 | 404 | `/api/products/NOT_EXIST` → `404 PRODUCT_NOT_FOUND` |

## 12. 常见问题

| 现象 | 原因与处理 |
| --- | --- |
| 列表页解析到 0 行 | 该机构名称不是平台披露主体（如“招商银行股份有限公司”）；或站点频率限制返回空结果页 → 间隔一段时间、降低速率、缩小批量再试 |
| 出现「请完成安全验证」点选/滑块 | 属人机验证。程序识别到即停止任务，`error_msg` 标明命中的提示词，并把现场截图存到 `data/snapshots/blocked/`。**不做自动通过**；请隔更久再跑、进一步缩小批量，或改为人工访问 |
| 详情页基准为空 | 该产品未进过详情、或页面本身“暂无数据”、或是公式类基准（见 §6.4） |
| 抓取中途任务失败 | 查看 `error_msg` 与 `crawl_snapshot`；命中访问限制属预期行为，不做绕过 |
| 浏览器启动失败 | 用 `CRAWL_BROWSER_CHANNEL=chrome/msedge` 复用本机浏览器，或重新 `playwright install chromium` |
| 前端页面打不开 | 开发模式需 `npm run dev`（5173）；单端口模式需先 `npm run build` 生成 `frontend/dist` |

## 13. 已知限制

- 站点对访问频率敏感，连续较快访问会先返回**空结果页**（非 403），继续访问则升级为**点选式人机验证**（「请完成安全验证，请依次点击【山,深,马】」）。
- 仅为单机构/多机构顺序抓取，无分布式并发（也是合规要求）。
- 任务为单进程内存队列，服务重启会中断进行中任务（已做状态自愈，不会悬挂）。
- 仅覆盖公开披露字段；净值、年化收益、最大回撤属 V2。
- 若站点反爬升级（登录、验证码、加密接口），本项目**停止采集**，改用人工导出或合规数据源。
- **不做主动压测**：不为了“测出阈值”而加大请求量去撞验证；节奏只用自然产生的任务记录做被动观测（见 13.1）。

### 13.1 节奏观测记录（被动统计，非压测）

数据来自本库 `crawl_task` / `crawl_snapshot` 与 `data/snapshots/blocked/` 存证，可用下列命令复现：

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\crawl_pace_report.py
```

2026-12-29 当天实测（同一 IP、`CRAWL_RATE_PER_SEC=0.5`、页面延迟 2–3 秒）：

| 时间 | 任务 | 请求数 | 结果 |
| --- | --- | --- | --- |
| 13:43–13:57 | 4 个任务，间隔 0–6 分钟 | ~27 | 1 次「请稍后再试」+ 3 次空结果页 |
| 14:28 / 14:37 | 间隔 30 / 9 分钟 | 2 / 6 | 成功 |
| 15:31 / 15:32 | 间隔 54 / 0 分钟 | 21 / 4 | 成功（单轮量小） |
| 15:58 | 间隔 25 分钟 | 1 | 成功 |
| **16:35** | 距上一任务 36 分钟 | 3 | ❌ 命中「安全验证」并截图存证 |
| **16:56** | 距上一任务 21 分钟 | 1 | ❌ 仍命中「安全验证」 |

可读出的结论：

1. **触发因素更像“当日累计请求量”而非单纯间隔**：15:58 之后仅隔 37 分钟、只发 3 个请求就被拦，而 13:46 那种 21 个请求的批次当时是成功的。当天累计约 70 个请求后进入惩罚窗口。
2. **冷却时间远大于直觉**：21 分钟不足以恢复，1 小时量级才值得再试。
3. **单轮体量比总时长更关键**：2–4 个请求的小批次（14:28、15:32、15:58）从未被拦。
4. 站点是否按“时段”限流**没有证据**；因此“最佳时间”按礼貌错峰设定，而不是按“测得的高限额时段”。

据此固化的保守参数：

| 参数 | 值 | 依据 |
| --- | --- | --- |
| `CRAWL_RATE_PER_SEC` | 0.5 | 观测期唯一速率，未出现因速率本身被拦 |
| `SCHEDULER_MAX_PRODUCTS` | 8 | 单轮请求 ≤ 9，接近观测中“从未被拦”的 2–6 量级 |
| `SCHEDULER_HOURS` | `2,14` | 夜间 2:05 + 午后 14:05；避开人工浏览高峰，且两轮间隔 12h，日均 ≤ 18 请求 |
| `CRAWL_ISSUER_INTERVAL_HOURS` | 2 | 同一机构最短重复抓取间隔（实际由上面的整点触发主导） |
| 连续失败处理 | 立即停 + 截图 | 命中验证后不再重试，等下一个整点窗口 |

若后续连续多日跑完都无拦截，再按“每次只放宽一个档位”的原则上调（例如 8 → 12 个产品），并回看 `crawl_pace_report.py` 的输出确认没有进入惩罚窗口。

## 14. 数据库迁移记录

| 版本 | 内容 |
| --- | --- |
| `0001_init` | 建 4 张表：`product`、`product_share`、`crawl_task`、`crawl_snapshot` |
| `0002_issuer` | 新增 `issuer` 表，`product.issuer_id` 外键 + 回填既有数据 |
| `0003_issuer_verify` | `issuer` 增加 `platform_name`、`verify_status`、`verified_at`、`is_active`、`last_crawled_at`、`note` |
| `0004_snapshot_task` | `crawl_snapshot` 增加 `task_id` + `idx_snapshot_task`，可追溯快照由哪个任务产生 |