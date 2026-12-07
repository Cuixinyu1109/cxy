#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""PMC 指数计算：规则化赋值 → 一级变量得分 → PMC 指数 → 质量自检。

用法:
    python score_pmc.py --project .

输入: config/variables.json, data/policy_meta.csv, corpus/<file>.txt
输出: data/scores.csv, data/variable_system.csv, data/pmc_index.csv

自检项（任一告警都必须处理后才可写结论）:
    A 二级变量命中率 0% 或 100%      → 该条无区分力，等于常数为 0/1
    B 一级变量全样本标准差 < 0.05    → 维度无区分度，需重构口径
    C 一级变量在样本上只取单一值     → 互斥穷尽分类的典型病灶（如恒为 0.25）
    D 正文长度与 PMC 相关系数过高    → 体裁效应，短通知天然低分
    E 维度数不等于 9                 → PMC 满分随维度数变化，报告须声明
"""
import argparse
import csv
import json
import os
import re
import statistics as st


def load_cfg(root):
    p = os.path.join(root, "config", "variables.json")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def load_meta(root):
    p = os.path.join(root, "data", "policy_meta.csv")
    with open(p, encoding="utf-8-sig") as f:
        return [r for r in csv.DictReader(f)]


def read_body(root, fname):
    """file 列可写 `P01`、`P01.txt` 或相对项目根的路径，三种都认。"""
    if not fname:
        return None
    name = fname if fname.endswith(".txt") else fname + ".txt"
    p = os.path.join(root, "corpus", name)
    if not os.path.exists(p):
        alt = os.path.join(root, fname)
        if not os.path.exists(alt):
            return None
        p = alt
    raw = open(p, encoding="utf-8").read()
    lines = raw.split("\n")
    i = 0
    while i < len(lines) and (lines[i].startswith("# ") or not lines[i].strip()):
        i += 1
    body = "\n".join(lines[i:]).strip()
    return body if len(body) >= 30 else raw


def judge(rule, meta, body):
    t = rule.get("type")
    if t == "meta":
        return 1 if meta.get(rule["field"], "") in rule.get("in", []) else 0
    if t == "not_meta":
        return 0 if meta.get(rule["field"], "") in rule.get("in", []) else 1
    for pat in rule.get("patterns", []):
        if re.search(pat, body):
            return 1
    return 0


def pearson(xs, ys):
    n = len(xs)
    if n < 3:
        return 0.0
    mx, my = sum(xs) / n, sum(ys) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / n
    sx, sy = st.pstdev(xs), st.pstdev(ys)
    return cov / (sx * sy) if sx and sy else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=".")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    root = os.path.abspath(a.project)

    cfg = load_cfg(root)
    metas = load_meta(root)
    variables = cfg["variables"]
    flat = [(v["id"], it) for v in variables for it in v["items"]]
    nvar = len(variables)

    rows, missing = [], []
    for m in metas:
        body = read_body(root, m["file"])
        if body is None:
            missing.append(m.get("file", "?"))
            continue
        s = {it["id"]: judge(it["rule"], m, body) for _, it in flat}
        rows.append((m, s, len(body)))

    if not rows:
        print("没有可用样本：检查 data/policy_meta.csv 的 file 列与 corpus/*.txt 是否对应")
        return
    if missing:
        print("WARN 缺正文快照：%s" % ", ".join(missing))

    # ---- 赋值明细 ----
    with open(os.path.join(root, "data", "scores.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "title", "doc_no", "date"] + [it["id"] for _, it in flat])
        for m, s, _ in rows:
            w.writerow([m["id"], m.get("title", ""), m.get("doc_no", ""), m.get("date", "")] +
                       [s[it["id"]] for _, it in flat])

    # ---- 变量体系与命中率 ----
    hit_rates = {}
    with open(os.path.join(root, "data", "variable_system.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["一级变量", "二级变量", "判定口径", "规则", "命中数", "命中率"])
        for vid, it in flat:
            hit = sum(r[1][it["id"]] for r in rows)
            rate = 100.0 * hit / len(rows)
            hit_rates[it["id"]] = rate
            r = it["rule"]
            rule_txt = ("meta:%s∈%s" % (r.get("field"), "/".join(r.get("in", [])))
                        if r["type"] in ("meta", "not_meta") else " | ".join(r.get("patterns", [])))
            w.writerow([vid, it["name"], it["desc"], rule_txt, hit, "%.1f%%" % rate])

    # ---- 一级得分与指数 ----
    idx = []
    for m, s, blen in rows:
        mv, vals = {}, []
        for v in variables:
            own = [s[it["id"]] for it in v["items"]]
            val = sum(own) / len(own)
            mv[v["id"]] = val
            vals.append(val)
        pmc = sum(vals)
        idx.append(dict(m=m, mv=mv, vals=vals, pmc=pmc, ratio=pmc / nvar, blen=blen))
    idx.sort(key=lambda r: (r["m"].get("date", ""), r["m"]["id"]))

    cuts = cfg.get("grade_cuts", [0.8, 0.6, 0.4])
    labels = cfg.get("grade_labels", ["优秀", "良好", "合格", "待完善"])

    def grade(ratio):
        for c, lab in zip(cuts, labels):
            if ratio >= c:
                return lab
        return labels[-1]

    with open(os.path.join(root, "data", "pmc_index.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "title", "doc_no", "date", "level", "tier",
                    "chars", "pmc_ratio"] + [v["id"] for v in variables] + ["PMC", "grade"])
        for r in idx:
            w.writerow([r["m"]["id"], r["m"].get("title", ""), r["m"].get("doc_no", ""),
                        r["m"].get("date", ""), r["m"].get("level", ""), r["m"].get("tier", ""),
                        r["blen"], "%.3f" % r["ratio"]] +
                       ["%.2f" % r["mv"][v["id"]] for v in variables] +
                       ["%.2f" % r["pmc"], grade(r["ratio"])])

    # ---- 摘要 ----
    pmcs = [r["pmc"] for r in idx]
    print("样本数 %d，维度数 %d，PMC 满分 %d" % (len(idx), nvar, nvar))
    print("PMC 区间 %.2f ~ %.2f，均值 %.2f，标准差 %.2f"
          % (min(pmcs), max(pmcs), st.mean(pmcs), st.pstdev(pmcs)))
    for r in idx:
        print("  %-5s %-20s %-8s PMC=%.2f %s"
              % (r["m"]["id"], (r["m"].get("doc_no") or "")[:20],
                 r["m"].get("date", "")[:10], r["pmc"], grade(r["ratio"])))

    # ---- 自检 ----
    if len(idx) < 3:
        print("\n" + "=" * 64)
        print("样本数 %d < 3，跳过区分度与体裁效应检验（统计量在此样本量下无意义）。" % len(idx))
        print("请先补齐样本再评估变量体系。")
        if nvar != 9:
            print("  注：当前 %d 维，PMC 满分 %d；报告须写明满分并同时给归一化比例。" % (nvar, nvar))
        print("=" * 64)
        return

    warns = []
    for vid, it in flat:
        if hit_rates[it["id"]] in (0.0, 100.0):
            warns.append("[A 零方差] %s %s 命中率 %.0f%%（该条对所有样本同值，等于常数）"
                         % (vid, it["name"], hit_rates[it["id"]]))
    for v in variables:
        col = [r["mv"][v["id"]] for r in idx]
        sd = st.pstdev(col)
        if sd < 0.05:
            warns.append("[B 无区分度] %s %s 全样本标准差 %.3f（取值 %.2f~%.2f）"
                         % (v["id"], v["name"], sd, min(col), max(col)))
        if len(set(round(x, 6) for x in col)) == 1:
            warns.append("[C 恒定值] %s %s 所有样本恒为 %.2f——多为互斥穷尽分类所致，建议改为可累加属性"
                         % (v["id"], v["name"], col[0]))
    r_len = pearson([r["blen"] for r in idx], pmcs)
    if abs(r_len) > 0.55:
        warns.append("[D 体裁效应] 正文长度与 PMC 相关 r=%.2f，高分可能来自篇幅而非政策强度；"
                     "须补长度控制（analyze_pmc.py 会给残差口径）" % r_len)
    if nvar != 9:
        warns.append("[E 维度数] 当前 %d 维，PMC 满分 %d；报告须写明满分并同时给归一化比例" % (nvar, nvar))

    print("\n" + "=" * 64)
    print("质量自检（正文长度与 PMC 相关 r = %.2f）" % r_len)
    if warns:
        for x in warns:
            print("  ! " + x)
        print("  共 %d 项告警——处理后重跑，不可带着告警直接写结论。" % len(warns))
    else:
        print("  通过：无零方差、无恒定维度、体裁效应在容忍范围内。")
    print("=" * 64)


if __name__ == "__main__":
    main()
