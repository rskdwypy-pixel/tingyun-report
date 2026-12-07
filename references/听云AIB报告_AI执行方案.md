# 听云 AIB 监控阶段性交付报告 · AI 执行方案

> 用途：把本文档交给 AI（新的对话会话即可），按阶段执行即可产出一份完整、可交付的客户监控报告（HTML + PPT）。
> 本文档**自包含**：所有关键脚本均以完整代码给出，无需依赖任何既有文件。
> 首次验证：2026-10-13，客户「某客户小程序」，产出 16 页 PPT + 单文件 HTML，客户端零返工通过。
> 配套：`听云AIB平台数据采集与报告编写经验文档.md`（接口与字段字典，本文只讲怎么执行）。

---

## 0. 执行前必读

### 0.1 需要向用户索取的输入

开工前先确认，缺任何一项都要主动问，**不要猜**：

| 输入项 | 说明 | 缺失后果 |
|---|---|---|
| 平台账号密码 | 听云 AIB 登录账号 | 无法开始 |
| 报告周期起止 | 如「2026-08-13 ~ 2026-10-13」 | 时间戳算不出，趋势全空 |
| 客户名称 / 项目名 | 用于标题页 | — |
| 报告侧重 | 数据优先 / 分析优先（见 §5.2） | 结构会跑偏 |

### 0.2 环境准备（第一条命令就做）

```bash
PY=python3
# 若不存在则创建
[ -x "$PY" ] || python3 -m venv ~/.workbuddy/binaries/python/envs/default
$PY -m pip install -q playwright requests pymupdf
$PY -m playwright install chromium 2>/dev/null || true   # 非必需，见下方说明

which slidep                                                    # PPT 生成依赖，必须存在
ls -d "/Applications/Google Chrome.app"                      # 必须存在
$PY -c "import playwright,requests;print('deps ok')"
```

> **关于浏览器**：必须用系统 Chrome（`p.chromium.launch(channel="chrome")`），**不要依赖 `playwright install`** —— 本环境下载 Chromium 常因网络超时失败。

### 0.3 三条铁律

1. **不要重跑全量重建脚本**。用户可能手工改过 PPT，全量重建会覆盖用户改动。改页必须走 §7 的 zip 级替换。
2. **不要用旧版告警接口**。`alarmStatic` 在本环境返回空列表，必须用 `alarmV2`。
3. **不要用各时间片 `availability` 的算术平均**。必须用 `ΣpointSucc / ΣpointTotal` 加权口径。

### 0.4 工作目录约定

先建好目录，后续脚本的路径常量与之对应：

```
<项目根>/
  .workbuddy/tmp/          # 中间产物（可丢弃）
    state.json             # 登录态
    data/*.json            # 原始数据
    summary.json           # 分析结果，PPT/HTML 的唯一数据源
    reqs/                  # 抓到的请求模板
  <客户名>_阶段性交付报告_<周期>.html
  <客户名>_阶段性交付汇报/
    slides/*.slide
    <客户名>.pptx
```

---

## 1. 阶段一：登录与会话建立

新建 `.workbuddy/tmp/login.py`（**替换 `BASE` 与账号密码**）：

```python
import asyncio, os
from playwright.async_api import async_playwright

BASE = "/绝对路径/.workbuddy/tmp"
os.makedirs(BASE, exist_ok=True)
URL = "https://wukong1.tingyun.com/aib-web#/"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome", headless=True)
        ctx = await browser.new_context(viewport={"width":1680,"height":1050}, locale="zh-CN")
        page = await ctx.new_page()
        page.set_default_timeout(30000)
        await page.goto(URL, wait_until="domcontentloaded")
        await page.wait_for_timeout(4000)
        await page.fill('input[name="username"], #username, input[type="text"]', "<账号>")
        await page.fill('input[name="password"], #password, input[type="password"]', "<密码>")
        await page.click('button:has-text("登"), input[value*="登"], .login-btn, #submit')
        await page.wait_for_timeout(8000)
        print("URL:", page.url)
        print("TEXT LEN:", len(await page.inner_text("body")))
        await ctx.storage_state(path=f"{BASE}/state.json")
        await browser.close()

asyncio.run(main())
```

