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

### 术中低血压预警的临床研究

Wijnberge 等在 *JAMA* 发表的 [HYPE 随机试验](https://pmc.ncbi.nlm.nih.gov/articles/PMC7078808/)中，将术中低血压预警与血流动力学处置流程结合。干预组每例低血压时间的中位数为 **8.0 分钟**，常规管理组为 **32.7 分钟**。这项试验比较的是整套预警与处置流程，不能单独归因于预警算法。

随后，Ripollés-Melchor 等在 *Anesthesiology* 发表的[多中心随机试验](https://pubmed.ncbi.nlm.nih.gov/39746186/)中，未证实 HPI 指导的管理能降低术后中重度急性肾损伤的发生率。因此，本阶段先评估预警是否能在血压下降前检出风险，以及会带来多少误报。

### 基于常规监护数据的短时预测

Zhu 等在 [*PLOS Medicine*](https://journals.plos.org/plosmedicine/article?id=10.1371/journal.pmed.1005024) 发表的研究中，利用术中常规监护序列预测未来 **5、10 和 15 分钟**的低血压，在南京鼓楼医院数据上开发模型，并用 VitalDB 做外部验证。在 5 分钟的内部验证中，Transformer 与 XGBoost 的 AUROC 接近；Transformer 检出的阳性窗口更多，但也有更多阴性窗口被判为阳性。

Mulder 等在 [*Anesthesiology*](https://pubmed.ncbi.nlm.nih.gov/38558038/) 的研究发现，预测未来 5 分钟低血压时，仅用当前平均动脉压（MAP）的 AUROC 为 **0.88**，与 HPI 的 **0.89** 接近。因此，我们先用当前 MAP 和近期 MAP 序列建立基线，再看加入其他体征后，预警能不能进一步改善。

### 术中监护信号的融合与跨院迁移

Ghanem 等在 *Nature Biomedical Engineering* 发表的 [ORacle 研究](https://www.nature.com/articles/s41551-026-01847-9)中，用门控和交叉注意力区分患者生理状态与用药影响。现阶段没有确认可用的连续用药数据，不复刻其用药分支。我们关注的是：结合这名患者在本台手术中较早的血压记录，能不能帮助模型更好地综合当前血压和其他体征？

Chen 等在 *npj Digital Medicine* 发表的 [PHASE 研究](https://pmc.ncbi.nlm.nih.gov/articles/PMC8654960/)中，先从生理时序学习信号表示，再将其用于其他数据集的预测任务。我们先测清楚模型换到合作医院后性能变化多少，再验证少量院内病例能不能帮助它适应新的数据。

### 研究一：个人血压参考能否改善短时预警

以最近 5 分钟的有创 MAP、心率、血氧饱和度和呼气末二氧化碳为输入。先比较**仅用当前 MAP、使用近期 MAP 序列、加入其他体征**三种情况，判断增益来自哪里。再让直接拼接、普通门控和个体化门控使用相同的监护数据和个人血压信息，检验改用门控后是否还有额外增益。

只在当前 MAP 不低于 65 mmHg 时发起预测，判断未来 5 分钟是否出现低于 65 mmHg 的读数。按手术时间顺序回放，在相近的每小时误报次数下，比较检出了多少新发低血压、比实际发生早多久。个人血压参考用于估计风险，不改变低血压阈值。现有 VitalDB 试跑尚未显示个体化门控有稳定增益。[新发事件评价的方法参考](https://pubmed.ncbi.nlm.nih.gov/42246545/)

### 研究二：术中低血压预警的跨院验证与适配

在 VitalDB 上完成模型开发后，先核实合作医院的监护字段、采样规则和低血压标签。不使用合作医院数据更新模型，先在院内独立队列上评估，了解原模型直接迁移后会漏报多少、误报多少，以及风险分数是否需要重新校准。

在取得足够的院内可标注病例后，保留预训练时序编码器，用少量病例学习提示参数并微调分类头。在未参与适配的患者中比较适配前后的预警表现，报告使用的院内病例数和性能变化。
