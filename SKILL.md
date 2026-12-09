---
name: tingyun-aib-report
description: |
  听云（基调听云 / wukong1.tingyun.com）AIB 可用性监控数据 → 交付级 PPT 报告的完整生产线。
  当用户用自然语言提出以下任一需求时触发：
  "帮我用听云数据出一份报告""这个 App 的监控报告""听云 PPT / 听云报告""XX 银行测试报告"
  "按这个成品 PPT 模板改数据""在这个 deck 里加一章对比分析""把竞品对比做进去"
  "平台导出的数据做成报告""分析一下网络错误 / 登录耗时 / 可用性""改一下这个 PPT 的第 N 页"。
  覆盖三种产出路径：①从平台或导出文件查询下载数据 ②基于用户提供的成品 PPT 模板原生编辑或语义绑定
  ③无模板从零生成 PPT。Studio 支持原生图表/表格、8 类报告形态、指标契约、证据索引与交付校验；
  Legacy SVG 保留既有客户复杂版式。也处理竞品对比分析、内嵌对比章、网络错误明细分析、品牌色调研。
  不适用于：非听云来源的监控数据、与 PPT 报告无关的听云平台运维操作、通用 PPT 美化。
metadata:
  ai.workbuddy.version: 3.0.0
  ai.workbuddy.display_name: 听云报告生产
  ai.workbuddy.display_name_en: Tingyun AIB Report Producer
  ai.workbuddy.description_zh: 从听云 AIB 平台或导出文件采集数据，产出原生可编辑的交付级 PPT 监控报告，支持模板编辑与从零生成。
  ai.workbuddy.description_en: Collect data from Tingyun AIB or exported files and produce editable delivery-grade PPT monitoring reports, with template editing and from-scratch generation.
  ai.workbuddy.capabilities:
    - 平台数据采集（CAS 登录 + 342 接口 / 22 分类，含样本六类证据链）
    - 导出文件导入（xlsx 明细解析）
    - 成品 deck 数值回读
    - 口径校验与 summary.json 生成
    - 品牌色调研与配色体系
    - 成品 PPT 模板原生编辑
    - 插入对比分析章
    - 内嵌对比章（单应用报告内嵌 4 页）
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
    - Studio 原生图表/表格报告（8 种形态）
    - 指标契约、空状态与样本覆盖审计
    - 文本/表格/图表/嵌入工作簿语义绑定
    - 模板主题资产提取与复用
    - 问题索引、证据 hash 与交付校验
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
| 9 | 内嵌对比章 | 单应用报告内嵌 4 页对比章 | "把对比内容并进测试报告" | 二/三 |
| 10 | 从零生成 PPT | 无模板时按 8 章标准结构原生生成 | "从零做一份监控报告" | 三 |
| 11 | 网络错误分析页 | 按 URL/状态码/异常类型聚合错误明细成页 | "P22 加网络错误分析" | 二/三 |
| 12 | 登录耗时分析页 | 逐片耗时+网络分段+横向对照分析 | "登录耗时太长，分析一下原因" | 二/三 |
| 13 | 交付前审计 | 客户用语扫描、页码连续、文本溢出、几何越界校验 | （自动执行，无需触发） | 全局 |
| 14 | 单样本分析 | 散点图列失败样本 uid → 读单样本内容（错误分析/网络瀑布/步骤）做超时归因 | "分析一下这个超时样本的原因" | 一 |
| 15 | 失败样本分类分析 | 先读正常样本基线 → 失败样本按类型分类汇总 → 每类逐类分析，写入 Excel 新 sheet 与 agent 数据 | "把失败样本分类分析一下，这是报告重点" | 一 |
| 16 | 根据采集数据完成 PPT | 采集目录 → gen_report.py（SVG，版式沿用客户成品）→ ppt-master 质检 → 原生 PPTX；按客户 App 风格选品牌色系 | "用采集的数据出一份 PPT 报告" | 三 |
| 17 | 根据报告模板完成 PPT | 复制用户模板 → 填封面/数据槽 → 无数值槽时按模板视觉追加数据页+失败分析页 | "用这个模板做报告" | 二 |
| 18 | 有数据任务清单 | 应用名 → 逐任务探测 pointTotal/首末日期 → 只列有数据的任务供用户勾选 | "九江银行 iOS 有哪些任务有数据" | 一 |
| 19 | 多任务合并报告 | 用户选 2+ 任务 → Σ成功/Σ总数 合并可用性 → 一份报告（一任务一页业务可用性） | "这几个任务合成一份报告" | 二/三 |
| 20 | 内嵌对比分析章 | 指定对比对象任务 → 自动加 4 页对比章（说明/综合/业务/结论），章号页码顺延 | "和竞品做一份对比报告" | 三 |
| 21 | Studio 统一入口 | `aib_studio.py` 统一 fetch/build/bind/theme/manifest/issues/validate/doctor | "安装后怎么生成和校验报告" | 全局 |
| 22 | 原生多形态生成 | availability/alarm/journey/portfolio/comparison/competitor/score/pc-app，图表和表格为原生对象 | "出一份告警月报/旅程月报/四方竞品报告" | Studio |
| 23 | 指标契约与问题索引 | manifest 记录来源/公式/窗口/覆盖/空状态；issue_index 记录证据 hash | "这些数字从哪里来、是否抽样" | Studio |
| 24 | 语义模板绑定 | dry-run 预览；文本、表格、图表 XML 与嵌入工作簿同步；缺槽位阻断 | "按模板更新所有数据，先预览" | Studio |
| 25 | 主题资产库 | 继承模板画布、字体、颜色、背景、Logo；SHA256 去重 | "提取这份客户报告的主题" | Studio |
| 26 | 交付校验 | 检查越界、ZIP、原生对象、绑定文本/表格/图表与工作簿数值 | "验证这份 PPT 数据是否一致" | Studio |

