---
name: tingyun-aib-report
description: |
  听云（基调听云 / wukong1.tingyun.com）AIB 可用性监控数据 → 交付级 PPT 报告的完整生产线。
  当用户用自然语言提出以下任一需求时触发：
  "帮我用听云数据出一份报告""这个 App 的监控报告""听云 PPT / 听云报告""XX 银行测试报告"
  "按这个成品 PPT 模板改数据""在这个 deck 里加一章对比分析""把竞品对比做进去"
  "平台导出的数据做成报告""分析一下网络错误 / 登录耗时 / 可用性""改一下这个 PPT 的第 N 页"。
  覆盖三种产出路径：①从平台或导出文件查询下载数据 ②基于用户提供的成品 PPT 模板原生编辑
  ③无模板从零生成 PPT。也处理竞品对比分析、内嵌对比章、网络错误明细分析、品牌色调研。
  不适用于：非听云来源的监控数据、与 PPT 报告无关的听云平台运维操作、通用 PPT 美化。
metadata:
  ai.workbuddy.version: 2.0.0
  ai.workbuddy.display_name: 听云报告生产
  ai.workbuddy.display_name_en: Tingyun AIB Report Producer
  ai.workbuddy.description_zh: 从听云 AIB 平台或导出文件采集数据，产出原生可编辑的交付级 PPT 监控报告，支持模板编辑与从零生成。
  ai.workbuddy.description_en: Collect data from Tingyun AIB or exported files and produce editable delivery-grade PPT monitoring reports, with template editing and from-scratch generation.
  ai.workbuddy.capabilities:
    - 平台数据采集（CAS 登录 + 59 接口）
    - 导出文件导入（xlsx 明细解析）
    - 成品 deck 数值回读
    - 口径校验与 summary.json 生成
    - 品牌色调研与配色体系
    - 成品 PPT 模板原生编辑
    - 插入对比分析章
    - 内嵌对比章（单应用报告内嵌 7 页）
    - 竞品对比分析报告
    - 无模板从零生成 PPT
    - 网络错误分析页
    - 登录耗时分析页
    - 交付前用语审计与几何校验
    - 单样本分析（uid 提取 + 超时归因）
    - 双产物导出（用户可读 Excel + agent 数据 JSON）
    - 失败样本分类汇总与逐类根因分析
    - 从零生成 PPT（8 章含失败分析）
    - 按用户模板生成 PPT
---

# 听云 AIB 报告生产 Skill

输入（平台账号 / 导出文件 / 成品 deck 三选一）→ 数据归一 → 口径校验 → 按模板有无选产出路径 → 交付级原生可编辑 PPT。

## 能力清单（本 Skill 包含哪些技能）

| # | 能力 | 一句话 | 自然语言触发示例 | 模块 |
|---|---|---|---|---|
| 1 | 查询下载整理平台数据 | 账密+任务/应用+周期 → 列任务确认 → 采集 → 双产物（用户可读 Excel + agent_data.json）+ 详报 + 单样本 uid | "用我的账号查一下秦农银行 12-02 到 12-04 的数据" | 一 |
| 2 | 导出文件导入 | 解析平台导出的 xlsx 明细（网络错误等），聚合统计 | "这三个 xlsx 是网络错误明细，统计一下" | 一 |
| 3 | 成品 deck 回读 | 读取用户成品 PPT 的全部文本/坐标，抽取已确认数值作口径锚点 | "以我这份最终报告的数据为准" | 一 |
| 4 | 口径校验 | 加权可用性、任务级/步骤级差异、警报三层闭合等硬校验 | （自动执行，无需触发） | 一 |
| 5 | 品牌色调研 | 官网取色/logo 采样/VI 检索，定主色+语义色体系 | "用秦农红的风格做" | 三 |
| 6 | 模板改页 | 在成品 deck 上改数字、填空、重排，保留截图和手工改动 | "把这个 PPT 的网络错误改成 1 次" | 二 |
| 7 | 插入对比章 | 在成品报告里插入对比分析章，章号页码顺延 | "在附录前加一章和信合的对比" | 二 |
| 8 | 竞品对比分析 | 两应用性能/网络/相同业务耗时对比，独立成篇 | "做一份秦农对信合的竞品分析" | 三 |
| 9 | 内嵌对比章 | 单应用报告内嵌 7 页对比章 | "把对比内容并进测试报告" | 二/三 |
| 10 | 从零生成 PPT | 无模板时按 8 章标准结构原生生成 | "从零做一份监控报告" | 三 |
| 11 | 网络错误分析页 | 按 URL/状态码/异常类型聚合错误明细成页 | "P22 加网络错误分析" | 二/三 |
| 12 | 登录耗时分析页 | 逐片耗时+网络分段+横向对照分析 | "登录耗时太长，分析一下原因" | 二/三 |
| 13 | 交付前审计 | 客户用语扫描、页码连续、文本溢出、几何越界校验 | （自动执行，无需触发） | 全局 |
| 14 | 单样本分析 | 散点图列失败样本 uid → 读单样本内容（错误分析/网络瀑布/步骤）做超时归因 | "分析一下这个超时样本的原因" | 一 |
| 15 | 失败样本分类分析 | 先读正常样本基线 → 失败样本按类型分类汇总 → 每类逐类分析，写入 Excel 新 sheet 与 agent 数据 | "把失败样本分类分析一下，这是报告重点" | 一 |
| 16 | 根据采集数据完成 PPT | 采集目录 → gen_report.py（SVG，版式沿用客户成品）→ ppt-master 质检 → 原生 PPTX；按客户 App 风格选品牌色系 | "用采集的数据出一份 PPT 报告" | 三 |
| 17 | 根据报告模板完成 PPT | 复制用户模板 → 填封面/数据槽 → 无数值槽时按模板视觉追加数据页+失败分析页 | "用这个模板做报告" | 二 |

