> ⚠️ **本文件是 2026-10-17 的早期版本（59 接口）**。完整清单已扩展到 **342 接口 / 22 分类**，见：
> - `references/听云平台接口分类总表.md`（人读，含状态/读写标记）
> - `references/api_catalog.json`（机器可读，`aib_collect.catalog_index()` 直接读）
> - `references/听云平台接口全量文档_20261208.md`（含请求体模板、样本证据链、WebSocket 协议）
>
> 新增三条铁律：`jsonCondition` 必须 URL 编码 ／ `relativeTime` 决定查询窗口 ／ `frUrl` 缺失会被 302。

---

# 听云 AIB 平台数据接口全量清单（REA 逆向）

> 用途：平台全部前端数据接口的权威清单，供数据采集/报告编写直接查阅。
> 逆向日期：2026-10-17 ｜ 工具：REA（Reverse Engineer Anything）v6.5.0 ｜ 目标：wukong1.tingyun.com（基调听云 AIB）
> 证据 ID：`ev_0834cc8f32057e60964d7a8559ac840e41857061c0e6e765c4faaf2dfccec26b`（REA capture_browser_scenario，62 步全完成，336 事件 0 丢弃）
> 登录：两种方式（**方式A 标准 CAS 登录，零验证码** / 方式B 管理员代理登录，短信 2FA）见第二章
> 数据实测：2026-10-17 `ceshi_my3` 账号，59 个动态接口 49 个返回 200，详见《听云AIB平台数据接口实测报告.md》
> MCP 封装：本清单全部接口已封装为 AI 可调用的 MCP 工具（自动登录/会话保活），见 `.workbuddy/mcp/tingyun-aib/README.md`

---

## 一、逆向方法与工具链

| 项 | 值 |
|---|---|
| 工具 | REA v6.5.0（github.com/morluto/rea，npm 包 `rea-agents`，MIT） |
| 分析模式 | `capture-browser-scenario` connect 模式（连接本机 Chrome CDP 调试端口） |
| 浏览器 | Google Chrome 155，`--remote-debugging-port=9222`，专用 profile |
| 登录态 | CAS 单点登录（account.tingyun.com），测试账号 `ceshi_my3` |
| 遍历范围 | 平台左侧菜单 **30 个页面**逐一访问，每页停留 4s 等待数据加载 |
| 捕获内容 | 全部 XHR/fetch 请求的方法、URL、查询参数名、响应状态码、资源类型 |
| 归一化 | 去掉 `t=` 时间戳；`frUrl`/`path` 等动态值模板化为 `<value>`；分页路径参数模板化 |

**关键坑点（复现必看）**：
1. REA connect 模式默认阻断 Service Worker，业务流程分析页（monitor-report）内嵌 iframe 会触发策略校验失败——场景里必须配 `environment.service_workers: "allow"`。
2. `observe-web-session` 只保留导航元数据，**不捕获网络请求**；抓接口必须用 `capture-browser-scenario`（events 选 `network`）。
3. 本环境直接 goto hash 路由可达全部页面（无需点击菜单）；若用菜单点击，父菜单需先展开。

---

## 二、登录与会话机制（两种方式，复现必读）

> 平台全系产品（aib-web、report-web、rpc-admin）统一挂在 CAS（`account.tingyun.com`）下。
> 调用任何数据接口的前提是建立一个有效会话。会话有两种获取方式——**验证码只出现在方式B**。

### 2.1 方式A：标准 CAS 登录（零验证码，推荐）

**适用**：账号未开启多因子认证（预检接口返回 `data=0`，如测试账号 `ceshi_my3`）。

| 步骤 | 请求 | 要点 |
|---|---|---|
| 1 | `GET https://account.tingyun.com/cas/login?service=<服务地址>` | 从登录页 HTML 取隐藏域 `lt`、`execution` |
| 2 | `POST /cas/multifactor/checkUserAndPassword`（form：username、password、abcValue） | 返回 `{"code":0,"data":0}` = 仅需账密；`data` 非 0 则已开多因子，走不通本方式 |
| 3 | `POST /cas/login?service=<服务地址>`（form：username、password、abcValue、lt、execution、`_eventId=submit`、multifactorLogin） | **密码不是明文**：`password = sha3_512(hex_md5(明文密码))`、`abcValue = sha3_512(明文密码)`（与登录页 JS 变换一致） |
| 4 | 跟随重定向链：CAS → `service?ticket=ST-xxx` → `j_acegi_cas_security_check.do` → 应用页 | 必须逐跳跟随重定向并收集 Set-Cookie |

