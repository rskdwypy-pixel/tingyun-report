# 听云 AIB 报告 Skill

一条命令，从听云平台账号到客户交付级 PPT 监测报告。

输入：平台账号密码 + 任务 ID + 时间范围 → 输出：**原生可编辑 PPTX**（版式沿用已交付客户的成品）+ **采集数据 Excel** + **结构化 JSON**。

报告内容：测试说明（含节点设备分布）→ 任务可用性与失败分析 → **失败单样本深度分析（六类证据交叉验证 + 故障截图）** → 业务可用性 → 性能分析 → 网络错误明细 → 总结 → 附录（平台介绍 + 指标说明）。

---

## 安装

### 1. 放到 skills 目录

```bash
git clone https://github.com/rskdwypy-pixel/tingyun-report.git
# 任选一个（按你用的 agent）：
ln -s "$PWD/tingyun-report" ~/.claude/skills/tingyun-aib-report      # Claude Code
ln -s "$PWD/tingyun-report" ~/.codex/skills/tingyun-aib-report        # Codex
ln -s "$PWD/tingyun-report" ~/.workbuddy/skills/tingyun-aib-report    # WorkBuddy / DSH
```

也可以直接把目录拷过去。装好后 agent 按自然语言自动触发（说"用听云数据出一份报告"即可），不需要报 skill 名。

### 2. 装依赖（Python ≥ 3.9）

```bash
cd tingyun-report
python3 setup.py            # 检查缺什么
python3 setup.py --install  # 自动安装（8 个包，约 1 分钟）
```

