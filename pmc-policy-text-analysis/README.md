# PMC 政策文本分析 Skill

把一批政策文件变成可比较、可发表、可回查的量化结果。基于 Ruiz Estrada 的 PMC 指数模型，封装成可直接调用的 WorkBuddy Skill。

> 核心不是算出一个分数，而是让每个分数都能被追问到底：这份文件从哪来、这条规则凭什么命中、这个维度为什么有区分度、换一种样本口径结论还成不成立。

[English version →](README.en.md)

---

## 它解决什么问题

用 PMC 做政策文本分析，方法本身不复杂，坑却集中在四个地方：

| 常见问题 | 本 Skill 的处理 |
|---|---|
| 维度设计成互斥分类，一级变量恒为 0.25，等于白算 | 赋值后自动做零方差 / 恒定值自检，直接告警 |
| 高分只因为文件长（纲要必满分、短通知必零分） | 内置长度控制：PMC 对 log(字数) 回归取残差 |
| 样本里混了非专属文件，被质疑"不聚焦" | 三层样本框 + 三口径敏感性检验，结论分方向报告 |
| 正文数字与数据表对不上，编号错位 | `verify_numbers.py` 正反双向回查，缺失和来源不明都列出 |

## 特性

- **全链路可执行**：抓取 → 溯源 → 赋值 → 指数 → 分析 → 出图 → 回查，每步独立可跑、产物落盘
- **溯源强制**：每份政策落盘正文快照并计算 MD5，重抓时正文变更会告警而非静默覆盖
- **变量体系外置**：`config/variables.json` 一个文件换主题，不碰代码
- **自检前置**：五类质量告警不清零就不该写结论
- **判读有规则**：方向一致性、长度控制、核心结论三口径一致，三条都过了才叫趋势

## 快速开始

依赖 Python 3.9+，仅需 `matplotlib`、`numpy`；抓 PDF 需 `pypdf`，回查 docx 需 `python-docx`。

```bash
pip install matplotlib numpy pypdf python-docx
```

```bash
# ① 建项目骨架
python scripts/init_project.py --dir ./proj --topic "某某政策"

# ② 抓原文并留痕（batch.tsv：文件名 URL 标题 文号 发文机关 日期 层级）
python scripts/fetch_policy.py --batch batch.tsv --project ./proj

# ③ 赋值与指数（含质量自检）
python scripts/score_pmc.py --project ./proj

# ④ 分阶段 / 注意力迁移 / 长度控制 / 跨口径敏感性
python scripts/analyze_pmc.py --project ./proj

# ⑤ 出图
python scripts/make_figs.py --project ./proj

# ⑥ 成稿后数值回查
python scripts/verify_numbers.py --project ./proj --docx report.docx
```

## 目录结构

```
pmc-policy-text-analysis/
├── SKILL.md                    技能主体：何时用、五步流程、判读规则、铁律
├── scripts/
│   ├── init_project.py         建骨架：配置、空表、批次模板、README
│   ├── fetch_policy.py         抓正文 + 快照 + MD5 + 回填溯源字段
│   ├── score_pmc.py            0/1 赋值 → 一级均值 → PMC → 五类自检
│   ├── analyze_pmc.py          阶段统计、注意力迁移、长度残差、敏感性
│   ├── make_figs.py            fig1—fig4：趋势、热力、曲面、年度
│   └── verify_numbers.py       正文数值正反双向回查
├── references/
│   ├── variable-design.md      九维变量体系设计原则与可复用清单
│   ├── pitfalls.md             七个真实翻车案例与修法
│   └── reporting.md            报告结构、表格、图表、附录规范
└── assets/templates/
    └── variables.json          通用九维模板（改关键词即可换主题）
```

## 模型要点

PMC（Policy Modeling Consistency）指数：九个一级变量，每个拆四个二级变量做 0/1 赋值，一级变量取二级均值，指数为九项之和，满分 9。跨研究比较时同时报归一化比例（PMC/9）与等级。

九维基础框架：文本完备度、政策时效、发文权威与协同、作用范围、政策工具、政策目标、覆盖对象、政策措施、监管保障。换主题主要改后六维的关键词，前三维偏文本形式与发文体制，跨领域通用性较强。

**三条设计铁律**：

1. 维度必须可累加，不能互斥穷尽——否则一级变量恒为 0.25；
2. 每个二级变量要有独立变异——命中率落在 20%—80% 才像指标；
3. 由纯关键词构成的维度要额外警惕体裁效应——分值可能是文件长短的函数。

## 实战案例

本 Skill 由一次真实研究沉淀而来：2016 年以来中国商业健康保险政策文本分析，样本 27 份（2015—2026），覆盖党中央国务院、国务院办公厅、多部委、金融监管部门四类发文主体。

过程中被数据推翻的三个判断，构成了 `references/pitfalls.md` 的主体：

- 两个维度因互斥分类恒为 0.250，重构后恢复区分度
- "作用范围持续扩大"在补样本后不成立，明确撤回
- "覆盖对象收窄"在全样本成立、在直接规制子样本呈 V 型反转，降级为描述性观察

跨口径检验（27 / 22 / 9）的结论：九个维度中仅 X1 的方向三口径同向，而"阶段 II 均值为三段最低"这一总体判断在三口径下均成立（4.84 / 4.81 / 3.38）。

## 引用

模型原始文献：

- Ruiz Estrada, M. A. (2011). Policy Modeling: Definition, Classification and Evaluation. *Journal of Policy Modeling*, 33(4), 523–536.
- Ruiz Estrada, M. A. (2017). Policy Modeling Consistency Index (PMC-Index) Method. *The Social Sciences*, 12(8), 1375–1386.

## 许可

MIT。脚本可自由修改用于学术研究；`references/` 下的经验与案例供参考，请结合自身数据重新校准变量与阈值。
