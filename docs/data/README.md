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

### 术中监护数据

| [① 查病例表](https://api.vitaldb.net/cases) | | [② 查监护目录](https://api.vitaldb.net/trks) | | [③ 下载监护读数](https://api.vitaldb.net/5e68ffda69677a28dca49f361e088903239fd1cf) |
| :---: | :---: | :---: | :---: | :---: |
| 找到手术编号 `caseid`<br>和手术起止时间 | **→** | 用手术编号和信号名<br>找到通道编号 `tid` | **→** | 用通道编号下载<br>时间与读数 |

点框标题可打开 VitalDB 的原始数据接口。第 ③ 步链接以**病例 1 的有创平均动脉压（MAP）**为例。接口返回压缩 CSV。[VitalDB API 说明](https://vitaldb.net/docs/?documentId=API%2FWeb_API_OpenDataset.md)

**检验数据单独获取：** [查检验表](https://api.vitaldb.net/labs) → 按同一个 `caseid` 筛选，直接得到检验时间、项目和结果。不经过监护目录。

<details>
<summary><strong>展开：病例 1 怎么从编号查到读数</strong></summary>

| 从哪里查 | 病例 1 查到什么 |
| --- | --- |
| 病例表 | `caseid = 1`，手术开始时间 `opstart = 1668` 秒 |
| 监护目录 | 用 `caseid = 1` 和 `Solar8000/ART_MBP` 找到这条血压记录的 `tid` |
| 监护读数 | 用这个 `tid` 下载。原始记录中，相对时间 1739.970 秒的 MAP 为 67 mmHg |
| 检验表 | 直接用 `caseid = 1` 筛选。例如相对时间 3060 秒有一条 pH 结果：7.46 |

</details>

### 本研究的病例筛选

筛选年龄 ≥18 岁、全身麻醉、记录的手术时长 ≥10 分钟且有有创平均动脉压（MAP）通道的病例，排除胸外科及血管手术。共逐台核验 2,476 台候选手术，检查监护通道和可用的时间窗。[筛选规则与核验记录](https://github.com/nandalock/vitaldb-pgft/blob/main/docs/vitaldb-data-audit.md)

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