- **aib-web 的 service**：`https://wukong1.tingyun.com/appops/j_acegi_cas_security_check.do?loginView=casLoginTingyun`
  （不带会话请求任意 `/appops/` 接口时，302 的 Location 中即此地址）
- **登录成功标志**：Cookie 中获得 `CASTGC`（域名 `.tingyun.com`，全局 SSO 票据 TGT）——
  凭它访问任何听云应用都不再登录，**后续任何调用都不再需要验证码**
- 2026-10-17 实测：`ceshi_my3` 预检 `data=0` → 零验证码登录成功 → `/appops/user/info` 返回 `code=ceshi_my3`

### 2.2 方式B：管理员代理登录（短信 2FA）

**适用**：需要以他人身份访问数据（管理员身份进 network-web 会被拒——无产品用户类型；rpc-admin 管理端的代理操作）。

| 步骤 | 请求 | 要点 |
|---|---|---|
| 1 | 管理员标准 CAS 登录（同方式A，service 指向 `http://rpc.networkbench.com/rpc-admin/j_acegi_cas_security_check`） | 管理员 `service_appm` 同样未开多因子，**此步零验证码** |
| 2 | `GET http://rpc.networkbench.com/rpc-admin/` | 自动跳到 CAS 代理登录页（含 delegateCode 表单 + lt/execution） |
| 3 | 表单 POST 到 CAS（字段：delegateCode、password、mobileNo、username、mobileVerificationCode、lt、execution、_eventId） | **需要短信验证码（6 位，一次性）**；password 同样做 `sha3_512(hex_md5())` 变换 |
| 4 | 跟随重定向链 → 获得代理身份会话 | 代理成功后 CASTGC 切换为被代理身份，后续接口以该身份返回数据 |

- 验证码由服务端下发到管理员绑定手机号，**服务端严格校验、无法绕过**（曾实测客户端自选码/空码/错码均被拒）
- 2026-10-17 实测：用一次性验证码完成 `service_appm → eciticcfc` 代理登录，随后 `/appops/` 接口 49/59 返回 200
- 纯 HTTP 提交代理表单可能返回 500，此时需用真实浏览器（Playwright）提交同一表单（requests 直提交有 Origin/LT 校验问题）

### 2.3 会话与 Cookie 结构

| Cookie | 域名 / 路径 | 作用 |
|---|---|---|
| `CASTGC` | `.tingyun.com` / `/` | **全局 SSO 票据（TGT）**，跨应用免登录的凭据 |
| `ty_saas_cas_uid` | account.tingyun.com / `/` | CAS 侧用户标识 |
| `JSESSIONID` | account.tingyun.com / `/cas` | CAS 会话 |
| `JSESSIONID` 等 | wukong1.tingyun.com / `/appops` | 应用本地会话，数据接口实际凭它鉴权 |

> 会话可持久化（导出 Cookie 复用）；失效后重新走方式A即可，无需验证码。

### 2.4 接口调用规则（与实测报告交叉引用）

- `frUrl` 必带、POST body 两族格式、重定向链必须跟随等规则见《听云AIB平台数据接口实测报告.md》第二章
- 本清单全部接口已封装为 MCP 工具（自动登录、会话失效自动重登）：`.workbuddy/mcp/tingyun-aib/`

---

## 三、平台页面与路由全表（30 项）