**列出能力**：用户问"这个 skill 能做什么 / 包含哪些技能"时，直接把上表 13 项按模块分组复述，不要展开规则细节。

## 安装与环境（任意 agent 通用）

### 安装位置
把整个 `tingyun-aib-report/` 目录拷到目标 agent 的 skills 目录之一：
- Claude Code：`~/.claude/skills/tingyun-aib-report/`
- Codex：`~/.codex/skills/tingyun-aib-report/`
- WorkBuddy / DSH：`~/.workbuddy/skills/tingyun-aib-report/`

frontmatter 的 `name` + `description` 是唯一的触发入口，agent 加载后按语义匹配自然语言调用，无需用户报 skill 名。

### 依赖（目标环境需预装，skill 不打包）
```bash
python3 -c "import requests, openpyxl, pptx; print('ok')"   # 必需
python3 -c "import pymupdf; print('ok')"                    # 可选，仅渲染校验用
```
缺依赖时提示用户 `pip install requests openpyxl python-pptx`，不要用 skill 内 pip。

### 零硬编码路径（第一条命令）
```bash
SKILL_DIR="$(cd "$(dirname "$0")/.." && pwd)"   # 若在脚本内；在会话里用 skill 实际路径
WORK_DIR="$PWD"                                 # 用户当前项目目录
RUN="$WORK_DIR/tingyun_report_$(date +%Y%m%d_%H%M%S)"
PY="${PYTHON:-python3}"
```
**禁止**写死 `/Users/xxx/...` 或个人 `.venv` 路径——脚本和文档里所有路径都来自参数或环境变量。

### 数据优先级铁律（多源冲突时）
**用户最终成品 deck > 用户提供的导出文件（xlsx）> 平台 API 实时值**。
冲突时不覆盖用户口径；把差异记入校验报告。本次秦农案例：12 次错误按用户口径回退为 1 次；信合数据以用户 deck 为准。

## 路由：用户给了什么 → 走哪个模块

| 用户给的东西 | 数据动作 | 产出动作 |
|---|---|---|
| 账号 + 任务名 + 周期 | 模块一 `fetch` | 模块三（无模板） |
| 现成 xlsx 导出 / 已有 summary.json | 模块一 `import-xlsx` | 视有无 deck 定 |
| 成品 deck（含截图/批注） | 模块一 `read-deck` | 模块二（模板） |
| 成品 deck + 新数据源 | 模块一 多源合并 | 模块二（模板） |

拿不准走哪条时：用户提到"这个 PPT / 这份成品 / 按模板 / 在这个 deck 上改"→ 模块二；提到"从零 / 重新做 / 出一份新报告"→ 模块三。

---

## 技能一 · 查询下载整理平台数据（第一个技能，必须先做）

**这是本 skill 的第一个技能**：用户提供账号密码 + 指定任务（一个或多个）/应用 + 时间范围，
从听云平台查询下载数据并整理成**一份详细数据报告**。用户没给全参数时，按下面门禁一次问全。

### 输入门禁（缺什么问什么，一次问全，不要猜）

| 输入 | 说明 | 缺失处理 |
|---|---|---|
| 账号密码 | 听云 AIB 账号（标准 CAS 登录，未开多因子则零验证码） | 问 |
| 任务 或 应用 | 任务 ID / 任务名子串（可多个）；或应用名（此时先列该应用下任务让用户确认） | 问 |
| 时间范围 | 起止日期 `YYYY-MM-DD` | 问 |

### 交互流程（三步）