运行后**必须确认**：URL 含 `data-overview`，且 TEXT LEN > 1000。

---

## 2. 阶段二：抓取接口模板（不可跳过）

**为什么必须做**：`jsonCondition` 里有几十个指标/维度定义字段，手写极易出错。**让前端自己发一次请求，然后抓下来。**

新建 `.workbuddy/tmp/capture_req.py`：

```python
import asyncio, os, json, urllib.parse
from playwright.async_api import async_playwright

BASE = "/绝对路径/.workbuddy/tmp"
REQ = f"{BASE}/reqs"; os.makedirs(REQ, exist_ok=True)
cnt = [0]

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome", headless=True)
        ctx = await browser.new_context(viewport={"width":1680,"height":1050}, locale="zh-CN",
                                        storage_state=f"{BASE}/state.json")
        page = await ctx.new_page()
        page.set_default_timeout(20000)

        async def on_request(req):
            if any(k in req.url for k in ("/appops/report-data","/appops/alarm","/appops/task/")):
                cnt[0] += 1
                base = req.url.split("?")[0].split("/appops/")[-1].replace("/","_")[:90]
                with open(f"{REQ}/{base}__{cnt[0]}.json","w") as f:
                    f.write(f"METHOD: {req.method}\nURL: {req.url}\nPOST_DATA: {req.post_data}\n")
        page.on("request", lambda r: asyncio.ensure_future(on_request(r)))

        await page.goto("https://wukong1.tingyun.com/aib-web#/", wait_until="domcontentloaded")
        await page.wait_for_timeout(4000)
        # 逐个点击菜单（父菜单需先展开，再点子菜单）
        for label in ["数据分析", "业务流程分析", "步骤分析", "网络分析", "错误分析",
                      "警报管理", "新版警报配置", "新版警报日志"]:
            try:
                await page.click(f'text={label}', timeout=8000)
                await page.wait_for_timeout(3500)
            except Exception as e:
                print("skip", label, e)
        await browser.close()
        print("captured", cnt[0])

asyncio.run(main())
```

然后**为每一类页面分别抽模板**（见下方陷阱说明，四份模板都要留）：

```python
import json, urllib.parse, glob

# 为每个 kind 单独存一份模板：condition_task.json / condition_step.json / ...
for kind in ("task","step","error","network"):
    f = sorted(glob.glob(f"reqs/report-data_trend_{kind}_table-json-original_single-1__*.json"))[0]
    raw = open(f).read()
    cond = json.loads(urllib.parse.parse_qs(raw.split("POST_DATA: ",1)[1])["jsonCondition"][0])
    cond["timeMode"] = 0          # ⚠️ 强制归零，写 1 会返回空数据
    json.dump(cond, open(f"data/condition_{kind}.json","w"), ensure_ascii=False)
    print(kind, "indicators:", len(cond.get("indicators", [])),
          "dimensions:", len(cond.get("dimensions", [])))
```

**✅ 通过判据**：四份模板都存在，且每份的 `timeMode == 0`；**四份模板的 `indicators` 数量应各不相同**（若相同说明抓包串页了，重抓）。

### ⚠️ 陷阱：模板不能跨页面复用（会导致静默丢数据）

`jsonCondition` 里的 `indicators`（约 51 项）是**当前页面的指标集**，`dimensions` 是维度集。**只改 `currentMenu` 不足以切换页面**——指标集不对时接口不报错，直接返回 `tableRow: []`。

实测：`task` 页模板能出 31 行数据，但同一份模板拿去请求 `network`，返回 0 行。

**正确做法**：四类页面各抓一份模板各自使用。若某类确实拿不到数据（如 Android 无网络请求数据），**在报告里显式标注"该平台无此数据"，不要静默留空**。

---

## 3. 阶段三：数据采集

### 3.1 拉任务清单与趋势数据

新建 `.workbuddy/tmp/collect.py`（**替换 `BASE` / `BEGIN_DATE`**）：

