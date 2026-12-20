from pathlib import Path
import concurrent.futures as cf
import csv,gzip,io,sys,time,json,urllib.request
import pandas as pd
import numpy as np
U='https://api.vitaldb.net/'
N={'MAP':'Solar8000/ART_MBP','HR':'Solar8000/HR','SpO2':'Solar8000/PLETH_SPO2','EtCO2':'Solar8000/ETCO2','SBP':'Solar8000/ART_SBP','DBP':'Solar8000/ART_DBP'}
L={'MAP':(0,None),'HR':(0,None),'SpO2':(0,100),'EtCO2':(-1,None)}
c=pd.read_csv('cases.csv',usecols=['caseid','subjectid','age','ane_type','department','optype','casestart','caseend','opstart','opend'])
t=pd.read_csv('trks.csv'); t=t[t.tname.isin(N.values())].drop_duplicates(['caseid','tname'])
w=t.pivot(index='caseid',columns='tname',values='tid')
c=c.join(w,on='caseid')
eligible=c[(c.age>=18)&c.ane_type.eq('General')&c.optype.ne('Vascular')&c.department.ne('Thoracic surgery')&c.opstart.ge(c.casestart)&c.opend.le(c.caseend)&c.opend.sub(c.opstart).ge(600)].copy()
def has(d,names):return d[[N[x] for x in names]].notna().all(axis=1)
ab=eligible[has(eligible,['MAP'])].copy()
common=ab[has(ab,['HR','SpO2','EtCO2'])].copy()
strict=common[has(common,['SBP','DBP'])].copy()
for a in (ab,common,strict):
 print(len(a),a.subjectid.nunique(),flush=True)
cand=ab[['caseid','subjectid','age','department','optype','opstart','opend']].copy()
for k in N:cand['has_'+k]=ab[N[k]].notna().to_numpy()
cand.to_csv('VitalDB_候选病例全表.csv',index=False,encoding='utf-8-sig')
def read(tid,expected):
 for j in range(3):
  try:
   url=U+tid
   with urllib.request.urlopen(url,timeout=18) as f: b=f.read()
   if b.startswith(b'\x1f\x8b'):b=gzip.decompress(b)
   d=pd.read_csv(io.BytesIO(b))
   if list(d.columns)!=['Time',expected]: raise ValueError(str(list(d.columns)))
   return d
  except Exception as e:
   error=type(e).__name__+': '+str(e)
   if j<2:
    delay=.5*(j+1)
    if getattr(e,'code',None) in (429,503):
     h=e.headers.get('Retry-After','')
     delay=max(15*(j+1),int(h) if h.isdigit() else 0)
    time.sleep(min(delay,180))
 raise RuntimeError(error)
def extract(d,key):
 begin,end=d.opstart,d.opend
 last=np.floor(end/60)
 ticks=pd.Index(np.arange(int(np.ceil(begin/60))+1,int(last)+1),name='minute_end')
 try:
  y=read(d[N[key]],N[key]); y.columns=['second','value']
  for k in y.columns:y[k]=pd.to_numeric(y[k],errors='coerce')
  lo,hi=L[key]
  y=y[y.second.ge(begin)&y.second.lt(end)&np.isfinite(y.value)&y.value.gt(lo)]
  if hi is not None:y=y[y.value.le(hi)]
  y['minute_end']=np.floor(y.second/60).astype(int)+1
  return y.sort_values('second').drop_duplicates('minute_end',keep='last').set_index('minute_end').value.reindex(ticks),''
 except Exception as e:
  return pd.Series(np.nan,index=ticks),str(e)
import os, collections
from datetime import datetime, timezone
from urllib.error import HTTPError
import threading
P=Path('fullscan')
P.mkdir(exist_ok=True)
lock=(P/'run.lock').open('a+')
try:
 if os.name=='nt':
  import msvcrt
  lock.seek(0)
  if not lock.read(1): lock.write('0'); lock.flush()
  lock.seek(0)
  msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
 else:
  import fcntl
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
except OSError: sys.exit('Already running')
keys=['MAP','HR','SpO2','EtCO2']
retry='--retry-failed' in sys.argv
staff=int(os.environ.get('VITALDB_WORKERS','12'))
if staff<1 or staff>16: raise ValueError('1–16 workers')
pilot=pd.read_csv('VitalDB_抽样分钟级数据.csv',usecols=['caseid','MAP','HR','SpO2','EtCO2','minute_end_relative_to_operation_seconds'])
pilotrows=pd.read_csv('VitalDB_抽样实测病例.csv')
pclean=set(pilotrows.loc[pilotrows.download_failures.isna(),'caseid'])
C={int(d.caseid):d for _,d in ab.iterrows()}
def utc():return datetime.now(timezone.utc).isoformat()
def atomic(path,b):
 tmp=path.with_suffix(path.suffix+'.tmp')
 tmp.write_bytes(b)
 tmp.replace(path)