依赖：`requests openpyxl python-pptx Pillow PyYAML numpy lxml PyMuPDF`。后 5 个是内嵌的 PPT 导出引擎（[ppt-master](https://github.com/hugohe3/ppt-master)，MIT）所需。

### 3. 自检

```bash
python3 scripts/selftest.py
```

期望输出 `结果：10/10 通过`。全部离线，不需要账号。

---

## 使用

### 方式一：一条命令（推荐）

```bash
python3 scripts/aib_report.py \
  --username <听云账号> --password <密码> \
  --task-id 8439 --begin 2026-12-01 --end 2026-12-07 \
  --brand adidas --title "adidas App监测报告" \
  --work ./adidas_report
```

跑完在 `./adidas_report/` 下得到：

| 文件 | 说明 |
|---|---|
| `adidas App监测报告_2026-12-01_12-07.pptx` | 交付报告，原生可编辑 |
| `collect/采集数据_用户可读.xlsx` | 8 sheet：任务/时段/步骤/单样本清单/失败分类/逐类分析 |
| `collect/agent_data.json` | 结构化数据，供其他 agent 或工具使用 |
| `collect/evidence/` | 失败样本的截图、视频、脚本日志、性能序列 |

`--brand` 按客户 App 风格选：`qinnong`（秦农红）/ `shaanxi`（信合绿）/ `adidas`（黑白）。其他客户在 `scripts/gen_report.py` 的 `BRANDS` 字典加一组即可。

### 方式二：让 agent 调用

装好后直接对 agent 说：

> 用听云账号 xxx / xxx，任务 9819，采 12-01 到 12-07，出一份陕西信合的监测报告

Agent 会读 `SKILL.md` 按流程执行。SKILL.md 里写了每一步的命令、口径铁律、交付规范（无内部说明、附录固定 4 页、失败分析页六类证据、结论句数据驱动等）。

### 方式三：分步执行

```bash
S=scripts; RUN=./work/collect
python3 $S/aib_data.py list   --username .. --password .. --task-name "信合" --out $RUN     # 先看有哪些任务
python3 $S/aib_data.py fetch  --username .. --password .. --task-id 9819 --begin .. --end .. --out $RUN
python3 $S/aib_enrich.py      --run $RUN --task-id 9819 --state $RUN/state.json --out $RUN/enrich.json
python3 $S/gen_report.py      --run $RUN --task-id 9819 --brand shaanxi --title "陕西信合App监测报告" --state $RUN/state.json --out ./proj/svg_output
python3 vendor/ppt-master/scripts/compact_svg_styles.py ./proj/svg_output --inplace
python3 vendor/ppt-master/scripts/svg_quality_checker.py ./proj --quick-generate --canonical-authoring --stage final --json
python3 vendor/ppt-master/scripts/svg_to_pptx.py ./proj --quick-generate --no-notes -o 报告.pptx
```

---

## 报告怎么生成的

```
采集 ─→ 每个时段的可用性 / 步骤 / 网络 / 警报
     ─→ 全部样本的 uid + 状态（散点图接口）
     ─→ 失败样本按类型分类（aib_failure_analysis）
     ─→ 每类失败的代表样本：六类证据（aib_evidence）
          ① 脚本日志（taskLog：OCR 结果 / 未找到文本 / 失败原话）← 第一证据
          ② 屏幕现场（失败时 OCR 识别到的文字）
          ③ 网络数据（ping 序列 + 请求级错误）
          ④ 性能数据（失败步骤窗口内 CPU / FPS / 内存）
          ⑤ 平台诊断   ⑥ 关联请求
          + 故障截图 / 视频
增强 ─→ 节点设备分布（城市 / 机型 / 运营商 / 系统）
     ─→ 请求级错误明细（URL × 状态码）
     ─→ 性能分片异常 + 水平评级
生成 ─→ SVG（版式沿用客户成品）→ 质检 → 原生 PPTX
```

**失败分析结论的推理链**：脚本原因（第一证据）→ 排除/确认网络 → 屏幕现场 → 设备状态。脚本日志没记录目标文本时，结论用中性表述，不编造。

---

## 文件结构

```
tingyun-report/
├── README.md
├── SKILL.md                  # agent 入口：流程、口径、交付规范
├── setup.py                  # 依赖检查/安装
├── scripts/
│   ├── aib_report.py         # 一键流水线
│   ├── aib_data.py           # 采集（list / fetch / import-xlsx / read-deck）
│   ├── aib_collect.py        # 平台接口（CAS 登录、59 接口）
│   ├── aib_analyze.py        # 口径归并
│   ├── aib_sample.py         # 单样本 uid + 详情
│   ├── aib_failure_analysis.py  # 失败分类 + 逐类分析
│   ├── aib_evidence.py       # 六类证据采集与交叉分析
│   ├── aib_enrich.py         # 设备维度 / 请求错误 / 性能异常
│   ├── aib_export.py         # Excel + agent_data.json
│   ├── gen_report.py         # SVG 生成器（主路线）
│   ├── build_report.py       # python-pptx 直绘（快速草稿备选）
│   ├── build_from_template.py   # 按用户模板生成
│   ├── normalize_data.py     # 格式适配
│   ├── deck_edit_lib.py      # 成品 deck 改页/校验
│   └── selftest.py           # 离线自检
├── vendor/ppt-master/        # PPT 导出引擎（MIT，已精简 17MB）
└── references/               # 平台接口清单、指标字典、执行方案
```

---

## 常见问题

| 现象 | 处理 |
|---|---|
| `CAS 登录失败（未获得 CASTGC）` | 账密错；或同会话 2 次失败触发限流，等几分钟 |
| `预检 data 非 0` | 账号开了多因子，标准登录不通 |
| 登录名带域名 | 平台账号常是 `xxx.com` 形式（如 `adidas.com`），不是 `adidas` |
| 某类趋势恒 0 行 | 正常，该周期平台无采样；报告会标注"无数据" |
| 质检报 `exceeds the root viewBox` | 页面文字越界，gen_report 会自动调整；若仍报，改 gen_report 对应页函数坐标 |
| 导出后图片在 group 里 | 正常，`<image>` 被包进 `<g>`；python-pptx 要递归 shapes 才能数到 |
| 想加新客户品牌色 | `gen_report.py` → `BRANDS` 字典加一组（B 主色 / D 深色标题 / L 浅卡底 / LINE 分隔线 / ON_DARK 深底文字色） |

---

## 已知限制

- **账号需未开多因子**（标准 CAS 登录）。
- **单样本证据需在线**：截图 / 视频 / 性能序列从平台实时拉取，离线只能出报告骨架。
- **请求级错误明细是抽样聚合**：全部失败样本 + 40 个等距抽样的成功样本（平台管理员接口无权限），不是全量。
- **报告不含竞品对比章**：对比分析是独立流程，见 SKILL.md §5.4。
- **字体**：导出用 `Arial, PingFang SC, Microsoft YaHei`，目标机器需有其中之一。
