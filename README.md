# 听云 AIB 报告 Skill

从听云平台账号、导出文件或成品 PPT，生成可校验、可溯源的客户交付报告。

当前有两条生成链路：

- **Studio（推荐）**：PowerPoint 原生图表/表格，指标契约、问题证据索引、语义模板绑定，支持 8 种报告形态。
- **Legacy SVG**：保留已交付客户的复杂版式，继续用于陕西信合、秦农、九江等既有样式。

## 一、安装

要求 Python ≥ 3.9。

### 1. 放入技能目录

```bash
git clone https://github.com/rskdwypy-pixel/tingyun-report.git
```

按使用的 Agent 选择一种安装方式：

```bash
# Claude Code
ln -s "$PWD/tingyun-report" ~/.claude/skills/tingyun-aib-report

# Codex
ln -s "$PWD/tingyun-report" ~/.codex/skills/tingyun-aib-report

# WorkBuddy / DSH
ln -s "$PWD/tingyun-report" ~/.workbuddy/skills/tingyun-aib-report
```

也可以直接复制整个目录。不要只复制 `SKILL.md`，脚本、参考文档和 `vendor/` 都需要保留。

### 2. 安装依赖并检查

```bash
cd tingyun-report
python3 setup.py --install
python3 scripts/aib_studio.py doctor
python3 scripts/selftest.py
```

当前自检包含基础 15 项和 Studio 扩展 10 项，汇总应为 **16/16 通过**。全部离线，不需要平台账号。

日常只用 Studio 离线生成时，核心依赖是 `python-pptx openpyxl Pillow lxml`；完整在线采集和旧 SVG 链路依赖由 `setup.py` 一次装齐。

## 二、安装后最常用的两种方式

### 方式 A：对 Agent 直接说

安装后无需记命令，可以直接描述任务：

- “用听云账号查任务 9344，采 12-01 到 12-07，出一份可用性周报。”
- “用这份采集目录生成告警驱动月报。”
- “把这两个任务映射成登录旅程和交易旅程，出一份业务旅程月报。”
- “用这个 PPT 模板更新文本、表格和图表，先给我绑定预览。”
- “提取这份 Adidas 报告的主题，下一期沿用。”

账号密码建议通过环境变量提供，不要写进脚本或报告：

```bash
export AIB_USERNAME='你的账号'
export AIB_PASSWORD='你的密码'
```

### 方式 B：命令行一条命令

```bash
python3 scripts/aib_report.py \
  --username "$AIB_USERNAME" --password "$AIB_PASSWORD" \
  --task-id 9342 --task-id 9344 \
  --begin 2026-12-01 --end 2026-12-07 \
  --brand jiujiang --title "九江银行iOS可用性周报" \
  --work ./jiujiang_report --studio --form availability
```

`--studio` 使用原生组件；去掉它则走旧 SVG 版式。

## 三、分步使用（最容易排查问题）

### 1. 看账号下有哪些任务

```bash
python3 scripts/aib_studio.py list \
  --username "$AIB_USERNAME" --password "$AIB_PASSWORD" \
  --app-name "九江" --out ./task_list
```

不确定任务 ID 时，先从这里选择有数据的任务。

### 2. 采集数据

```bash
python3 scripts/aib_studio.py fetch \
  --username "$AIB_USERNAME" --password "$AIB_PASSWORD" \
  --task-id 9342 --task-id 9344 \
  --begin 2026-12-01 --end 2026-12-07 \
  --out ./run
```

主要产物：

| 文件 | 用途 |
|---|---|
| `run/agent_data.json` | 报告生成的结构化输入 |
| `run/summary.json` | 趋势报表主口径汇总 |
| `run/enrich.json` | 设备、运营商、样本覆盖、请求错误与性能增强 |
| `run/failure_analysis.json` | 失败分类与代表样本 |
| `run/采集数据_用户可读.xlsx` | 交付给用户的采集明细 |
| `run/evidence/` | 截图、视频与单样本证据 |