**列出能力**：用户问"这个 skill 能做什么 / 包含哪些技能"时，把上表 26 项按模块分组复述，不要展开规则细节。

## 安装与环境（任意 agent 通用）

详见 `README.md`。摘要：
1. 把整个 skill 目录放到 agent 的 skills 目录（`~/.claude/skills/` / `~/.codex/skills/` / `~/.workbuddy/skills/`）
2. `python3 setup.py --install`（8 个依赖；PPT 导出引擎 ppt-master 已内嵌在 `vendor/`，无需另装）
3. `python3 scripts/selftest.py` → 基础与 Studio 汇总 16/16（随用例扩展，以实际输出为准）

frontmatter 的 `name` + `description` 是触发入口，agent 按语义匹配自然语言调用。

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

## Studio 安装后快速路由

完整命令见 `README.md`。优先按用户目标选择，不再只有单一可用性模板：

| 用户目标 | 命令/入口 |
|---|---|
| 账号 → 数据 → 一份报告 | `aib_report.py ... --studio --form availability` |
| 已有采集目录 → 原生报告 | `aib_studio.py build --run RUN --form availability --task-id ID --out report.pptx` |
| 告警复盘 | `--form alarm` |
| 业务旅程 | `--form journey --spec report_spec.json`（必须有 journeys 映射） |
| 多应用运营 | `--form portfolio` |
| 上期/版本/运营商对比 | `--form comparison` + baseline 或 `spec.dimension` |
| 主任务 + 多竞品 | `--form competitor`，2+ 任务，spec.main_task_id 指定主体 |
| 可审计评分 | `--form score --spec ...`（必须给权重和 min/max） |
| PC/Web/CDN 外部数据 | `--form pc-app --external-data ...`（独立 JSON provider，非在线 PC 采集） |
| 成品模板全量更新 | `aib_studio.py bind ... --dry-run`，确认后正式 bind，再 `validate --binding-report` |
| 复用客户风格 | `aib_studio.py theme extract`，下一次 `build --theme` |
| 旧客户复杂版式 | `aib_studio.py legacy ...` 或原 `aib_report.py` |

Studio 每次 build 都同时产出 `.manifest.json`、`.binding_data.json`、`.provenance.json` 和 `.validation.json`。结构校验通过不代表逐页视觉检查完成，客户交付前仍需 PowerPoint/WPS 渲染复核。

---

## 报告形态谱系（48 份 PPT 全量复核）

`references/报告范式规范.md` —— `~/Downloads/报告/` 全部 PPTX + 用户补充两份，共 **48 份、1978 页、48/48 解析成功**；2 组精确重复，去重后 46 份内容。另有 2 份 PDF 历史参考。
原始数据：项目目录 `报告全量复盘_20261209/`（逐页结构、图表 XML、字体颜色、CSV 汇总与视觉抽查）。
改进路线：`references/技能改进路线_20261209.md`——其中列的是待办能力，不代表已经实现。

**15 类形态，按 `章节命名体系 + 画布 + 内容密度` 三者共同识别**：