```python
import asyncio, json, os, time
from datetime import datetime, timezone, timedelta
from playwright.async_api import async_playwright

BASE = "/绝对路径/.workbuddy/tmp"
DATA = f"{BASE}/data"; os.makedirs(DATA, exist_ok=True)
CST = timezone(timedelta(hours=8))
BEGIN = int(datetime(2026, 8, 13, 0, 0, 0, tzinfo=CST).timestamp() * 1000)   # ← 改这里
END   = int(time.time() * 1000)
TAG   = "2m"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome", headless=True)
        ctx = await browser.new_context(locale="zh-CN", storage_state=f"{BASE}/state.json")
        req = ctx.request
        base = "https://wukong1.tingyun.com/appops"

        def url(p): return f"{base}/{p}?t={int(time.time()*1000)}"

        # --- 任务清单 ---
        r = await req.post(url("task/simple/find"))
        tasks = await r.json()
        json.dump(tasks, open(f"{DATA}/tasks.json","w"), ensure_ascii=False, indent=1)
        tlist = tasks if isinstance(tasks, list) else tasks.get("data", [])
        print("TASKS:", [(x.get("id"), x.get("name"), x.get("appOsType")) for x in tlist])

        # ⚠️ 每类页面必须用各自抓包的模板，指标集不同不可复用
        COND = {k: json.load(open(f"{DATA}/condition_{k}.json"))
                for k in ("task","step","error","network")}
        MENU = {"task":"2-1","step":"2-2","error":"2-3","network":"2-5"}

        # --- 四类趋势 ---
        for task in tlist:
            tid = task["id"]
            all_idx = sorted({s["stepIndex"] for s in task.get("steps", [])})
            key_idx = sorted({s["stepIndex"] for s in task.get("steps", []) if s.get("keyStep")})
            print(f"TASK {tid} {task['name']} steps={all_idx} key={key_idx}")
            for kind in ("task","step","error","network"):
                c = json.loads(json.dumps(COND[kind]))
                c["beginTime"] = BEGIN; c["endTime"] = END
                c["timeMode"] = 0
                c["currentMenu"] = MENU[kind]
                c["tasks"] = [{"allStepIndexList": all_idx,
                               "keyStepIndexList": key_idx,
                               "stepIndexList": [], "taskID": tid}]
                rr = await req.post(url(f"report-data/trend/{kind}/table-json-original/single-1"),
                                    form={"jsonCondition": json.dumps(c, ensure_ascii=False)})
                try: j = await rr.json()
                except Exception: j = {"_status": rr.status}
                rows = j.get("data",{}).get("tableRow",[]) if isinstance(j,dict) else []
                # ⚠️ rows=0 可能是假阴性，必须重试确认
                tries = 1
                for attempt in range(2, 4):
                    if rows: break
                    tries = attempt
                    await asyncio.sleep(1)
                    rr = await req.post(url(f"report-data/trend/{kind}/table-json-original/single-1"),
                                        form={"jsonCondition": json.dumps(c, ensure_ascii=False)})
                    try: j = await rr.json()
                    except Exception: j = {}
                    rows = j.get("data",{}).get("tableRow",[]) if isinstance(j,dict) else []
                json.dump(j, open(f"{DATA}/trend_{kind}_{tid}_{TAG}.json","w"), ensure_ascii=False)
                print(f"  {kind}: rows={len(rows)} tries={tries}")
                # ⚠️ 重试后仍为 0 → 说明该平台确实无此数据，报告中须显式标注"无数据"，不要静默留空
        await browser.close()

asyncio.run(main())
```

> **注意**：`currentMenu` 必须随 `kind` 变化（task=2-1、step=2-2、error=2-3、network=2-5），沿用默认值会拿不到对应数据。
> `stepIndex` 需从 `task/simple/find` 的该任务 `steps` 中 `int()` 转换后使用，不要沿用模板写死值。

### 3.2 步骤级数据必须循环请求

新建 `.workbuddy/tmp/collect_steps.py`：