### 3. 生成报告

```bash
python3 scripts/aib_studio.py build \
  --run ./run --form availability \
  --task-id 9342 --task-id 9344 \
  --title "九江银行iOS可用性周报" \
  --out ./report.pptx
```

生成后会自动做结构校验。输出目录还包括：

- `report.manifest.json`：每个指标的来源、公式、窗口、样本覆盖和状态。
- `report.binding_data.json`：模板绑定所需的数据。
- `report.provenance.json`：逐页来源。
- `report.validation.json`：原生对象、越界、ZIP、工作簿和绑定校验结果。
- `run/issue_index.json`：问题索引与证据 hash。

## 四、八种报告形态

| `--form` | 用途 | 额外输入 |
|---|---|---|
| `availability` | 单客户可用性周报/月报 | 无 |
| `alarm` | 告警汇总、趋势、问题详情和修复闭环 | 有告警数据最佳；无告警会明确标注 |
| `journey` | 按业务旅程组织问题，支持中英双语 | `spec.journeys` |
| `portfolio` | 多应用/多任务运行态势与风险清单 | 应用元数据越完整越好 |
| `comparison` | 跨期、版本基线或运营商/机型/城市/系统维度对比 | 基线 run 或 `spec.dimension` |
| `competitor` | 一个主任务 + 多个竞品的可用性、业务、性能、网络、稳定性对比 | 2+ 任务；`main_task_id` 指定主任务 |
| `score` | 可审计综合评分 | 必须提供权重和归一化区间 |
| `pc-app` | PC/Web/CDN/App 综合外部数据报告 | 独立 JSON，不是 PC 在线采集器 |

获取完整配置示例：

```bash
python3 scripts/aib_studio.py spec-example --out ./report_spec.json
```

### 业务旅程月报

在 `report_spec.json` 中配置：

```json
{
  "journeys": [
    {"name": "登录旅程", "name_en": "Login Journey", "task_ids": [9342]},
    {"name": "交易旅程", "name_en": "Transaction Journey", "task_ids": [9344]}
  ]
}
```

```bash
python3 scripts/aib_studio.py build \
  --run ./run --form journey --spec ./report_spec.json \
  --title "业务旅程月报" --out ./journey.pptx
```

旅程由配置映射，不根据任务名猜测。

### 基线对比

```bash
python3 scripts/aib_studio.py build \
  --run ./current_run --form comparison --task-id 9344 \
  --compare-run ./previous_run --compare-task-id 9344 \
  --title "本期与上期对比" --out ./comparison.pptx
```

维度对比在 spec 中设置 `"dimension": "isp"`，也支持 `hdModel`、`city`、`os`。维度数据来自重新运行后的 `enrich.json`。

### 主任务与多竞品对比

```bash
python3 scripts/aib_studio.py build \
  --run ./run --form competitor \
  --task-id 9823 --task-id 9824 --task-id 9825 --task-id 9826 \
  --spec ./competitor_spec.json \
  --title "微信竞品对比分析报告" --out ./competitor.pptx
```

`competitor_spec.json` 里用 `"main_task_id": 9823` 指定主体。报告包含四方可用性、启动与资源消耗、同名关键业务耗时、网络、稳定性、问题证据和结论；并列领先会明确写成并列，不随意选一家。

### 综合评分

必须显式配置每个指标的 `weight / min / max / higher_better`。缺配置或有效权重为 0 时会阻断，不会自行编造分数。

### PC + App

```bash
python3 scripts/aib_studio.py build \
  --form pc-app --external-data references/pc_web.example.json \
  --out ./pc_app.pptx
```

这里的 provider 是**外部 JSON 适配器**，用于已有 PC/Web/CDN 导出数据；不代表已经实现在线 PC 平台采集。

## 五、用成品 PPT 做语义绑定

Studio 支持文本 run、表格单元格、原生图表和嵌入工作簿同步更新。

