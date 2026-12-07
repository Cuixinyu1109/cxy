# 流程图

GitHub 与多数 Markdown 预览器可直接渲染以下 Mermaid 图；不渲染时按文字读亦可。

## 一、主流程：六步，产物逐级落盘

```mermaid
flowchart TD
    A["① 建骨架<br/>init_project.py"] --> B["② 抓原文并留痕<br/>fetch_policy.py<br/>正文 + URL + 快照 + md5"]
    B --> C["③ 规则赋值<br/>score_pmc.py<br/>二级 0/1 → 一级均值 → PMC"]
    C --> D{"自检 A—G<br/>零方差 / 恒定值 / 体裁 / 维度数"}
    D -- 有告警 --> E["改口径或重构维度"] --> C
    D -- 清零 --> F["③.5 双编码一致性<br/>reliability.py<br/>kappa ≥ 0.67？"]
    F -- 否 --> G["修编码簿，重编争议条目"] --> C
    F -- 是 --> H["④ 阶段 / 迁移 / 敏感性<br/>analyze_pmc.py + aggregate_sensitivity.py"]
    H --> I["⑤ 成稿并回查数值<br/>verify_numbers.py"]
    I --> J["交付：docx + 数据表 + 图 + 溯源附录"]
```

## 二、赋值三阶：规则初筛 → 模型复评 → 人工仲裁

```mermaid
flowchart LR
    T["政策正文"] --> R["规则赋值<br/>正则 / 元数据<br/>可复现、零成本"]
    T --> L["LLM 复评<br/>llm_assist.py export<br/>给编码簿与证据片段"]
    R --> C{"逐条比对<br/>llm_assist.py compare"}
    L --> C
    C -- "一致率 ≥ 80%" --> OK["沿用规则值"]
    C -- "一致率 < 80%" --> Q["adjudication_queue.csv<br/>人工裁定"]
    Q --> FIX["写回 scores.csv"]
    OK --> FIX
    FIX --> REL["reliability.py<br/>报告 kappa 与 alpha"]
```

规则与模型各有系统性偏差：规则漏判同义表达，模型易被长文本的泛泛表述诱导。
两者不一致的地方，才是需要人看的 5%—10%。

## 三、稳健性四重检验：结论要经得起四种换法

```mermaid
flowchart TD
    S["主结果：S1 全样本 · 等权求和 · 规则口径 · 原始分值"] --> A1
    A1["① 换样本框<br/>S2 去环境性 / S3 仅直接规制"] --> D{"方向是否同号<br/>且 |Δ| > 0.03"}
    S --> A2["② 换聚合<br/>熵权 / 第一主成分 / 留一维度"]
    A2 --> D2{"Spearman ≥ 0.90<br/>最低阶段不变"}
    S --> A3["③ 换长度<br/>PMC ~ log(字数) 残差"]
    A3 --> D3{"趋势是否消失"}
    S --> A4["④ 换编码口径<br/>规则 vs LLM / 双人赋值"]
    A4 --> D4{"kappa ≥ 0.67"}
    D --> R["四者皆过：写「稳健」<br/>任一不过：降级为「描述性观察」并注明口径"]
    D2 --> R
    D3 --> R
    D4 --> R
```

判读的顺序不能颠倒：先看信度（④）再看结论（①②③）。编码本身不可信时，
后面三项检验只是在检验一个错误测量的稳定性。