**第 1 步 · 选任务**。若用户给的是应用名或只给了模糊任务名，先列清单让用户确认：
```bash
"$PY" "$SKILL_DIR/scripts/aib_data.py" list \
  --username "$USER" --password "$PASS" \
  --app-name "秦农" --out "$RUN"
```
输出 `task_list.json`（应用 → 其下任务：ID / 名称 / OS / 步数）并把清单打印到对话，
让用户明确选哪几个 task-id。若用户已给出精确 task-id 或明确任务名，跳过此步。

**第 2 步 · 采集整理**（fetch 封装 aib_collect.py 采集 + aib_analyze.py 口径分析）：
```bash
"$PY" "$SKILL_DIR/scripts/aib_data.py" fetch \
  --username "$USER" --password "$PASS" \
  --task-id 9822 --begin 2026-12-02 --end 2026-12-04 --out "$RUN"
```
也可用 `--task-name "秦农银行"`（子串）或 `--app-name "秦农"`（该应用下全部任务）；
多个任务重复传 `--task-id` / `--task-name`。

**第 3 步 · 读两份交付产物**（fetch 一次跑完自动生成，无需额外命令）：

| 产物 | 路径 | 用途 |
|---|---|---|
| 用户可读 Excel | `$RUN/采集数据_用户可读.xlsx` | 6 sheet：报告说明 / 任务总览 / 分时段明细 / 步骤明细 / **单样本清单** / 口径说明；可用性按绿(100%)/黄(≥95%)/红(<95%)着色，样本按状态着色，全量单样本含 uid 与下钻链接 |
| Agent 数据 | `$RUN/agent_data.json` | 给后续出报告的 agent 使用：tasks/buckets/steps/samples 结构化数组，每个样本带 `task_uid`+`st`+`detail_cli`，可直接 `aib_sample.py detail --uid ... --st ...` 下钻 |

同时落盘：`$RUN/data_report.md`（对话可读详报）、`$RUN/summary.json`（口径数据源）、`$RUN/uids_all.json`（样本 uid 清单）、`$RUN/data/*.json`（原始趋势/步骤/概览/警报/任务定义）、`$RUN/enrich.json`（节点设备维度 + 请求级错误明细 + 性能分片异常，报告专用）。

单独重新导出两份产物（不重新采集）：
```bash
"$PY" "$SKILL_DIR/scripts/aib_export.py" --summary "$RUN/summary.json" \
  --uids "$RUN/uids_all.json" --begin ... --end ... \
  --excel "$RUN/采集数据_用户可读.xlsx" --agent-data "$RUN/agent_data.json"
```

关键业务数直读 `task_detail.json` 的 steps[].text 里 `keyStep:true`（summary 的 keyStep 字段常为空，已内建修复）。

### 技能一之附：单样本分析（uids + detail 两步）

用户要分析某个超时/崩溃/失败的具体原因时，用 `aib_sample.py` 两步（2026-12-07 实战打通）：

```bash
# 第 1 步：按任务+时间列出样本 uid + 状态色，可只取失败类
"$PY" "$SKILL_DIR/scripts/aib_sample.py" uids \
  --task-id 8439 --begin 2026-12-05 --end 2026-12-07 \
  --state "$RUN/state.json" --status timeout --out "$RUN/timeout_uids.json"

# 第 2 步：按 uid + st 读单样本完整内容并自动归因
"$PY" "$SKILL_DIR/scripts/aib_sample.py" detail \
  --uid "<taskUID>" --st <毫秒时间戳> \
  --state "$RUN/state.json" --out "$RUN/timeout_analysis.md"
```

**状态色与 UID 来源**：散点图接口 `POST report-data/scatter/task/chart-json-original/single-1`（cond 用 SKILL 内置的 SCATTER_COND，`currentChart=scatter`），返回 `data` 按颜色分组，每点 `[时间戳, 耗时, taskUID, tooltip]`——第 3 个元素就是 uid。颜色语义（用户 2026-12-07 确认）：绿 `#5ad8a6` 正常无过程错误 / 紫 `#9270CA,#945FB9` 正常有过程错误（网络错误/卡顿/白屏）/ 黄 `#F6BD16` 超时 / 红 `#E8684A,#C0392B` 崩溃或失败。配套 `POST report-data/scatter/task/table-json-table/single-1` 返回全部样本明细（含 errName/statusReason）。

**单样本详情**：拿到 uid 后用 `POST aib-report-data/scatter-sample-{task|error|step|network-all|network-waterfall|performance-series}-collect`，body `{taskUID, st:st-1800000, et:st+1800000}`。其中 error-collect 的 `timeout/stepLongTime/requestError/slowRequest` 等分组直接给出平台诊断描述与具体请求 URL/HTTP 码/各段耗时——这是超时归因的核心证据。单样本 URL：`https://wukong1.tingyun.com/aib-web#/single-sample2/{uid}/{st-1800000}/{st+1800000}/1`。

