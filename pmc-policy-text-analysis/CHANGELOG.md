# 变更记录

## v2.1 — 2026-12-08

安装验证（解压 → 建项目 → 赋值 → 信度 → 稳健性，全链路跑一遍）时查出三处可用性缺陷，均已在源头修掉。这一版没有新增功能，只是让"装上就能用"成立。

### 修复

- `score_pmc.py` / `llm_assist.py` 的 `read_body()` 只认 `file` 列不带扩展名的写法，用户填了 `P01.txt` 就报「没有可用样本」。现兼容 `P01`、`P01.txt` 与相对项目根的路径三种写法。
- `reliability.py` 把 κ 无法计算（常数变量、双方完全一致）与 κ 不达标（<0.67）混在一张修订清单里，导致 100% 一致的复算也报「24 条待修订」。现区分两种成因：完全一致判为「可靠（κ 无定义）」，不再入清单；仅当一致率 <1 且 κ 不可定义时提示人工复核。
- `reliability.py` 的报告表述不再无条件写「κ 低于 0.67 的条目已列入修订清单」，改为按实际条目数生成。
- `init_project.py` 在 `batch.tsv` 与 README 中写明 `file` 列的三种写法，避免首次使用者踩坑。

### 验证

- 22 个文件解压至干净目录，9 个脚本全部编译通过、无缺失依赖（numpy / matplotlib / python-docx / pypdf 齐备）。
- `init_project.py` 生成 9 维 36 变量 + 编码簿 + 两张表模板，无报错。
- 3 份合成样本走完 `score_pmc → reliability → aggregate_sensitivity → llm_assist`，输出齐全；自比对一致率 100%、κ=1.000，修订清单为空；注入 10% 人工分歧后 κ 降至 0.641 并正确列出不可接受条目。

## v2.0 — 2026-12-08

对标 GitHub 同类实现后的整合升级。新增的三项能力都指向同一件事：让结论可被追问。

### 新增

- `scripts/reliability.py` — 一致率、Cohen's κ、Krippendorff's α（名义/有序），逐条修订清单与可直接引用的表述。补上 v1 最大的方法学缺口：赋值由人判断，却不报信度。
- `scripts/llm_assist.py` — 规则初筛 → 模型复评 → 人工仲裁三阶流程。不绑定厂商，导出 JSONL 提示与回填表，比对后自动生成 `adjudication_queue.csv`。定位明确：模型是筛查器，不是裁判。
- `scripts/aggregate_sensitivity.py` — 熵权法、第一主成分、留一维度三种聚合口径的排序一致性（Spearman / Kendall τ-b / 前五重合 / 最低阶段），可选构念效度（领域关键词密度与 PMC 的关系）。
- `assets/templates/codebook.csv` — 编码簿模板：概念定义、纳入判据、排除判据、正例、反例、边界情形。正则写不出反例，说明变量还没想清楚。
- `tools/pmc_calculator.html` — 离线打分器，勾选 36 项即得 PMC、归一化比例与等级，可导出 CSV。
- `tools/reliability_calculator.html` — 离线信度计算器，粘贴两列即得一致率、κ、α 与 2×2 列联表。
- `diagrams/pipeline.md` — 三张 Mermaid 图：主流程、赋值三阶、稳健性四重。

### 改动

- `SKILL.md` 重写为六步流程，新增「阶段 → 先读哪份文档 → 用哪个脚本」路由表；自检由五类扩到七类（新增 F 一致率虚高而 κ 低、G 等权未检验）；判读规则由三条扩到四条（新增聚合稳健性）。
- `references/variable-design.md` 增补两条设计原则：政策工具三分法要按「条款是否出现」而非「文件属哪类」编码；变量不得与结论同义反复。新增编码簿一节与校准—信度衔接说明。
- `references/pitfalls.md` 由七个案例扩到十一个：等权未检验、一致率冒充信度、模型赋值没有金标准、硬编码路径与 Excel 中转。
- `references/reporting.md` 新增「稳健性一节怎么写」的四句式范式与表 8 范式。
- `README.md` / `README.en.md` 同步至 v2，案例数据更新为 28 份（2014.10—2026.11）。

### 对标来源

- RoyalTonyP/PMC-analysis-using-LLM — 采纳「模型赋值 + 人工标准 + 准确率比对」的思路，改造为方法无关的三阶流程，并明确其认识论边界（模型一致 ≠ 编码正确）。
- Temmp1e/NLP_system（PMC-AE）— 采纳「非线性聚合」的问题意识，但不用自编码器（不可解释、依赖 TF），改为熵权与主成分两种可解释口径。
- maydengximin-sketch/qualitative-research-skill — 采纳「阶段路由表 + 模板 + 离线工具 + 独立 pitfalls」的 skill 工程化结构。
- 未采纳：固定 Flask Web 系统（重、不可复现）、硬编码绝对路径、以 BERTopic 主题数替代先验维度设计。

## v1.0 — 2026-12-07

首个可用版本：五步流程（骨架 / 抓取 / 赋值 / 分析 / 回查）、九维变量模板、五类质量自检、三口径敏感性、数值双向回查，配三个真实翻车案例与成稿规范。
