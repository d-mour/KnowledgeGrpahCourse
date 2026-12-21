# LoL 知识图谱 Embeddings 实验

实验使用 Riot Data Dragon 16.20.1 的俄语区快照，涵盖 173 名英雄和 865 个技能。训练图只包含 130 名训练英雄及其技能。冻结共享参数后，用可观察属性构造 43 名测试英雄及其技能的向量。

| 路径 | 内容 |
| --- | --- |
| [俄语实验报告](reports/report.md) | 数据、训练过程、排名、聚类、分类和缺失链接预测 |
| [实验 Notebook](notebooks/embeddings.ipynb) | CPU 复跑和各项结果的展示 |
| [源码](src/) | 运行入口和共用模块 |
| [数据](data/) | 英雄和技能的本地 CSV 快照 |
| [结果](results/champion_holdout/) | 指标、图谱划分、逐样本预测、向量和聚类图 |

## 运行实验

从本目录使用 Python 3.11 运行。安装依赖后可离线训练。Notebook 可以从实验根目录或 `notebooks/` 启动。

```powershell
python -m pip install -r requirements.txt
python src/run_champion_holdout.py
```

使用 `--out` 可以将复跑结果写入其他目录。

## 结果文件

- [指标](results/champion_holdout/metrics.json)包含三种排名方法、槽位预测对照、分类结果和聚类指标。
- 运行脚本后生成的 `results/champion_holdout/graph.json` 记录训练、验证、开发和测试三元组，该文件按提交要求未附带。
- [逐样本预测](results/champion_holdout/predictions.json)记录各方法的排名、预测值和聚类坐标。
- [保存的向量](results/champion_holdout/embeddings.npz)包含实体、关系和下游任务使用的英雄向量。
- [基础聚类图](results/champion_holdout/clusters_base.png)与[成长属性聚类图](results/champion_holdout/clusters_growth.png)分别展示两组特征的聚类结果。

此前的已知节点对照保留了归档指标和聚类图。 [历史对照结果](results/known_nodes/)
