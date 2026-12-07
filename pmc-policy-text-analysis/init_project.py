#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""初始化一个 PMC 政策文本分析项目骨架。

用法:
    python init_project.py --dir ./my_pmc --topic "商业健康保险政策"
    python init_project.py --dir ./my_pmc --topic "..." --vars my_variables.json

生成:
    <dir>/config/variables.json   九维变量体系（可编辑，赋值的唯一真相源）
    <dir>/data/policy_meta.csv    政策元数据表（含溯源字段）
    <dir>/data/scope_class.csv    样本框三层分类表
    <dir>/corpus/                 政策正文纯文本
    <dir>/output/                 图表输出
    <dir>/README.md               项目说明与执行顺序
"""
import argparse
import csv
import json
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
TEMPLATE = os.path.join(SKILL, "assets", "templates", "variables.json")

META_HEADER = ["id", "file", "title", "issuer", "doc_no", "date", "level",
               "doctype", "tier", "official_url", "fetch_url", "fetched_at",
               "md5", "source_note"]
SCOPE_HEADER = ["id", "date", "title", "doc_no", "scope", "scope_label",
                "kw_main", "kw_related", "kw_org", "chars", "pmc", "grade"]

README = """# {topic} — PMC 政策文本分析

本目录由 `pmc-policy-text-analysis` skill 初始化。

## 执行顺序

```bash
# 1) 抓取政策原文（同时写溯源字段：URL / 抓取时间 / md5）
python scripts/fetch_policy.py --batch batch.tsv --project .

# 2) 规则化赋值 → 指数（含七类质量自检）
python scripts/score_pmc.py --project .

# 3) 信度：导出提示 → 模型复评 → 与规则比对（无模型时跳过，改双人赋值）
python scripts/llm_assist.py --project . --mode export
python scripts/reliability.py --a data/scores.csv --b data/llm_scores.csv

# 4) 分阶段 / 注意力迁移 / 长度控制 / 短板（含样本口径敏感性）
python scripts/analyze_pmc.py --project .

# 5) 聚合方式与留一维度稳健性（可选 --construct 加构念效度）
python scripts/aggregate_sensitivity.py --project .

# 6) 出图 + 成稿后回查正文数值
python scripts/make_figs.py --project .
python scripts/verify_numbers.py --project . --docx report.docx
```

## 目录约定

| 路径 | 内容 |
|---|---|
| `config/variables.json` | 九维变量体系与判定规则，改这里即可换主题 |
| `data/codebook.csv` | 编码簿：定义 / 纳入判据 / 排除判据 / 正例 / 反例 / 边界情形 |
| `data/policy_meta.csv` | 每份政策的元数据 + 溯源信息，**不可缺 md5 与 official_url** |
| `data/scope_class.csv` | 样本框三层分类（直接 / 相关 / 环境），驱动敏感性检验 |
| `corpus/*.txt` | 政策正文，首三行为来源头注释；`policy_meta.csv` 的 `file` 列填文件名（写不写 `.txt` 都认） |
| `output/` | fig1—fig7 的 png 与 svg |

## 铁律

1. 每条政策必须能回溯到 `official_url`，且 `corpus/*.txt` 与 `md5` 一致。
2. 一级变量若出现零方差或全样本同分，必须重构该变量（见 `references/pitfalls.md`）。
3. 先报信度再报结论：κ < 0.67 的条目修订编码簿后重编，不得进入结论。
4. 结论必须过四重检验：样本口径、聚合方式、长度控制、编码信度。
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True, help="项目目录")
    ap.add_argument("--topic", default="政策文本", help="研究主题，写入标题与 README")
    ap.add_argument("--vars", help="自定义变量体系 JSON；缺省用内置通用九维模板")
    a = ap.parse_args()

    root = os.path.abspath(a.dir)
    for sub in ("config", "data", "corpus", "output"):
        os.makedirs(os.path.join(root, sub), exist_ok=True)

    # 变量体系
    src = os.path.abspath(a.vars) if a.vars else TEMPLATE
    with open(src, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["topic"] = a.topic
    dst = os.path.join(root, "config", "variables.json")
    if os.path.exists(dst):
        print("SKIP config/variables.json 已存在，未覆盖")
    else:
        with open(dst, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        print("OK   config/variables.json  (%d 个一级变量, %d 个二级变量)"
              % (len(cfg["variables"]), sum(len(v["items"]) for v in cfg["variables"])))

    # 空表
    for name, header in (("policy_meta.csv", META_HEADER), ("scope_class.csv", SCOPE_HEADER)):
        p = os.path.join(root, "data", name)
        if os.path.exists(p):
            print("SKIP data/%s 已存在，未覆盖" % name)
            continue
        with open(p, "w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f).writerow(header)
        print("OK   data/%s" % name)

    p = os.path.join(root, "README.md")
    if not os.path.exists(p):
        with open(p, "w", encoding="utf-8") as f:
            f.write(README.format(topic=a.topic))
        print("OK   README.md")

    # 编码簿模板（含正例/反例/边界，示例行可留可删）
    src_cb = os.path.join(SKILL, "assets", "templates", "codebook.csv")
    p = os.path.join(root, "data", "codebook.csv")
    if os.path.exists(src_cb) and not os.path.exists(p):
        shutil.copyfile(src_cb, p)
        print("OK   data/codebook.csv（编码簿模板）")

    # 示例 batch 模板
    p = os.path.join(root, "batch.tsv")
    if not os.path.exists(p):
        with open(p, "w", encoding="utf-8") as f:
            f.write("# 文件名\tURL\t标题\t文号\t发文机关\t日期\t层级\n")
            f.write("# 第一列是 corpus/ 下的文件名，写不写 .txt 都认；正文由 fetch_policy.py 落到 corpus/<文件名>.txt\n")
            f.write("# 示例：\n")
            f.write("# p01_example\thttps://www.gov.cn/xxx/content.html\t关于加强××工作的意见\t国办发〔2024〕1号\t国务院办公厅\t2024-01-15\t国务院办公厅\n")
        print("OK   batch.tsv（模板）")

    print("\n项目已就绪：%s" % root)
    print("下一步：编辑 data/policy_meta.csv 或 batch.tsv，抓取正文后跑 score_pmc.py")


if __name__ == "__main__":
    main()
