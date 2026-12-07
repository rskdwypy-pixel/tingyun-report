# 听云 AIB 平台数据采集与交付报告编写经验文档

> 用途：后续为任意客户编写「监控阶段性交付报告」时，直接复用本文档的采集方法、接口清单、指标口径与报告结构。
> 首次沉淀：2026-10-13（客户：某客户小程序监控项目）

---

## 一、平台与登录

| 项目 | 值 |
|---|---|
| 平台 | 基调听云 AIB（应用性能监控/前端监控） |
| 入口 | `https://wukong1.tingyun.com/aib-web#/` |
| 鉴权 | 跳转至 `account.tingyun.com/cas/login`（CAS 单点登录） |
| 会话复用 | 登录后 `storage_state` 存为 JSON，后续用 `new_context(storage_state=...)` 直接复用 |
| 数据接口前缀 | `https://wukong1.tingyun.com/appops/...` |

### 关键坑点
1. **登录页在 CAS 域**，需填 `input[name=username]` / `input[name=password]`，登录成功后跳回 `#/layout-container/data-overview`。
2. **SPA hash 路由不可猜**：直接访问 `#/layout-container/xxx` 会静默回落到概览页。必须**点击左侧菜单**进入。
3. **父级菜单是折叠的**：需先点父级（如"数据分析"）展开，再点子级（如"步骤分析"）。
4. **本地已有 Google Chrome**，用 `p.chromium.launch(channel="chrome")` 可复用系统浏览器，无需下载 Chromium（agent-browser 的 Chromium 下载在本环境常因网络超时失败）。

---

## 二、菜单结构与路由对照

| 一级菜单 | 子菜单 | hash 路由 |
|---|---|---|
| 概览 | — | `#/layout-container/data-overview` |
| 数据分析 | 业务流程分析（=**任务分析**） | `#/layout-container/monitor-report/monitor-trend` |
| 数据分析 | **步骤分析** | `#/layout-container/monitor-step/monitor-trend` |
| 数据分析 | 网络分析 | `#/layout-container/monitor-network/monitor-trend` |
| 数据分析 | 错误分析 | `#/layout-container/monitor-error/monitor-trend` |
| 测试管理 | 任务管理 / 应用管理 / 用例管理 / 资源管理 / 节点组管理 | `#/layout-container/task-manager` 等 |
| 智能探测 | 任务管理 | — |
| 警报管理 | 警报配置（旧） | `#/layout-container/alarm-watcher-list` |
| 警报管理 | 警报日志（旧） | `#/layout-container/alarm-list` |
| 警报管理 | **新版警报配置** | `#/layout-container/alarm/watcher` |
| 警报管理 | **新版警报日志** | `#/layout-container/alarm/logs` |
| 报告管理 | 即时报告 / 定时报告 | `#/layout-container/report/report-manager` |
| 噪点管理 | 手动噪点 | `#/layout-container/noise/noise-manager` |

> **报告数据一律以「新版警报配置/日志」（alarmV2）为准**，旧版 alarmStatic 在本环境返回空列表。

---

## 三、核心 API 清单（报告数据来源）

### 3.1 基础数据

| 用途 | 方法 | 路径 | 请求体 |
|---|---|---|---|
| 任务列表（含步骤定义） | POST | `task/simple/find` | 无 |
| 任务列表（分页） | POST | `task/list/{page}/{size}` | 无 |
| 应用列表 | POST | `app/list/{page}/{size}` | 需带 `frUrl` 参数，否则返回非 JSON |

`task/simple/find` 返回关键字段：
```
id, name, appID, appOsType(1=iOS, 2=Android), scriptID, status, expire, mtime,
steps: [{ stepIndex, name, keyStep, text }]
```
> `appOsType` 是判断 iOS/Android 的唯一依据；`keyStep` 标识关键步骤。

### 3.2 数据分析（报告主体数据）

统一路径模板：
```
POST /appops/report-data/trend/{kind}/table-json-original/single-1
Content-Type: application/x-www-form-urlencoded
Body: jsonCondition=<URL编码的 JSON>
```
`kind` ∈ `task` | `step` | `error` | `network`

**jsonCondition 关键字段：**
```json
{
  "beginTime": 1786550400000,          // ms 时间戳，开始时间
  "endTime":   1791862278872,          // ms 时间戳，结束时间
  "timeMode":  0,                       // ⚠️ 自定义区间时必须为 0，写 1 会返回空数据
  "relativeTime": 1440,                // 相对时间（分钟），自定义区间时可不改
  "currentMenu": "2-1",                // task=2-1, step=2-2, error=2-3, network=2-5
  "currentIndicator": "availability",
  "currentDimension": "summary",
  "indicators": [ ...指标定义，勿删... ],
  "dimensions": [ ...维度定义，勿删... ],
  "tasks": [{"taskID": 9536, "allStepIndexList":[...], "keyStepIndexList":[...], "stepIndexList":[...]}]
}
```

> **黄金做法**：先在浏览器里打开目标页面，让前端自己发一次请求，用 `page.on("request")` 抓下 `POST_DATA`，URL 解码后存成模板文件。之后只需替换 `beginTime` / `endTime` / `tasks` 即可批量拉取任意区间，**不必手写这堆指标定义**。