### 1. 先预览，不写文件

```bash
python3 scripts/aib_studio.py bind \
  --template ./base.pptx \
  --spec references/template_slots.example.json \
  --data ./report.binding_data.json \
  --dry-run --report ./binding_preview.json
```

### 2. 确认后生成新文件

```bash
python3 scripts/aib_studio.py bind \
  --template ./base.pptx \
  --spec ./slots.json --data ./report.binding_data.json \
  --out ./bound.pptx --report ./binding.json
```

模板原件不会被覆盖。默认严格模式：缺形状、缺数据、图表系列长度不一致都会阻断。

### 3. 校验文本、表格、图表和工作簿

```bash
python3 scripts/aib_studio.py validate \
  --deck ./bound.pptx --binding-report ./binding.json \
  --out ./bound.validation.json
```

旧的 `build_from_template.py` 仍保留用于简单文本模板；需要更新图表或表格时使用上述 Studio 绑定链路。

## 六、提取并复用客户主题

```bash
python3 scripts/aib_studio.py theme extract \
  --template ./customer_deck.pptx --library ./themes \
  --name adidas --version 202611

python3 scripts/aib_studio.py theme list --library ./themes

python3 scripts/aib_studio.py build \
  --run ./run --form availability --task-id 9344 \
  --theme ./themes/theme-xxx.json \
  --title "业务监测月报" --out ./themed.pptx
```

主题包含真实画布、字体、颜色、背景和 Logo；同一模板重复提取会按 SHA256 去重。

## 七、旧版复杂版式

继续沿用原 SVG 生产线：

```bash
python3 scripts/aib_studio.py legacy \
  --username "$AIB_USERNAME" --password "$AIB_PASSWORD" \
  --task-id 9344 --begin 2026-12-01 --end 2026-12-07 \
  --brand shaanxi --title "陕西信合App测试报告" --work ./shaanxi_report
```

也可以直接使用 `scripts/aib_report.py`，参数相同。

## 八、常用检查命令

```bash
# 环境与能力
python3 scripts/aib_studio.py doctor

# 只生成指标契约
python3 scripts/aib_studio.py manifest --run ./run --out ./metrics.json

# 只生成问题索引与证据清单
python3 scripts/aib_studio.py issues --run ./run --out ./issues.json

# 校验任意 PPTX
python3 scripts/aib_studio.py validate --deck ./report.pptx --out ./validation.json

# 完整离线自检
python3 scripts/selftest.py
```

## 九、数据口径与交付边界

- 任务可用性主口径是趋势报表的 `Σ成功/Σ总数`。
- 散点/失败分析存在样本上限；长周期会标记 `TRUNCATED`，不把抽样写成全量。
- `TRUE_ZERO`、`NO_SAMPLE`、`NOT_COLLECTED`、`NO_PERMISSION`、`API_ERROR` 等状态分开处理。
- 无告警不等于无业务失败；无网络请求不等于网络无错误。
- 评分权重、旅程映射和问题修复状态都来自配置，不由模型虚构。
- Studio 的结构校验不等于逐页视觉检查。交付客户前仍应在 PowerPoint/WPS 中检查字体替换、文本换行、截图清晰度和图表标签。

## 十、常见问题

| 现象 | 处理 |
|---|---|
| CAS 登录失败 | 检查账密、是否开启多因子、是否触发登录限流 |
| 某任务无数据 | 先用 `list` 查看有数据日期，不要在零数据周期硬出报告 |
| 网络章为空 | 查 manifest 是 `NOT_COLLECTED` 还是 `TRUE_ZERO` |
| 模板绑定被阻断 | 看 binding report 的页码、shape 名和数据引用 |
| 图表数值不一致 | 跑 `validate --binding-report`，会核对图表 XML 和工作簿 |
| 中文字体替换 | 用主题继承模板字体，并在目标机器检查字体可用性 |
| 想要旧客户版式 | 用 Legacy；想要原生图表/表格，用 Studio |