def output(cid,a,errs,source):
 d=C[cid]
 mapv=a.MAP
 observed=mapv.notna()
 onset=mapv.lt(65)&mapv.shift(1).ge(65)
 future=pd.concat([mapv.shift(-i) for i in range(1,6)],axis=1)
 future_complete=future.notna().all(axis=1)
 future_low=future.lt(65).any(axis=1)
 elig=mapv.ge(65)&observed.rolling(5).sum().eq(5)&(a.index<=a.index.max()-5)
 allsignals=a.notna().all(axis=1)
 multi=elig&allsignals.rolling(5).sum().eq(5)
 labels=pd.Series(pd.NA,index=a.index,dtype='Int64')
 labels.loc[elig&future_low]=1;labels.loc[elig&future_complete&~future_low]=0
 ev=set(a.index[onset])
 def covered(pred):return len({m+i for m in a.index[pred] for i in range(1,6)} & ev)
 vals=dict(caseid=cid,subjectid=int(d.subjectid),operation_grid_minutes=len(a),MAP_minutes=int(observed.sum()),HR_minutes=int(a.HR.notna().sum()),SpO2_minutes=int(a.SpO2.notna().sum()),EtCO2_minutes=int(a.EtCO2.notna().sum()),coobserved_minutes=int(allsignals.sum()),MAP_windows=int(labels.notna().sum()),MAP_positive=int(labels.eq(1).sum()),MAP_unknown=int((elig&labels.isna()).sum()),multisignal_windows=int((multi&labels.notna()).sum()),multisignal_positive=int((multi&labels.eq(1)).sum()),multisignal_unknown=int((multi&labels.isna()).sum()),recorded_new_onsets=int(onset.sum()),MAP_evaluable_onsets=covered(elig&labels.eq(1)),multisignal_evaluable_onsets=covered(multi&labels.eq(1)),download_failures=errs,source=source,has_all_four_by_catalog=bool(all(pd.notna(d[N[k]]) for k in keys)))
 a['caseid']=cid;a['subjectid']=int(d.subjectid)
 a['minute_end_relative_to_operation_seconds']=a.index*60-d.opstart
 a['MAP_window_eligible']=elig;a['multisignal_window_eligible']=multi
 a['label_5min']=labels;a['observed_new_onset']=onset
 atomic(P/f'{cid}.csv.gz',gzip.compress(a.to_csv(index=False).encode(),compresslevel=3))
 atomic(P/f'{cid}.json',json.dumps(vals,ensure_ascii=False,separators=(',',':')).encode())
def status(done,total,phase):
 val={'time_utc':utc(),'completed':done,'total':total,'phase':phase}
 atomic(P/'progress.json',json.dumps(val).encode())
 print(val,flush=True)
for cid,g in pilot.groupby('caseid'):
 if cid not in pclean or cid not in C or (P/f'{cid}.json').exists():continue
 d=C[cid]
 a=g[keys].copy();a.index=((g.minute_end_relative_to_operation_seconds+d.opstart)/60).round().astype(int)
 output(int(cid),a,{},'verified_pilot')
existing={int(p.stem) for p in P.glob('[0-9]*.json')}
if retry:
 todo=[cid for cid in sorted(existing) if json.loads((P/f'{cid}.json').read_text())['download_failures']]
else:
 todo=[cid for cid in sorted(C) if cid not in existing]
status(len(existing),len(C),'retrying' if retry else 'running')
def fetch_batch(batch):
 jobs={}
 with cf.ThreadPoolExecutor(max_workers=staff) as ex:
  for cid in batch:
   d=C[cid]
   for k in keys:
    if pd.notna(d[N[k]]):jobs[ex.submit(extract,d,k)]=(cid,k)
  picked={cid:{} for cid in batch}
  err={cid:{} for cid in batch}
  for f in cf.as_completed(jobs):
   cid,k=jobs[f];v,e=f.result();picked[cid][k]=v
   if e:err[cid][k]=e
   d=C[cid]
   if len(picked[cid])==sum(pd.notna(d[N[z]]) for z in keys):
    a=pd.DataFrame(picked[cid]).reindex(columns=keys)
    output(cid,a,err[cid],'public_api')
 for e in err.values():
  for v in e.values():
   if '429' in v or '503' in v: time.sleep(2)
for j in range(0,len(todo),24):
 fetch_batch(todo[j:j+24])
 status(len(list(P.glob('[0-9]*.json'))),len(C),'retrying' if retry else 'running')
status(len(list(P.glob('[0-9]*.json'))),len(C),'retry_completed' if retry else 'scan_completed')