```python
import asyncio, json, os, time
from datetime import datetime, timezone, timedelta
from playwright.async_api import async_playwright

BASE = "/绝对路径/.workbuddy/tmp"
DATA = f"{BASE}/data"
CST = timezone(timedelta(hours=8))
BEGIN = int(datetime(2026, 8, 13, 0, 0, 0, tzinfo=CST).timestamp() * 1000)
END   = int(time.time() * 1000)

tasks = json.load(open(f"{DATA}/tasks.json"))
cond  = json.load(open(f"{DATA}/condition_step.json"))   # 步骤页专用模板

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome", headless=True)
        ctx = await browser.new_context(locale="zh-CN", storage_state=f"{BASE}/state.json")
        req = ctx.request
        base = "https://wukong1.tingyun.com/appops"
        out = []
        for task in tasks:
            tid = task["id"]
            all_idx = sorted({s["stepIndex"] for s in task.get("steps", [])})
            keyset  = {s["stepIndex"] for s in task.get("steps", []) if s.get("keyStep")}
            for idx in all_idx:
                c = json.loads(json.dumps(cond))
                c["beginTime"]=BEGIN; c["endTime"]=END; c["timeMode"]=0
                c["currentMenu"]="2-2"
                # ⚠️ stepIndexList 每次只能传一个，否则只返回 1 个步骤
                c["tasks"]=[{"allStepIndexList":all_idx,"keyStepIndexList":sorted(keyset),
                             "stepIndexList":[idx],"taskID":tid}]
                rr = await req.post(f"{base}/report-data/trend/step/table-json-original/single-1?t={int(time.time()*1000)}",
                                    form={"jsonCondition": json.dumps(c, ensure_ascii=False)})
                try: j = await rr.json()
                except Exception: j = {}
                rows = j.get("data",{}).get("tableRow",[]) if isinstance(j,dict) else []
                print(f"  task={tid} step={idx} rows={len(rows)}")
                out += rows
                await asyncio.sleep(0.3)     # 控制频率，避免被限流
        json.dump(out, open(f"{DATA}/steps_all_2m.json","w"), ensure_ascii=False)
        print("TOTAL STEP ROWS:", len(out))

asyncio.run(main())
```

### 3.3 告警配置与日志

```python
# 追加进 collect.py，或单独脚本
async def post_json(path, body=None, form=None):
    url = f"{base}/{path}?t={int(time.time()*1000)}"
    if form is not None:   r = await req.post(url, form=form)
    elif body is not None: r = await req.post(url, data=json.dumps(body),
                                              headers={"content-type":"application/json"})
    else:                  r = await req.post(url)
    try: return await r.json()
    except Exception: return {"_status": r.status, "_text": (await r.text())[:500]}

# 配置
cfg = await post_json("alarmV2/list", body={"page":1,"pageSize":100,"indicator":None,"name":None,"category":None})
json.dump(cfg, open(f"{DATA}/alarm_v2_list.json","w"), ensure_ascii=False, indent=1)

# 日志（必须分页循环，读 totalPages）
logs, page_n = [], 1
while True:
    body = {"page":page_n,"pageSize":100,"name":None,"category":None,"alarmLevel":None,
            "beginTime":"2026-08-13 00:00:00",
            "endTime":datetime.fromtimestamp(END/1000,CST).strftime("%Y-%m-%d %H:%M:%S")}
    j = await post_json("alarmV2/log-list", body=body)
    res = j.get("data",{}).get("resultList",[]) if isinstance(j.get("data"),dict) else []
    logs += res
    tp = j.get("data",{}).get("totalPages",1) if isinstance(j.get("data"),dict) else 1
    print(f"  alarmV2 logs {page_n}/{tp} got {len(res)}")
    if page_n >= (tp or 1): break
    page_n += 1
json.dump(logs, open(f"{DATA}/alarm_v2_logs_2m.json","w"), ensure_ascii=False, indent=1)
```