| # | 形态 | 章节体系（识别标志） | 画布 | 页数 | 什么时候用 |
|---|---|---|---|---|---|
| 1 | 横向竞品分析 | 测评情况说明/测评数据对比/测评总结 | **1344×864 或 1536×864** | 32–68 | 同行对比，指标矩阵 |
| 2 | 纵向版本对比 | 评测说明/综合评分/详情分析/总结/附录 | 1280×720 | 42–66 | 自家版本迭代（带综合评分） |
| 3 | 编号式竞品分析 | `1.1 测评内容说明` / `2.3 对比--启动` | 1280×720 | 43 | 旧版同行对比 |
| 4 | **可用性监测** | 测试说明/测试范围与业务覆盖/本期测试概览/…/附录 | 1280×720 | 38–42 | **本 skill 主线**（周报/月报） |
| 5 | 周期拨测汇总 | 拨测说明/拨测情况/拨测总结 | 1280×720 | 15–24 | 问题清单驱动 |
| 6 | 运行态势报告 | 项目概览/运行态势与分析/问题风险与建议 | 1280×720 | 24 | 多应用/多小程序年度运营 |
| 7 | 服务汇报 | Part 1/2/3 | 1280×720 | 27 | 半年度讲服务价值 |
| 8 | 专题分析 | 拨测概况/核心结论/指标总览/各维度/建议 | 1280×720 | 12 | 单维度深挖（如网络质量） |
| 9 | POC 汇报 | 问题总结/测试方案/数据分析 | 1280×720 | 12–20 | 售前验证 |
| 10 | 问题排查单 | 测试1/测试2/测试总结 | 1280×720 | 5 | 单点故障定位 |
| 11 | 小程序测试 | 带分页标记 `01 测试说明 (1/2)` | **960×540** | 18 | 小程序专项 |
| 12 | 产品介绍 | 产品简介/使用场景/特点/指标/功能 | 1280×720 | 26 | 售前物料 |
| 13 | **业务旅程月报** | `情况概述 Overview / 发现问题 Problems found`（中英） | 1280×720 | 14 | 国际品牌看"哪条业务旅程断了" |
| 14 | **告警驱动月报** | `告警问题汇总 / 拨测总结 / 拨测说明`（告警前置） | 1280×720 | 24 | 看"这期报了几次警、修没修" |
| 15 | **PC + App 综合拨测** | PC测试总览/PC报告分析/APP满足说明/APP报告分析/脚本录制场景 | 1280×720 | 111 | PC/Web、CDN、文件下载与 App 场景混合交付，需独立 provider |

**月报有三种切法，别只认一种**（详见规范 3.7）：#4 关心整体运行质量（26–42 页）/ #13 关心业务旅程（14 页，一问一句 + 次数）/ #14 关心告警复盘（24 页，告警章节放最前）。

**三条硬约束**（混用就露馅）：