| # | 一级菜单 | 子菜单 | hash 路由 |
|---|---|---|---|
| 1 | — | 概览 | `/layout-container/data-overview` |
| 2 | 数据分析 | 业务流程分析 | `/layout-container/monitor-report/monitor-trend` |
| 3 | 数据分析 | 步骤分析 | `/layout-container/monitor-step/monitor-trend` |
| 4 | 数据分析 | 网络分析 | `/layout-container/monitor-network/monitor-trend` |
| 5 | 数据分析 | 错误分析 | `/layout-container/monitor-error/monitor-trend` |
| 6 | 测试管理 | 任务管理 | `/layout-container/task-manager` |
| 7 | 测试管理 | 应用管理 | `/layout-container/app-manager` |
| 8 | 测试管理 | 用例管理 | `/layout-container/project-list` |
| 9 | 测试管理 | 资源管理 | `/layout-container/resource-manager` |
| 10 | 测试管理 | 节点组管理 | `/layout-container/node-manager` |
| 11 | 行情监控 | 任务管理 | `/layout-container/finbench/finbench-task-manager` |
| 12 | 行情监控 | 对比分析 | `/layout-container/finbench/finbench-compare` |
| 13 | 行情监控 | 数据分析 | `/layout-container/finbench/finbench-analyse` |
| 14 | 行情监控 | 数据导出 | `/layout-container/finbench/finbench-task-export` |
| 15 | 智能探测 | 任务管理 | `/layout-container/npm/npm-task-manager` |
| 16 | 智能探测 | 数据分析 | `/layout-container/npm/npm-task-analysis` |
| 17 | 警报管理 | 警报配置 | `/layout-container/alarm-watcher-list` |
| 18 | 警报管理 | 警报日志 | `/layout-container/alarm-list` |
| 19 | 警报管理 | 新版警报配置 | `/layout-container/alarm/watcher` |
| 20 | 警报管理 | 新版警报日志 | `/layout-container/alarm/logs` |
| 21 | AI幻方 | 幻方对话 | `/layout-container/aiview/ai-chat` |
| 22 | AI幻方 | 幻方页面 | `/layout-container/aiview/saved-pages` |
| 23 | AI幻方 | --拨测点次前五任务看板 | `/layout-container/aiview/saved-page/990814e004e7cbcb3c8fc8e3530a22d7` |
| 24 | AI幻方 | --拨测节点健康度看板 | `/layout-container/aiview/saved-page/0c736b12dbb86d943c21d3a8a2fe2b05` |
| 25 | AI幻方 | >>>Dashbaord-YK | `/layout-container/aiview/saved-page/5882de3d77586a811a1c223fde0663dd` |
| 26 | 报告管理 | 即时报告 | `/layout-container/report/report-manager` |
| 27 | 报告管理 | 定时报告 | `/layout-container/report/scheduled-report-list` |
| 28 | 噪点管理 | 手动噪点 | `/layout-container/noise/noise-manager` |
| 29 | 远程桌面 | 多机大屏 | `/layout-container/multi-device-list` |
| 30 | 子账号管理 | 子账号列表 | `/layout-container/subaccount/subaccount-menu-grant` |

---

## 四、接口总览

| 指标 | 数量 |
|---|---|
| 捕获网络事务（去重前） | 112 |
| 唯一接口端点 | 65 |
| 　动态数据接口（xhr/fetch） | **59** |
| 　静态资源/文件接口 | 6 |
| 覆盖页面 | 30 / 30 |
| 响应状态 | 200 × 108，500 × 4（均为 report-data/image 图片路径失效，见 §七） |

**接口基址**：`https://wukong1.tingyun.com/appops/...`

---

## 五、动态数据接口清单（59 个）

> 说明：`?` 后为查询参数（`t`=毫秒时间戳、`frUrl`=来源路由，几乎所有接口都带；分页接口页码/页长在路径中）。
> 状态列为本次遍历实测响应码；触发页面按 REA 事件接收窗口归属。

### 通用/概览（7 个）

| 方法 | 接口路径 | 查询参数 | 状态 | 触发页面 |
|---|---|---|---|---|
| POST | `/appops/condition/changed` | `?t=<value>` | 200 | 数据分析 > 业务流程分析、数据分析 > 步骤分析、数据分析 > 网络分析、数据分析 > 错误分析 |
| GET | `/appops/customError/user/list` | `?t=<value>` | 200 | 数据分析 > 业务流程分析 |
| GET | `/appops/nodeGroup/latitude/find` | `?t=<value>` | 200 | 数据分析 > 业务流程分析、数据分析 > 步骤分析、数据分析 > 网络分析、数据分析 > 错误分析 |
| POST | `/appops/report-data/overview/overview/table-json-original/single-1` | `?t=<value>` | 200 | 概览 |
| POST | `/appops/task/simple/find` | `?frUrl=<value>&t=<value>` | 200 | 数据分析 > 业务流程分析、数据分析 > 步骤分析、数据分析 > 网络分析、数据分析 > 错误分析 |
| POST | `/appops/task/simple/find` | `?t=<value>` | 200 | 报告管理 > 定时报告 |
| GET | `/appops/user/info` | `?t=<value>` | 200 | 概览 |

