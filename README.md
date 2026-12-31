# 银行理财产品查询

本地部署的小型系统：用 Python 爬虫采集**中国理财网信息披露平台**（<https://xinxipilu.chinawealth.com.cn/>）**公开披露页面**的银行理财产品信息，存入本地 MySQL 8，并提供 Vue3 网站做筛选、排序、详情查看与爬虫任务管理。

> **合规声明（务必先读）**
> 1. 仅采集公开披露页面，不登录、不破解接口加密/签名、不绕过验证码或任何反爬机制。
> 2. 请求限速 1–2 请求/秒（服务端强制夹在 0.5–2.0），失败指数退避；命中验证码 / 人机验证（点选、滑块）/ 403 / 429 / 访问频繁提示时**立即停止任务、截图存证并记录原因**，不做任何自动通过或绕过。
> 3. 页面未披露的字段一律写入 `NULL`（界面留空），不编造、不插值、不用同类产品推断。
> 4. 数据仅用于本地个人研究，不对外提供公开 API 或数据下载服务。
> 5. 所有页面均展示数据来源与最后抓取时间，并标注“业绩比较基准不是预期收益率，不构成收益承诺”。
> 6. **本工具不提供投资建议。**“业绩比较基准中值排序”不是实际收益，也不代表未来表现。

---

## 1. 功能范围

- **爬虫**：按发行机构抓列表页 → 按登记编码抓详情页 → 入库；支持单机构全量/增量、多机构轮询（SWEEP）、抓前校验机构名称、原始快照留存。
- **数据**：产品级信息（名称/登记编码/产品代码/发行机构/风险等级/投资性质/运作模式/期限类型/状态/起止日期）+ 份额级业绩比较基准（原文/上下限/中值/测算依据）。
- **网站**：`/login` 登录 / 注册、`/products` 列表（筛选 + 排序 + 分页）、`/products/{prodRegCode}` 详情、`/crawl` 爬虫任务（默认任务列表，点「全部执行记录」切换为执行明细，可返回）。
- **定时任务**：`scheduled_job` 表存计划，页面可新增/编辑/启停/删除/立即执行，支持“每天指定整点”与“按间隔小时”两种频率；每次触发都会生成一条 `crawl_task` 并关联来源。
- **访问控制**：账号存 `app_user` 表（密码 scrypt 哈希），登录页可自助注册；未登录只能看到登录页，`/api/*` 返回 `401`。
- **不包含（V2）**：实际净值、年化收益、最大回撤。需要时另建 `product_metric` 表并明确数据来源与频率，本期不编造。

## 2. 技术栈

| 层 | 技术 |
| --- | --- |
| 后端 | Python 3.11+、FastAPI、SQLAlchemy 2.0（async）、MySQL 8、APScheduler |
| 爬虫 | Playwright（Chromium，可复用本机 Chrome/Edge）+ 标签驱动解析 + 原始 JSON 快照 |
| 前端 | Vue 3 + Vite + Element Plus |

## 3. 目录结构

```
bank-product/
├─ README.md
├─ .env.example                     # 环境变量样例（真实 .env 放在仓库根或 backend/，不入仓）
├─ docker-compose.yml               # 内网自托管：mysql + backend（前端产物由后端托管）
├─ scripts/bank_wealth.sql          # 建表 SQL（Navicat 导出快照，可选：也可让程序自动建表）
├─ backend/
│  ├─ Dockerfile                    # 基于 Playwright 镜像（自带 Chromium），多阶段构建前端
│  ├─ deploy/entrypoint.sh          # 等库 → 建表 + 机构种子 → 启动 uvicorn
│  ├─ requirements.txt
│  ├─ scripts/inspect_page.py       # 只读的页面结构校准工具
│  ├─ scripts/seed_issuers.py       # 空库写入默认发行机构（调度对象）
│  ├─ scripts/manage_user.py        # 登录账号维护：list/add/reset-password/disable/enable
│  ├─ tests/test_parser.py          # 解析器用例（无需 pytest）
│  └─ app/
│     ├─ main.py                    # FastAPI 装配、异常、CORS、会话、鉴权、前端静态托管
│     ├─ core/                      # 配置、日志、异常、限速器、合规文案、登录鉴权、密码哈希
│     ├─ db/                        # 异步引擎与会话、建表（启动时幂等 create_all）
│     ├─ models/                    # issuer / product / product_share / crawl_task / crawl_snapshot / app_user
│     ├─ schemas/                   # 请求模型
│     ├─ api/routes/                # auth / products / crawl / meta / health
│     ├─ services/                  # 查询、筛选项、任务队列与调度
│     ├─ crawler/                   # 浏览器会话、列表页、详情页、解析、入库、任务编排
│     └─ scheduler/jobs.py          # 定时多机构轮询（默认关闭）
└─ frontend/
   ├─ vite.config.js                # dev 代理 /api → 127.0.0.1:8000
   └─ src/
      ├─ views/                     # Login / ProductList / ProductDetail / ScheduledJobs（任务列表 + 执行明细视图）
      ├─ components/                # DataCell（空值留空）、DisclaimerBar（页脚合规提示）
      └─ api/                       # axios 封装（401 统一跳登录）
```

