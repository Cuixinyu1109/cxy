#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""LLM 辅助赋值：规则初筛 → 大模型复评 → 与规则分比对 → 人工仲裁。

为什么需要这一步: 正则只能命中"字面像"，判不了"意思到没到"。一份文件写了
"对既往症人群可适当放宽"，规则可能因缺"既往症"三字而漏判；反过来，通篇转述
上级文件也可能把关键词全命中。LLM 复评不是替代规则，而是把两类错误暴露出来，
再由人裁定。

三步（不绑定任何厂商，任何能读 JSONL 的模型都可用）:
    1) export   生成 data/llm_prompts.jsonl（每份政策一条，内含编码簿与该文件的证据片段）
                同时生成 data/llm_scores_template.csv（待回填的宽表）
    2) import   把模型返回的 CSV 校验后写入 data/llm_scores.csv
    3) compare  与 data/scores.csv 逐条比对，输出一致率与仲裁清单

用法:
    python llm_assist.py --project . --mode export
    python llm_assist.py --project . --mode import --input 模型回填.csv
    python llm_assist.py --project . --mode compare

判读: 逐条一致率 < 80% 的变量进入 data/adjudication_queue.csv；人工裁定后
      以裁定值为准，并重跑 score_pmc.py 之外的聚合与图表步骤。