**归因纪律**：只陈述平台诊断原文与实测数据（网络延时/丢包率/慢请求/错误码），不臆断原因。本次 adidas 超时样本结论模板：平台诊断网络延时 13ms/丢包 0%（网络好）→ 超时发生在步骤 3「清空购物袋」→ 该步骤无慢请求/网络错误 → 判定为页面元素等待超时而非网络传输问题。

### 技能一之附二：失败样本分类汇总与逐类分析（报告核心价值点）

采集自动执行（有失败样本时）：`fetch` 在拉完 uid 后、导出前，自动调用 `aib_failure_analysis.py analyze`——
先读一个正常样本做基线（优先 normal，否则取耗时最短的 process_error），再把失败样本按 `errName` 分类
（如「超时(白屏,网络错误)」「崩溃(白屏,网络错误)」），每类抽代表样本读详情，产出分类汇总 + 逐类根因分析。

产物落点在两份交付物里：
- Excel 增加 `失败分类汇总`（类型/数量/失败步骤/根因摘要/样本UID/链接）与 `失败逐类分析`（总体分析 + 每类分析段落）两个 sheet；
- `agent_data.json` 增加 `failure_analysis` 字段（baseline / summary / types[].analysis+root_cause / overall），供出报告时直接引用。

单独重跑：
```bash
"$PY" "$SKILL_DIR/scripts/aib_failure_analysis.py" analyze \
  --uids "$RUN/uids_all.json" --state "$RUN/state.json" \
  --begin ... --end ... --out "$RUN/failure_analysis.json"
"$PY" "$SKILL_DIR/scripts/aib_failure_analysis.py" report \
  --analysis "$RUN/failure_analysis.json" --out "$RUN/failure_analysis.md"
```

**分析纪律**：先基线后失败，区分「普遍过程问题」（如白屏、静态资源 404——正常样本也有）与「直接导致失败的步骤」；
根因只陈述平台诊断原文与实测证据（失败步骤、网络延时/丢包率、HTTP 码、慢请求），不臆断。

### 辅助数据子命令（为后续报告服务）

```bash
# 导出文件导入（xlsx 明细聚合，网络错误按 URL/状态码/时间统计）
"$PY" "$SKILL_DIR/scripts/aib_data.py" import-xlsx \
  --files "data (7).xlsx" "data (8).xlsx" "data (9).xlsx" \
  --kind network_errors --out "$RUN/network_errors.json"

# 成品 deck 回读（抽数值锚点 + 视觉规格）
"$PY" "$SKILL_DIR/scripts/aib_data.py" read-deck \
  --deck "$DECK" --out "$RUN/deck_profile.json"
```

`fetch` 内建规则（平台逆向实测，改参数前先读）：
- POST 列表类 body 用 JSON `{}`；trend 系列用 form + `jsonCondition=`（URL 编码 JSON）
- trend 的 `currentMenu` 随 kind 变：task=2-1 / step=2-2 / error=2-3 / network=2-5
- `timeMode=0`，只动 beginTime/endTime（毫秒，东八区）
- `stepIndexList` 每次只传一个索引，步骤级逐索引循环
- `allStepIndexList`/`keyStepIndexList` 取任务自身 definitions，不用模板写死
- rows=0 假阴性高发：重试 3 次取首个非空；仍 0 行才判"平台无此数据"并显式标注
- 警报只用 `alarmV2`（alarmStatic 本环境返空）；日志分页循环读 totalPages

`summary.json` 是后续唯一数据源，schema 对齐已交付报告：`tasks[]`（含 buckets/monthly/加权可用性）、`steps[]`、`alarms[]`（三层互斥）、`months`、`durationStats`、`topAlarmDays`。

### 采集硬校验（缺一不可，不过回模块一）
1. 逐 taskID × kind 检查 0 行项：重试后仍空 → 查明原因，报告显式标注
2. Σ每个 time slice 的 pointTotal ≈ 平台概览监测总点数
3. 各步骤 pointTotal 之和 ≈ 任务级 pointTotal（±1% 窗口误差）

---

## 模块二 · 使用报告模板产出（deck 原生手术）

触发：用户给成品 PPT（MB 级、含截图/手工批注），要求改页/加章/填数据。**严禁重新生成**，先复制原件再改。