### 数据分析 · 业务流程分析（task）（3 个）

| 方法 | 接口路径 | 查询参数 | 状态 | 触发页面 |
|---|---|---|---|---|
| POST | `/appops/report-data/trend/task/chart-json-original/single-1` | `?t=<value>` | 200 | 数据分析 > 业务流程分析 |
| POST | `/appops/report-data/trend/task/table-json-original/single-1` | `?t=<value>` | 200 | 数据分析 > 业务流程分析 |
| POST | `/appops/report-data/trend/task/table-json-summary/single-1` | `?t=<value>` | 200 | 数据分析 > 业务流程分析 |

### 数据分析 · 步骤分析（step）（4 个）

| 方法 | 接口路径 | 查询参数 | 状态 | 触发页面 |
|---|---|---|---|---|
| POST | `/appops/report-data/dimension/step/chart-json-summary/single-1` | `?t=<value>` | 200 | 数据分析 > 步骤分析 |
| POST | `/appops/report-data/trend/step/chart-json-original/single-1` | `?t=<value>` | 200 | 数据分析 > 步骤分析 |
| POST | `/appops/report-data/trend/step/table-json-original/single-1` | `?t=<value>` | 200 | 数据分析 > 步骤分析 |
| POST | `/appops/report-data/trend/step/table-json-summary/single-1` | `?t=<value>` | 200 | 数据分析 > 步骤分析、数据分析 > 网络分析 |

### 数据分析 · 网络分析（network）（3 个）

| 方法 | 接口路径 | 查询参数 | 状态 | 触发页面 |
|---|---|---|---|---|
| POST | `/appops/report-data/trend/network/chart-json-original/single-1` | `?t=<value>` | 200 | 数据分析 > 网络分析 |
| POST | `/appops/report-data/trend/network/table-json-original/single-1` | `?t=<value>` | 200 | 数据分析 > 网络分析 |
| POST | `/appops/report-data/trend/network/table-json-summary/single-1` | `?t=<value>` | 200 | 数据分析 > 网络分析 |

### 数据分析 · 错误分析（error）（3 个）

| 方法 | 接口路径 | 查询参数 | 状态 | 触发页面 |
|---|---|---|---|---|
| POST | `/appops/report-data/trend/error/chart-json-original/single-1` | `?t=<value>` | 200 | 数据分析 > 错误分析 |
| POST | `/appops/report-data/trend/error/table-json-original/single-1` | `?t=<value>` | 200 | 数据分析 > 错误分析 |
| POST | `/appops/report-data/trend/error/table-json-summary/single-1` | `?t=<value>` | 200 | 数据分析 > 错误分析 |

### 测试管理（7 个）

| 方法 | 接口路径 | 查询参数 | 状态 | 触发页面 |
|---|---|---|---|---|
| POST | `/appops/app/list/{page}/{size}` | `?frUrl=<value>&t=<value>` | 200 | 测试管理 > 应用管理 |
| GET | `/appops/appConcise/list/distinct/{appId}` | `?frUrl=<value>&t=<value>` | 200 | 测试管理 > 资源管理 |
| GET | `/appops/appConcise/list/distinct/{appId}` | `?t=<value>` | 200 | 测试管理 > 用例管理 |
| POST | `/appops/nodeGroup/list/{page}/{size}` | `?frUrl=<value>&t=<value>` | 200 | 测试管理 > 节点组管理 |
| POST | `/appops/resource/list/{page}/{size}` | `?t=<value>` | 200 | 测试管理 > 资源管理 |
| POST | `/appops/script/list/{page}/{size}` | `?frUrl=<value>&t=<value>` | 200 | 测试管理 > 用例管理 |
| POST | `/appops/task/list/{page}/{size}` | `?frUrl=<value>&t=<value>` | 200 | 测试管理 > 任务管理 |