## 4. 数据库

7 张表（MySQL 8，`utf8mb4`）：

| 表 | 说明 | 关键点 |
| --- | --- | --- |
| `issuer` | 发行机构 | `name` 唯一；`platform_name` 平台披露主体；`verify_status`（UNVERIFIED/OK/NO_DATA/MISMATCH）、`verified_at`、`is_active`、`last_crawled_at`、`note` |
| `product` | 产品级信息 | 主键 `product_reg_code`；`issuer_id` 外键关联 `issuer`，`issuer` 保留机构全称冗余文本；索引 `issuer`、`issuer_id`、`risk_level`、`investment_type`、`status` |
| `product_share` | 份额级业绩比较基准 | 唯一键 `(product_reg_code, share_code)`；`benchmark_text` 原文 + `benchmark_low/high/mid` 数值；索引 `benchmark_mid` |
| `crawl_task` | 抓取任务 | `PENDING/RUNNING/SUCCESS/PARTIAL/FAILED` + `started_at`、`finished_at`、`total/success/fail_count`、`error_msg`；`scheduled_job_id` 指向来源定时任务（手动触发为空） |
| `scheduled_job` | 定时任务 | `name` 唯一；`task_type`/`issuer`/`filters_json` 描述抓什么；`cron_hours`（如 `2,14`）或 `interval_hours` 描述频率；`enabled` 启停；`last_task_id`、`last_run_at` 记录最近一次执行 |
| `crawl_snapshot` | 原始快照 | 每次抓取的页面结构 JSON（表格/键值/文本块/正文）；`task_id` 记录由哪个任务产生，便于按任务回溯 |
| `app_user` | 登录账号 | `username` 唯一；`password_hash` 存 scrypt 哈希（不存明文）；`is_active` 停用后不可登录；`last_login_at` 记录最近登录 |

