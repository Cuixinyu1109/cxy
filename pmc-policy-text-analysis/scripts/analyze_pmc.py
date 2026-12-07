#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""PMC 结果的二次分析：分阶段统计、注意力迁移、长度控制、短板识别、跨口径敏感性。

用法:
    python analyze_pmc.py --project .

输出:
    data/stage_stats.csv       分阶段 PMC 与九维均值
    data/attention_shift.csv   各维度首末变化与趋势判定
    output/fig5_attention_shift.png|svg
    data/sensitivity.csv + output/fig6_scope_sensitivity.png|svg   （需 scope_class.csv 有分类）

三条判读规则（写结论前必看）:
    1. 方向一致性：某维度在三种口径下 Δ 同号且 |Δ|>0.03，才可称"演进趋势"；否则只作描述。
    2. 长度控制：PMC 对 log(字数) 回归取残差，若残差口径下趋势消失，说明原趋势是篇幅差异。
    3. 核心结论：阶段均值最低/最高的位置在三口径下须一致，否则结论不稳健。
"""
import argparse
import csv
import json
import math
import os
import statistics as st

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

UP, DOWN, FLAT = "#c0392b", "#2d7d5a", "#9aa5ad"


def read_csv(p):
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def ols_resid(xs, ys):
    """一元 OLS，返回残差列表。"""
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return [y - my for y in ys]
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    a = my - b * mx
    return [y - (a + b * x) for x, y in zip(xs, ys)]


def spread(vals, gap):
    """把一组 y 值按最小间距推开，避免标签重叠。"""
    order = sorted(range(len(vals)), key=lambda k: vals[k])
    out = list(vals)
    for j in range(1, len(order)):
        a, b = order[j - 1], order[j]
        if out[b] - out[a] < gap:
            out[b] = out[a] + gap
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=".")
    a = ap.parse_args()
    root = os.path.abspath(a.project)

    cfg = json.load(open(os.path.join(root, "config", "variables.json"), encoding="utf-8"))
    variables = cfg["variables"]
    stages = cfg.get("stages", [])
    idx_rows = read_csv(os.path.join(root, "data", "pmc_index.csv"))
    if not idx_rows:
        print("缺 data/pmc_index.csv，请先跑 score_pmc.py")
        return
    if len(stages) < 2:
        print("config/variables.json 的 stages 至少需要 2 段")
        return

    recs = []
    for r in idx_rows:
        recs.append(dict(id=r["id"], date=r["date"], y=str(r["date"])[:4],
                         pmc=float(r["PMC"]), chars=int(float(r["chars"] or 0)),
                         vals=[float(r[v["id"]]) for v in variables]))
    recs.sort(key=lambda x: (x["date"], x["id"]))
    nvar = len(variables)

    def in_stage(rec, s):
        return s["start"] <= rec["y"] <= s["end"]

    # 阶段区间按实际样本年份收口：配置里 end 可留到未来（如 2030），
    # 但图上只应显示到真实末样本年，否则读者会以为 2027—2030 也有样本
    max_year = max(r["y"] for r in recs)

    def span_of(s):
        return "%s—%s" % (s["start"], min(str(s["end"]), max_year))

    # ---------- 1. 分阶段统计 ----------
    print("=" * 66)
    print("[1] 分阶段统计")
    stage_mv = []
    with open(os.path.join(root, "data", "stage_stats.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["阶段", "区间", "样本数", "PMC均值", "PMC标准差", "最小值", "最大值"] +
                   ["%s均值" % v["id"] for v in variables])
        for s in stages:
            g = [r for r in recs if in_stage(r, s)]
            p = [r["pmc"] for r in g]
            mv = [st.mean([r["vals"][i] for r in g]) for i in range(nvar)] if g else [0] * nvar
            stage_mv.append(mv)
            span = span_of(s)
            name = "%s %s" % (s.get("label", ""), s.get("name", ""))
            print("  %-22s n=%2d  均值 %.2f  标准差 %.2f  区间[%.2f, %.2f]"
                  % (name, len(g), st.mean(p), st.pstdev(p), min(p), max(p)))
            print("      " + " ".join("%s=%.2f" % (v["id"], mv[i]) for i, v in enumerate(variables)))
            w.writerow([name.strip(), span, len(g), "%.2f" % st.mean(p), "%.2f" % st.pstdev(p),
                        "%.2f" % min(p), "%.2f" % max(p)] + ["%.2f" % x for x in mv])

    # ---------- 2. 长度控制残差 ----------
    print("=" * 66)
    print("[2] 长度控制：PMC ~ log(正文字数) 回归残差")
    xs = [math.log(max(r["chars"], 1)) for r in recs]
    resid = ols_resid(xs, [r["pmc"] for r in recs])
    for r, e in zip(recs, resid):
        r["resid"] = e
    for s in stages:
        g = [r["resid"] for r in recs if in_stage(r, s)]
        print("   %-22s 残差均值 %+.2f" % (s.get("label", "") + " " + s.get("name", ""), st.mean(g)))
    raw_seq = [st.mean([r["pmc"] for r in recs if in_stage(r, s)]) for s in stages]
    res_seq = [st.mean([r["resid"] for r in recs if in_stage(r, s)]) for s in stages]
    print("   原始序列 " + " → ".join("%.2f" % v for v in raw_seq))
    print("   残差序列 " + " → ".join("%+.2f" % v for v in res_seq))
    label = [s.get("label", "") for s in stages]
    raw_low, res_low = label[raw_seq.index(min(raw_seq))], label[res_seq.index(min(res_seq))]
    print("   最低段：原始口径 %s，残差口径 %s" % (raw_low, res_low))
    if raw_low != res_low:
        print("   ! 控制篇幅后最低段改变——「某阶段最低」的结论对文本长度敏感，须在正文注明")
    if (raw_seq[-1] - raw_seq[0]) * (res_seq[-1] - res_seq[0]) < 0:
        print("   ! 首末方向反转（原始 %+.2f，残差 %+.2f）——阶段 I 与末段的相对高低由篇幅贡献，"
              "不宜直接解释为政策强度变化" % (raw_seq[-1] - raw_seq[0], res_seq[-1] - res_seq[0]))

    # ---------- 3. 注意力迁移 ----------
    print("=" * 66)
    print("[3] 注意力迁移：各维度分阶段均值")
    trends = {}
    print("   %-3s %-14s %s    首末变化" % ("维度", "变量名", "  ".join(s.get("label", "S%d" % i) for i, s in enumerate(stages, 1))))
    for i, v in enumerate(variables):
        seq = [stage_mv[k][i] for k in range(len(stages))]
        d = seq[-1] - seq[0]
        if all(seq[k] < seq[k + 1] for k in range(len(seq) - 1)):
            t = "↑ 单调上升"
        elif all(seq[k] > seq[k + 1] for k in range(len(seq) - 1)):
            t = "↓ 单调下降"
        elif d > 0.03:
            t = "↗ 净上升"
        elif d < -0.03:
            t = "↘ 净下降"
        else:
            t = "→ 基本持平"
        trends[v["id"]] = t
        print("   %-4s %-14s %s   %+.2f  %s"
              % (v["id"], v["name"], "  ".join("%.2f" % x for x in seq), d, t))

    with open(os.path.join(root, "data", "attention_shift.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["维度", "变量名"] + [s.get("label", "S%d" % i) for i, s in enumerate(stages, 1)] +
                   ["首末变化", "趋势"])
        for i, v in enumerate(variables):
            seq = [stage_mv[k][i] for k in range(len(stages))]
            w.writerow([v["id"], v["name"]] + ["%.2f" % x for x in seq] +
                       ["%+.2f" % (seq[-1] - seq[0]), trends[v["id"]]])

    # 斜率图
    left_raw = [stage_mv[0][i] for i in range(nvar)]
    right_raw = [stage_mv[-1][i] for i in range(nvar)]
    left_lbl, right_lbl = spread(left_raw, 0.026), spread(right_raw, 0.028)
    fig, ax = plt.subplots(figsize=(8.4, 5.4), dpi=160)
    xpos = np.arange(len(stages))
    for i, v in enumerate(variables):
        seq = [stage_mv[k][i] for k in range(len(stages))]
        d = seq[-1] - seq[0]
        c, lw = (UP, 2.0) if d > 0.03 else ((DOWN, 2.0) if d < -0.03 else (FLAT, 1.1))
        ax.plot(xpos, seq, marker="o", ms=5, lw=lw, color=c, alpha=0.9, zorder=2)
        ax.text(-0.10, left_lbl[i], v["id"] + " " + v["name"], ha="right", va="center",
                fontsize=7.2, color=c)
        ax.text(len(stages) - 1 + 0.10, right_lbl[i], "%s %.2f" % (v["id"], seq[-1]),
                ha="left", va="center", fontsize=7.2, color=c)
    ax.set_xticks(xpos)
    ax.set_xticklabels(["%s\n%s" % (s.get("label", ""), span_of(s)) for s in stages],
                       fontsize=8.5)
    ax.set_xlim(-1.55, len(stages) - 0.45)
    ymin = min(min(seq) for seq in stage_mv)
    ymax = max(max(seq) for seq in stage_mv)
    ax.set_ylim(max(0, ymin - 0.12), min(1.05, ymax + 0.12))
    ax.set_ylabel("维度平均得分（0~1）", fontsize=9)
    ax.set_title("%s：政策注意力迁移（%d 维度分阶段均值）" % (cfg.get("topic", ""), nvar), fontsize=11)
    ax.grid(axis="y", ls=":", lw=0.5, alpha=0.6)
    from matplotlib.lines import Line2D
    ax.legend(handles=[Line2D([], [], color=UP, lw=2, label="上升"),
                       Line2D([], [], color=DOWN, lw=2, label="下降"),
                       Line2D([], [], color=FLAT, lw=1.1, label="基本持平")],
              fontsize=7.5, loc="upper left", framealpha=0.9)
    fig.tight_layout()
    for ext in ("png", "svg"):
        fig.savefig(os.path.join(root, "output", "fig5_attention_shift." + ext), bbox_inches="tight")
    plt.close(fig)

    # ---------- 4. 短板 ----------
    print("=" * 66)
    print("[4] 短板识别（全样本维度均值，低→高）")
    means = sorted(((variables[i]["id"], variables[i]["name"],
                     st.mean([r["vals"][i] for r in recs])) for i in range(nvar)), key=lambda t: t[2])
    for vid, name, m in means:
        print("   %-4s %-14s %.3f  %s" % (vid, name, m, "#" * int(m * 40)))

    # ---------- 5. 跨口径敏感性 ----------
    scope_rows = read_csv(os.path.join(root, "data", "scope_class.csv"))
    if not scope_rows:
        print("\n" + "=" * 66)
        print("[5] 跨口径敏感性：缺 data/scope_class.csv，跳过。")
        print("    要回应“样本框是否影响结论”的质疑，需补该表（id, scope: 直接/相关/环境）。")
        return

    scope = {r["id"]: r.get("scope", "") for r in scope_rows}
    direct = [i for i, s in scope.items() if s == "直接"]
    env = [i for i, s in scope.items() if s == "环境"]
    schemes = [("S1 全样本", [r["id"] for r in recs]),
               ("S2 去环境性", [r["id"] for r in recs if r["id"] not in set(env)]),
               ("S3 仅直接规制", [r["id"] for r in recs if r["id"] in set(direct)])]
    schemes = [s for s in schemes if len(s[1]) >= 3]

    rows_out, consistent = [], []
    print("\n" + "=" * 66)
    print("[5] 跨口径敏感性（%s）" % "；".join("%s n=%d" % (n, len(ids)) for n, ids in schemes))
    for name, ids in schemes:
        for s in stages:
            g = [r for r in recs if r["id"] in set(ids) and in_stage(r, s)]
            if not g:
                continue
            mv = [st.mean([r["vals"][i] for r in g]) for i in range(nvar)]
            rows_out.append(dict(口径=name, 阶段=s.get("label", ""), 政策数=len(g),
                                 PMC均值="%.2f" % st.mean([r["pmc"] for r in g]),
                                 PMC标准差="%.2f" % st.pstdev([r["pmc"] for r in g]),
                                 **{v["id"]: "%.2f" % mv[i] for i, v in enumerate(variables)}))
        g = [r for r in recs if r["id"] in set(ids)]
        rows_out.append(dict(口径=name, 阶段="合计", 政策数=len(g),
                             PMC均值="%.2f" % st.mean([r["pmc"] for r in g]),
                             PMC标准差="%.2f" % st.pstdev([r["pmc"] for r in g]),
                             **{v["id"]: "" for v in variables}))
    with open(os.path.join(root, "data", "sensitivity.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows_out[0].keys()))
        w.writeheader()
        w.writerows(rows_out)

    print("   %-4s %-14s %-22s %s" % ("维度", "变量名", "三口径 Δ(末段−首段)", "同向"))
    for i, v in enumerate(variables):
        d = []
        for name, ids in schemes:
            m = [st.mean([r["vals"][i] for r in recs if r["id"] in set(ids) and in_stage(r, s)])
                 for s in stages]
            d.append(m[-1] - m[0])
        same = all(x > 0.03 for x in d) or all(x < -0.03 for x in d)
        if same:
            consistent.append(v["id"])
        print("   %-4s %-14s %s   %s"
              % (v["id"], v["name"], "  ".join("%+.3f" % x for x in d), "是" if same else "否"))
    print("\n   跨口径同向的维度：" + ("、".join(consistent) if consistent else "无——所有维度趋势均不稳健"))
    print("   判读：仅同向维度可写成‘演进趋势’，其余降级为‘描述性观察’并注明口径敏感性。")

    # 图6 双面板
    if len(schemes) >= 2:
        fig, axes = plt.subplots(1, 2, figsize=(10.2, 4.3), dpi=160)
        colors = ["#95a5a6", "#d98b6a", "#8e4b3f", "#6b7f8a"]
        wbar = 0.8 / len(schemes)
        xpos = np.arange(len(stages))
        picks = [("PMC", "PMC 指数"), (variables[0]["id"], variables[0]["id"] + " " + variables[0]["name"])]
        for ax, (key, title) in zip(axes, picks):
            for j, (name, ids) in enumerate(schemes):
                vals = [st.mean([r["pmc"] if key == "PMC" else r["vals"][0]
                                 for r in recs if r["id"] in set(ids) and in_stage(r, s)]) for s in stages]
                bars = ax.bar(xpos + (j - (len(schemes) - 1) / 2) * wbar, vals, wbar * 0.94,
                              color=colors[j % len(colors)], label="%s（n=%d）" % (name, len(ids)),
                              edgecolor="w", lw=0.6)
                for b, v in zip(bars, vals):
                    ax.text(b.get_x() + b.get_width() / 2, v + (0.09 if key == "PMC" else 0.022),
                            "%.2f" % v, ha="center", fontsize=7.2, color="#2c3e50")
            ax.set_xticks(xpos)
            ax.set_xticklabels(["%s\n%s" % (s.get("label", ""), span_of(s)) for s in stages],
                               fontsize=8.5)
            ax.set_ylabel(title, fontsize=9.5)
            ax.set_title(title + "：三种样本口径的分阶段均值", fontsize=10.5, pad=8)
            ax.grid(axis="y", ls=":", lw=0.5, alpha=0.55)
            ax.set_axisbelow(True)
        axes[0].legend(fontsize=7.6, loc="upper right", framealpha=0.9)
        fig.tight_layout()
        for ext in ("png", "svg"):
            fig.savefig(os.path.join(root, "output", "fig6_scope_sensitivity." + ext), bbox_inches="tight")
        plt.close(fig)
        print("   已输出 data/sensitivity.csv 与 output/fig6_scope_sensitivity.png|svg")


if __name__ == "__main__":
    main()