### 3.3 步骤分析的特别处理

`kind=step` 时，若 `stepIndexList` 为空数组，接口**只返回 1 个步骤**（默认第一个关键步骤）。
**必须按步骤索引逐个请求**：

```python
for idx in all_step_indices:
    cond["tasks"][0]["stepIndexList"] = [idx]      # 每次只传一个
    fetch(f"trend/step/...", cond)
```
参数：
- `allStepIndexList`：任务全部步骤索引（从 `task/simple/find` 的 `steps` 取）
- `keyStepIndexList`：关键步骤索引（`keyStep=True` 的）
- `stepIndexList`：本次要查的单个索引

### 3.4 警报配置与日志

**新版警报配置**（含内外阈值、通知渠道）：
```
POST /appops/alarmV2/list
Content-Type: application/json
{"page":1,"pageSize":100,"indicator":null,"name":null,"category":null}
```
返回结构：
```
data.resultList[] = {
  id, name, status, category, ctime, mtime, pause,
  pingDelay, pingPacketLoss, dataFilter, restore,
  conditions: [{ indicator, indicatorCalculateMethod, timeGranularity,
                 frequency, minPointTrigger, continual, continualRestore,
                 threshold_n, threshold_s, restore }],
  objects:    [{ appId, taskId, osType, stepIndex }],
  notify:     [{ users, notifier, recipients, weeks, notificationType,
                 start, end, typeList }]
}
```

**新版警报日志**（报告警报统计的唯一来源）：
```
POST /appops/alarmV2/log-list
Content-Type: application/json
{"page":1,"pageSize":100,"name":null,"category":null,"alarmLevel":null,
 "beginTime":"2026-08-13 00:00:00","endTime":"2026-10-13 11:33:00"}
```
> 日志量可能上千条，**必须分页循环**（读 `data.totalPages`）。
> `recipients` 为空 = 内部警报；非空 = 对外客户警报。这是区分内外警报的判据。

日志字段：
```
alarmId, name, title, taskId, appId, stepIndex, indicator, alarmLevel,
triggerCount, threshold_n, threshold_s, beginTime, endTime, duration(分钟)
```

---

## 四、指标字段对照（tableRow）

### 任务级 / 步骤级通用
| 字段 | 含义 | 备注 |
|---|---|---|
| `period` | 时间片标签 | 如 `08-13 00:00 ～ 08-15 00:00`，**按 2 天自动聚合** |
| `availability` | 可用性(%) | ⚠️ 各时间片的算术值 |
| `pointTotal` | 监测总点数 | |
| `pointSucc` | 成功点数 | |
| `pointErr` | 失败点数 | |
| `pointTimeout` | 超时点数 | |
| `pointException` | 异常点数 | |
| `pointCrash` | 崩溃点数 | |
| `pointNoResponse` | 无响应点数 | |
| `pointWhite` | 白屏点数 | |
| `pointLaunchFailed` | 启动失败点数 | |
| `ut` | 耗时(ms) | |
| `keyStepUt` | 关键步骤耗时(ms) | |
| `launch` | 启动时间(ms) | |
| `utOverview` / `stepAvail` | 总览耗时 / 步骤可用性 | |
| `cpu` / `mem` / `jank` / `flr` | CPU% / Memory(MB) / Jank / 丢帧率% | |
| `trafficSummary` / `uploadTraffic` / `downloadTraffic` | 流量 KB | |
| `ping4` / `packetLoss4` / `jitter4` | IPv4 延迟/丢包/抖动 | |
| `requestCount` / `requestErrCount` / `requestErrPercent` | 网络请求数/错误数/错误率 | ⚠️ 部分任务为 0 |
| `responseTime` / `dnsTime` / `connectTime` / `sslTime` / `firstPacketTime` | 网络分段耗时 | 主要看 network 接口 |
| `osType` | 1=iOS, 2=Android | |
| `stepName` / `step` | 步骤名 / 步骤序号文本（如 `3. 首页`） | ⚠️ 序号文本需 `split(".")[0]` 转 int |

### 警报配置字段语义
| 字段 | 含义 |
|---|---|
| `indicator` | `avail`=可用性，`pointTimeout`=超时点数 |
| `indicatorCalculateMethod` | `AVG`=平均值，`CONTINUAL_HAVE`=持续满足，`HAVE`=出现即触发 |
| `timeGranularity` | 统计粒度（分钟） |
| `threshold_n` | 主阈值（可用性=百分比；超时=点数） |
| `threshold_s` | 辅助阈值 |
| `minPointTrigger` | 最小触发点数 |
| `restore` | 恢复阈值 |
| `notify.typeList` | 通知渠道：`1`=邮件，`2`=短信 |
| `notify.recipients` | 接收人；**空=内部，非空=客户** |

---

## 五、统计口径（写报告必须统一）