### 行情监控（finbench）（11 个）

| 方法 | 接口路径 | 查询参数 | 状态 | 触发页面 |
|---|---|---|---|---|
| GET | `/appops/finbench/experience/avg` | `?t=<value>` | 200 | 行情监控 > 对比分析 |
| POST | `/appops/finbench/market_data/compare_radar` | `?t=<value>` | 200 | 行情监控 > 对比分析、行情监控 > 数据分析 |
| POST | `/appops/finbench/market_data/devices` | `?t=<value>` | 200 | 行情监控 > 对比分析 |
| POST | `/appops/finbench/market_data/query` | `?t=<value>` | 200 | 行情监控 > 数据分析 |
| POST | `/appops/finbench/market_data/ranking` | `?t=<value>` | 200 | 行情监控 > 对比分析 |
| POST | `/appops/finbench/market_data/summary` | `?t=<value>` | 200 | 行情监控 > 数据分析 |
| POST | `/appops/finbench/market_data/trend` | `?t=<value>` | 200 | 行情监控 > 对比分析 |
| GET | `/appops/finbench/market_task/devices/{taskId}` | `?t=<value>` | 200 | 行情监控 > 数据分析 |
| POST | `/appops/finbench/market_task/list/{page}/{size}` | `?t=<value>` | 200 | 行情监控 > 任务管理 |
| GET | `/appops/finbench/market_task/list_all` | `?t=<value>` | 200 | 行情监控 > 对比分析、行情监控 > 数据分析、行情监控 > 数据导出、远程桌面 > 多机大屏 |
| GET | `/appops/finbench/stock_base/used_in_tasks` | `?t=<value>` | 200 | 行情监控 > 任务管理 |

### 智能探测（npm）（5 个）

| 方法 | 接口路径 | 查询参数 | 状态 | 触发页面 |
|---|---|---|---|---|
| POST | `/appops/aib-report-data/npm-chart-line-original` | `?t=<value>` | 200 | 智能探测 > 数据分析 |
| POST | `/appops/aib-report-data/npm-table-line-original` | `?t=<value>` | 200 | 智能探测 > 数据分析 |
| POST | `/appops/aib-report-data/npm-table-line-summary` | `?t=<value>` | 200 | 智能探测 > 数据分析 |
| GET | `/appops/network_task/list/single_task` | `?t=<value>` | 200 | 智能探测 > 数据分析 |
| POST | `/appops/network_task/list/{page}/{size}` | `?t=<value>` | 200 | 智能探测 > 任务管理 |

### 警报管理（5 个）

| 方法 | 接口路径 | 查询参数 | 状态 | 触发页面 |
|---|---|---|---|---|
| POST | `/appops/alarm/log/list` | `?frUrl=<value>&t=<value>` | 200 | 警报管理 > 警报日志 |
| POST | `/appops/alarmStatic/list/{page}/{size}` | `?frUrl=<value>&t=<value>` | 200 | 警报管理 > 警报配置 |
| POST | `/appops/alarmStatic/task` | `?frUrl=<value>&t=<value>` | 200 | 警报管理 > 警报配置 |
| POST | `/appops/alarmV2/list` | `?t=<value>` | 200 | 警报管理 > 新版警报配置 |
| POST | `/appops/alarmV2/log-list` | `?t=<value>` | 200 | 警报管理 > 新版警报日志 |

### AI幻方（aivision）（5 个）

| 方法 | 接口路径 | 查询参数 | 状态 | 触发页面 |
|---|---|---|---|---|
| GET | `/appops/api/ai/conversations` | `?page=0&size=50&t=<value>` | 200 | 行情监控 > 对比分析、行情监控 > 数据分析 |
| GET | `/appops/api/aivision/agent/conversations` | `?t=<value>` | 200 | AI幻方 > 幻方对话 |
| GET | `/appops/api/aivision/pages` | `?t=<value>` | 200 | AI幻方 > 幻方页面 |
| POST | `/appops/api/pages/{pageId}/agent-data` | — | 200 | AI幻方 > --拨测点次前五任务看板、AI幻方 > --拨测节点健康度看板、AI幻方 > >>>Dashbaord-YK |
| GET | `/appops/api/pages/{pageId}/agent-options` | — | 200 | AI幻方 > --拨测点次前五任务看板、AI幻方 > --拨测节点健康度看板、AI幻方 > >>>Dashbaord-YK |

