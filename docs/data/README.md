# VitalDB 术中监护数据提取与处理

## VitalDB 有哪些数据

VitalDB 是韩国首尔大学医院公开的术中监护数据库，包含 6,388 台非心脏手术。以 **1 号手术**为例：病例表里有一行登记信息，监护和检验结果则分别保存多条记录。三类数据都能按手术编号（`caseid`）对应起来。

| 数据 | 全库目录 | 每行是什么 |
| --- | --- | --- |
| 病例表 | 74 列（含病例编号） | 一台手术的登记信息 |
| 监护记录 | 196 种监护信号（含数值和波形） | 对数值信号来说，是某个时刻的一次读数 |
| 检验表 | 34 个检验项目 | 一次检验的结果 |

196 种信号是全库目录，不是每台手术都有 196 种。下面三张表只展示 1 号手术的部分原始记录。

**[打开 VitalDB 完整数据表](https://vitaldb-pgft-data-viewer.warm-lily-7739.chatgpt.site)**（需页面所有者登录 ChatGPT）。表格窗口内可上下、左右滚动。

<details open>
<summary><strong>病例表：1 号手术的登记信息</strong></summary>

| 手术编号 | 年龄（岁） | 麻醉方式 | 手术开始时间（相对秒） |
| --- | ---: | --- | ---: |
| 1 | 77.0 | 全身麻醉 | 1668 |

</details>

<details>
<summary><strong>监护记录：1 号手术的血压读数</strong></summary>

| 记录时间（相对秒） | 有创平均动脉压（mmHg） |
| ---: | ---: |
| 1739.970 | 67 |
| 1741.970 | 67 |
| 1743.970 | 67 |
| 1745.970 | 68 |

这是同一台手术、同一种信号的 4 次原始读数，本段间隔约 2 秒，还未做分钟级处理。

</details>

<details>
<summary><strong>检验表：1 号手术的检验结果</strong></summary>

| 手术编号 | 检验时间（相对秒） | 检验项目 | 结果 |
| --- | ---: | --- | ---: |
| 1 | 3060 | pH | 7.46 |
| 1 | 12609 | 血红蛋白（hb） | 13.4 |
| 1 | 12614 | 肌酐（cr） | 0.88 |

</details>

[下载 Excel：VitalDB 全字段与实验输入](https://raw.githubusercontent.com/nandalock/vitaldb-pgft/main/docs/data/vitaldb-fields.xlsx) · [数据论文](https://doi.org/10.1038/s41597-022-01411-5) · [官方字段说明](https://vitaldb.net/docs/?documentId=OpenDataset%2FOverview.md)

## 数据获取

[![VitalDB 原始数据获取与本研究实验数据构建流程](./vitaldb-acquisition-flow.png)](https://vitaldb-pgft-data-viewer.warm-lily-7739.chatgpt.site/flow.html)

[打开交互流程图](https://vitaldb-pgft-data-viewer.warm-lily-7739.chatgpt.site/flow.html)（页面所有者登录 ChatGPT 后可用）。点框查看病例 1 的原始记录、四路信号提取规则或五分钟输入示例。也可[下载 HTML 文件](./vitaldb-acquisition-flow.html)，用浏览器打开，无需登录。

**原始数据：** [病例表](https://api.vitaldb.net/cases) · [监护目录](https://api.vitaldb.net/trks) · [病例 1 有创平均动脉压](https://api.vitaldb.net/5e68ffda69677a28dca49f361e088903239fd1cf) · [检验结果](https://api.vitaldb.net/labs)

### 本研究的病例筛选

筛选年龄 ≥18 岁、全身麻醉、记录的手术时长 ≥10 分钟且有有创平均动脉压（MAP）通道的病例，排除胸外科及血管手术。共逐台核验 2,476 台候选手术，检查监护通道和可用的时间窗。[筛选规则与核验记录](https://github.com/nandalock/vitaldb-pgft/blob/main/docs/vitaldb-data-audit.md)

**入选病例示例（点击查看明细）**

- [手术 65：远端胃切除术](./vitaldb-case-examples.md#手术-65)
- [手术 191：子宫切除术](./vitaldb-case-examples.md#手术-191)
- [手术 1038：肾切除术](./vitaldb-case-examples.md#手术-1038)

## 数据对齐

| 指标 | VitalDB 通道 |
| --- | --- |
| 有创平均动脉压（MAP） | `Solar8000/ART_MBP` |
| 心率（HR） | `Solar8000/HR` |
| 外周血氧饱和度（SpO₂） | `Solar8000/PLETH_SPO2` |
| 呼气末二氧化碳（EtCO₂） | `Solar8000/ETCO2` |

只保留手术起止范围内的完整分钟。各通道分别取每分钟结束前最后一个有效读数，没有读数的分钟记为缺失，不用上一分钟的读数填补。本轮使用监护仪输出的数值，不使用动脉压波形。

## 特征与标签

- **近期监护序列：**取当前及之前 4 个分钟点的四路读数，作为一个 5 × 4 的输入窗口。只在四路记录完整且当前 MAP ≥65 mmHg 时预测。
- **个人 MAP 参考：**取同一台手术中距当前第 −34 至 −5 分钟的 MAP。至少有 15 条有效读数时，计算中位数、中位数减当前 MAP 的差值及有效读数个数。有效读数不足时，只使用近期监护序列。门控调节个人参考对预测的影响，不改变 65 mmHg 的标签阈值。
- **预测标签：**未来 5 个分钟点中，任一有效 MAP <65 mmHg 记为阳性；五点都有有效记录且均 ≥65 mmHg 记为阴性；其他情况不判定。未来读数不进入模型。单个分钟点低于阈值，不代表血压已连续低于阈值 1 分钟。

### 病例 1 的完整输入窗口（标准化前）

<details>
<summary><strong>展开查看：连续 5 个分钟点的模型输入</strong></summary>

| 相对当前时点 | 有创 MAP | 心率（HR） | 血氧（SpO₂） | 呼末二氧化碳（EtCO₂） |
| --- | ---: | ---: | ---: | ---: |
| 前 4 分钟 | 131 | 113 | 100 | 32 |
| 前 3 分钟 | 127 | 108 | 100 | 32 |
| 前 2 分钟 | 125 | 104 | 100 | 32 |
| 前 1 分钟 | 119 | 101 | 100 | 32 |
| 当前 | 115 | 95 | 100 | 32 |

此时距手术开始 1,212 秒。另有 15 条较早的有效 MAP 读数，中位数为 75 mmHg；中位数减当前 MAP 为 −40 mmHg，个人参考可用。这是模型输入，不是预测结果。

</details>

## 数据划分

按患者编号划分训练集（1,558 人）、验证集（335 人）和留出测试集（335 人）。同一患者的手术和时间窗不跨组，特征标准化参数只用训练集计算。本轮使用训练集和验证集，共 1,893 人、1,936 台手术；未使用留出测试集或合作医院数据。

数据来源：Lee HC, et al. *VitalDB, a high-fidelity multi-parameter vital signs database in surgical patients*. Scientific Data, 2022, 9:279. [论文](https://doi.org/10.1038/s41597-022-01411-5) · [API 文档](https://vitaldb.net/docs/?documentId=API%2FWeb_API_OpenDataset.md) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。

## 国际研究现状与拟开展的工作

国际研究主要回答三个问题：**预警配合临床处置能否减少低血压，常规监护能否替代高频波形做预测，模型换到另一家医院后能否保持性能。** 技术路线已从动脉压波形发展到常规体征、多源融合和跨院迁移。我们的两个实验分别检验个人血压参考的作用，以及预警模型跨院后能否用少量病例适配。

### 1. 从动脉压波形到临床预警

**Hatib 等｜Anesthesiology，2018。** 麻醉学专业代表性期刊，原始模型开发与验证研究。研究从高保真动脉压波形提取逐搏特征，预测术中低血压。这条路线需要连续波形，与我们目前能获得的分钟级 MAP 不同。[原文](https://pubmed.ncbi.nlm.nih.gov/29894315/)

**Wijnberge 等｜JAMA，2020。** 综合医学顶刊，HYPE 随机试验。预警联合处置流程组与常规管理组的低血压时间中位数分别为 **8.0 和 32.7 分钟**。这是低血压持续时间，不是预警提前量。[原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC7078808/)

<p align="center"><img src="./figures/literature/hype-trial.svg" width="840" alt="HYPE 随机试验：每例术中低血压时间中位数"></p>

**Ripollés-Melchor 等｜Anesthesiology，2025。** 28 家医院的随机试验未证实 HPI 指导的管理能降低术后中重度急性肾损伤发生率。[原文](https://pubmed.ncbi.nlm.nih.gov/39746186/)

### 2. 用常规监护做短时预测

**Mulder 等｜Anesthesiology，2024。** 前瞻性观察研究。预测未来 5 分钟低血压时，HPI 与仅用当前 MAP 的 AUROC 分别为 **0.89 和 0.88**。因此，当前 MAP 本身就是需要比较的基线。[原文](https://pubmed.ncbi.nlm.nih.gov/38558038/)

**Zhu 等｜PLOS Medicine，2026。** 国际综合医学期刊，回顾性模型开发与外部验证。南京鼓楼医院团队用常规体征预测未来 5、10、15 分钟的低血压，再用 VitalDB 外部验证。5 分钟内部验证里，Transformer 比 XGBoost 检出更多阳性窗口，特异度则更低。[原文表 2](https://journals.plos.org/plosmedicine/article?id=10.1371/journal.pmed.1005024#pmed.1005024.t002)

<p align="center"><img src="./figures/literature/five-minute-comparison.svg" width="840" alt="Mulder 和 Zhu 两项研究的 5 分钟结果"></p>

<p align="center"><a href="https://journals.plos.org/plosmedicine/article/figure/image?download=&amp;id=10.1371%2Fjournal.pmed.1005024.g001&amp;size=large"><img src="https://journals.plos.org/plosmedicine/article/figure/image?download=&amp;id=10.1371%2Fjournal.pmed.1005024.g001&amp;size=large" width="840" alt="Zhu 等原文图 1：数据、特征及预测流程（高清 PNG）"></a></p>

原图：Zhu 等，*PLOS Medicine*，2026，[图 1](https://doi.org/10.1371/journal.pmed.1005024.g001)（CC BY，原图未改）。[图 3：院内和外部验证的 ROC 曲线](https://doi.org/10.1371/journal.pmed.1005024.g003)可对照查看。原文低血压定义要求持续至少 1 分钟；我们的分钟数据只能确认某个采样点低于阈值，不能直接套用论文分数。

**Kapral 等｜eClinicalMedicine，2024。** *The Lancet Discovery Science* 旗下临床医学期刊。用每 15 秒记录的体征、用药、通气等信息预测未来 7 分钟的血压轨迹，并在 VitalDB 验证。它预测的是一段血压曲线，和我们输出一次低血压风险的任务不同。[原文及 ROC 图](https://pmc.ncbi.nlm.nih.gov/articles/PMC11402414/)

### 3. 多源融合与跨院迁移

**Ghanem 等｜Nature Biomedical Engineering，2026。** 生物医学工程代表性期刊。ORacle 用门控和交叉注意力建模患者生理状态及用药影响。原文图 4a 中，ORacle 与仅按当前 MAP 由低到高排列风险的对照，AUROC 为 **0.90 和 0.82**，AUPRC 为 **0.46 和 0.35**。它用到了药物记录，预测窗口也不同；我们只借鉴融合思路。[原文图 4](https://www.nature.com/articles/s41551-026-01847-9#Fig4)

**Chen 等｜npj Digital Medicine，2021。** 数字医学专业期刊。PHASE 先从分钟级监护记录学习生理时序表示，再将其迁移到另一数据集预测围术期不良事件。这为先在公共数据学习、再到目标医院验证提供了方法参考。[原文](https://www.nature.com/articles/s41746-021-00536-y)

<p align="center"><a href="https://www.nature.com/articles/s41746-021-00536-y#Fig1"><img src="https://media.springernature.com/full/springer-static/image/art%3A10.1038%2Fs41746-021-00536-y/MediaObjects/41746_2021_536_Fig1_HTML.png" width="840" alt="PHASE 原文图 1：生理信号表示与跨院迁移"></a></p>

原图：Chen 等，*npj Digital Medicine*，2021，[图 1](https://www.nature.com/articles/s41746-021-00536-y#Fig1)（[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，原图未改）。汇报时重点看 **b 图**：表示模型在来源医院训练，到目标医院后用于下游预测。

另一项直接相关的研究是 Li 等的 [CSA-TTA](https://doi.org/10.1609/aaai.v40i27.39460)，发表于 **AAAI 2026（人工智能国际会议，不是医学期刊）**。研究已将 TimesFM 和 UniTS 用于术中低血压的测试时适配。我们拟做的是用少量**有标签**院内病例做适配，再用独立患者评估，不把首次使用时序基础模型作为创新。

### 4. 本研究拟开展的两项工作

#### 研究一：个人血压参考能否改善短时预警

<p align="center"><img src="./figures/literature/study-one.svg" width="840" alt="研究一：双分支 Transformer、交叉注意力、个体化门控与 5 分钟风险"></p>

先与当前 MAP 和近期 MAP 序列比较，再固定输入比较直接拼接、普通门控与个体化门控。只在当前 MAP ≥65 mmHg 时预测，在相近的每小时误报次数下比较新发事件检出率和提前量。[Aubouin-Pairault 等，Anesthesiology，2026：已发生的低血压不应算作提前预警](https://pubmed.ncbi.nlm.nih.gov/42246545/)

#### 研究二：术中预警的跨院验证与适配

<p align="center"><img src="./figures/literature/study-two.svg" width="840" alt="研究二：冻结时序编码器、提示学习、分类头微调与独立验证"></p>

在 VitalDB 训练源院分类头。院内标注满足要求后，冻结时序编码器，在同一批未参与适配的院内患者上比较**直接迁移、仅微调分类头、提示学习加分类头微调**。
