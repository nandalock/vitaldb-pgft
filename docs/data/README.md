# VitalDB 术中监护数据提取与处理

## VitalDB 有哪些数据

VitalDB 是韩国首尔大学医院的公开术中监护数据库，包含 6,388 台非心脏手术。数据分为病例信息、术中监护和检验结果。病例表一行对应一台手术；监护记录按通道保存时间戳和读数；检验表一行对应一项检验结果。[数据论文](https://doi.org/10.1038/s41597-022-01411-5) · [官方字段说明](https://vitaldb.net/docs/?documentId=OpenDataset%2FOverview.md)

[下载 Excel：VitalDB 全字段与实验输入](https://raw.githubusercontent.com/nandalock/vitaldb-pgft/main/docs/data/vitaldb-fields.xlsx)。工作簿列出公开目录中的 74 个病例字段、196 个监护通道和 34 个检验项目，并标注本实验使用的信号。不同病例不一定都有同样的通道。

**病例表原始记录节选**（保留 CSV 原字段和数值）

<a href="./vitaldb-case-preview.png"><img src="./vitaldb-case-preview.png" alt="VitalDB 病例表原始记录节选" width="710"></a>

表格和图片取自 VitalDB 公开数据或其处理结果，采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)；不包含合作医院数据。

## 数据获取

数据来自 [VitalDB 开放数据库](https://vitaldb.net/dataset/?query=overview)。先从 [病例表](https://api.vitaldb.net/cases)读取年龄、麻醉方式和手术起止时间，再从[通道表](https://api.vitaldb.net/trks)按手术编号和通道名称找到对应的通道编号（`tid`），最后通过 `https://api.vitaldb.net/{tid}` 下载监护读数。

筛选年龄 ≥18 岁、全身麻醉、记录的手术时长 ≥10 分钟且有有创平均动脉压（MAP）通道的病例，排除胸外科及血管手术。共逐台核验 2,476 台候选手术，检查监护通道和可用的时间窗。[筛选规则与核验记录](../vitaldb-data-audit.md)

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

<a href="./vitaldb-model-input-preview.png"><img src="./vitaldb-model-input-preview.png" alt="5 个分钟点的四路信号和个人 MAP 参考" width="710"></a>

## 数据划分

按患者编号划分训练集（1,558 人）、验证集（335 人）和留出测试集（335 人）。同一患者的手术和时间窗不跨组，特征标准化参数只用训练集计算。本轮使用训练集和验证集，共 1,893 人、1,936 台手术；未使用留出测试集或合作医院数据。

数据来源：Lee HC, et al. *VitalDB, a high-fidelity multi-parameter vital signs database in surgical patients*. Scientific Data, 2022, 9:279. [论文](https://doi.org/10.1038/s41597-022-01411-5) · [API 文档](https://vitaldb.net/docs/?documentId=API%2FWeb_API_OpenDataset.md) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。