### 报告管理（2 个）

| 方法 | 接口路径 | 查询参数 | 状态 | 触发页面 |
|---|---|---|---|---|
| GET | `/appops/inspection-report/list/{page}/{size}` | `?t=<value>` | 200 | 报告管理 > 定时报告 |
| POST | `/appops/report/list/{page}/{size}` | `?t=<value>` | 200 | 报告管理 > 即时报告 |

### 噪点管理（1 个）

| 方法 | 接口路径 | 查询参数 | 状态 | 触发页面 |
|---|---|---|---|---|
| POST | `/appops/noise-strategy/list` | `?t=<value>` | 200 | 噪点管理 > 手动噪点 |

### 远程桌面（2 个）

| 方法 | 接口路径 | 查询参数 | 状态 | 触发页面 |
|---|---|---|---|---|
| POST | `/appops/multi-device-cfg/list/{page}/{size}` | `?t=<value>` | 200 | 远程桌面 > 多机大屏 |
| GET | `/appops/multi-device-cfg/task/list` | `?t=<value>` | 200 | 远程桌面 > 多机大屏 |

### 子账号管理（1 个）

| 方法 | 接口路径 | 查询参数 | 状态 | 触发页面 |
|---|---|---|---|---|
| GET | `/appops/cloudManage/subaccount/list` | `?t=<value>` | 200 | 子账号管理 > 子账号列表 |

---

## 六、静态资源与文件接口（6 个）

| 方法 | 路径 | 状态 | 说明 |
|---|---|---|---|
| GET | `/appops/js/aivision-editor.js` | 200 | AI幻方页面编辑器脚本 |
| GET | `/appops/js/echarts.min.js` | 200 | 图表库（服务端托管） |
| GET | `/appops/p/0c736b12dbb86d943c21d3a8a2fe2b05` | 200 | AI幻方保存的看板页面 HTML |
| GET | `/appops/p/5882de3d77586a811a1c223fde0663dd` | 200 | AI幻方保存的看板页面 HTML |
| GET | `/appops/p/990814e004e7cbcb3c8fc8e3530a22d7` | 200 | AI幻方保存的看板页面 HTML |
| GET | `/appops/report-data/image?path=<value>` | 200, 500 | 报告/看板中的图片，`path` 为 nbfs3 存储路径 |

另观察到 3 个非 appops 图片资源（概览页图标）：`/aib-web/img/android-mis.*.png`、`/aib-web/img/ios-mis.*.png`、`/aib-web/img/ai-robot.*.png`。

---

## 七、参数规律与观察备注

### 7.1 通用查询参数

| 参数 | 规律 |
|---|---|
| `t` | 毫秒时间戳，前端防缓存，几乎每个接口都带 |
| `frUrl` | 来源页面路由（URL 编码后的当前 hash），列表类接口必带，缺失时部分接口返回非 JSON |
| `page`/`size` | AI幻方对话列表分页（`api/ai/conversations?page=0&size=50`） |
| `path` | `report-data/image` 的 nbfs3 图片路径 |

### 7.2 路径参数（模板）

| 模式 | 实例 |
|---|---|
| `/list/{page}/{size}` | `task/list/1/20`、`app/list/1/20`、`nodeGroup/list/1/20`、`resource/list/1/20`、`script/list/1/20`、`report/list/1/10`、`alarmStatic/list/1/10`、`multi-device-cfg/list/1/10`、`network_task/list/1/10`、`finbench/market_task/list/1/10`、`inspection-report/list/1/10` |
| `/list/distinct/{appId}` | `appConcise/list/distinct/0` |
| `/market_task/devices/{taskId}` | `finbench/market_task/devices/21` |
| `/pages/{pageId}/...` | AI幻方看板 `api/pages/<32位hex>/agent-data`、`agent-options` |

### 7.3 报告主体数据接口（trend 系列）

```
POST /appops/report-data/trend/{kind}/{form}/single-1
  kind ∈ task | step | network | error
  form ∈ chart-json-original | table-json-original | table-json-summary
  Content-Type: application/x-www-form-urlencoded
  Body: jsonCondition=<URL编码JSON>（beginTime/endTime/timeMode/indicators/dimensions/tasks…）
```

