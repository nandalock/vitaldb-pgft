from pathlib import Path
import json, gzip, zipfile, shutil
import pandas as pd
P=Path('fullscan')
files=sorted(P.glob('[0-9]*.json'),key=lambda f:int(f.stem))
rows=[json.loads(f.read_text()) for f in files]
cand=pd.read_csv('VitalDB_候选病例全表.csv')
assert len(rows)==len(cand)==2476 and {r['caseid'] for r in rows}==set(cand.caseid)
m=pd.DataFrame(rows)
assert m.caseid.is_unique and (m.multisignal_windows<=m.MAP_windows).all()
for f in files:assert f.with_suffix('.csv.gz').stat().st_size>30
T=P/'deliverable';T.mkdir(exist_ok=True)
# Include partially verified cases for explicit missingness reporting, not model evaluation.
m['download_failures']=m.download_failures.apply(lambda x:json.dumps(x,ensure_ascii=False) if x else '')
map_ok=m.download_failures.map(lambda e:not e or 'MAP' not in json.loads(e))&m.MAP_windows.gt(0)
multi_ok=m.download_failures.eq('')&m.multisignal_windows.gt(0)
m['eligible_MAP_baseline']=map_ok
m['eligible_multisignal']=multi_ok
shutil.copyfile('VitalDB_候选病例全表.csv',T/'VitalDB_候选病例全表.csv')
m.to_csv(T/'VitalDB_全量逐台核验.csv',index=False,encoding='utf-8-sig')
m.loc[map_ok,'caseid'].to_csv(T/'VitalDB_MAP基线病例.csv',index=False)
m.loc[multi_ok,'caseid'].to_csv(T/'VitalDB_多源队列病例.csv',index=False)
s={'candidate_cases':len(m),'candidate_patients':int(m.subjectid.nunique()),'incomplete_download_cases':int(m.download_failures.ne('').sum()),'unresolved_track_failures':sum(len(json.loads(e)) for e in m.download_failures if e),'MAP_missing_track_failures':sum('MAP' in json.loads(e) for e in m.download_failures if e)}
for title,eligible,win,pos,onset in [('MAP',map_ok,'MAP_windows','MAP_positive','MAP_evaluable_onsets'),('multi',multi_ok,'multisignal_windows','multisignal_positive','multisignal_evaluable_onsets')]:
 d=m.loc[eligible]
 s[title]={'cases':len(d),'patients':int(d.subjectid.nunique()),'positive_windows':int(d[pos].sum()),'labeled_windows':int(d[win].sum()),'patients_with_positive_windows':int(d.loc[d[pos].gt(0),'subjectid'].nunique()),'patients_with_evaluable_onsets':int(d.loc[d[onset].gt(0),'subjectid'].nunique()),'evaluable_new_onsets':int(d[onset].sum())}
(T/'summary.json').write_text(json.dumps(s,ensure_ascii=False,indent=2))
# Validate counts independently against actual per-minute rows and keep only data for eligible MAP cases.
valid=set(m.loc[map_ok,'caseid'])
with gzip.open(T/'VitalDB_全量分钟级数据.csv.gz','wb',compresslevel=5) as out:
 n=0
 for f,record in zip(files,rows):
  g=f.with_suffix('.csv.gz'); cid=record['caseid']; d=pd.read_csv(g)
  assert len(d)==record['operation_grid_minutes'] and d.caseid.eq(cid).all() and not d.minute_end_relative_to_operation_seconds.duplicated().any()
  assert d.label_5min.notna().sum()==record['MAP_windows']
  assert (d.multisignal_window_eligible&d.label_5min.notna()).sum()==record['multisignal_windows']
  assert d.observed_new_onset.sum()==record['recorded_new_onsets']
  if cid in valid:
   with gzip.open(g,'rb') as src:
    header=src.readline()
    if n==0: out.write(header)
    shutil.copyfileobj(src,out); n+=1
assert n==s['MAP']['cases'] and n>0
for fn in ['full_scan.py','pack_full.py']:shutil.copyfile(fn,T/fn)
readme=Path('README.md').read_text()
rules=readme[readme.index('## 筛选与临时统计口径'):]
(T/'README.md').write_text('''# VitalDB 全量候选逐台核验

本包对相同初筛口径下全部 2,476 台有创 MAP 候选手术进行实测，不设抽样上限；先前 60 例通过核验的数据直接复用。相同患者可能有多台手术，分析切分须以 subjectid 为组；不要把手术数写为独立患者数。

- 候选病例全表：公开目录存在性。
- 全量逐台核验：分钟覆盖、有效窗口、下载失败等。下载失败不等同于通道未记录。
- MAP 基线与多源队列病例：供后续筛取。MAP 队列要求 MAP 获取成功且至少一个可判定窗口；多源队列另要求四轨获取成功且至少一个可判定共同窗口。这是最低可用口径，不是最终论文质控线。不因低血压未出现而排除病例。
- 全量分钟级数据：含 MAP 基线队列的公共数据匿名编号、手术相对时间、分钟读数及窗标签。多源实验须按独立队列清单及 multisignal_window_eligible 选择窗口；共同窗口实验对所有模型使用相同测试患者和时间窗。
- summary.json：手术、患者、窗口和事件分别计数。event 是相邻分钟记录的由非低到低，不等于持续低血压。记录是否足以做个人历史参考仍需在冻结基线定义之后核实。
- 复现：从官方 API 获取 cases.csv、trks.csv，原 60 例压缩包解压后置于同目录，安装 pandas、numpy，运行 python full_scan.py；如接口失败可运行 python full_scan.py --retry-failed 一次，再运行 python pack_full.py。仅从官方开放数据下载，没有合作医院数据。本包不含模型性能。

'''+rules.replace('对实测四个','对实测四个').replace('本次未训练模型；不可作为正式样本量','本次未训练模型；不可直接视为正式样本量'))
dest=Path('VitalDB_全量候选逐台核验.zip')
with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
 for p in sorted(T.iterdir()): z.write(p,p.name)
with zipfile.ZipFile(dest) as z: assert z.testzip() is None
print(json.dumps(s,ensure_ascii=False,indent=2))
print(dest.resolve(),dest.stat().st_size)
