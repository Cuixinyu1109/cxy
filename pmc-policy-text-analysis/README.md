# PMC 政策文本分析 Skill

把一批政策文件变成可比较、可发表、可回查的量化结果。基于 Ruiz Estrada 的 PMC 指数模型，封装成可直接调用的 WorkBuddy Skill。

> 核心不是算出一个分数，而是让每个分数都能被追问到底：这份文件从哪来、这条规则凭什么命中、这个维度为什么有区分度、换一种样本口径或聚合方式结论还成不成立。

[English version →](README.en.md)

---

## 安装

Skill 是纯文件，没有安装程序，放进 skills 目录即可生效。

**本机（WorkBuddy 用户级）**

```bash
# 目录结构须保持：<skills>/pmc-policy-text-analysis/SKILL.md
unzip pmc-policy-text-analysis_v2.zip -d ~/.workbuddy/skills/
```

装完重启 WorkBuddy，在对话里说“用 PMC 模型分析这批政策”即会自动路由到本 Skill；也可在技能列表中确认 `pmc-policy-text-analysis` 已出现。

**依赖**（缺了只有对应脚本报错，其余照常可用）

```bash
pip install matplotlib numpy        # 赋值、分析、出图
pip install pypdf python-docx       # 抓 PDF 原文、回查 docx 正文
```

**装完自检**（30 秒，确认不是“文件在但跑不起来”）

```bash
S=~/.workbuddy/skills/pmc-policy-text-analysis
python $S/scripts/init_project.py --dir /tmp/pmc_check --topic 自检
python $S/scripts/score_pmc.py --project /tmp/pmc_check   # 应提示“没有可用样本”，说明脚本能跑、只是还没数据
```

三件事都过，才算装好：`SKILL.md` 能被识别、脚本能 import、`init_project.py` 能生成 9 维 36 变量的骨架。

## 它解决什么问题

用 PMC 做政策文本分析，方法本身不复杂，坑却集中在六处：

| 常见问题 | 本 Skill 的处理 |
|---|---|
| 维度设计成互斥分类，一级变量恒为 0.25，等于白算 | 赋值后自动做零方差 / 恒定值自检，直接告警 |
| 高分只因为文件长（纲要必满分、短通知必零分） | 内置长度控制：PMC 对 log(字数) 回归取残差 |
| 样本里混了非专属文件，被质疑"不聚焦" | 三层样本框 + 三口径敏感性检验，结论分方向报告 |
| 编码是人判的，却说不出信度 | `reliability.py` 给一致率、Cohen's κ、Krippendorff's α 与逐条修订清单 |
| 九维等权是惯例，没人验证它成立 | `aggregate_sensitivity.py` 跑熵权、主成分、留一维度三种口径比排序 |
| 正文数字与数据表对不上，编号错位 | `verify_numbers.py` 正反双向回查，缺失和来源不明都列出 |

## 特性

- **全链路可执行**：抓取 → 溯源 → 赋值 → 信度 → 指数 → 稳健性 → 出图 → 回查，每步独立可跑、产物落盘
- **溯源强制**：每份政策落盘正文快照并计算 MD5，重抓时正文变更会告警而非静默覆盖
- **变量体系外置**：`config/variables.json` 一个文件换主题，不碰代码
- **信度前置**：先证明尺子准，再量东西；κ < 0.67 的条目不得进入结论
- **模型不越位**：大模型只做复评与筛查，裁定权在人；报告写"方法间一致率"，不写"信度"
- **离线可用**：无 Python 环境时，`tools/` 两个 HTML 直接双击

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

# ③ 赋值与指数（含七类质量自检）
python scripts/score_pmc.py --project ./proj

# ③.5 信度：规则 vs 模型 / 双人 / 严宽口径
python scripts/llm_assist.py --project ./proj --mode export
python scripts/llm_assist.py --project ./proj --mode import --input 回填.csv
python scripts/reliability.py --a data/scores.csv --b data/llm_scores.csv

# ④ 分阶段 / 注意力迁移 / 长度控制 / 聚合与留一维度
python scripts/analyze_pmc.py --project ./proj
python scripts/aggregate_sensitivity.py --project ./proj --construct

# ⑤ 出图
python scripts/make_figs.py --project ./proj