初始化：**启动时自动建表**（`Base.metadata.create_all`，缺表就建、已有表不动，不记录任何版本号）。

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
# 启动日志出现“数据库表检查完成”即建表成功
```

也可以先手工执行建表 SQL（内容与程序一致）：`mysql -u root -p < scripts/bank_wealth.sql`。

> 因为不做版本管理，**模型新增字段不会自动改已有表**：加列/改列需手工 `ALTER TABLE`，或删库重建后重新抓取。

## 5. 快速开始

### 5.1 准备环境

- Python 3.11+、Node 18+、MySQL 8（本地）
- `.env` 固定放在 `backend/`（后端与 `scripts/*.py` 都从该目录读取，已在 `.gitignore`）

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
| `AUTH_ENABLED` | 应用内登录开关（内网私用）；开启后除登录/注册接口与健康检查外全部需要登录 |
| `AUTH_ALLOW_REGISTER` | 是否开放登录页自助注册（默认 `true`；关掉后只能用 `scripts/manage_user.py` 建号） |
| `AUTH_USERNAME` / `AUTH_PASSWORD` | **仅兜底用**：`app_user` 表为空时启动会自动创建该管理员（密码需 ≥6 位）；日常注册/登录不依赖这两个变量 |
| `AUTH_SESSION_SECRET` / `AUTH_SESSION_MAX_AGE_HOURS` / `AUTH_COOKIE_SECURE` | 会话签名密钥（留空则每次启动随机生成）、会话有效期（小时）、Cookie 是否仅 HTTPS |
| `ENABLE_SCHEDULER` | 定时调度总开关。`false` 时不会自动触发，但 `/crawl` 页面仍可手动「执行」；`true` 时按 `scheduled_job` 表自动触发 |
| `SCHEDULER_INTERVAL_HOURS` / `SCHEDULER_ISSUERS_PER_TICK` / `SCHEDULER_MAX_PRODUCTS` / `SCHEDULER_HOURS` | 旧版内置轮询参数，仅用于历史参考；现在频率在页面 `/crawl` 的定时任务里维护 |

### 5.3 启动

启动不涉及任何账号密码参数，账号在站点登录页注册/登录。

```powershell
# 后端（API + 前端托管，单端口）
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
# 健康检查 /api/health，接口文档 /docs（需登录后访问）

# 前端（开发模式，热更新）
cd frontend
npm install
npm run dev        # http://127.0.0.1:5173，/api 已代理到 8000

# 前端（生产构建，由后端托管）
npm run build      # 产物落在 frontend/dist，之后只需跑后端即可
```

首次使用：浏览器打开站点 → 自动跳转 `/login` → 切到「注册」创建账号 → 回到「登录」用刚注册的账号登录。

账号说明：

- 账号存放在 `app_user` 表，密码只存 scrypt 哈希，`AUTH_ENABLED=false` 可整体关掉登录（仅限本机调试）。
- 自助注册受 `AUTH_ALLOW_REGISTER` 控制；设为 `false` 后只能在服务器上用脚本创建账号：

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\manage_user.py list
.\.venv\Scripts\python.exe scripts\manage_user.py add <用户名> <密码> [展示名]
.\.venv\Scripts\python.exe scripts\manage_user.py reset-password <用户名> <新密码>
.\.venv\Scripts\python.exe scripts\manage_user.py disable|enable <用户名>
```

- 若 `app_user` 表为空，启动时还会用 `AUTH_USERNAME` / `AUTH_PASSWORD` 兜底创建一个管理员，便于自动化部署后先登录；正常注册流程下这两个变量无需关心。

### 5.4 内网自托管（Docker Compose）

单机常驻部署：MySQL + FastAPI + Playwright 抓取在同一个 Compose 里，前端产物由后端托管，只开一个端口。

```powershell
# 1) 准备配置（同目录 .env 会被 compose 读取）
Copy-Item .env.example .env
# 必改：MYSQL_ROOT_PASSWORD、AUTH_SESSION_SECRET
# 内网其他机器要访问就把 BIND_HOST 改成 0.0.0.0（或本机内网 IP）

# 2) 构建并启动（首次会拉取带 Chromium 的 Playwright 镜像，体积较大）
docker compose up -d --build
docker compose logs -f backend     # 观察建表、机构种子与启动日志

# 3) 访问 http://<内网IP>:8000 → 注册账号 → 登录，即可查看列表/触发抓取
```

容器启动顺序由 [entrypoint.sh](backend/deploy/entrypoint.sh) 固定：等库就绪 → 建表 + `seed_issuers.py` 写入默认机构（空库必需）→ 启动 uvicorn。

要点：

- **只跑一个副本**：抓取队列与调度器都在进程内，多副本会重复抓取。
- **挂卷**：`backend/data`（快照）与 `backend/logs` 落在宿主机，重建容器不丢。
- **首次数据**：空库启动后由 `/crawl` 里的定时任务（预置 4 条，默认 2:05 / 6:05 / 8:05 / 10:05 / 14:05）低频慢慢抓；也可以点单条任务的「执行」，或进「全部执行记录」手动触发 `FULL`/`SWEEP`。
- 想用域名访问：可在前面加 Caddy/nginx 反代到 `8000`，并把 `AUTH_COOKIE_SECURE=true`（配 HTTPS）和 `CORS_ORIGINS` 改成对应地址。

## 6. 爬虫使用

### 6.1 任务类型

| 类型 | 行为 |
| --- | --- |
| `LIST_DETAIL` | 只抓列表页（先验证页面结构、机构名称是否正确） |
| `FULL` | 列表 + 详情全量覆盖，**不做时间窗跳过**（补数据用这个） |
| `INCREMENT` | 列表 + 详情，跳过 `CRAWL_INCREMENTAL_HOURS` 内已抓取的产品；整页都新近则停止翻页 |
| `SWEEP` | 按 `issuer` 表轮询多个机构：最久未抓优先、机构间冷却、抓前校验披露主体；同一机构需间隔 `CRAWL_ISSUER_INTERVAL_HOURS`（默认 24h）才会再次入选 |

### 6.2 定时任务（`/crawl`，库表 `scheduled_job`）

页面 `/crawl` 是定时任务列表，表里预置 4 条（时间错峰，避免串行队列互相等待）：

| 名称 | 类型 | 机构 | 频率 |
| --- | --- | --- | --- |
| 多机构轮询 | SWEEP | 全部（issuer 表驱动） | 每天 2:05 / 14:05 |
| 招银理财-增量 | INCREMENT | 招银理财有限责任公司 | 每天 6:05 |
| 杭银理财-增量 | INCREMENT | 杭银理财有限责任公司 | 每天 8:05 |
| 浙银理财-增量 | INCREMENT | 浙银理财有限责任公司 | 每天 10:05 |

行内操作：

- **启用开关**：停用后不再自动触发，历史记录保留；
- **执行**：立即入队跑一次（等同于手动触发，会关联该定时任务）；
- **详情**：查看类型、机构、频率、过滤条件、下次/最近执行；
- **执行记录**：只看这条定时任务产生的 `crawl_task`（分页）；
- **编辑 / 删除**：改频率、机构、过滤条件或整条删除；保存后调度**自动重排，无需重启**。

补充说明：

- 频率两种写法：`cron_hours`（如 `2,14` → 每天 2:05、14:05）或 `interval_hours`（每 N 小时）；
- 预置的默认值：SWEEP 单次 1 家机构、8 个产品；其余增量任务 3 页、8 个产品，可按需在页面调整；
- `ENABLE_SCHEDULER=false` 时页面顶部会提示“定时调度未启用”，此时不会自动触发，但「执行」仍可用；
- 所有执行记录（手动 + 定时）都在 `/crawl` 右上角「全部执行记录」里，`来源` 列标注 `定时 #id` 或 `手动`。

### 6.3 手动触发接口

页面：<http://127.0.0.1:8000/crawl> 点右上角「全部执行记录」进入明细视图（发行机构、任务类型、风险等级/投资性质过滤、页数上限、产品数上限；SWEEP 额外有机构数上限），单条任务也可在行内直接「执行」。

接口：

```powershell
# 单机构小批量（推荐先这样验证）
$p = @{ issuer='浙银理财有限责任公司'; task_type='FULL'; filters=@{ risk_level='R2'; max_pages=1; max_products=5 } } | ConvertTo-Json -Depth 5
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/crawl/tasks -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($p))

# 多机构轮询（SWEEP，issuer 可留空）
$p = @{ task_type='SWEEP'; filters=@{ risk_level='R2'; max_issuers=2; max_pages=1; max_products=3 } } | ConvertTo-Json -Depth 5
```

### 6.4 发行机构（issuer 表）

- 下拉项与轮询对象都来自 `issuer` 表；名称必须是**平台的披露主体全称**。
- 典型坑：招商银行的产品披露在「招银理财有限责任公司」名下；用「招商银行股份有限公司」查不到任何产品。
- `SWEEP` 会先做 1 次列表请求校验：有结果 → `verify_status=OK` 并复用该页继续抓；连续两次无结果 → `NO_DATA`（写备注、后续跳过），不再反复空跑。
- 新机构：向 `issuer` 插一行（`is_active=1`）即可，无需改代码。

### 6.5 缺基准怎么补

- 只有**进过详情页**的产品才有份额级基准；只跑过 `LIST_DETAIL` 的产品不会有。
- 补齐用 `FULL` 小批量（`INCREMENT` 会跳过 24h 内抓过的产品）：`max_products` 设 5–10，跑完隔几分钟再跑下一批。
- 基准原文为公式/指数挂钩（如 `30%×活期利率+70%×中债指数收益率`）时，`low/high/mid` 一律 `NULL`（公式里的百分数是权重，不是基准水平），只保留原文。
- 「待售」产品详情页常为“暂无数据”，等其进入募集/存续后重抓才有基准。

## 7. API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/auth/register` | `{username,password,display_name?}` 自助注册 → `201`；用户名重复 `409`，未开放注册 `403` |
| POST | `/api/auth/login` | `{username,password}` 校验 `app_user` 表 → 写入会话 Cookie；失败 `401` |
| POST | `/api/auth/logout` | 清除会话 |
| GET | `/api/auth/me` | 当前登录状态（`authenticated` / `username` / `display_name` / `auth_enabled`） |
| GET | `/api/products` | `issuer`、`risk_level`、`investment_type`、`term_type`、`status`、`keyword`、`sort`、`page`、`page_size`（≤100） |
| GET | `/api/products/{product_reg_code}` | 产品 + 全部份额 + 最近详情快照 + 来源与时间 |
| POST | `/api/crawl/tasks` | `issuer`（SWEEP 可空）、`task_type`、`filters{risk_level,investment_type,max_pages,max_products,max_issuers}` → `202 {task_id,status}`；已有进行中任务 → `409` |
| GET | `/api/crawl/tasks` | 任务列表（分页） |
| GET | `/api/crawl/tasks/{id}` | 任务状态与统计 |
| GET | `/api/meta/filters` | 发行机构/风险等级/投资性质/期限类型/状态去重值 + 排序项 + 合规提示文案 |
| GET | `/api/scheduled-jobs` | 定时任务列表（含 `schedule_text`、`next_run_at`、`last_run_at`、`last_run_status`、`scheduler_enabled`） |
| POST | `/api/scheduled-jobs` | 新增定时任务 → `201`；名称重复 `409`，非 SWEEP 缺机构 `422` |
| GET | `/api/scheduled-jobs/{id}` | 定时任务详情 |
| PATCH | `/api/scheduled-jobs/{id}` | 修改（含启停 `enabled`、频率 `cron_hours`/`interval_hours`），保存后自动重排调度 |
| DELETE | `/api/scheduled-jobs/{id}` | 删除 → `204`（历史执行记录保留） |
| POST | `/api/scheduled-jobs/{id}/run` | 立即执行一次 → `202 {task_id}`；已有进行中任务 `409` |
| GET | `/api/scheduled-jobs/{id}/runs` | 该定时任务的执行记录（分页） |
| GET | `/api/health` | 服务与数据库健康检查（免登录） |

> 开启 `AUTH_ENABLED=true` 后，除 `/api/auth/*` 与 `/api/health` 外全部接口（含 `/docs`、`/openapi.json`）都需要登录会话，未登录返回 `401 {code:"UNAUTHORIZED"}`。
> `status` 筛选按**当前时间与起止日期**推算：`待售`（起始日期在今天之后）、`存续`（已起始且未结束/无结束日期）、`已结束`（结束日期早于今天）；库里的 `status` 列只是抓取时刻的瞬时值，不参与筛选。
> 产品列表默认按 `待售` 过滤，清空状态筛选项即查看全部；起始/结束日期都为空的产品无法推算状态，任何状态筛选都不会命中。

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

1. **未登录拦截**：未登录访问 `/products` 自动跳 `/login`；直接请求 `/api/products` 返回 `401 UNAUTHORIZED`；`/api/health` 仍返回 `200`。
2. **注册并登录**：登录页切到「注册」创建账号（用户名 3-32 位、密码 ≥6 位）→ 回到「登录」用该账号登录 → 进入产品列表，右上角显示展示名与「退出登录」。
3. **抓取入库**：在 `/crawl` 点「全部执行记录」→「手动触发」，填 `浙银理财有限责任公司`、`FULL`、风险 `R2`、页数上限 1、产品数上限 5 → 任务变为 `SUCCESS/PARTIAL`，`product` 有数据。
   `SELECT COUNT(*) FROM product WHERE issuer='浙银理财有限责任公司';`
4. **详情多份额**：进入任一产品详情 → 展示基本信息、份额表（份额代码/原文/中值/测算依据）、来源 URL、最后抓取时间。
   `SELECT share_code, benchmark_low, benchmark_high, benchmark_mid FROM product_share WHERE product_reg_code='<编码>';`
5. **排序与提示**：`/products` 选“业绩比较基准中值 从高到低（非实际收益）”→ 中值降序、空值集中在最后；排序处有“非实际收益”说明，页脚有数据来源与免责声明。
6. **缺失不编造**：`product_code`、`benchmark_mid` 等未披露字段在库中为 `NULL`，页面留空（不填“未披露”字样）。
7. **任务可追踪**：`GET /api/crawl/tasks/{id}` 含 `started_at`、`finished_at`、`success_count`、`fail_count`、`error_msg`。
8. **定时任务页**：`/crawl` 默认显示任务列表 4 条预置任务；关掉某条开关后刷新仍为停用；点「执行记录」只显示该任务产生的记录。
9. **执行明细视图**：点右上角「全部执行记录」同页切换（URL 仍是 `/crawl`）并出现「返回任务列表」；`来源` 列为 `定时 #id` 或 `手动`。
11. **合规自检**：全局搜索无 `sign/encrypt/decrypt/captcha/verify` 相关破解逻辑；命中站点限制时任务 `FAILED` 且提示“未尝试绕过”。

## 11. 测试与自检

解析器用例（8 个，覆盖区间/单值/公式/无法解析/缺失不覆盖）：

```powershell
cd backend
.\.venv\Scripts\python.exe -m tests.test_parser
```

其余为手工自检项，逐条对照即可：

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
| 打开站点只看到登录页 | 未登录或会话过期（默认 12 小时，`AUTH_SESSION_MAX_AGE_HOURS`）；注册/登录后即可访问 |
| 忘记密码 / 需要新建账号 | `cd backend` 后 `.\.venv\Scripts\python.exe scripts\manage_user.py reset-password <用户名> <新密码>`；新建用 `add`，停用用 `disable` |
| 登录页没有「注册」页签 | `AUTH_ALLOW_REGISTER=false`，改回 `true` 重启，或直接用 `manage_user.py add` 建号 |
| 列表页解析到 0 行 | 该机构名称不是平台披露主体（如“招商银行股份有限公司”）；或站点频率限制返回空结果页 → 间隔一段时间、降低速率、缩小批量再试 |
| 出现「请完成安全验证」点选/滑块 | 属人机验证。程序识别到即停止任务，`error_msg` 标明命中的提示词，并把现场截图存到 `data/snapshots/blocked/`。**不做自动通过**；请隔更久再跑、进一步缩小批量，或改为人工访问 |
| 详情页基准为空 | 该产品未进过详情、或页面本身“暂无数据”、或是公式类基准（见 §6.4） |
| 抓取中途任务失败 | 查看 `error_msg` 与 `crawl_snapshot`；命中访问限制属预期行为，不做绕过 |
| 浏览器启动失败 | 用 `CRAWL_BROWSER_CHANNEL=chrome/msedge` 复用本机浏览器，或重新 `playwright install chromium` |
| 前端页面打不开 | 开发模式需 `npm run dev`（5173）；单端口模式需先 `npm run build` 生成 `frontend/dist` |
| 启动报 `Table 'xxx' doesn't exist` | 应用启动会自动建表；若数据库账号无 DDL 权限，先手工执行 `mysql -u root -p < scripts/bank_wealth.sql` |

## 13. 已知限制

- 站点对访问频率敏感，连续较快访问会返回**空结果页**（非 403）；能稳定跑的量级取决于速率与冷却，建议 `0.5 req/s` + 小批量。
- 仅为单机构/多机构顺序抓取，无分布式并发（也是合规要求）。
- 任务为单进程内存队列，服务重启会中断进行中任务（已做状态自愈，不会悬挂）。
- 仅覆盖公开披露字段；净值、年化收益、最大回撤属 V2。
- 不做数据库版本管理：启动只建缺失的表，**模型加列不会自动同步到已有库**，需手工 `ALTER TABLE`。
- 若站点反爬升级（登录、验证码、加密接口），本项目**停止采集**，改用人工导出或合规数据源。