**✅ 采集阶段的三条硬校验（缺一不可）**：
```
步骤级告警数 + 应用级告警数 == 告警日志总数
每个 time slice 的 pointTotal 求和 == 平台任务概览显示的监测总点数
各步骤 pointTotal 求和 == 任务级 pointTotal（允许采集窗口边界 ±1% 误差）
```

**⚠️ 采集完备性校验（逐任务逐类型）**：
```
对每个 taskID × 每个 kind，若 rows == 0 → 必须查明原因，不得默认跳过
```
本次实测踩坑：抓包时页面停留在 iOS 任务，导致 `network` 只采到 iOS（31 行）、Android 为 0 行。
**处理**：切到对应任务页面重新抓包；确认该平台确实无此数据（如 Android 无网络请求埋点），
**在报告中显式标注"该平台无此数据"，不要静默留空**。

**⚠️⚠️ rows=0 可能是假阴性，必须重试确认**

实测同一组参数连续请求，第一次 `rows=0`、第二次 `rows=31`（参数完全相同）。接口存在缓存或负载均衡导致的偶发空返回。

**因此**：
- 采集脚本对每个 taskID × kind **必须做重试**（建议 3 次，间隔 1s），取首次非空结果
- **不要把单次 0 行当作"该平台无此数据"的证据**，必须重试后再下结论
- 采集日志要打印重试次数，便于后续复核

```python
async def fetch_with_retry(req, url, cond, tries=3):
    for attempt in range(1, tries + 1):
        r = await req.post(url, form={"jsonCondition": json.dumps(cond, ensure_ascii=False)})
        try: j = await r.json()
        except Exception: j = {}
        rows = j.get("data", {}).get("tableRow", []) if isinstance(j, dict) else []
        if rows:
            return j, rows, attempt
        print(f"    retry {attempt}/{tries}: empty")
        await asyncio.sleep(1)
    return j, [], tries
```

### ⚠️ 步骤索引必须取自任务自身定义

`allStepIndexList` / `keyStepIndexList` 要从 `task/simple/find` 返回的该任务 `steps` 中提取
（`stepIndex` 需 `int()` 转换），**不要沿用抓包模板里的写死值** —— 不同任务的步骤编号体系不同。

---

## 4. 阶段四：分析与口径统一

### 4.1 核心指标定义

| 指标 | 公式 |
|---|---|
| 加权可用性 | `ΣpointSucc / ΣpointTotal × 100%` |
| 失败点数 | `ΣpointErr` |
| 失败归因 | 比较 `pointErr` 与 `pointTimeout`，相等则 100% 超时 |
| 月度聚合 | `period[:2]` 取月份（**不要用 `period[:5]`**，会得到 "08-13"） |
| 持续时长 | 直接用日志 `duration`（分钟），算 mean/P50/P90/max |

> ⚠️ 数值字段在接口里是**字符串**，需统一 `float()` 转换并过滤 None，否则求和报错。
> ⚠️ `stepName`/`step` 字段形如 `3. 首页`，取序号需 `split(".")[0]` 转 int。

### 4.2 警报分三层（本次确立的口径）

**按「接收人 + 通知渠道」互斥归类**，切勿把嵌套关系算重：

| 类别 | 判据 | 本期触发量 |
|---|---|---|
| 内部告警 | `notifier` 不含客户标识，`recipients` 为空 | 29 |
| 客户邮件告警 | `recipients` 含客户邮箱，`notificationType="1"` | 390 |
| 高频告警 | `recipients` 含客户邮箱，`notificationType="1,2"`（含短信） | 14 |

```python
def classify(cfg):
    nt = " ".join(n.get("notifier","") for n in cfg.get("notify", []))
    rc = " ".join(n.get("recipients","") for n in cfg.get("notify", []))
    tl = set()
    for n in cfg.get("notify", []):
        tl |= set(n.get("typeList") or [])
    if 2 in tl and rc:                      # 含短信且有客户邮箱 → 高频
        return "高频告警"
    if rc:                                  # 有客户邮箱 → 客户邮件
        return "客户邮件告警"
    return "内部告警"                        # recipients 为空 → 内部
```

