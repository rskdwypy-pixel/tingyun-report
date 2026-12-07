# 听云 AIB 报告生产 Skill · 安装说明

## 安装

把整个 `tingyun-aib-report/` 目录拷到目标 agent 的 skills 目录：

| Agent | 目录 |
|---|---|
| Claude Code | `~/.claude/skills/tingyun-aib-report/` |
| Codex | `~/.codex/skills/tingyun-aib-report/` |
| WorkBuddy / DSH | `~/.workbuddy/skills/tingyun-aib-report/` |
| 其它遵循 SKILL.md 约定的 agent | 该 agent 的 skills 目录 |

无需改任何路径或配置。触发靠 `SKILL.md` frontmatter 的 `description`，agent 加载后按语义匹配自然语言，用户不必报 skill 名。

## 依赖

```bash
python3 -c "import requests, openpyxl, pptx; print('ok')"
```

缺什么装什么：

```bash
pip install requests openpyxl python-pptx
# 可选（渲染校验）：pip install pymupdf
```

## 目录结构

```
tingyun-aib-report/
├── SKILL.md              # 主入口：能力清单 + 三模块 + 口径铁律
├── INSTALL.md            # 本文件
├── references/           # 随技能分发的权威参考
│   ├── 指标系统v2.xlsx               # 41 项指标字典
│   ├── 听云AIB平台数据接口全量清单.md  # 59 接口 + CAS 登录
│   ├── 听云AIB报告_AI执行方案.md       # 采集/口径/校验实测细节
│   └── 听云AIB平台数据采集与报告编写经验文档.md
└── scripts/
    ├── aib_data.py       # 数据统一入口（fetch / import-xlsx / read-deck）
    ├── aib_collect.py    # 平台采集（被 fetch 调用）
    ├── aib_analyze.py    # 口径分析（被 fetch 调用）
    ├── deck_edit_lib.py  # 成品 deck 编辑公共库 + scan / verify CLI
    └── build_report.py   # 无模板从零生成 PPT
```

## 测试

### 离线自检（无需账密，装好立刻跑）
```bash
python3 "$SKILL_DIR/scripts/selftest.py"
# 带成品 PPT 时追加一项 deck 回读测试：
python3 "$SKILL_DIR/scripts/selftest.py" --deck /path/to/成品.pptx
```
内置样本数据，验证 6–7 项：脚本语法、依赖、xlsx 聚合、详细数据报告生成、从零生成 PPT、成品校验、deck 回读。全 PASS 即离线环节就绪。

### 在线测试（需用户提供账密）
```
用户：用这个账号测一下：username=XXX password=XXX，先列出应用「秦农」下的任务
→ agent 跑 aib_data.py list，对话打印应用→任务清单

用户：就采 task 9822，周期 2026-12-02 到 12-04
→ agent 跑 aib_data.py fetch --task-id 9822 --begin ... --end ...，
  对话打印数据摘要，落盘 data_report.md / summary.json / data/*.json
```
核对点：数据摘要的可用性、探测次数与平台概览页一致；data_report.md 的时段行数与平台分片数一致；关键业务数与任务定义一致。

## 自然语言触发示例

装好后，直接用大白话：

- "帮我用听云数据出一份秦农银行的报告，12-02 到 12-04"
- "这三个 xlsx 是网络错误明细，统计后加到 P22"
- "在这个成品 PPT 的附录前加一章对比分析，用信合做竞品"
- "把网络错误次数统一改成 1 次，全篇检查一下"
- "这个 skill 能做哪些事情？"（agent 会列出 SKILL.md 里的 13 项能力清单）

## 凭据

平台账号不随技能分发。运行时由用户本轮提供，或由目标环境的 MCP 配置提供（skill 读取 `AIB_USERNAME` / `AIB_PASSWORD` 环境变量，或 `aib_data.py fetch --username/--password`）。

## 可移植性保证

- SKILL.md 与全部脚本零硬编码个人路径，输出目录一律走 `--out` 参数或当前工作目录。
- 不依赖 ppt-master（模块三用 python-pptx 原生生成）。
- 无平台锁定的 Python 环境要求，用目标 agent 的 `python3` 即可。