1. **画布继承具体模板，不按形态猜**：实测 1280×720、1344×864、1536×864、960×540 四种；#1 内部也有两种宽画布。
2. **章节命名体系跟形态绑定**：`测评`(#1#2#3) / `测试`(#4#5#11) / `拨测`(#5#6) / `Part`(#7)。客户看过的报告会形成预期，换名字显得不专业。
3. **无数据章节直接删**，目录里也不列；不以“待补充”页面凑页数。

**标题句式分形态，别搞反**：

- 竞品类（#1#2#3）：**机械式** `iOS 同行业对比---平均DNS耗时`、`2.3 业务交易耗时对比--启动`（实测 440 处）——横向扫读，不要结论式。
- 监测类（#4–#7）：**结论式** `02 可用性趋势：全程稳定在 90% 以上`、`03 问题业务（一）：无感加油全程不可用`。
- 排查类（#10）：**现象式** `测试1：iOS26.5版本测试（页面高度异常，白屏）`。

**问题发现页（#5 核心，也用于 #4 失败分析）**：

```
标题：问题发现：登录弹出人脸识别页面
标签：视频回放 / 故障截图 + 时间区间
现象：（具体到什么按钮、什么表现、持续多久）
平台发现：1. …… 2. ……（编号列证据，每条可回溯到样本/日志/截图）
建议：具体到接口 / 参数 / 排期
```

选型走 `报告范式规范.md` 第二节决策树；出报告前对照第八节自检清单逐条过。

---

## 接口分类索引（342 接口 / 22 分类，2026-12-08 CDP 逆向）

完整分类表：`references/听云平台接口分类总表.md`；机器可读：`references/api_catalog.json`。
程序里直接用注册表，不要硬编码路径：

```python
import sys; sys.path.insert(0, "$SKILL_DIR/scripts")
import aib_collect as ac

ac.catalog_index()                 # {分类: [路径...]}
ac.find_endpoint("scatter-sample") # [(分类, path, methods, status)] 模糊搜
ac.api_call(s, "task", "/appops/task/simple/find", body={})        # 自动补 t/frUrl、分 json/form 两族
ac.scatter_samples(s, 9332, begin_ms, end_ms, page_size=500)       # 单任务全部样本（含 taskUID）
ac.sample_evidence(s, uid, st, et)                                 # 单样本六类证据一次拉齐
```

| 分类 | key | 接口数 | 典型接口 |
|---|---|---|---|
| 会话与鉴权 | `session` | 8 | `user/info` `condition/init` `uuid/websocket` |
| 概览与仪表盘 | `overview` | 4 | `report-data/overview/*` `aib-report-data/overview-step` |
| 数据分析报表 | `report_data` | 23 | `report-data/{trend,dimension,map,scatter}/{task,step,error,network}/*` |
| 样本级证据与媒体 | `sample_evidence` | 31 | `aib-report-data/scatter-sample-*` `video-slices` `report-data/image` `auth.po/*` |
| 任务管理 | `task` | 17 | `task/simple/find` `task/list/{page}/{size}` `task/status` |
| 应用管理 | `app` | 17 | `app/list/{page}/{size}` `appConcise/list/distinct/{appId}` |
| 脚本与用例 | `script` | 18 | `script/list/{page}/{size}` `script/find` `script/version/list` |
| 节点与设备 | `device` | 14 | `nodeGroup/list` `nodeGroup/latitude/find` `os/list` `hdModel/list` |
| 资源与文件 | `resource` | 14 | `resource/list` `sysFile/list` `androidAppVersion/list` |
| 警报管理 | `alarm` | 22 | `alarmV2/list` `alarmV2/log-list` `alarmV2/log-table/{id}` `alarmStatic/task` |
| 报告管理 | `report` | 16 | `report/list` `inspection-report/list` `report-data/exportExcel` `report-data/excel` |
| 行情监控 | `finbench` | 23 | `finbench/market_data/*` `finbench/market_task/*` |
| 智能探测 | `npm` | 6 | `network_task/list` `aib-report-data/npm-*` |
| AI幻方 | `aivision` | 15 | `api/aivision/pages` `api/ai/conversations/*` `api/pages/{id}/agent-data` |
| 远程桌面与真机 | `remote` | 15 | `multi-device-cfg/*` `remoteDesktop/record/*` `websocket/v1_1/*` |
| 噪点管理 | `noise` | 8 | `noise-strategy/list` `noise-strategy/scatter` |
| 自动化任务 | `automatic` | 5 | `automatic/list` `automatic/log` |
| 云管理与子账号 | `cloud` | 10 | `cloudManage/subaccount/list` `cloudManage/record/list` |
| 管理端 admin | `admin` | 15 | 全部 **403**（需 isAdmin=true） |
| 计费与用量 | `bill` | 4 | `bill/currConfig` `bill/used` |
| 调试与错误日志 | `log` | 4 | `debugLog/list` `errorLog/list` |

**三条新增铁律（都踩过坑）**：

1. **`jsonCondition` 必须 URL 编码**。手拼 `jsonCondition={"a":1}` 不编码 → 服务端**静默返回 `{"status":200}` 且无 data**，不报错不提示。用 `data={"jsonCondition": json.dumps(...)}`。
2. **`relativeTime` 才是查询窗口**（分钟）。`beginTime/endTime` 只是展示值；`relativeTime=0` 返回空。1440=今天 / 10080=7天 / 43200=30天。
3. **`frUrl` 缺失会被 302 到 CAS**。格式 `https://wukong1.tingyun.com/aib-web%23/layout-container/<页面路由>`。

**样本容量**：`report-data/scatter/task/table-json-table/single-1` 的 `tableField.sizePerPage` 实测可设 500；增强采集使用 1000。**页大小不等于已取全量**：单任务散点样本存在 2000 上限，长周期必须在指标契约里标注覆盖数与是否抽样。

---

## 技能一 · 查询下载整理平台数据（第一个技能，必须先做）

**这是本 skill 的第一个技能**：用户提供账号密码 + 指定任务（一个或多个）/应用 + 时间范围，
从听云平台查询下载数据并整理成**一份详细数据报告**。用户没给全参数时，按下面门禁一次问全。

### 输入门禁（缺什么问什么，一次问全，不要猜）

| 输入 | 说明 | 缺失处理 |
|---|---|---|
| 账号密码 | 听云 AIB 账号（标准 CAS 登录，未开多因子则零验证码） | 问 |
| 任务 或 应用 | 任务 ID / 任务名子串（可多个）；或应用名 → **必须先跑 `list` 列出该应用下有数据的任务，由用户勾选**（可多选） | 问 |
| 时间范围 | 起止日期 `YYYY-MM-DD` | 问 |

门禁铁律：
- 应用名给定时，**只把 `has_data=true` 的任务交给用户**；无数据的任务不列进选择集，除非用户点名要它（此时显式提示「该任务在探测窗口内无数据」）。
- 任务与周期**都由用户定**，不替用户猜；用户只说「出个报告」时，先把有数据任务清单 + 可选周期摆出来，等回答再采集。
- 多任务合并是默认支持的（见下文「多任务合并口径」）；用户选 2 个及以上即出一份合并报告，不拆成多份。

### 交互流程（三步）

**第 1 步 · 选任务（带数据可用性）**。用户给应用名或模糊任务名时，先列清单让用户确认：
```bash
"$PY" "$SKILL_DIR/scripts/aib_data.py" list \
  --username "$USER" --password "$PASS" \
  --app-name "秦农" --probe-days 180 --out "$RUN"
```
`list` 默认逐任务探测数据可用性（`--no-probe` 可跳过），输出 `task_list.json` 每个任务带
`has_data / point_total / slices / first_date / last_date`，并按应用打印「N 个任务，M 个有数据」。
把**有数据**的任务做成选择项（含 ID / 名称 / 端 / 步数 / 数据跨度 / 近周期探测数）交给用户，
由用户决定用哪几个、用哪段周期。用户已给精确 task-id 时跳过此步。

**第 2 步 · 采集整理**（fetch 封装 aib_collect.py 采集 + aib_analyze.py 口径分析）：
```bash
"$PY" "$SKILL_DIR/scripts/aib_data.py" fetch \
  --username "$USER" --password "$PASS" \
  --task-id 9822 --begin 2026-12-02 --end 2026-12-04 --out "$RUN"
```
也可用 `--task-name "秦农银行"`（子串）或 `--app-name "秦农"`（该应用下全部任务）；
多个任务重复传 `--task-id`。多任务 fetch 的产物全部带任务归属：样本 `task_id`、失败类型
`task_ids`、`enrich` 按所选任务合并（设备计数求和、请求错误合并、性能分片池化）。

> ⚠️ 依赖：`aib_export.py` 需要 `openpyxl` / `python-pptx`。用系统 Python 跑 fetch 常因缺依赖
> 在最后一步失败；先用 `python3 setup.py --install` 或换成装了依赖的解释器（如项目 `.venv`）。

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

### 多任务合并口径（一次报告覆盖多个任务，脚本已内建）

用户选多个任务时**出一份报告**，不拆多份。合并只在这些量上做，且全部走同一公式：

| 量 | 合并方式 |
|---|---|
| 任务可用性 | `ΣpointSucc / ΣpointTotal`（与平台加权口径一致），禁止算术平均 |
| 探测次数 / 成功 / 失败 / 超时 / 崩溃 / 卡顿 / 启动失败 / 白屏 | 逐任务求和 |
| 时间片 | 按 `period` 归并求和后重算可用性；launch/cpu/mem/flr 取该片各任务均值 |
| 日趋势 | 由合并后的时间片重算 |
| 步骤 | 保留任务归属（`task` 字段），任务内 `no` 不变；不做跨任务同名合并 |
| 关键业务整体可用性 | `1 - Σ关键步骤失败点 / Σ关键步骤总点` |
| 关键业务 100% 计数 | 只统计**有探测数据**（`total>0`）且零失败的步骤；无数据步骤单列，不计入 100% |
| 性能 | 分片池化后重算 P50/P90/峰值/离群（`aib_enrich.py` 多任务模式） |
| 设备/城市/运营商/系统 | 各任务散点表计数求和后重算分布（多任务模式下 `total` 为合计样本数） |
| 请求级错误 | 按 URL × HTTP 聚合求和 |
| 失败分析 | 失败类型按 `task_ids` 归属，报告里标注「涉及 N 个任务 / 代表样本任务」 |

报告结构随之调整：测试说明增加「测试任务」行（任务数 + 名称）；范围页改为逐任务清单
（步数 / 关键业务 / 探测 / 可用性）；业务可用性章**一任务一页**；耗时页跨任务取前 16 条，
重名步骤加任务号后缀。单任务报告的版式与数字完全不变。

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
# 一键流水线（推荐）：采集 → 增强 → 证据 → SVG → 质检 → PPTX，全部自动
"$PY" "$SKILL_DIR/scripts/aib_report.py" \
  --username "$USER" --password "$PASS" --task-id <tid> \
  --begin <YYYY-MM-DD> --end <YYYY-MM-DD> --brand <qinnong|shaanxi|adidas> \
  --title "<客户> App监测报告" --work "$WORK_DIR/<客户>报告"

# 分步时：ppt-master 引擎内嵌在 $SKILL_DIR/vendor/ppt-master/scripts/（无需另装），质检/导出命令：
PPTM="$SKILL_DIR/vendor/ppt-master/scripts"
export CODEBUDDY_SAFE_DELETE_BULK_APPROVAL_ENABLED=0
"$PY" "$PPTM/compact_svg_styles.py" "$PROJ/svg_output" --inplace
"$PY" "$PPTM/svg_quality_checker.py" "$PROJ" --quick-generate --canonical-authoring --stage final --json
"$PY" "$PPTM/svg_to_pptx.py" "$PROJ" --quick-generate --no-notes -o "<输出>.pptx"
```

**品牌色系按客户 App 风格定**（dashi-ppt 的"风格跟内容走"原则）：

| 客户类型 | --brand | 主色 | 适用 |
|---|---|---|---|
| 红色系品牌（秦农等农商行） | `qinnong` | #E42028 秦农红 | 官网 logo 像素采样 |
| 绿色系品牌（信合等） | `shaanxi` | #00602B 信合绿 | VI 规范 |
| 黑白 / 运动品牌（adidas） | `adidas` | #1A1A1A 近黑 | 品牌 logo |
| 其他客户 | 在 `gen_report.py` 的 `BRANDS` 字典加一组 | 主色 + 深色标题 + 浅卡底 + 分隔线 | 取自 App 图标 / 官网 |

语义色（绿 OK / 琥珀 WARN / 红 BAD）不随品牌变，由 `sem(可用性)` 自动判定。

**章节结构（用户 2026-12-08 定稿：6 固定 + 2 可选，章号自动）**

| 序 | 章节 | 触发条件 |
|---|---|---|
| 固定 | 01 测试说明 | 总是出 |
| 固定 | 02 任务可用性与失败分析 | 总是出；失败分析页数 = 失败类型数 |
| 固定 | 03 业务可用性与失败分析 | 总是出；多任务时一任务一页可用性 |
| 固定 | 04 性能分析 | 总是出；`needs_analysis` 为真再加一页分析 |
| 可选 | 05 网络数据分析 | `D.nreq > 0`（平台有请求级数据）才出；无数据整章不加，错误明细页另按 `req_errors.urls` |
| 可选 | 对比分析 | 传入 `--compare-run` + `--compare-task-id` 才出（4 页：说明 / 综合 / 相同业务 / 结论） |
| 固定 | 总结 | 总是出 |
| 固定 | 附录 | 总是出（平台介绍 3 页 + 指标说明 + 尾页） |

章号由 `add_chapter()` 按装配顺序生成（`01..0N`），两个可选章任意组合都不重号；目录按条目数
自适应分行（≤8 章不重叠），页码以实际装配顺序回写。封面 → 目录之后依次排章。

对比章调用：
```bash
"$PY" "$SKILL_DIR/scripts/gen_report.py" --run "$RUN" --task-id 9344 \
  --compare-run "$COMPETITOR_RUN" --compare-task-id 8235 \
  --brand jiujiang --title "九江银行 vs XX" --out "$PROJ/svg_output"
```
对比口径：同周期原始数据；可用性同公式；业务耗时只比两侧**同名**关键步骤；占优判定
可用性/耗时/占用按指标方向取优，差值 <1% 记持平；竞品侧一律中性色 `#5B6B7C`。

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

### 5.3 标准结构 · 单应用/多任务监控报告（6 固定 + 2 可选，20±6 页）

```
必出 01 测试说明：应用与版本 / 端 / 任务（多任务时列任务名）/ 周期 / 节点设备分布 / 业务覆盖 / 本期概览
必出 02 任务可用性与失败分析：加权可用性 Hero → 日趋势 → 失败分析（一失败类型一页）
必出 03 业务可用性与失败分析：仅关键步骤（keyStep）→ 关键业务耗时（前 16 条）
必出 04 性能分析：性能 KPI + 分片稳定性；有离群片或指标偏高再加一页逐项分析
可选 05 网络数据分析：仅当平台有请求级数据（nreq>0）才出；有错误明细再附一页
可选 0N 对比分析：仅当指定 --compare-run/--compare-task-id 才出（说明 / 综合 / 业务 / 结论）
必出 0N 总结：数据结论一览（数据优先模式无归因）
必出 0N 附录：平台介绍 ×3 + 指标说明（references/指标系统v2.xlsx，41 项指标）+ 尾页
```
> 章号不写死：由 `add_chapter()` 按装配顺序生成，两个可选章任意组合都不重号；
> 早期版本曾把「06 故障分析」并进 02 章，本文以本节为准。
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

### 5.5 内嵌对比章（4 页，脚本生成，插在总结前）

`gen_report.py --compare-run <对比对象采集目录> --compare-task-id <id>` 自动加章：
对比说明（双主体 + 口径）→ 综合对比（可用性/探测/崩溃率/启动/CPU/内存/丢帧/错误率，逐项标占优方）→
相同业务耗时（只比同名关键步骤，双条对照）→ 对比结论（占优/落后/持平 + 差异来源）。
章号由 `add_chapter()` 顺延，总结与附录自动后移；竞品侧统一中性色 `#5B6B7C`。

模板改页路径（模块二）仍可手工插章，但先看脚本能否直接出：能出就不要手工搬页。

---

## 口径铁律（全局，脚本已内建，引用数字时也要守）

**⚠️ 散点接口有样本上限，报告里必须标口径（2026-12-08 实测）**

`scatter/task/table-json-table` 与散点图接口**单任务最多返回 2000 个样本**。
30 天窗口的任务有 3981 次探测，散点只回 2000（约 50%）。

后果：`summary.json`（趋势报表口径，全量）与 `uids_all.json`（散点口径，抽样）的失败数会不一致——
月度报告里出现「探测 7951 / 失败 710」与「失败分析 633+23=656」并存。

处理规则：
- **主口径用趋势报表**（Σ成功/Σ总数），失败分析页必须加脚注说明是抽样；
- 窗口 > 14 天时先估算：`探测数 × 天数 / 30 > 2000` 就该预告抽样；
- 不要用抽样数去修正全量数，也不要因为两者不一致就改数字。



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
| 有网络数据的应用生成崩：`NameError: name 'num'` | 已修（`p18(num=...)` 动态章号）；若回退旧版必现，检查 `p18` 是否带 `num` 形参 |
| fetch 末尾 `[FATAL] 需要 openpyxl` | 跑 fetch 的解释器缺依赖：`python3 setup.py --install` 或换项目 venv |
| `enrich` 报 `agent_data.json 不存在` | 旧版把 enrich 排在 export 前；现版已改为「导出后 enrich」，单独补跑需先 export |
| 出报告 abort「所选任务在该周期内无探测数据」 | 正确阻断：换周期或换任务，不要生成零值报告 |
| 多任务报告失败页串任务 | `uids_all.json` 样本必须带 `task_id`（现版自动打标），`failure_analysis` 类型带 `task_ids` |
| 合并报告关键业务「N 项中 M 项 100%」对不上 | 现版只统计 `total>0` 的步骤，无数据步骤单列「本期无探测数据」 |
| 目录第 7、8 条重叠 | 旧版最后一条固定 y=534；现版按条目数分行，≤8 章不重叠 |
| 用户中途改口径 | 从原始 deck 重跑，不在已改文件上叠加 |
| 捆绑 Python 无 requests | 采集走有依赖的环境或 `pip install requests openpyxl python-pptx` |

## 测试自检

装好后先跑离线自检（无需账密，内置样本数据）：
```bash
"$PY" "$SKILL_DIR/scripts/selftest.py" [--deck 成品.pptx]
```
验证脚本语法、依赖、xlsx 聚合、详细数据报告、旧 SVG 生成、成品校验，以及 Studio 的指标契约、语义绑定、原生图表/表格、八种形态、主题、证据和失败分支。当前基础 15 项 + Studio 汇总 1 项，合计 16/16；Studio 内部为 11/11（含竞品测评结构与排名）。在线功能（list/fetch）用用户账密实测：先 `list` 列任务确认，再 `fetch --task-id` 采集，核对对话摘要的可用性/探测次数与平台概览一致。

## 参考文件（随 skill 分发，按序读）

1. `references/指标系统v2.xlsx` —— 41 项指标 × 分类 × iOS 定义 × 开发状态（openpyxl 读 iOS 列）
2. `references/api_catalog.json` —— **342 接口 × 22 分类**机器可读总表（`aib_collect.CATALOG` / `catalog_index()` / `find_endpoint()` 直接读）
3. `references/听云平台接口分类总表.md` —— 342 接口分类索引（人读版，含状态与读写标记）
3b. `references/报告范式规范.md` —— **15 类报告形态谱系**（含月报三切法、PC+App 综合）+ 选型决策树 + 核心骨架 + 标题句式 + 六类证据 + 自检清单（48 份 PPT 全量复核）
3c. `references/技能改进路线_20261209.md` —— P0/P1/P2 改进项与实施状态；已完成项对应 Studio 代码和自检，未实现项会明确标注
3d. `references/report_spec.example.json` / `template_slots.example.json` / `pc_web.example.json` —— Studio 报告规格、语义绑定和 PC/Web 外部数据示例
4. `references/听云AIB平台数据接口全量清单.md` —— 早期 59 接口字典 + CAS 登录机制（历史版，补充参考）
5. `references/听云AIB报告_AI执行方案.md` —— 采集/口径/校验全部实测细节
6. `references/听云AIB平台数据采集与报告编写经验文档.md` —— 指标字段字典
7. `scripts/` —— **aib_studio.py（统一新入口）+ studio/（契约/绑定/组件/生成/主题/证据/校验）**；aib_report.py（一键流水线，`--studio` 可切新链路）/ aib_data.py（采集入口）/ aib_collect.py / aib_analyze.py / gen_report.py（Legacy SVG）/ aib_enrich.py / aib_evidence.py / selftest.py + selftest_studio.py；其余旧脚本继续保留兼容。

> 平台账号、会话凭据不随 skill 分发；由用户本轮提供或目标环境的 MCP 配置提供。

---

## 修复记录

### v3.0（2026-12-09 · Studio 原生报告与可信绑定）

| # | 改进 | 实现 |
|---|---|---|
| 1 | 模板只改文本、图表/表格可能残留旧值 | 新增语义绑定：文本、表格、chart XML 与嵌入工作簿同步，支持 dry-run 与严格阻断 |
| 2 | 报告数字缺少来源与抽样语义 | 新增 metric manifest、逐页 provenance、空状态枚举、散点覆盖和失败分析截断校验 |
| 3 | 从零生成没有原生图表/表格 | 新增 NativeDeck，原生柱状/折线图表、表格与嵌入工作簿 |
| 4 | 只有单一可用性叙事 | 新增 availability/alarm/journey/portfolio/comparison/competitor/score/pc-app 八种形态 |
| 5 | 缺版本、月度、运营商等比较 | 新增 baseline manifest 对比与 enrich 维度指标聚合 |
| 6 | 证据只按失败类型展示 | 新增 issue index，按任务/步骤/原因/URL/版本聚合，证据文件带 hash |
| 7 | 品牌与画布硬编码 | 新增模板主题资产库，继承画布、字体、颜色、背景与 Logo |
| 8 | 旧自检覆盖不到新风险 | 新增 selftest_studio 10 项，主 selftest 汇总 16/16 |
| 9 | 使用入口分散 | 新增 aib_studio 统一 CLI；aib_report 增加 `--studio`；Legacy 保留兼容 |

### v2.1（2026-12-08 · 三条需求验收 + 九江银行 iOS 实测）

| # | 缺陷 | 修复 |
|---|---|---|
| 1 | 有网络数据必崩（`p18` 用未定义 `num`） | `p18(num)` 形参 + 调用传入动态章号 |
| 2 | 章号只按「有无网络章」二选一，加不了第二个可选章 | `add_chapter()` 按装配顺序发号，`p18b/p_summary` 去默认章号 |
| 3 | 8 章目录第 7、8 条同坐标重叠 | `p02` 按条目数算行距与卡高，末条奇偶自适应 |
| 4 | 应用版本缺失打印 `版本 None` | 回退链：任务定义 → 样本 `app_version` → 「版本未标注」 |
| 5 | 端侧硬编码 iOS | 读 `appOsType` 映射；应用名走 `app_map.json` |
| 6 | 节点设备分布显示占比 | 只列名称（`合肥市　南昌市`），超 4 项给「等 N 种」 |
| 7 | 无数据任务崩 `TypeError` / 谎报 0% | 生成前 `Σtotal==0` 直接阻断并给任务名 |
| 8 | 空关键业务被算进「100%」 | 只统计 `total>0` 且零失败；无数据单列 |
| 9 | 用户指定应用时查不出有数据任务 | `list --probe-data`（默认开）逐任务探测 `has_data/point_total/first/last` |
| 10 | 多任务无法合并成一份报告 | `--task-id` 多值 + `load_tasks()` 合并 + 一任务一页业务可用性 |
| 11 | 多任务 run 出单任务报告会串失败类型 | 样本带 `task_id`、失败类型带 `task_ids`、`_filter_fa()` 按任务过滤 |
| 12 | enrich 排在 export 前必然失败；只采首个任务 | 顺序改为导出后 enrich；多任务一次传入并合并 |
| 13 | 无对比分析章 | `--compare-run/--compare-task-id` 自动加 4 页对比章 |
| 14 | 流水线不校验生成结果，崩了照常导出 | `aib_report.py` 检查 `gen_report` 返回码 |
| 15 | 自检覆盖不到网络章/缺版本/8 章/合并 | selftest 增 5 条回归用例（现 15/15） |
| 16 | 测试说明长文本在「·」处硬切出尾缀「·」 | `split_two()` 按分隔符择优断行，两段都不超宽 |
| 17 | 多任务失败样本上千时 enrich 逐样本扫 waterfall 过慢 | `--fail-sample-cap`（默认 150）等距抽样，实测 662 失败样本 3 分钟出结果 |