**✅ 通过判据**：三类条数之和 == 配置总数；三类触发量之和 == 日志总数；占比加总 == 100.0%。

> 本次踩坑：早期把高频告警同时计入客户级，导致 93.3%+6.7%+3.2%=103.2%。**互斥归类是硬要求。**

### 4.3 步骤维度归并

步骤级告警按 `stepIndex` 归集，**跨端同语义步骤合并**（如「首页 / 首页」算同一环节），否则看不出共性问题。

**✅ 通过判据**：各环节告警数之和 == 步骤级告警总数。

**⚠️ 必须显式说明的口径坑**：部分步骤未纳入告警配置，其告警数为 0 属配置覆盖所致，**不代表没有失败**。此说明必须写进页面，否则会被误读。

---

## 5. 阶段五：HTML 报告

### 5.1 技术要求

- **单文件**，Chart.js 必须内联（`cdn.jsdelivr.net` 本环境常不可达）
- 生成后用 Playwright 校验渲染：

```javascript
// 在页面上下文执行，检查 canvas 真的有像素被绘制
const painted = (() => {
  const c = document.querySelector('canvas');
  if (!c) return -1;
  const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
  let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 0) n++;
  return n;
})();
```
- 内联时**不要误删 `<script>` 开标签**

### 5.2 报告结构与写作要求

用户明确要求：**侧重点在数据展现，减少问题分析——分析部分由用户自己完成。**
全篇删除：判断、归因、结论、建议、瓶颈、锁定、优化、下一步行动、责任方、时间要求。

---

## 6. 阶段六：PPT 生成（16 页骨架）

### 6.1 页面骨架

| 页 | 内容 | 源文件 |
|---|---|---|
| 1 | 封面 | `01.slide` |
| 2 | 目录 | `02.slide` |
| 3 | 章节 01 数据总览 | `03.slide` |
| 4 | 本期数据总览表 | `04.slide` |
| 5 | 双端可用性 Hero | `05.slide` |
| 6 | 章节 02 可用性与性能 | `06.slide` |
| 7 | 月度走势 + 明细 | `07.slide` |
| 8 | 双端指标对照 | `08.slide` |
| 9 | 平台侧运行指标 | `08b.slide` |
| 10 | 章节 03 步骤级数据 | `09.slide` |
| 11 | 步骤失败率分布 | `10.slide` |
| 12 | 步骤全量明细 | `11.slide` |
| 13 | 章节 04 警报数据 | `12.slide` |
| 14 | 警报接收人矩阵（三层） | `13.slide` |
| 15 | 警报步骤维度分布 | `14.slide` |
| 16 | 谢谢 | `15.slide` |

### 6.2 页面骨架 DSL 模板

```jsx
<Slide style={{ width: 1280, height: 720, background: '#FFFFFF',
                fontFamily: 'Arial, "PingFang SC", "Microsoft YaHei", sans-serif',
                flexDirection: 'column' }}>
    <Box style={{ paddingLeft: 52, paddingRight: 52, paddingTop: 42 }}>
        <Text style={{ fontSize: 33, fontWeight: 'bold', color: '#061F32', lineHeight: 1.28 }}>
            页面标题：一句话说清本页结论
        </Text>
        <Box style={{ height: 1, background: '#061F32', marginTop: 11 }} />
    </Box>

    <Box style={{ flex: 1, paddingLeft: 52, paddingRight: 52, flexDirection: 'row', gap: 26 }}>
        {/* 左栏 */}
        <Box style={{ width: 716, flexDirection: 'column', gap: 8 }}>
            {/* 表格行 */}
            {DATA.map((r, i) => (
                <Box key={i} style={{ flexDirection: 'row', alignItems: 'center',
                                      borderBottom: '1px solid #E7E6E6', paddingLeft: 14 }}>
                    <Text style={{ width: 150, fontSize: 15, fontWeight: 'bold',
                                   color: '#061F32' }}>{r.k}</Text>
                    <Text style={{ flex: 1, fontSize: 15, color: '#44546A' }}>{r.v}</Text>
                </Box>
            ))}
        </Box>

        {/* 右栏 */}
        <Box style={{ flex: 1, flexDirection: 'column', gap: 10 }} />
    </Box>

    <Box style={{ height: 52, paddingLeft: 52, paddingRight: 52, paddingBottom: 12,
                  flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-end' }}>
        <Text style={{ fontSize: 13, color: '#808080' }}>Source：听云 AIB 平台，<周期></Text>
        <Text style={{ fontSize: 13, color: '#808080' }}>页码</Text>
    </Box>
</Slide>
```

