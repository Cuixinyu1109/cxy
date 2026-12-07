#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""PMC 四张主图：指数趋势、维度热力图、3x3 曲面、年度演进。

用法:
    python make_figs.py --project .

输出: output/fig1_pmc_trend, fig2_dimension_heatmap,
      fig3_surface_{mean,top,low}, fig4_year_evolution  （png + svg）

出图约定（评审易挑刺处，逐条对过）:
    - 曲面横纵轴是九维折叠成 3x3，轴标签须写清是哪三个维度，否则读者会误读为时间×空间；
    - 热力图行序按发布时间，列序按维度，格子内标数值并做深浅反色；
    - 年度图用柱表均值、折线表数量，量纲不同必须双轴且标注 n；
    - 标题里的 n 必须等于实际样本数，别写死。
"""
import argparse
import csv
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import cm

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def read_csv(p):
    with open(p, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=".")
    a = ap.parse_args()
    root = os.path.abspath(a.project)
    out = os.path.join(root, "output")
    os.makedirs(out, exist_ok=True)

    cfg = json.load(open(os.path.join(root, "config", "variables.json"), encoding="utf-8"))
    variables = cfg["variables"]
    topic = cfg.get("topic", "政策文本")
    idx = read_csv(os.path.join(root, "data", "pmc_index.csv"))
    idx.sort(key=lambda r: (r["date"], r["id"]))
    nvar = len(variables)

    def vals(r):
        return [float(r[v["id"]]) for v in variables]

    pmcs = [float(r["PMC"]) for r in idx]
    n = len(idx)
    full = nvar

    # ---- fig1 趋势 ----
    labels = ["%s\n%s" % (r["date"][:7], r["id"]) for r in idx]
    fig, ax = plt.subplots(figsize=(11, 4.4), dpi=160)
    ax.plot(range(n), pmcs, marker="o", color="#c0392b", lw=1.5, ms=5, zorder=3)
    ax.axhline(full * 0.8, ls="--", lw=0.8, color="#e67e22",
               label="优秀线 (%.2f)" % (full * 0.8))
    ax.axhline(sum(pmcs) / n, ls=":", lw=0.9, color="#2980b9",
               label="样本均值 %.2f" % (sum(pmcs) / n))
    ax.set_xticks(range(n))
    ax.set_xticklabels(labels, fontsize=6.8)
    ax.set_ylabel("PMC 指数")
    ax.set_xlabel("发布时间 / 政策编号")
    ax.set_title("%s PMC 指数演进（n=%d）" % (topic, n), fontsize=11)
    ax.set_ylim(0, full)
    ax.grid(axis="y", ls=":", lw=0.5, alpha=0.6)
    ax.legend(fontsize=7.5, loc="upper right", framealpha=0.9)
    fig.tight_layout()
    for ext in ("png", "svg"):
        fig.savefig(os.path.join(out, "fig1_pmc_trend." + ext), bbox_inches="tight")
    plt.close(fig)

    # ---- fig2 热力图 ----
    mat = np.array([vals(r) for r in idx])
    fig, ax = plt.subplots(figsize=(7.2, max(4.6, 0.26 * n + 1.6)), dpi=160)
    im = ax.imshow(mat, cmap="RdYlGn", vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(range(nvar))
    ax.set_xticklabels([v["id"] for v in variables], fontsize=8)
    ax.set_yticks(range(n))
    ax.set_yticklabels(["%s %s" % (r["date"][:7], r["id"]) for r in idx], fontsize=7)
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            ax.text(j, i, "%.2f" % mat[i, j], ha="center", va="center", fontsize=6,
                    color="#222" if mat[i, j] > 0.35 else "#fff")
    ax.set_title("各政策 %d 维度一级变量得分" % nvar, fontsize=11)
    fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02)
    fig.tight_layout()
    for ext in ("png", "svg"):
        fig.savefig(os.path.join(out, "fig2_dimension_heatmap." + ext), bbox_inches="tight")
    plt.close(fig)

    # ---- fig3 曲面 ----
    # 九维折成 3x3：行 = (X1X2X3)/(X4X5X6)/(X7X8X9)，列 = (X1X4X7)/(X2X5X8)/(X3X6X9)
    def grid_labels():
        if nvar != 9:
            return ([str(i + 1) for i in range(3)], ["1·4·7", "2·5·8", "3·6·9"])
        ids = [v["id"] for v in variables]
        return (["·".join(ids[3 * i:3 * i + 3]) for i in range(3)],
                ["·".join([ids[0], ids[3], ids[6]]),
                 "·".join([ids[1], ids[4], ids[7]]),
                 "·".join([ids[2], ids[5], ids[8]])])

    def surface(values, title, fname):
        if nvar != 9:
            print("SKIP 曲面图：需要 9 个一级变量，当前 %d" % nvar)
            return
        M = np.array(values, dtype=float).reshape(3, 3)
        x = np.arange(3)
        X, Y = np.meshgrid(x, x)
        fig = plt.figure(figsize=(6.4, 5.2), dpi=160)
        ax = fig.add_subplot(111, projection="3d")
        ax.plot_surface(X, Y, M, cmap=cm.RdYlGn, vmin=0, vmax=1,
                        edgecolor="w", lw=0.5, alpha=0.95, antialiased=True)
        row_lbl, col_lbl = grid_labels()
        ax.set_xticks(x)
        ax.set_yticks(x)
        ax.set_xticklabels(col_lbl, fontsize=7.5)
        ax.set_yticklabels(row_lbl, fontsize=7.5)
        ax.set_zlim(0, 1.0)
        ax.set_zlabel("一级变量得分", fontsize=8)
        ax.set_title(title, fontsize=10, pad=8)
        ax.view_init(elev=24, azim=-124)
        fig.tight_layout()
        for ext in ("png", "svg"):
            fig.savefig(os.path.join(out, fname + "." + ext), bbox_inches="tight")
        plt.close(fig)

    surface(np.mean(mat, axis=0).tolist(), "样本整体 PMC 曲面（%d 维均值）" % nvar, "fig3_surface_mean")
    top = max(idx, key=lambda r: float(r["PMC"]))
    low = min(idx, key=lambda r: float(r["PMC"]))
    surface(vals(top), "PMC 曲面：%s（%.2f）" % (top["doc_no"][:18], float(top["PMC"])), "fig3_surface_top")
    surface(vals(low), "PMC 曲面：%s（%.2f）" % (low["doc_no"][:18], float(low["PMC"])), "fig3_surface_low")

    # ---- fig4 年度演进 ----
    by_year = {}
    for r in idx:
        by_year.setdefault(r["date"][:4], []).append(float(r["PMC"]))
    years = sorted(by_year)
    means = [sum(by_year[y]) / len(by_year[y]) for y in years]
    counts = [len(by_year[y]) for y in years]
    xs = np.arange(len(years))

    fig, ax1 = plt.subplots(figsize=(8.4, 3.9), dpi=160)
    bars = ax1.bar(xs, means, width=0.55, color="#5b8db8", alpha=0.85, label="年均 PMC 指数", zorder=2)
    for b, m, c in zip(bars, means, counts):
        ax1.text(b.get_x() + b.get_width() / 2, m - 0.42, "%.2f" % m,
                 ha="center", fontsize=7.2, color="#fff", fontweight="bold")
        ax1.text(b.get_x() + b.get_width() / 2, 0.15, "n=%d" % c, ha="center", fontsize=6.5, color="#fff")
    ax1.set_xticks(xs)
    ax1.set_xticklabels(years, fontsize=8)
    ax1.set_ylim(0, full)
    ax1.set_ylabel("PMC 指数（年均）", fontsize=9)
    ax1.set_xlabel("政策发布年度", fontsize=9)
    ax1.grid(axis="y", ls=":", lw=0.5, alpha=0.6)
    ax1.set_title("%s PMC 指数的年度演进" % topic, fontsize=11)

    ax2 = ax1.twinx()
    ax2.plot(xs, counts, marker="s", ms=4, color="#c0392b", lw=1.3, label="政策数量")
    ax2.set_ylim(0, max(counts) + 2)
    ax2.set_ylabel("政策数量（份）", fontsize=9, color="#c0392b")
    ax2.tick_params(axis="y", labelcolor="#c0392b", labelsize=8)
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, fontsize=7.5, loc="upper left", framealpha=0.9)
    fig.tight_layout()
    for ext in ("png", "svg"):
        fig.savefig(os.path.join(out, "fig4_year_evolution." + ext), bbox_inches="tight")
    plt.close(fig)

    print("已输出 fig1—fig4 到 %s（n=%d，%d 维）" % (out, n, nvar))


if __name__ == "__main__":
    main()