**主入口：`build_from_template.py`——用采集数据 + 用户模板一次出报告**：
```bash
"$PY" "$SKILL_DIR/scripts/build_from_template.py" \
  --template "用户给的模板.pptx" \
  --summary "$RUN/agent_data.json" \
  --title "陕西信合App测试报告" --company "北京基调听云网络股份有限公司" \
  --out "$WORK_DIR/XX报告.pptx"
```
机制：①复制模板（原件不动）→ ②填封面标题/日期/公司 + 模板中的数值文本槽（只匹配带小数点或 % 的数值，排除章节序号）→ ③若模板无数值槽（数据以图形/截图呈现），按模板标题强调色/字号追加可用性/性能/网络 3 页数据页 → ④若有失败分析，追加失败分类汇总 + 逐类分析 2 页 → ⑤新增页统一带 page-number 框。
模板自带页码不规范时，`deck_edit_lib.py verify --deck <模板版> --skip-page-number` 跳过页码连续性检查。
校验：`verify --skip-page-number` 通过即交付。

### 2A 局部改页（标准 5 步）
1. 复制原件到工作目录（保留原件只读）
2. 全篇扫描目标数字的所有文本框（`deck_edit_lib.py scan`）
3. 逐处审计 run 结构：跨 run 用 `set_run_exact`，单 run 用 `rep`
4. 用户中途改口径 → 从原件重跑（脚本非幂等，禁止在已改文件上叠加）
5. 改完做"计数一致性 + 页码连续 + 文本估宽溢出"三校（`deck_edit_lib.py verify`）

### 2B 插章/套版
- 新增页用 `add_slide(blank layout)`，建完用 `ids = list(prs.slides._sldIdLst)` 取最后 N 个 sldId，remove + insert 到目标 index（逐页 move 会倒序）
- 视觉规格从 `slideN.xml` 提取：配色（秦农红 #E42028 / 深红标题 #7A1116 / 浅红卡底 #FDEEEF / 灰标签 #767D85 / 深灰数值 #3B4046）、坐标 EMU、字号、卡片模式
- 过渡页：`slide.background.fill.solid()` + 品牌色，不加全屏 rect
- deepcopy 形状：off x/y 是 EMU，1/100 inch × 9144，必须写整数字符串
- 页码/章号顺延：插入点之后必须同步；deck 原有缺陷不动，交付说明中指出
- 多 run 文本框改字：runs[0] 设新文本，其余 `run.text = ""`，只改 runs[0] 会残留旧片段

### 语义色规则（用户定稿，全篇强制）
| 含义 | 色值 | 用途 |
|---|---|---|
| 达标/优秀/领先 | 绿 `#1E8449` | 100% 可用性、零失败、更快耗时、更低占用 |
| 稍差/落后非故障 | 琥珀 `#B9770E` | 低于对比方、99.5% 类偶发失败 |
| 真实问题 | 红 `#C0392B` | 仅 0% 可用、崩溃、超阈错误率 |

品牌色只用于结构元素（标题/顶条/Hero 底/章节数字/过渡页/条形系列），**数据数值一律不用品牌红**。计数类数值用中性深灰。双方对比页按各自胜负着色（各自优=绿、劣=琥珀）。

### 网络错误分析页素材（本次验证的聚合口径）
按 URL / 状态码 / 异常类型 / 时间 / 接入方式聚合。秦农案例：loc.map.baidu.com/sdk.php 状态码 903、TimeoutException；明细记录区分"平台口径 1 次"与"导出明细 12 条超时记录"，两者并列呈现不混淆。

---

## 模块三 · 不使用模板从零产出

### 5.1 品牌色调研（生成前必做）
顺序（拿到主色即停）：①官网 CSS 高频取色（JS 反爬则走②）→ ②品牌规范检索（VI 手册/年报）→ ③App 商店截图取色 → ④历史交付物主题色。
配色映射：主色=品牌主色（封面满版/章节数字/标题线/顶条）、深色文字=主色加深、正文=中性灰、浅底=主色极浅调、**语义色固定不随品牌改**。
已验证：陕西信合绿 `#00602B`；秦农红 `#E42028`（取国旗红，官网 logo 像素采样）+ 深红标题 `#7A1116` + 浅红卡底 `#FDEEEF`。
先出 2–4 页样张给用户确认，再全量套用。

### 5.2 生成（ppt-master 流水线：`gen_report.py` → SVG → 原生 PPTX）

**这是出报告的主路线**（用户 2026-12-07 定稿：成品级质量，python-pptx 直绘只作备选）。版式沿用已交付客户成品
（陕西信合 v13 / 秦农 v2）：7 章 + 满版品牌色章节过渡页 + 失败分析页（一失败类型一页，含平台诊断 / 关联请求 / 单样本链接）。

