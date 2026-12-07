#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""聚合方式与维度剔除的敏感性检验：结论是否只是"等权求和"的产物。

PMC 的常规做法是九维等权相加。等权本身是一个未加论证的假设，审稿人常问：
"换成别的权重、或去掉某一维度，结论还成立吗？" 本脚本给出四种平行口径：

    W1 等权求和（基线）
    W2 熵权法        由样本内部分布差异客观赋权
    W3 第一主成分    由维度间协方差结构赋权（符号对齐基线）
    W4 留一维度     逐一剔除一个维度后重算（9 次），检验单维依赖

判读: Spearman >= 0.90 且最低阶段位置不变 → 结论不依赖聚合方式；
      若某维度剔除后排序大幅变动（|Δrank| 均值 > 2），说明结论由该维度单独支撑，
      须在正文交代，不能把九个维度说成同等重要。

用法:
    python aggregate_sensitivity.py --project .
    python aggregate_sensitivity.py --project . --construct    # 追加构念效度（需 scope_class.csv 含 kw_* 与 chars）

输出:
    data/aggregation_scores.csv     各口径得分与排名
    data/aggregation_summary.csv    各口径与基线的一致性
    data/jackknife.csv              留一维度结果
    output/fig7_aggregation_sensitivity.png|svg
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
INK, ACC, WARN = "#2c3e50", "#8e4b3f", "#c0392b"


def read_csv(p):
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def ranks(xs):
    """平均秩（处理并列）。"""
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and abs(xs[order[j + 1]] - xs[order[i]]) < 1e-12:
            j += 1
        avg = (i + j) / 2.0 + 1
        for k in range(i, j + 1):
            r[order[k]] = avg
        i = j + 1
    return r