`currentMenu` 浏览器实测值：**task=1**（业务流程分析页默认即发 trend/task、menu=1；传 2-1 返回同样数据）、step=2-2、error=2-3、network=2-5。
完整 jsonCondition 模板（浏览器抓包获得，含 charts/dimensions/menus/timeGranularity 等全字段）见
`.workbuddy/mcp/tingyun-aib/trend_template.json`；`tasks[].stepIndexList` 传 `[]` 表示不限步骤。

### 7.4 警报接口两套并存

| 套系 | 接口 | 页面 | 备注 |
|---|---|---|---|
| 新版（推荐） | `alarmV2/list`、`alarmV2/log-list` | 新版警报配置/日志 | 报告数据以此为准 |
| 旧版 | `alarmStatic/list/1/10`、`alarmStatic/task`、`alarm/log/list` | 警报配置/警报日志 | 仍可用，旧版列表接口 |

### 7.5 实测 500 错误

`GET /appops/report-data/image?path=nbfs3://…` 共 4 次 500（业务流程分析/步骤分析页的报告缩略图），系图片存储路径失效，不影响数据接口。

---

## 八、复现方法（REA 场景）

```bash
# 1. 安装
cd <node workspace> && npm install rea-agents

# 2. 启动调试浏览器（专用 profile）
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  --remote-debugging-port=9222 --user-data-dir=<profile目录> about:blank

# 3. Playwright 连接 CDP 登录（CAS 页填 #username/#password），保持浏览器开着

# 4. 列出目标
rea list-browser-targets http://127.0.0.1:9222 --allowed-origins https://wukong1.tingyun.com

# 5. 跑场景（30 路由 goto + 等待，events 选 network，service_workers 必须 allow）
rea capture-browser-scenario scenario.json --format json > result.json
```
场景 JSON 骨架见 `.workbuddy/tmp/rea_scenario.json`；解析后的机器可读清单见 `.workbuddy/tmp/api_inventory.json`。

---
*本清单由 REA 被动观察生成，仅覆盖遍历期间前端实际发起的请求；页面内进一步交互（如切换任务、改时间范围、翻页）会触发同族接口的更多参数组合。*
## 附录：单样本（Detailed Sample）接口 —— 2026-12-07 从 app.js 逆向补充

单样本详情页路由：`/single-sample2/{taskUID}/{beginTime}/{endTime}/{taskType}`（beginTime/endTime 为毫秒，通常取样本 st ± 18e5 即 ±30 分钟）。

**数据接口**（GET，返回 data 含 steps / networkWaterfall / networkSummary / deviceInfo / videoUrl / testCase 等完整单样本内容）：
```
GET /appops/report-data/scatterSample/scatterSample/chart-json-original/single-{taskType}?taskUID=<UID>&beginTime=<ms>&endTime=<ms>&t=<ts>
```

**taskUID 的来源（关键难点）**：趋势 chart/table 数据里**不含** taskUID。已知可拿到 taskUID 的路径：
- 警报日志表 `/appops/alarmV2/log-table/{id}` 的 tableRow 含 taskUID（前提：该任务配置了警报）；
- 平台前端「业务流程分析」点趋势图的失败点跳 scatter 页，散点数据点的 `value[2]` 即 taskUID（该 scatter 数据接口尚未捕获，需在浏览器里点开样本时抓包）；
- 单样本 URL 本身（用户从平台复制的链接）里第 1 段就是 taskUID。

**配套接口**（均在 app.js 中发现，参数未完全验证）：
`/appops/aib-report-data/scatter-sample-{error-collect|network-all|network-waterfall|step-collect|step-logs|task-collect|white-detail|performance-series}`、
`/appops/aib-report-data/scatter-sample-npm-{detail|detailsPageable|mount}`、
`POST /appops/recorder/simpleSampleScatter`（快速验证数据，fileType）。

**结论**：仅凭 skill 当前采集的趋势数据无法反推 taskUID；要读取具体失败样本，需用户提供单样本链接，或后续补做浏览器抓包捕获 scatter 接口。

### 单样本两步技能设计（2026-12-07，第 1 步入口待补）

