---
name: pmc-policy-text-analysis
description: 政策文本的 PMC 指数建模与演进分析全流程，覆盖样本框构建、原文抓取与溯源（URL+快照+md5）、九维变量规则化赋值、编码簿与双编码信度（Cohen's kappa / Krippendorff's alpha）、LLM 复评与人工仲裁、PMC 指数计算、零方差与体裁效应自检、分阶段注意力迁移、四重稳健性检验（样本口径/聚合方式/长度控制/编码信度）、成稿数值回查。当用户要求量化评估政策文本、做政策演进或政策力度/政策工具分析、复现或改进 Ruiz Estrada 的 PMC 指数模型、回应"样本框是否影响结论""指标是否只是篇幅的函数""等权是否成立"等评审质疑、或需要给政策文本分析补可溯源材料时使用。Also use for PMC index modeling, policy text quantification, policy evolution analysis, policy instrument coding, and inter-coder reliability for policy coding.
agent_created: true
---

# PMC 政策文本分析

用 Ruiz Estrada 的 PMC 指数模型把一批政策文本变成可比较、可发表、可回查的量化结果。核心不是跑出一个分数，而是**让每个分数都能被追问到底**：这份文件从哪来、这条规则凭什么命中、这个维度为什么有区分度、换一种样本口径或聚合方式结论还成不成立。

## 何时使用

- 做政策演进、政策力度、政策工具组合、政策注意力迁移的量化分析
- 已有一批政策文件（或清单），要求打分、排名、分阶段比较
- 要在论文/报告中回应"样本框是否影响结论""指标是否只是篇幅的函数""九个维度凭什么等权"这类评审质疑
- 需要给政策文本分析补可溯源材料（官方链接、正文快照、校验码）
- 编码结果要报信度（κ / α），或要判断该不该引入大模型辅助赋值

不适用：纯文本挖掘（LDA、词频共现）用专门的主题模型工具；单份文件的政策解读不需要建指数。

## 全流程

六步，顺序不可颠倒（流程图见 `diagrams/pipeline.md`）。每步产物落盘，后一步只读前一步的表。

```
① 建骨架 → ② 抓原文并留痕 → ③ 规则赋值+自检 → ③.5 信度 → ④ 阶段/迁移/稳健性 → ⑤ 成稿+数值回查
```

| 阶段 | 先读 | 用哪个脚本 | 产物 |
|---|---|---|---|
| ① 建骨架 | 本文件 | `init_project.py` | `config/variables.json`、`data/*.csv`、`corpus/`、`output/` |
| 变量怎么设计 | `references/variable-design.md` + `assets/templates/codebook.csv` | 手写 | `variables.json`、编码簿 |
| ② 抓原文 | 本文件 | `fetch_policy.py` | `corpus/*.txt`、`policy_meta.csv` 回填 URL/md5 |
| ③ 赋值与自检 | `references/pitfalls.md` | `score_pmc.py` | `scores.csv`、`variable_system.csv`、`pmc_index.csv` |
| ③.5 信度 | `references/reliability.md` | `reliability.py` + `llm_assist.py` | `reliability.csv`、`adjudication_queue.csv` |
| ④ 分析与稳健性 | 本文件 | `analyze_pmc.py`、`aggregate_sensitivity.py` | `stage_stats.csv`、`attention_shift.csv`、`sensitivity.csv`、`aggregation_summary.csv`、`jackknife.csv` |
| ⑤ 成稿 | `references/reporting.md` | `verify_numbers.py` + `make_figs.py` | `report.docx`、`fig1—fig7` |
| 无 Python 环境 | — | `tools/*.html` | 浏览器内完成打分与信度计算 |

### ① 建骨架

```bash
python scripts/init_project.py --dir ./proj --topic "某某政策"
```

生成 `config/variables.json`（九维变量体系，**赋值的唯一真相源**）、`data/policy_meta.csv`、`data/scope_class.csv`、`corpus/`、`output/`。

先改 `variables.json`：把每条关键词换成目标领域的实际话语。通用模板只是起点，直接套用会得到一批无区分度的维度。

### ② 抓原文并留痕

```bash
python scripts/fetch_policy.py --batch batch.tsv --project ./proj
```