def pearson(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx == 0 or syy == 0:
        return 1.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / math.sqrt(sxx * syy)


def spearman(xs, ys):
    return pearson(ranks(xs), ranks(ys))


def kendall_tau_b(xs, ys):
    n = len(xs)
    conc = disc = tie_x = tie_y = 0
    for i in range(n):
        for j in range(i + 1, n):
            dx = xs[i] - xs[j]
            dy = ys[i] - ys[j]
            if dx == 0 and dy == 0:
                continue
            if dx == 0:
                tie_x += 1
            elif dy == 0:
                tie_y += 1
            elif dx * dy > 0:
                conc += 1
            else:
                disc += 1
    denom = math.sqrt((conc + disc + tie_x) * (conc + disc + tie_y))
    return (conc - disc) / denom if denom else 1.0


def entropy_weights(M):
    """M: n×k 矩阵（效益型指标）。返回权重向量，和为 1。"""
    n, k = M.shape
    mn, mx = M.min(axis=0), M.max(axis=0)
    span = np.where(mx - mn == 0, 1.0, mx - mn)
    X = (M - mn) / span
    P = X / np.where(X.sum(axis=0) == 0, 1.0, X.sum(axis=0))
    with np.errstate(divide="ignore", invalid="ignore"):
        L = np.where(P > 0, P * np.log(P), 0.0)
    e = -L.sum(axis=0) / math.log(n)
    d = 1 - e
    return d / d.sum() if d.sum() else np.ones(k) / k


def pca1(M):
    """第一主成分得分（标准化后 SVD）。"""
    Z = (M - M.mean(axis=0)) / np.where(M.std(axis=0) == 0, 1.0, M.std(axis=0))
    U, S, Vt = np.linalg.svd(Z, full_matrices=False)
    pc = U[:, 0] * S[0]
    return pc


def stage_means(vals, years, stages):
    out = []
    for s in stages:
        g = [v for v, y in zip(vals, years) if s["start"] <= y <= s["end"]]
        out.append(st.mean(g) if g else float("nan"))
    return out


def pick(row, names, default=""):
    """按候选列名取值，兼容中文表头（日期/文号）与英文表头。"""
    for n in names:
        v = row.get(n)
        if v not in (None, ""):
            return v
    return default


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=".")
    ap.add_argument("--construct", action="store_true", help="追加构念效度：领域关键词密度与 PMC 的关系")
    a = ap.parse_args()
    root = os.path.abspath(a.project)

    cfg = json.load(open(os.path.join(root, "config", "variables.json"), encoding="utf-8"))
    variables = cfg["variables"]
    stages = cfg.get("stages", [])
    rows = read_csv(os.path.join(root, "data", "pmc_index.csv"))
    if not rows:
        print("缺 data/pmc_index.csv，请先跑 score_pmc.py")
        return
    dims = [v["id"] for v in variables]
    rows = [r for r in rows if all(r.get(d) not in (None, "") for d in dims)]
    rows.sort(key=lambda r: (pick(r, ["date", "日期"]), pick(r, ["id", "编号"])))
    ids = [pick(r, ["id", "编号"]) for r in rows]
    years = [str(pick(r, ["date", "日期"]))[:4] for r in rows]
    titles = {pick(r, ["id", "编号"]): (pick(r, ["doc_no", "文号"]) or
                                        pick(r, ["title", "政策名称"])) for r in rows}
    M = np.array([[float(r[d]) for d in dims] for r in rows], dtype=float)
    base = M.sum(axis=1)
    n, k = M.shape

    # ---- 四种口径 ----
    w_ent = entropy_weights(M)
    s_ent = M @ w_ent
    s_ent = s_ent * (base.mean() / s_ent.mean()) if s_ent.mean() else s_ent

    s_pca = pca1(M)
    if spearman(list(s_pca), list(base)) < 0:
        s_pca = -s_pca
    s_pca = (s_pca - s_pca.mean()) / (s_pca.std() or 1.0) * base.std() + base.mean()

    schemes = [("W1 等权求和", base), ("W2 熵权法", s_ent), ("W3 第一主成分", s_pca)]
    print("=" * 68)
    print("聚合方式敏感性（n=%d，维度 %d）" % (n, k))
    print("  熵权： " + "  ".join("%s %.3f" % (d, w) for d, w in zip(dims, w_ent)))
    Z = (M - M.mean(axis=0)) / np.where(M.std(axis=0) == 0, 1.0, M.std(axis=0))
    sv = np.linalg.svd(Z, compute_uv=False)
    print("  第一主成分方差解释率 %.1f%%" % (100 * sv[0] ** 2 / (sv ** 2).sum()))
    print("-" * 68)

    rk = {name: ranks(list(v)) for name, v in schemes}
    summary = []
    for name, v in schemes:
        rho = spearman(list(v), list(base))
        s_means = stage_means(list(v), years, stages) if stages else []
        summary.append(dict(
            口径=name,
            Spearman=round(rho, 3),
            Kendall_tau_b=round(kendall_tau_b(list(v), list(base)), 3),
            排序变动均值=round(float(np.mean([abs(x - y) for x, y in zip(rk[name], rk["W1 等权求和"])])), 2),
            前五重合=len(set(sorted(range(n), key=lambda i: -v[i])[:5]) &
                      set(sorted(range(n), key=lambda i: -base[i])[:5])),
            阶段均值="/".join("%.2f" % x for x in s_means) if s_means else "",
            最低阶段=(stages[int(np.nanargmin(s_means))]["label"] if s_means else ""),
        ))
        print("  %-14s rho=%.3f  tau=%.3f  平均位次变动 %.2f  前五重合 %d/5  %s"
              % (name, rho, summary[-1]["Kendall_tau_b"], summary[-1]["排序变动均值"],
                 summary[-1]["前五重合"], summary[-1]["阶段均值"]))

    # ---- 留一维度 ----
    jk = []
    print("-" * 68)
    print("留一维度剔除（每次去掉一维，剩余维度等权折回 %d 分制）" % (k * 9 // k))
    for j, d in enumerate(dims):
        keep = [i for i in range(k) if i != j]
        s = M[:, keep].sum(axis=1) * k / len(keep)
        rho = spearman(list(s), list(base))
        mv = float(np.mean([abs(x - y) for x, y in zip(ranks(list(s)), rk["W1 等权求和"])]))
        s_means = stage_means(list(s), years, stages) if stages else []
        jk.append(dict(剔除维度=d, 变量名=variables[j]["name"], Spearman=round(rho, 3),
                       排序变动均值=round(mv, 2),
                       阶段均值="/".join("%.2f" % x for x in s_means) if s_means else "",
                       最低阶段=(stages[int(np.nanargmin(s_means))]["label"] if s_means else "")))
        print("  去掉 %-3s %-14s rho=%.3f  平均位次变动 %.2f  %s"
              % (d, variables[j]["name"], rho, mv, jk[-1]["阶段均值"]))

    min_stage = {x["最低阶段"] for x in summary if x["最低阶段"]}
    jk_min = {x["最低阶段"] for x in jk if x["最低阶段"]}
    rho_min = min(x["Spearman"] for x in summary)
    jack_worst = max(jk, key=lambda x: x["排序变动均值"])
    print("-" * 68)
    print("判读：")
    print("  三聚合口径最低阶段一致：%s；留一维度最低阶段一致：%s"
          % ("是（%s）" % list(min_stage)[0] if len(min_stage) == 1 else "否",
             "是（%s）" % list(jk_min)[0] if len(jk_min) == 1 else "否"))
    print("  最小 Spearman %.3f → %s"
          % (rho_min, "排序不依赖聚合方式" if rho_min >= 0.90 else "排序随聚合方式变动，须在正文交代"))
    print("  最敏感维度：%s（剔除后平均位次变动 %.2f）%s"
          % (jack_worst["剔除维度"], jack_worst["排序变动均值"],
             "——若 >2，说明结论由该维度单独支撑" if jack_worst["排序变动均值"] > 2 else ""))

    # ---- 落盘 ----
    with open(os.path.join(root, "data", "aggregation_scores.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "doc_no"] + [s[0] for s in schemes] +
                   ["rank_" + str(i + 1) for i in range(len(schemes))])
        for i in range(n):
            w.writerow([ids[i], titles[ids[i]]] + ["%.2f" % s[1][i] for s in schemes] +
                       ["%.0f" % rk[s[0]][i] for s in schemes])
    with open(os.path.join(root, "data", "aggregation_summary.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
        w.writeheader()
        w.writerows(summary)
    with open(os.path.join(root, "data", "jackknife.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(jk[0].keys()))
        w.writeheader()
        w.writerows(jk)

    # ---- 图 7 ----
    if stages:
        fig, axes = plt.subplots(1, 3, figsize=(11.4, 3.9), dpi=160)
        ax = axes[0]
        ax.scatter(rk["W1 等权求和"], rk["W2 熵权法"], s=22, color="#95a5a6", label="熵权法",
                   zorder=3, edgecolor="w", lw=0.5)
        ax.scatter(rk["W1 等权求和"], rk["W3 第一主成分"], s=22, color=ACC, marker="^",
                   label="第一主成分", zorder=3, edgecolor="w", lw=0.5)
        lim = [0, n + 1]
        ax.plot(lim, lim, ls=":", color="#7f8c8d", lw=0.9)
        ax.set_xlim(lim)
        ax.set_ylim(lim)
        ax.set_xlabel("等权求和 排名", fontsize=8.5)
        ax.set_ylabel("替代口径 排名", fontsize=8.5)
        ax.set_title("(a) 排序一致性", fontsize=9.5)
        ax.legend(fontsize=7.0, loc="upper left", framealpha=0.9)
        ax.grid(ls=":", lw=0.4, alpha=0.5)

        ax = axes[1]
        xpos = np.arange(len(stages))
        wbar = 0.8 / len(summary)
        cols = ["#b7c4cf", "#95a5a6", "#8e4b3f"]
        handles = []
        allv = []
        for j, s in enumerate(summary):
            vals = [float(x) for x in s["阶段均值"].split("/")] if s["阶段均值"] else []
            allv += vals
            b = ax.bar(xpos + (j - 1) * wbar, vals, wbar * 0.92, color=cols[j % 3],
                       edgecolor="w", lw=0.6, label=s["口径"])
            handles.append(b[0])
            for bb, vv in zip(b, vals):
                ax.text(bb.get_x() + bb.get_width() / 2, vv + 0.05, "%.2f" % vv,
                        ha="center", fontsize=6.6, color=INK)
        ax.set_xticks(xpos)
        ax.set_xticklabels([s.get("label", "") for s in stages], fontsize=8.5)
        ax.set_ylim(0, (max(allv) if allv else 6) * 1.16)
        ax.set_ylabel("阶段均值", fontsize=8.5)
        ax.set_title("(b) 分阶段均值", fontsize=9.5)
        ax.grid(axis="y", ls=":", lw=0.4, alpha=0.5)
        ax.set_axisbelow(True)

        ax = axes[2]
        xs = [x["剔除维度"] for x in jk]
        ys = [x["Spearman"] for x in jk]
        colors = [WARN if v < 0.9 else "#7f9a8e" for v in ys]
        ax.bar(range(len(xs)), ys, color=colors, edgecolor="w", lw=0.6)
        ax.axhline(0.9, ls="--", lw=0.9, color="#7f8c8d")
        ax.set_xticks(range(len(xs)))
        ax.set_xticklabels([x.upper() for x in xs], fontsize=7.4)
        lo = min(0.85, min(ys) - 0.03)
        ax.set_ylim(lo, 1.005)
        ax.set_ylabel("与基线的 Spearman", fontsize=8.5)
        ax.set_title("(c) 留一维度", fontsize=9.5)
        ax.grid(axis="y", ls=":", lw=0.4, alpha=0.5)
        ax.set_axisbelow(True)
        fig.legend(handles=handles, labels=[s["口径"] for s in summary],
                   loc="lower center", ncol=3, fontsize=7.6, frameon=False,
                   bbox_to_anchor=(0.5, 0.005))
        fig.tight_layout(rect=[0, 0.055, 1, 1])
        for ext in ("png", "svg"):
            fig.savefig(os.path.join(root, "output", "fig7_aggregation_sensitivity." + ext), bbox_inches="tight")
        plt.close(fig)
        print("  已输出 data/aggregation_scores.csv、data/aggregation_summary.csv、data/jackknife.csv")
        print("  已输出 output/fig7_aggregation_sensitivity.png|svg")

    # ---- 构念效度（可选）----
    if a.construct:
        sc = read_csv(os.path.join(root, "data", "scope_class.csv"))
        kwcol = [c for c in (sc[0].keys() if sc else []) if c.startswith("kw_")]
        if not sc or not kwcol:
            print("\n  构念效度跳过：scope_class.csv 缺 kw_* 列")
            return
        density = {}
        for r in sc:
            ch = float(r.get("chars") or 0)
            if ch > 0:
                density[r["id"]] = sum(float(r.get(c) or 0) for c in kwcol) / ch * 1000
        common = [i for i in ids if i in density]
        pmc_c = [float(base[ids.index(i)]) for i in common]
        den_c = [density[i] for i in common]
        rho = spearman(den_c, pmc_c)
        print("\n" + "=" * 68)
        print("构念效度：领域关键词密度（每千字命中数）与 PMC 的关系（n=%d）" % len(common))
        print("  合并 Spearman rho = %.3f" % rho)
        out = []
        ym = dict(zip(ids, years))
        for s in stages:
            g = [(d, p) for i, d, p in zip(common, den_c, pmc_c)
                 if s["start"] <= ym.get(i, "0000") <= s["end"]]
            if g:
                out.append(dict(阶段=s.get("label", ""), 关键词密度=round(st.mean([x[0] for x in g]), 1),
                                PMC均值=round(st.mean([x[1] for x in g]), 2)))
                print("  %-6s 关键词密度 %6.1f  PMC %.2f" % (s.get("label", ""), out[-1]["关键词密度"], out[-1]["PMC均值"]))
        with open(os.path.join(root, "data", "construct_validity.csv"), "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(out[0].keys()) if out else ["阶段"])
            w.writeheader()
            w.writerows(out)
        print("  已输出 data/construct_validity.csv")


if __name__ == "__main__":
    main()