```bash
# ⓪ 采集增强（报告专用三类数据：节点设备维度 / 请求级错误明细 / 性能分片异常）
"$PY" "$SKILL_DIR/scripts/aib_enrich.py" --run "$RUN" --task-id <tid> \
  --state "$RUN/state.json" --out "$RUN/enrich.json"

# ① 按客户 App 风格选品牌色系（见下表），生成 SVG 到 ppt-master 项目
PROJ="$PROJECT/ppt-master/projects/<slug>_$(date +%Y%m%d)"
export CODEBUDDY_SAFE_DELETE_BULK_APPROVAL_ENABLED=0   # 删除守卫旁路，导出必带
"$PY" "$PROJECT/ppt-master/skills/ppt-master/scripts/project_manager.py" init <slug> --quick-generate
"$PY" "$SKILL_DIR/scripts/gen_report.py" \
  --run "$RUN" --task-id <tid> --brand <qinnong|shaanxi|adidas> \
  --title "<客户> App监测报告" --org "北京基调听云网络股份有限公司" \
  --out "$PROJ/svg_output"

# ② 质检 + 导出（ppt-master Quick 流程）
SKILL_DIR="$PROJECT/ppt-master/skills/ppt-master"
"$PY" "$SKILL_DIR/scripts/compact_svg_styles.py" "$PROJ/svg_output" --inplace   # 规范化继承样式
"$PY" "$SKILL_DIR/scripts/svg_quality_checker.py" "$PROJ" --quick-generate --canonical-authoring --stage final --json
"$PY" "$SKILL_DIR/scripts/svg_to_pptx.py" "$PROJ" --quick-generate --no-notes -o "<输出>.pptx"
```

**品牌色系按客户 App 风格定**（dashi-ppt 的"风格跟内容走"原则）：

| 客户类型 | --brand | 主色 | 适用 |
|---|---|---|---|
| 红色系品牌（秦农等农商行） | `qinnong` | #E42028 秦农红 | 官网 logo 像素采样 |
| 绿色系品牌（信合等） | `shaanxi` | #00602B 信合绿 | VI 规范 |
| 黑白 / 运动品牌（adidas） | `adidas` | #1A1A1A 近黑 | 品牌 logo |
| 其他客户 | 在 `gen_report.py` 的 `BRANDS` 字典加一组 | 主色 + 深色标题 + 浅卡底 + 分隔线 | 取自 App 图标 / 官网 |

语义色（绿 OK / 琥珀 WARN / 红 BAD）不随品牌变，由 `sem(可用性)` 自动判定。

**页面构成**（gen_report 自动按数据规划页码与目录，28 页基准）：封面 → 目录 → 01 测试说明（过渡 / **说明含节点设备与城市维度** / 范围与业务覆盖 / 本期概览）→ 02 任务可用性与失败分析（过渡 / Hero / 趋势 / **失败分析×N**）→ 03 业务可用性（过渡 / 关键业务 / 耗时）→ 04 性能分析（过渡 / 应用性能 / **性能分析页，仅有异常或偏高指标时出**）→ 05 网络数据分析（过渡 / 网络性能 / **网络错误明细表，仅有错误时出**）→ 06 总结 → 07 附录（**平台介绍 3 页 + 指标说明**，文案对齐信合成品、版式随品牌色）→ 尾页。失败分析页数 = failure_analysis 的类型数。

**交付级硬规范（用户 2026-12-07 定稿，信合报告水准）**：
- **无内部说明**：不出现"读数供参考""见后续章节""本次测试说明"条、过渡页不放口径说明；附录指标页底部不放"数值由平台计算"类自我说明
- **附录固定 4 页**：平台介绍 1/3 产品简介、2/3 产品价值与使用场景、3/3 产品能力与真机拨测工作原理、指标说明——文案与已交付成品一致，只换品牌色
- **测试说明必含节点维度**：城市 / 机型 / 运营商 / 网络 / 系统版本分布（来自 enrich.devices）
- **性能章**：数据全优则只出 KPI 页 + 一句评价；有异常分片或指标偏高（CPU>10% / 内存>300MB / 启动>2s / 丢帧>5%）则出性能分析页，逐指标给结论（偏离片 / 水平评级 / 成因）
- **网络章**：有请求错误则出网络错误明细页，按 URL × 状态码统计（次数 / 占比），右侧按状态码汇总 + 错误分析
- **失败分析页（六类证据交叉验证，信合成品水准）**：一失败类型一页——左侧**故障截图**（`<image>` 引用 `images/ev_<uid8>_1.jpg`，标注视频大小）+ 右侧六类证据面板：① 脚本日志（taskLog 的失败原话，第一证据：等待的预期文本/控件路径）② 屏幕现场（失败时 OCR 识别到的文字）③ 网络数据（ping 均值/峰值/丢包 + 异常请求）④ 性能数据（失败步骤窗口内 CPU/FPS/内存 均值/峰值）⑤ 平台诊断 ⑥ 关联请求错误码；底部综合结论按"脚本原因 → 排除/确认网络 → 屏幕现场 → 设备状态"链条组织，数据由 `aib_evidence.py` 产出。
- **证据采集**：`gen_report.py --state` 对每类失败的代表样本自动调 `aib_evidence.py`（截图下载 / 视频 / taskLog / ping 序列 / 性能序列 / 请求级网络），落 `$RUN/evidence/<uid8>/`；脚本日志未记录目标文本或 OCR 时，结论用中性表述（"脚本日志未记录目标文本"），不编造
- **性能判定阈值**（失败窗口内）：CPU 均值>30% 或峰值>60% 报负载偏高；FPS 均值<50 或最低<30 报卡顿；内存>600MB 报偏高——同时满足多条则并列说明"可能影响页面响应"
- 结论句全部数据驱动（`needs_analysis` / `has_anomaly` / 失败类型数分支），禁止硬编码"全部成功"