1. **可用性用加权口径** = `ΣpointSucc / ΣpointTotal`，**不要用各时间片 availability 的算术平均**（采样密度不同会失真）。
2. **周期对齐**：查询区间取 `beginTime = 周期首日 00:00:00 (GMT+8)`，`endTime = 当前时刻`。
3. **时间粒度由平台自动决定**（2 个月 → 2 天/片，31 片）。报告写"按 2 天粒度聚合"即可。
4. **月度对比**：`period[:2]` 取月份（注意 `period[:5]` 取到的是"08-13"这种错误值）。
5. **失败归因**：比较 `pointErr` 与 `pointTimeout`，若相等则 100% 为超时。
6. **警报持续时间**：直接用日志 `duration` 字段（分钟），可算 mean/P50/P90/max 及超阈值次数。

---

## 六、报告结构模板（已验证有效）

```
header（深蓝渐变）      客户项目 / 报告周期 / 平台 / 报告日期
一、交付概述            KPI 卡片组 + 一句话核心结论（callout）
二、监控范围与配置       任务清单表 + 双端业务链路对照表
三、可用性趋势分析       折线图(可用性+客户红线) + 柱状图(超时点) + 月度对比表 + 趋势解读
四、步骤级诊断双栏表(Android/iOS) + 关键步骤失败率柱状图 + 问题定位 callout
五、性能与资源开销       双端指标对照表 + 网络请求质量表 + 差异说明
六、警报机制与阈值配置   内外阈值配置表(全部字段) + 双层阈值设计说明
七、警报触发情况分析     KPI + 月度堆叠柱状图 + 时段分布图 + TOP问题日 + 重点关注
八、结论与后续建议       交付结论(4条) + 优化建议(P0/P1/P2 分级)
附录 · 数据说明统计周期/口径/接口来源
```

**图表建议（Chart.js 4）**：
- 可用性趋势用折线图 + `y:{min:75,max:102}`，并叠加客户红线（阈值 50%）
- 超时点用柱状图，双端并排
- 警报月度分布用**堆叠柱状图**，每条警报一个 dataset
- 时段分布用堆叠柱状图区分客户级/内部级
- 配色：Android `#2c5f8d`，iOS `#e08b2e`，告警 `#c0392b`，达标 `#0f8a5f`，关注 `#c2700a`

---

## 七、工程实现要点（可复用脚本）

### 环境
```bash
# venv 与依赖（本机路径）
python3
pip install playwright requests pillow
# 必须用系统 Chrome：channel="chrome"，避免下载 Chromium
```

### 采集流程（4 步）
1. `login.py` → 登录并导出 `state.json`（storage_state）
2. `capture_req.py` → 遍历菜单，`page.on("request")` 抓 `jsonCondition` 模板 + 接口清单
3. `collect.py` → 复用模板，替换时间/任务，批量拉取 task/step/error/network + alarmV2 配置与日志
4. `collect_steps.py` → 按 stepIndex 循环补齐步骤级数据

### 交付要点
- **HTML 单文件 + Chart.js 内联**（`cdn.jsdelivr.net` 在本环境可能加载失败，必须内联）
- 生成后用 Playwright 截图验证：`canvas` 的 `getImageData` 检查 `painted` 像素数 > 0，确认图表真的渲染了
- 内联脚本时注意**不要误删 `<script>` 开标签**

---

## 八、常见问题速查

| 现象 | 原因 | 解决 |
|---|---|---|
| 页面文本只有 200~300 字符 | hash 路由猜错，回落概览页 | 点击左侧菜单进入 |
| 父菜单点了没反应 | 父级菜单需先展开 | 先点父级再点子级 |
| trend 接口返回 rows=0 | `timeMode` 被设为 1 | 改回 `timeMode: 0`，只改 begin/endTime |
| 步骤分析只返回 1 个步骤 | `stepIndexList` 为空 | 逐个索引循环请求 |
| `app/list` 返回非 JSON | 缺 `frUrl` query 参数 | 补 `?frUrl=<当前路由>` |
| 图表空白、canvas 300x150 | Chart.js CDN 未加载 | 内联 chart.umd.min.js |
| 图表不渲染但 Chart 已加载 | 内联时误删 `<script>` 开标签 | 检查 `<script>` 标签数量 |
| 告警统计为 0 | 用了旧版 alarmStatic | 改用 `alarmV2/list` + `alarmV2/log-list` |
| 月度汇总键错 | `period[:5]` | 用 `period[:2]` |
| `agent-browser` Chromium 下载超时 | 网络限制 | 改用 Playwright + `channel="chrome"` |

---

## 九、快速复用清单

写新客户报告时按此顺序执行：
1. 登录 → 存 `state.json`
2. `task/simple/find` → 确认任务与步骤（分清 iOS/Android）
3. 浏览器打开「业务流程分析」+「步骤分析」→ 抓 `jsonCondition` 模板
4. 拉 4 类 trend 数据（task/step/error/network）
5. 拉 `alarmV2/list`（配置）+ `alarmV2/log-list`（日志，分页）
6. 计算加权可用性、失败归因、步骤瓶颈、警报内外分层统计
7. 按第六节结构生成 HTML（图表内联）
8. 截图验证渲染
9. **同步更新本文档**（新增客户特有的字段/接口/口径）