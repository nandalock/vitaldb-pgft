# 术中低血压短时预警｜VitalDB 数据与特征流程

> **研究一 · 主任汇报简版**  
> 在当前有创平均动脉压（MAP）仍 ≥65 mmHg 时，只用已经采集到的监护数据，估计接下来 5 分钟内是否会记录到 MAP <65 mmHg。本轮仅使用公开的 VitalDB 数据，未使用合作医院病例，也不是临床上线验证。

![VitalDB 数据筛选与特征时间轴](docs/vitaldb-flow.png)

[查看原始全量核验说明](docs/vitaldb-data-audit.md)

## 图 1｜数据从哪里来，怎样进入实验？

```mermaid
flowchart LR
    A["VitalDB 公开数据<br/>6,388 台手术"] --> B["筛病例、查通道<br/>2,476 台候选逐台核验"]
    B --> C["下载 4 路监护数值<br/>按术中时间对齐到 1 分钟"]
    C --> D["按患者固定划分<br/>2,228 名患者"]
    D --> E["训练 1,558 人<br/>验证 335 人"]
    D --> F["留出测试 335 人<br/>本轮未使用"]
    classDef src fill:#e7f5f1,stroke:#178477,color:#132d42;
    classDef main fill:#edf3fa,stroke:#547fa6,color:#132d42;
    classDef held fill:#f4f5f7,stroke:#76879a,color:#132d42;
    class A,E src;
    class B,C,D main;
    class F held;
```

**怎么找数据：** 从 [VitalDB 官方开放接口](https://api.vitaldb.net/)读取 `/cases`（病例、麻醉方式及手术起止），用 `/trks` 查每台手术是否登记了所需监护通道，再按通道编号 `/{tid}` 下载实际读数。候选筛选：年龄 ≥18 岁、全麻、记录的手术时长 ≥10 分钟、手术起止在记录范围内；按原筛选规则排除胸外科及血管手术，先要求有有创 MAP 通道，再逐台检查四路信号是否足以构造窗口。**2,476 是核验的候选手术台次，2,228 是固定划分中的患者数，不是同一统计单位。** 本轮实际开发集为 1,893 人、1,936 台手术。

**怎么对齐：** 只取记录的手术起止范围，以 1 分钟为单位，每一路取该分钟内最后一个有效读数。没有有效值就保留缺失，不拿上分钟的值来顶替。用的是监护仪输出的**数值记录**，不是高频动脉压波形。

## 图 2｜模型到底看到了什么？

```mermaid
flowchart LR
    A["本台手术较早的 MAP<br/>至少 15 条有效读数"] --> B["个人参考<br/>MAP 中位数、偏离量、有效点数"]
    C["最近 5 个分钟点<br/>有创 MAP、HR、SpO₂、EtCO₂"] --> D["近期监护序列<br/>当前 MAP ≥65 才预测"]
    B -. "有参考时才传入" .-> E["输出一个风险概率<br/>没有参考也能预测"]
    D --> E
    E --> F["未来 5 个分钟点<br/>只用于事后判定对错"]
    classDef ref fill:#e7f5f1,stroke:#178477,color:#132d42;
    classDef obs fill:#edf3fa,stroke:#547fa6,color:#132d42;
    classDef lab fill:#fff3de,stroke:#b6812f,color:#463318;
    class A,B ref;
    class C,D,E obs;
    class F lab;
```

| 输入 | 含义 | VitalDB 字段 |
|---|---|---|
| 有创 MAP | 反映血压水平及近期变化 | `Solar8000/ART_MBP` |
| HR | 心率 | `Solar8000/HR` |
| SpO₂ | 外周血氧饱和度 | `Solar8000/PLETH_SPO2` |
| EtCO₂ | 呼气末二氧化碳 | `Solar8000/ETCO2` |
| 个人 MAP 参考 | 较早记录的中位数、**中位数 − 当前 MAP**、有效读数个数 | 从同台手术历史 MAP 计算 |

- **近期窗口**：包括当前在内，要求连续 5 个分钟点、4 路信号都有效。送进模型的是四路序列，不是预先手算的一堆斜率指标。
- **个人参考**：回看近期窗口之前的 30 个分钟格（相对当前为第 −34 至 −5 分钟），至少有 15 条有效 MAP 才构建，不用未来信息；有效记录不足时，个人参考不参与，但近期监护仍可出分。这个版本的门控调节的是**个人参考对预测的贡献**，不改变低血压阈值。
- **标签**：未来 5 个分钟点中，任一有效 MAP <65 记为阳性；5 点都有效且均 ≥65 才记为阴性；其余记为无法判定。**一个分钟读数低于 65，不等于已经证实持续低血压 1 分钟。**
- **建模处理**：近期序列及个人参考的标准化参数只用训练集计算；验证集复用这些参数。
- **这轮没用**：用药、检验、原始波形或术后结局。

## 主任问“现在做到哪一步了？”

**已完成**公开数据筛选、分钟级对齐、特征与标签构建，以及首轮开发集比较和回顾性报警回放。**尚未使用**最终留出测试集，尚未做合作医院外部验证。若后续讨论对接数据，优先确认：有创 MAP 能否按原始时间戳导出、每分钟记录的取值规则，以及 HR、SpO₂、EtCO₂ 是否能同步提供。

## 复现入口

以下命令对应此前单独交付的整合脚本和固定划分文件。本次仓库更新仅包含文档和总览图，没有提交 `vitaldb_study1_integrated.py` 或 `patient_splits.csv`。先在本地把两者放入同一目录。下面两条 PowerShell 命令分别是**官网试取一台**与**核查本轮冻结数据**，不是同一份输入。

```powershell
python .\vitaldb_study1_integrated.py download --splits ".\patient_splits.csv" --out ".\vitaldb_smoke.zip" --max-cases 1 --workers 1
python .\vitaldb_study1_integrated.py audit --archive ".\VitalDB_全量候选逐台核验.zip" --splits ".\patient_splits.csv" --out ".\coverage.json"
```

重建训练及验证数据时去掉 `--max-cases 1` 并使用新的输出文件名；下载脚本不下载最终测试集。重下载不等于当时的冻结快照。
- **数据来源：**Lee HC, et al. *VitalDB, a high-fidelity multi-parameter vital signs database in surgical patients*. Scientific Data, 2022, 9:279. [原始论文](https://doi.org/10.1038/s41597-022-01411-5) · [官方 API 文档](https://vitaldb.net/docs/?documentId=API%2FWeb_API_OpenDataset.md) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。