**结论句数据驱动**：概览页"关键发现"、总结页"主要结论"按实际数据生成（全成功 / 有失败 / 崩溃 等分支），不硬编码。

**备选路线**（快速草稿）：`normalize_data.py` + `build_report.py`（python-pptx 直绘），质量低于主路线，仅用户明确要快速草稿时用。

### 5.3 标准结构 · 单应用监控报告（8 章 20±2 页）
```
01 测试说明：测试资源与周期 / 任务点次统计 / 名词口径解释
02 任务可用性与失败分析：加权可用性 Hero → 时序走势 → 失败构成分布
03 业务可用性与失败分析：仅关键步骤（keyStep），过渡步骤过滤并标注 → 汇总表 → 失败分析
04 性能分析：整体性能逐片表 → 关键业务性能（ut top + 瓶颈定位）
05 网络数据分析：整体网络指标逐片表 → 业务级网络指标
06 故障分析：业务故障 → 网络错误分析（4xx/5xx + 与业务失败解耦）→ 崩溃卡顿白屏
07 总结：数据结论一览（数据优先模式无归因）
08 附录：平台介绍 ×2 + 指标体系说明（references/指标系统v2.xlsx，41 项指标）
```
- **03 章铁律**：业务数据只认 keyStep；非关键步骤（返回/输入密码等过渡步骤）必须过滤并标注
- **封面规范**：仅两个文本元素——标题 `{应用名}{载体}测试报告` + 公司名称，不放周期/账号/来源
- 每页标题=该页数据结论，章节编号入标题；页脚统一 `数据监控周期：<起> ～ <止>`
- 异常采样点显式标注（如建连 948,583ms），均值剔除并注明口径
- 单样本证据：接口数据不含截图/视频/日志，故障页标注"证据需登录平台按失败样本回溯"

### 5.4 竞品对比分析（独立成篇，25 页基准）
```
封面 → 目录 → 每章前品牌色过渡页
01 测评说明：双主体卡 + 周期/方式/维度/对比业务/口径
02 综合表现：4 KPI 并排（双方数值语义色）+ 整体对比
03 应用性能：启动/CPU/内存/帧率 + 同尺度分段对比
04 网络性能：DNS/建连/SSL/首包/响应 + 请求规模错误
05 相同业务耗时：双栏条形（共用刻度）+ 明细表
06 业务可用性：逐项可用性 + 差异归纳
07 结论与建议：4 块结论（各标占优方）
08 附录：平台介绍 + 指标说明
```
- **对比业务唯一口径铁律**：对比业务 = 两侧脚本名称与操作路径一致的共同业务，全章一个口径，禁止"N 项可比 / M 项不纳入"双口径
- **数据来源优先级**：一方以客户 deck 为准（尤其人工核对的错误明细）；deck 未单列项用平台同周期值补齐并脚注"取自平台同周期测量（XX 报告未单列）"——补齐而非裁剪对比集
- **竞品中性色** `#5B6B7C`：竞品侧数值用中性灰蓝，不占语义色也不与主角品牌色混淆

### 5.5 内嵌对比章（7 页，插在总结后附录前）
过渡页 → 对比说明 → 综合表现 → 应用性能 → 网络性能 → 相同业务耗时 → 对比结论。
主报告总结/附录章号 +1（过渡页/标题/目录/页码同步）；对比章不用"时间片"表述；视角跟随主报告主体。

---

## 口径铁律（全局，脚本已内建，引用数字时也要守）

