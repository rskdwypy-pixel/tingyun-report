# -*- coding: utf-8 -*-
"""问题聚合与证据清单：按业务问题组织，不仅按样本状态。"""
import os
from collections import defaultdict

from .common import load_data, save_json, sha256_file, short_hash


def _evidence_files(run, uid):
    folder = os.path.join(run, "evidence", str(uid or "")[:8])
    out = []
    if not os.path.isdir(folder):
        return out
    for name in sorted(os.listdir(folder)):
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            continue
        out.append({"name": name, "path": path, "bytes": os.path.getsize(path),
                    "sha256": sha256_file(path)})
    return out


def build_issues(run, failure_analysis=None):
    failure_analysis = failure_analysis or {}
    issues = {}
    for typ in failure_analysis.get("types") or []:
        reps = {r.get("uid"): r for r in typ.get("representatives") or []}
        for sample in typ.get("samples") or []:
            uid = sample.get("uid")
            rep = reps.get(uid) or (typ.get("representatives") or [{}])[0]
            failed_steps = rep.get("failed_steps") or []
            step = "、".join(str(x.get("name") or x.get("index")) for x in failed_steps[:2])
            net_errors = rep.get("network_errors") or []
            first_net = net_errors[0] if net_errors else {}
            key = (sample.get("task_id"), typ.get("type"), step,
                   first_net.get("url") or "", str(first_net.get("http_code") or ""),
                   rep.get("app_version") or "")
            iid = "ISS-" + short_hash("|".join(str(x) for x in key))
            issue = issues.setdefault(iid, {
                "issue_id": iid, "title": " · ".join(str(x) for x in (typ.get("type"), step) if x),
                "type": typ.get("type"), "count": 0,
                "task_id": sample.get("task_id"), "task_name": rep.get("task_name") or "",
                "step": step, "url": first_net.get("url") or "",
                "http_code": first_net.get("http_code"), "version": rep.get("app_version") or "",
                "root_cause": typ.get("root_cause") or rep.get("diagnosis") or "",
                "status": "待处理", "samples": [], "sample_url": sample.get("sample_url") or rep.get("sample_url"),
                "representative_uid": uid, "evidence": [],
            })
            issue["count"] += 1
            issue["samples"].append({"uid": uid, "st": sample.get("st"),
                                     "time": sample.get("time"), "sample_url": sample.get("sample_url")})
            if not issue["evidence"]:
                issue["evidence"] = _evidence_files(run, uid)
    result = sorted(issues.values(), key=lambda x: -x["count"])
    # 如果分类汇总没有样本但存在代表样本，也保留问题页。
    if not result:
        for typ in failure_analysis.get("types") or []:
            for rep in typ.get("representatives") or []:
                uid = rep.get("uid")
                step = "、".join(str(x.get("name") or x.get("index")) for x in (rep.get("failed_steps") or [])[:2])
                iid = "ISS-" + short_hash(str(uid))
                result.append({"issue_id": iid, "title": f"{typ.get('type')} · {step}",
                               "type": typ.get("type"), "count": typ.get("count", 0),
                               "task_id": rep.get("task_id"), "task_name": rep.get("task_name") or "",
                               "step": step, "url": "", "http_code": None,
                               "version": rep.get("app_version") or "",
                               "root_cause": typ.get("root_cause") or "", "status": "待处理",
                               "samples": [{"uid": uid, "st": rep.get("st"), "sample_url": rep.get("sample_url")}],
                               "sample_url": rep.get("sample_url"), "representative_uid": uid,
                               "evidence": _evidence_files(run, uid)})
    for issue in result:
        uid = issue.get("representative_uid")
        evidence_json = os.path.join(run, "evidence", str(uid or "")[:8], "evidence.json")
        if os.path.isfile(evidence_json):
            try:
                raw = load_data(evidence_json)
                analysis = raw.get("analysis") or {}
                issue["evidence_analysis"] = analysis
                if analysis.get("conclusion"):
                    issue["root_cause"] = analysis["conclusion"]
            except Exception:
                pass
    return result


def save_issue_index(run, issues, path=""):
    path = path or os.path.join(run, "issue_index.json")
    payload = {"schema_version": "studio.issue-index.v1", "count": len(issues),
               "total_samples": sum(i.get("count", 0) for i in issues), "issues": issues}
    save_json(payload, path)
    return payload