### 6.3 Keynote 兼容硬约束

| 约束 | 原因 |
|---|---|
| **只能用 `Box` 画图表** | `Chart` 组件与 SVG 在 Keynote 中均实测不渲染 |
| 柱状图 | 外层 `alignItems:'flex-end'` + 柱体百分比高度 `height:(v/max*100)+'%'` |
| 堆叠柱 | 柱体内再套子 Box，各自百分比高度，`flexDirection:'column'` + `justifyContent:'flex-end'` |
| 网格线 | 父容器加 `position:'relative'`，子元素 `position:'absolute'` |
| 表格 | 可用 `.map()` 动态生成 |

**✅ 通过判据**：`slidep lint` 返回 `{"ok":true,"diagnostics":[]}`。溢出必报 `no-overflow`。

---

## 7. 阶段七：改页而不破坏用户改动（关键）

### 7.1 为什么不能直接 upsert

实测两条都会破坏用户改动：

| 操作 | 实测后果 |
|---|---|
| `rebuild.sh` 全量重建 | `.slide` 源文件落后于用户手改的 pptx → 全部覆盖 |
| `slidep upsert-dsl` 直接写 pptx | 经本地服务**重写整个文件** → 16 页里另外 14 页被改回旧文案 |

### 7.2 正确做法：zip 级替换

```python
import zipfile, re, os

# 1) 在临时文件生成新页（page-index 用 0，不是目标页号）
#    slidep create tmp.pptx
#    slidep upsert-dsl tmp.pptx --dsl-file X.slide --page-index 0
new = zipfile.ZipFile("tmp.pptx").read("ppt/slides/slide1.xml")

# 2) 前置校验：新页不得有 r:id / r:embed 外部引用
assert not re.findall(r'r:(?:id|embed)="([^"]+)"', new.decode())

# 3) 只替换目标页，其余部件按 infolist() 原样搬运
src = zipfile.ZipFile("current.pptx")
zout = zipfile.ZipFile("out.pptx", "w", zipfile.ZIP_DEFLATED)
for item in src.infolist():
    data = new if item.filename == "ppt/slides/slideN.xml" else src.read(item.filename)
    zout.writestr(item, data)
zout.close()
```

> 前提：目标页与新页共用同一个 `slideLayout`，因此原 `.rels` 可原样沿用。

### 7.3 落盘前必做双重校验

```python
import zipfile, re
def runs(f, n):
    z = zipfile.ZipFile(f)
    return re.findall(r'<a:t>(.*?)</a:t>', z.read(n).decode("utf8"), re.S)

zb, za = zipfile.ZipFile("current.pptx"), zipfile.ZipFile("out.pptx")
ns = sorted([n for n in zb.namelist() if re.match(r'ppt/slides/slide\d+\.xml$', n)],
            key=lambda n: int(re.search(r'(\d+)', n).group(1)))

# 校验一：只有目标页文本有差异
diff = [n for n in ns if runs("current.pptx", n) != runs("out.pptx", n)]
assert diff == ["ppt/slides/slideN.xml"], f"意外改动页: {diff}"

# 校验二：其余部件字节完全一致
parts = [n for n in zb.namelist()
         if n != "ppt/slides/slideN.xml" and zb.read(n) != za.read(n)]
assert not parts, f"意外改动部件: {parts}"

# 页数不变
assert len([n for n in za.namelist() if re.match(r'ppt/slides/slide\d+\.xml$', n)]) == len(ns)
```

**两项都通过才允许落盘。**

### 7.4 交付前渲染验证