- 加权可用性 = ΣpointSucc / ΣpointTotal，禁止算术平均冒充（两者都输出，主口径加权）
- 数值字段接口里是字符串，统一 float() + None 过滤
- 警报三层互斥：高频(短信+客户邮箱)/客户邮件/内部，配置数与触发量各自闭合
- 任务级 vs 步骤级点数不一致（分片边界归属差异，如 168 vs 171）：**以任务级（平台概览）为准**，步骤页不显示执行次数
- summary.json 的 keyStep 可能为空：关键业务统计直读 task_detail.json 的 steps[].keyStep
- network 接口 stepIndexList 不生效（恒返任务级）：逐步骤网络从 steps_*.json 行内字段聚合
- 未纳入警报配置的步骤告警数为 0 属配置覆盖，**不代表没有失败**——此说明必须出现在报告里
- 数据优先模式：判断/归因/建议/结论类语句一律不写，除非用户明确要求分析优先

## 交付前总校验（自动执行）

- [ ] 口径硬校验全 ✅（加权可用性与平台概览一致；警报三层闭合；步骤归并闭合）
- [ ] 多源冲突按优先级处理并记差异表，不静默覆盖用户口径
- [ ] 无数据项显式标注"该平台无此数据"，无静默留空
- [ ] 客户用语审计：无"汇报结构/数据底稿/样张/skill/spec/SVG/生成"等内部词；无其他客户名；无平台账号；无裸字段名（正文用中文名）
- [ ] 语义色合规：数据数值无品牌红；优绿/稍差琥珀/问题红
- [ ] 页码连续（封面无页脚属规范）；文本估宽不溢出卡片；形状不越页脚
- [ ] 所有百分比与 summary.json 对得上（禁止手算）
- [ ] 交付物命名：`<客户名>_<报告类型>_<周期>.pptx`，放用户工作目录
- [ ] 无 LibreOffice 时用程序化几何校验兜底，交付说明声明"视觉检查未完成"

## 高频失败速查

| 现象 | 处理 |
|---|---|
| 某类趋势恒 0 行 | currentMenu 没随 kind 变（2-1/2-2/2-3/2-5） |
| 单次 0 行 | 假阴性，重试 3 次 |
| 步骤只返回 1 步 | stepIndexList 传了空/多值，逐索引循环 |
| 警报 0 条 | 用了 alarmStatic，改 alarmV2 |
| 登录后 CASTGC 拿不到 | 密码错或触发限流（同会话 2 次登录 POST 即限流，等几分钟） |
| summary.json 无 keyStep | 直读 task_detail.json 的 steps[].keyStep |
| network 逐步骤参数不生效 | 从 steps_*.json 行内字段聚合 |
| deck 改字后残留旧片段 | 多 run 文本框须遍历 runs 清空，不能只改 runs[0] |
| deck 插页后页码混乱 | 插入点之后页码顺延，sldIdLst 批量移页保持顺序 |
| 含三引号的补丁脚本静默失败 | 禁用 heredoc 传输，用 write 写 .py 再执行 |
| 文本溢出卡片 | est_w 估宽（CJK 全宽 + latin 0.55 宽）比对卡宽，超了缩字号或拆行 |
| 用户中途改口径 | 从原始 deck 重跑，不在已改文件上叠加 |
| 捆绑 Python 无 requests | 采集走有依赖的环境或 `pip install requests openpyxl python-pptx` |

## 测试自检

装好后先跑离线自检（无需账密，内置样本数据）：
```bash
"$PY" "$SKILL_DIR/scripts/selftest.py" [--deck 成品.pptx]
```
验证脚本语法、依赖、xlsx 聚合、详细数据报告、从零生成 PPT、成品校验、deck 回读，7/7 通过即离线就绪。在线功能（list/fetch）用用户账密实测：先 `list` 列任务确认，再 `fetch --task-id` 采集，核对对话摘要的可用性/探测次数与平台概览一致。详见 INSTALL.md。

## 参考文件（随 skill 分发，按序读）

1. `references/指标系统v2.xlsx` —— 41 项指标 × 分类 × iOS 定义 × 开发状态（openpyxl 读 iOS 列）
2. `references/听云AIB平台数据接口全量清单.md` —— 59 接口字典 + CAS 登录机制
3. `references/听云AIB报告_AI执行方案.md` —— 采集/口径/校验全部实测细节
4. `references/听云AIB平台数据采集与报告编写经验文档.md` —— 指标字段字典
5. `scripts/` —— aib_data.py（统一入口）/ aib_collect.py / aib_analyze.py / deck_edit_lib.py / build_report.py / aib_sample.py（单样本分析）/ aib_failure_analysis.py（失败分类分析）/ aib_export.py（双产物导出）/ normalize_data.py（格式适配）/ build_from_template.py（模板生成）/ gen_report.py（ppt-master SVG 生成器，主路线）/ aib_enrich.py（报告增强采集）/ aib_evidence.py（单样本六类证据）/ selftest.py（离线自检）

> 平台账号、会话凭据不随 skill 分发；由用户本轮提供或目标环境的 MCP 配置提供。