"""
import argparse
import csv
import importlib.util
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def load_reliability():
    spec = importlib.util.spec_from_file_location("reliability", os.path.join(HERE, "reliability.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read_body(root, fname):
    """file 列可写 `P01`、`P01.txt` 或相对项目根的路径，三种都认。"""
    if not fname:
        return ""
    name = fname if fname.endswith(".txt") else fname + ".txt"
    p = os.path.join(root, "corpus", name)
    if not os.path.exists(p):
        alt = os.path.join(root, fname)
        if not os.path.exists(alt):
            return ""
        p = alt
    raw = open(p, encoding="utf-8").read()
    lines = raw.split("\n")
    i = 0
    while i < len(lines) and (lines[i].startswith("# ") or not lines[i].strip()):
        i += 1
    return "\n".join(lines[i:]).strip()


def read_csv(p):
    with open(p, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def evidence(body, patterns, span=90, limit=3):
    """抽取命中处上下文，作为给模型的证据片段。"""
    out = []
    for pat in patterns:
        for m in re.finditer(pat, body):
            a, b = max(0, m.start() - span), min(len(body), m.end() + span)
            snippet = re.sub(r"\s+", " ", body[a:b]).strip()
            if snippet and snippet not in out:
                out.append(snippet)
            if len(out) >= limit:
                return out
    return out


def do_export(root):
    cfg = json.load(open(os.path.join(root, "config", "variables.json"), encoding="utf-8"))
    metas = read_csv(os.path.join(root, "data", "policy_meta.csv"))
    codebook, pats = [], {}
    for v in cfg["variables"]:
        for it in v["items"]:
            codebook.append({"id": it["id"], "dim": v["id"], "name": it["name"],
                             "definition": it["desc"]})
            pats[it["id"]] = (it.get("rule") or {}).get("patterns", []) or []
    recs, skipped = [], []
    for m in metas:
        body = read_body(root, m.get("file", ""))
        if len(body) < 30:
            skipped.append(m["id"])
            continue
        shots = []
        for it in codebook:
            ev = evidence(body, pats.get(it["id"], []))
            if ev:
                shots.append({"item": it["id"], "context": ev})
        recs.append({
            "id": m["id"], "title": m.get("title", ""), "doc_no": m.get("doc_no", ""),
            "issuer": m.get("issuer", ""), "date": m.get("date", ""),
            "level": m.get("level", ""), "doctype": m.get("doctype", ""),
            "chars": len(body),
            "head": re.sub(r"\s+", " ", body[:1600]),
            "keyword_context": shots,
            "codebook": codebook,
            "instruction": (
                "你是政策文本编码员。对每个二级变量给出 0 或 1：1 表示该文件以明确条款"
                "（而非仅标题、附件名或一句转述）体现了这一属性，0 表示未体现或仅泛泛提及。"
                "只依据所给正文，不得依据常识补全。输出严格 JSON："
                '{"id":"<政策id>","scores":{"X1a":0,...},"basis":{"X1a":"原文<=40字"}}'
                "。scores 必须覆盖全部变量 id，basis 只写判 1 的条目。"
            ),
        })
    os.makedirs(os.path.join(root, "data"), exist_ok=True)
    p1 = os.path.join(root, "data", "llm_prompts.jsonl")
    with open(p1, "w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    p2 = os.path.join(root, "data", "llm_scores_template.csv")
    with open(p2, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id"] + [it["id"] for it in codebook])
        for r in recs:
            w.writerow([r["id"]] + [""] * len(codebook))
    print("已导出 %d 份政策的提示（%d 份缺正文已跳过）" % (len(recs), len(skipped)))
    print("  提示：%s（每行一条，喂给任一模型，收集其 JSON 输出）" % p1)
    print("  回填表：%s（把 0/1 填进去）" % p2)


def do_import(root, inp):
    cfg = json.load(open(os.path.join(root, "config", "variables.json"), encoding="utf-8"))
    items = [it["id"] for v in cfg["variables"] for it in v["items"]]
    rows = read_csv(inp)
    have = set(rows[0].keys()) if rows else set()
    miss = [i for i in items if i not in have]
    if miss:
        sys.exit("回填表缺列：%s（%d 列）" % ("、".join(miss[:8]), len(miss)))
    bad = []
    out = []
    for r in rows:
        vals = {}
        for it in items:
            v = str(r.get(it, "")).strip()
            if v not in ("0", "1"):
                bad.append((r.get("id"), it, v))
                v = "0"
            vals[it] = v
        out.append([r.get("id")] + [vals[it] for it in items])
    p = os.path.join(root, "data", "llm_scores.csv")
    with open(p, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id"] + items)
        w.writerows(out)
    print("已写入 %s（%d 份 × %d 变量）" % (p, len(out), len(items)))
    if bad:
        print("  注意：%d 个单元格不是 0/1，已按 0 处理，请复核前 5 例：%s"
              % (len(bad), bad[:5]))


def do_compare(root):
    rel = load_reliability()
    a = os.path.join(root, "data", "scores.csv")
    b = os.path.join(root, "data", "llm_scores.csv")
    if not os.path.exists(b):
        sys.exit("缺 data/llm_scores.csv，先跑 --mode import")
    ra, rb = rel.read_table(a), rel.read_table(b)
    cols = [c for c in ra[0].keys() if rel.is_item_col(c) and c in rb[0]]
    ids, pairs = rel.align(ra, rb, cols)
    if not ids:
        sys.exit("按 id 对不上：检查两份表的 id 是否一致")
    per, queue = [], []
    for c in cols:
        v = [(p[2], p[3]) for p in pairs if p[1] == c]
        agree = sum(1 for x, y in v if x == y)
        rate = agree / len(v)
        k = rel.kappa_binary(v)
        per.append(dict(变量=c, 样本数=len(v), 一致数=agree, 一致率="%.1f%%" % (100 * rate),
                        kappa="%.3f" % k if k is not None else "-",
                        规则命中数=int(sum(1 for x, _ in v if x == 1)),
                        模型命中数=int(sum(1 for _, y in v if y == 1))))
        if rate < 0.8:
            for i, cc, x, y in pairs:
                if cc == c and x != y:
                    queue.append(dict(政策=i, 变量=c, 规则值=int(x), 模型值=int(y),
                                      差异="规则1模型0" if x == 1 else "规则0模型1"))
    out = os.path.join(root, "data", "llm_vs_rules.csv")
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(per[0].keys()))
        w.writeheader()
        w.writerows(per)
    allp = [(p[2], p[3]) for p in pairs]
    po = sum(1 for x, y in allp if x == y) / len(allp)
    print("=" * 66)
    print("规则 vs 模型：%d 份 × %d 条 = %d 单元格" % (len(ids), len(cols), len(allp)))
    print("  总体一致率 %.1f%%  kappa %.3f" % (100 * po, rel.kappa_binary(allp)))
    print("  逐条明细：%s" % out)
    if queue:
        qp = os.path.join(root, "data", "adjudication_queue.csv")
        with open(qp, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["政策", "变量", "规则值", "模型值", "差异"])
            w.writeheader()
            w.writerows(queue)
        print("  一致率 < 80%% 的变量累计 %d 个争议单元，待人工裁定：%s" % (len(queue), qp))
    else:
        print("  所有变量一致率 >= 80%，无需人工仲裁")
    print("  提示：裁定后请把结果写回 data/scores.csv，再重跑 analyze 与作图。")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=".")
    ap.add_argument("--mode", choices=["export", "import", "compare"], required=True)
    ap.add_argument("--input", default=None, help="import 模式下的回填 CSV")
    a = ap.parse_args()
    root = os.path.abspath(a.project)
    if a.mode == "export":
        do_export(root)
    elif a.mode == "import":
        if not a.input:
            sys.exit("import 模式需 --input 指定回填 CSV")
        do_import(root, a.input)
    else:
        do_compare(root)


if __name__ == "__main__":
    main()