`batch.tsv` 每行 `文件名<TAB>URL<TAB>标题<TAB>文号<TAB>发文机关<TAB>日期<TAB>层级`。脚本把正文存为 `corpus/<file>.txt`，首三行写来源、抓取时间、正文 md5，并回填 `policy_meta.csv` 的 `official_url / fetched_at / md5`。

溯源是硬要求：**缺 `official_url` 或缺 `md5` 的行不算合格样本**，宁可剔除也不能补一个推测链接。重抓时 md5 变化会告警而不覆盖，避免静默换掉正文。

### ③ 赋值、算指数、自检

```bash
python scripts/score_pmc.py --project ./proj
```

二级变量 0/1 赋值 → 一级变量取二级均值 → PMC 为一级之和（九维满分 9）→ 按归一化比例分级。

**自检告警必须先清掉再写结论**，七类：

| 告警 | 含义 | 处置 |
|---|---|---|
| A 二级变量命中率 0% 或 100% | 该条对所有样本同值，是常数不是指标 | 改判定口径或删除该条 |
| B 一级变量标准差 < 0.05 | 维度无区分度 | 重构该维度 |
| C 一级变量恒为同一值 | 互斥穷尽分类的典型病灶（如四项各 0.25） | 改为可累加的属性，不要分类 |
| D 长度与 PMC 相关过高 | 体裁效应：纲要必满分、短通知必零分 | 补长度控制残差口径 |
| E 维度数 ≠ 9 | 满分随维度数变化 | 报告写明满分并同时给归一化比例 |
| F 一致率虚高而 κ 低 | 只报一致率掩盖多数类偏置 | 补 κ/α，按 κ 判定 |
| G 等权未检验 | 结论可能只属于一种聚合方式 | 跑 `aggregate_sensitivity.py` |

C 类是最容易犯也最致命的错：把"文件属于哪一类"做成四个互斥选项，每份文件必然只命中一个，一级变量永远等于 0.25，九个维度里三个直接报废。**一个维度应当由可同时成立的若干属性构成**，例如"文本完备度"拆成援引依据、条文结构、责任分工、时限安排，一份文件可以同时具备多项。

### ③.5 信度：先证明尺子准，再量东西

```bash
python scripts/reliability.py --a data/scores.csv --b data/llm_scores.csv --label-a 规则 --label-b 模型
```

三种用法同一套算法：双人独立赋值、规则 vs 大模型复评、严宽口径对比。输出一致率、Cohen's κ、Krippendorff's α 与逐条修订清单。

- κ ≥ 0.80 可靠；0.67—0.80 仅作探索性；< 0.67 修订编码簿后重编，**不得进入结论**
- κ 显示"不可计算"时先看成因：双方完全一致属无变异（正常，判可靠），一致率却低于 100% 才是真问题，须人工复核该条
- 只有一位研究者时，用 `llm_assist.py` 三阶流程（导出提示 → 模型独立赋值 → 比对筛选），但报告只能写"方法间一致率"，不得称"编码者间信度"
- 分歧不取平均。按编码簿裁定，或披露为边界情形

```bash
python scripts/llm_assist.py --project . --mode export     # 生成提示与回填表
python scripts/llm_assist.py --project . --mode import --input 回填.csv
python scripts/llm_assist.py --project . --mode compare    # 输出对比与仲裁清单
```

### ④ 三个阶段判读 + 四重稳健性

```bash
python scripts/analyze_pmc.py --project ./proj            # 阶段、迁移、长度控制、样本口径
python scripts/aggregate_sensitivity.py --project ./proj --construct   # 聚合方式、留一维度、构念效度
```

四条判读规则，写结论前逐条过：

1. **方向一致性**：某维度在 S1 全样本 / S2 去环境性 / S3 仅直接规制三种口径下 Δ 同号且 |Δ|>0.03，才可称"演进趋势"；方向不一致的降级为"描述性观察"并注明口径。
2. **聚合稳健性**：换熵权、第一主成分、留一维度后 Spearman ≥ 0.90 且最低阶段不变，才可说结论不依赖等权假设；某维剔除后位次大幅变动（均值 > 2），说明结论由该维单独支撑，须交代。
3. **长度控制**：PMC 对 log(字数) 回归取残差后趋势若反转或消失，说明原趋势是篇幅差异而非政策强度。
4. **核心结论**：阶段均值的最低/最高位置须在四重检验下一致，否则该结论不稳健。

