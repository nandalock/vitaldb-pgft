# VitalDB 术中监护数据提取与处理

![VitalDB 数据筛选与特征时间轴](docs/vitaldb-flow.png)

## 数据获取

数据来自 [VitalDB 开放数据库](https://vitaldb.net/dataset/?query=overview)。先从 [病例表](https://api.vitaldb.net/cases)读取年龄、麻醉方式和手术起止时间，再从[通道表](https://api.vitaldb.net/trks)按手术编号和通道名称找到对应的通道编号（`tid`），最后通过 `https://api.vitaldb.net/{tid}` 下载监护读数。

筛选年龄 ≥18 岁、全身麻醉、记录的手术时长 ≥10 分钟且有有创平均动脉压（MAP）通道的病例，排除胸外科及血管手术。共逐台核验 2,476 台候选手术，检查监护通道和可用的时间窗。[筛选规则与核验记录](docs/vitaldb-data-audit.md)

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

## 数据划分

按患者编号划分训练集（1,558 人）、验证集（335 人）和留出测试集（335 人）。同一患者的手术和时间窗不跨组，特征标准化参数只用训练集计算。本轮使用训练集和验证集，共 1,893 人、1,936 台手术；未使用留出测试集或合作医院数据。

数据来源：Lee HC, et al. *VitalDB, a high-fidelity multi-parameter vital signs database in surgical patients*. Scientific Data, 2022, 9:279. [论文](https://doi.org/10.1038/s41597-022-01411-5) · [API 文档](https://vitaldb.net/docs/?documentId=API%2FWeb_API_OpenDataset.md) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。