# ⑥ 成稿后数值回查
python scripts/verify_numbers.py --project ./proj --docx report.docx
```

## 目录结构

```
pmc-policy-text-analysis/
├── SKILL.md                    技能主体：何时用、六步流程、判读规则、铁律
├── scripts/
│   ├── init_project.py         建骨架：配置、空表、批次模板、README
│   ├── fetch_policy.py         抓正文 + 快照 + MD5 + 回填溯源字段
│   ├── score_pmc.py            0/1 赋值 → 一级均值 → PMC → 七类自检
│   ├── reliability.py          一致率 / κ / α，逐条修订清单
│   ├── llm_assist.py           提示导出 → 回填校验 → 与规则比对 → 仲裁队列
│   ├── analyze_pmc.py          阶段统计、注意力迁移、长度残差、样本口径敏感性
│   ├── aggregate_sensitivity.py 熵权 / 主成分 / 留一维度 / 构念效度
│   ├── make_figs.py            fig1—fig4：趋势、热力、曲面、年度
│   └── verify_numbers.py       正文数值正反双向回查
├── references/
│   ├── variable-design.md      九维设计原则、政策工具三分法、编码簿写法
│   ├── reliability.md          一致率/κ/α 区别、阈值、双编码 SOP、报告句式
│   ├── pitfalls.md             十一个真实翻车案例与修法
│   └── reporting.md            报告结构、表格范式、稳健性一节写法
├── assets/templates/
│   ├── variables.json          通用九维模板（改关键词即可换主题）
│   └── codebook.csv            编码簿模板：定义/纳入/排除/正例/反例/边界
├── tools/
│   ├── pmc_calculator.html     离线打分：勾选 36 项即得 PMC 与等级
│   └── reliability_calculator.html  离线信度：粘贴两列即得 κ 与 α
└── diagrams/pipeline.md        主流程、赋值三阶、稳健性四重的流程图
```

## 模型要点

PMC（Policy Modeling Consistency）指数：九个一级变量，每个拆四个二级变量做 0/1 赋值，一级变量取二级均值，指数为九项之和，满分 9。跨研究比较时同时报归一化比例（PMC/9）与等级。

九维基础框架：文本完备度、政策时效、发文权威与协同、作用范围、政策工具、政策目标、覆盖对象、政策措施、监管保障。换主题主要改后六维的关键词，前三维偏文本形式与发文体制，跨领域通用性较强。

**四条设计铁律**：

1. 维度必须可累加，不能互斥穷尽——否则一级变量恒为 0.25；
2. 每个二级变量要有独立变异——命中率落在 20%—80% 才像指标；
3. 由纯关键词构成的维度要额外警惕体裁效应——分值可能是文件长短的函数；
4. 变量不能与结论同义反复——遮住变量名后，应能想象一份主题相同但取值相反的文件。

## 实战案例

本 Skill 由一次真实研究沉淀而来：2014 年 10 月以来中国商业健康保险政策文本分析，样本 28 份（2014.10—2026.11），覆盖党中央国务院、国务院办公厅、多部委、金融监管部门四类发文主体。

过程中被数据推翻的判断，构成了 `references/pitfalls.md` 的主体：

- 两个维度因互斥分类恒为 0.250，重构后恢复区分度
- "作用范围持续扩大"在补样本后不成立，明确撤回
- "覆盖对象收窄"在全样本成立、在直接规制子样本反转，降级为描述性观察
- "9 份全部单一部委"因补入国办发〔2014〕50 号而改写

稳健性结果：三口径（28 / 23 / 10）下阶段 II 均值均为最低（4.84 / 4.81 / 3.38）；熵权、第一主成分与留一维度三种聚合的排序 Spearman 在 0.92—0.99，最低阶段不变。

## 引用

模型原始文献：

- Ruiz Estrada, M. A. (2011). Policy Modeling: Definition, Classification and Evaluation. *Journal of Policy Modeling*, 33(4), 523–536.
- Ruiz Estrada, M. A. (2017). Policy Modeling Consistency Index (PMC-Index) Method. *The Social Sciences*, 12(8), 1375–1386.

信度方法：

- Krippendorff, K. (2004). *Content Analysis: An Introduction to Its Methodology* (2nd ed.). Sage.
- Landis, J. R., & Koch, G. G. (1977). The measurement of observer agreement for categorical data. *Biometrics*, 33(1), 159–174.

## 许可

MIT。脚本可自由修改用于学术研究；`references/` 下的经验与案例供参考，请结合自身数据重新校准变量与阈值。