经验：真正稳健的往往只有一两个维度加一个总体判断。把不稳健的维度老老实实降级，比强行讲九个趋势更能通过评审。

### ⑤ 成稿与数值回查

报告里每个数字都从 CSV 来，不手抄。定稿后：

```bash
python scripts/verify_numbers.py --project ./proj --docx report.docx
```

正向查"应出现的数值是否都在"，反向查"正文出现的每个两位小数能否由数据重算"。反向命中"来源不明"的，逐个确认是图表读数、外部引用还是旧版残留。

## 样本框分层

政策场域很少有纯粹的"本领域专属文件"。把样本按规制对象分三层，主分析保留全部，同时报告分层结果：

- **直接**：以本领域为规制对象（标题与主体条款均指向该领域）
- **相关**：宽领域文件（规划纲要、跨领域意见）中含本领域专门条款
- **环境**：本领域仅一处提及或仅作背景

分层不是为凑数，而是把"这份文件算不算数"的争议变成可检验的问题。表里加一列规制对象，结论按层报告，再补一节三口径敏感性——审稿人问"删掉环境性文件结论还成立吗"时，答案已经在正文里。

## 交付物

| 文件 | 内容 |
|---|---|
| `data/policy_meta.csv` | 元数据 + `official_url` / `fetch_url` / `fetched_at` / `md5` |
| `data/scores.csv` | 二级变量赋值明细，可逐条复核 |
| `data/variable_system.csv` | 每个二级变量的判定口径、正则、命中率 |
| `data/pmc_index.csv` | 九维得分、PMC、归一化比例、等级 |
| `data/reliability.csv` | 逐条一致率、κ、α、判定；`reliability_revise.csv` 修订清单 |
| `data/stage_stats.csv` / `attention_shift.csv` | 分阶段与维度迁移 |
| `data/sensitivity.csv` | 三口径 × 各阶段 |
| `data/aggregation_summary.csv` / `jackknife.csv` | 聚合方式与留一维度的排序一致性 |
| `data/extra_numbers.csv` | 个案专用派生数值登记（正文有、表里无算的，须写清算法） |
| `output/fig1—fig7` | 趋势、热力、曲面、年度、迁移、样本口径、聚合敏感性（png+svg） |

## 目录

```
SKILL.md              主流程（本文件）
references/           variable-design · reliability · pitfalls · reporting
assets/templates/     variables.json（变量体系）· codebook.csv（编码簿）
scripts/              init_project · fetch_policy · score_pmc · reliability
                      llm_assist · analyze_pmc · aggregate_sensitivity
                      make_figs · verify_numbers
tools/                pmc_calculator.html · reliability_calculator.html（离线可用）
diagrams/pipeline.md  主流程、赋值三阶、稳健性四重的流程图
```

## 详细参考

- `references/variable-design.md` — 变量体系怎么设计、关键词怎么写、政策工具三分法的正确用法、编码簿怎么写
- `references/reliability.md` — 一致率/κ/α 的区别、阈值、双编码标准动作、单人研究的三种替代、报告句式
- `references/pitfalls.md` — 十一个真实翻车案例与修法（零方差、X4 撤回、X7 反转、等权未检验、一致率冒充信度、硬编码路径等）
- `references/reporting.md` — 报告结构、表格范式、稳健性一节写法、图表规范、可溯源附录

## 铁律

1. 数据先于结论。分数从表里来，不从印象里来。
2. 告警不清零不动笔。带着零方差维度写出的"趋势"经不起一句追问。
3. 先信度后结论。编码本身不可信时，后面所有稳健性检验都在检验一个错误的测量。
4. 换口径再看一遍。只在一个样本框、一种聚合方式下成立的结论，只能叫观察。
5. 不掩盖反例。同类文件里"全文零提及目标领域"的，单独列出来说明为何保留，比悄悄塞进样本更能取信。