```bash
osascript << 'EOS'
tell application "Keynote"
  set d to open POSIX file "<pptx绝对路径>"
  delay 3
  export d to POSIX file "<输出PDF路径>" as PDF
  delay 2
  close d saving no
end tell
EOS
# 再用 pymupdf 渲染目标页为 PNG，逐页看图确认无溢出/遮挡/空白
```
> 若报 `[10201]Export file is occupied`，说明 WPS 正占用该文件，请用户关闭。

### 7.5 备份纪律

**动手前先 `cp` 一份备份**，文件名如 `.workbuddy_backup_before_pNN.pptx`。出错立即回滚。

---

## 8. 阶段八：交付前总校验清单

逐项打勾，任何一项不过就回到对应阶段：

**数据层**
- [ ] 三条采集校验通过（§3.3）
- [ ] 逐 taskID × kind 检查无意外 0 行（重试 3 次后仍空才算真无数据，§3.3）
- [ ] 无数据项在报告中已显式标注"该平台无此数据"
- [ ] 加权可用性与平台概览一致
- [ ] 警报三类占比加总 == 100.0%
- [ ] 步骤归并合计 == 步骤级总数

**内容层**
- [ ] 全篇无分析性表述（判断/归因/建议/结论/瓶颈）
- [ ] 未覆盖步骤的 0 值有口径说明
- [ ] 所有百分比与正文描述一致

**PPT 层**
- [ ] 全部页面 `slidep lint` 通过
- [ ] 改页后仅目标页变化（§7.3 双重校验）
- [ ] Keynote 导出 PDF 逐页看图确认
- [ ] 页数与目录页码一致

---

## 9. 常见失败速查

| 现象 | 根因 | 处理 |
|---|---|---|
| 趋势数据 0 行 | `timeMode=1` | 改 0，只动 begin/endTime |
| **某类趋势恒为 0 行** | **复用了别的页面模板，指标集不匹配** | **四类页面各抓一份模板，见 §2 陷阱说明** |
| **同一参数偶发 0 行，重试又正常** | **接口偶发空返回（缓存/负载均衡）** | **每次请求重试 3 次取首次非空，勿凭单次 0 行下结论** |
| 步骤分析只返回 1 步 | `stepIndexList` 为空 | 逐索引循环 |
| 某类趋势取不到数据 | `currentMenu` 未随 kind 改 | task=2-1 / step=2-2 / error=2-3 / network=2-5 |
| 告警统计为 0 | 用了 alarmStatic | 改 `alarmV2` |
| 页面文本仅 200 字 | hash 路由猜错 | 点击菜单进入 |
| 父菜单点击无反应 | 需先展开 | 先点父级再点子级 |
| `app/list` 返回非 JSON | 缺 `frUrl` | 补 `?frUrl=<路由>` |
| 求和 / 排序报错 | 数值字段是字符串 | 统一 `float()` 并过滤 None |
| 步骤序号排序错乱 | `step` 字段是 `3. xxx` 文本 | `split(".")[0]` 转 int |
| 图表空白 | Chart.js CDN 不可达 | 内联 |
| 图表不渲染但已加载 | 内联误删 `<script>` 开标签 | 检查标签完整性 |
| PPT 图表 Keynote 不显示 | 用了 Chart/SVG | 改纯 `Box` |
| PPT 改一页却动多页 | 用了 `upsert-dsl` 直接写 pptx | 走 §7.2 zip 级替换 |
| 月度键错值 `08-13` | `period[:5]` | 用 `period[:2]` |
| `Export file is occupied` | WPS 占用文件 | 用户关闭后重试 |
| 占比加总 >100% | 告警分类嵌套重复计数 | 改互斥归类 |
| Chromium 下载超时 | 网络限制 | `channel="chrome"` |

---

## 10. 执行顺序一句话总结

```
环境自检 → 登录 → 抓模板 → 采数据 → 三条硬校验 → 统一口径 → HTML(内联+渲染校验)
→ PPT 16 页(Box 绘制+lint) → zip 级改页(双重校验) → Keynote 看图 → 备份交付
```