用户需求：把「分析单样本」做成采集技能两步：①获取失败样本的 taskUID；②按 UID 读单样本内容。

**第 2 步（已确认可用）**：拿到 taskUID 后——
```
GET /appops/report-data/scatterSample/scatterSample/chart-json-original/single-1?taskUID=<UID>&beginTime=<st±1800000>&endTime=<et±1800000>&t=<ts>
```
返回 data 含 steps / networkWaterfall / networkSummary / deviceInfo / videoUrl / testCase，可直接做超时归因。同系列明细接口：
- `POST /appops/aib-report-data/scatter-sample-error-collect` {taskUID,st,et}
- `POST /appops/aib-report-data/scatter-sample-step-collect` {taskUID,st,et}
- `POST /appops/aib-report-data/scatter-sample-step-logs` {taskUID,st,et}
- `POST /appops/aib-report-data/scatter-sample-network-waterfall` {taskUID,st,et}
- `POST /appops/aib-report-data/scatter-sample-network-all` {taskUID,st,et}
- `POST /appops/aib-report-data/scatter-sample-performance-series` {taskUID,st,et}
（注意：post_json 的 BASE 已是 /appops，传相对路径 `aib-report-data/xxx`；鉴权Bad用 taskUID 而非 taskID，传 taskID 返回 500。）

**第 1 步（卡点，待补）**：趋势 chart/table 的失败点只有 taskID + st/et，不含 taskUID；`alarmV2/log-table/{id}` 有 taskUID 但需任务配了警报。scatter 页面 URL：
`https://wukong1.tingyun.com/aib-web#/layout-container/monitor-report/monitor-scatter`
用户确认该页面能列出所有单样本并拿到 uid。需在浏览器里打开该页并抓包，找到「按 taskID + 时间范围列出样本（含 taskUID）」的接口——散点图数据点 `value[2]` 即 taskUID（见 app.js `handleClickPoint`：`/single-sample2/{value[2]}/...`）。浏览器抓包后补此接口即可闭环。

**已知失败尝试（勿重复）**：scatter-sample-task-collect / error-collect 传 taskID 或伪造 taskUID 均 500；scatterSample chart 传 taskID 返回 status=200 但 data=null。

### 单样本第 1 步：散点图接口（2026-12-07 用户提供并实测打通）

```
POST /appops/report-data/scatter/task/chart-json-original/single-1     状态图：data 按颜色分组，点=[st, ut, taskUID, tooltip]
POST /appops/report-data/scatter/task/table-json-table/single-1        全样本表：data.tableRow（含 taskUID/errName/statusReason）
```
form: `jsonCondition=<JSON>`。cond 关键字段：`currentChart=scatter, currentMenu=2-1, currentIndicator=ut, tasks=[{taskID, allStepIndexList, keyStepIndexList, stepIndexList:[]}], beginTime/endTime(ms), tableField{currentPageIndex,sizePerPage}`。完整模板见 `scripts/aib_sample.py` 的 `SCATTER_COND`。

颜色语义：`#5AD8A6` 正常 / `#945FB9,#9270CA` 紫=有过程错误但成功 / `#F6BD16` 黄=超时 / `#E8684A,#C0392B` 红=崩溃或失败。

### 单样本第 2 步：详情接口（实测打通）

```
POST /appops/aib-report-data/scatter-sample-{task|error|step|network-all|network-waterfall|performance-series}-collect
body: {taskUID: <uid>, st: <样本st-1800000>, et: <样本st+1800000>}
```
返回：task=概览(appVersion/device/performanceInfo)、error=错误分析(timeout/stepLongTime/requestError/slowRequest 各含 errorAnalysis.description 与请求明细)、step=步骤、network-all=网络汇总、waterfall=瀑布图、performance-series=性能序列。
单样本 URL：`https://wukong1.tingyun.com/aib-web#/single-sample2/{uid}/{st-1800000}/{st+1800000}/1`。

**这两步已在 adidas 8439 超时样本上跑通**（5 个超时 uid 全部拿到，超时样本归因：步骤3「清空购物袋」等待超时，网络延时13ms/丢包0%，无慢请求 → 非网络传输问题）。此前"taskUID 无法从趋势反推"的结论作废——用散点图接口即可。
