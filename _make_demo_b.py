import pandas as pd
import numpy as np
from pathlib import Path
p = Path(r"D:\NGODING\BismarAI\backend\data\bismarai_demo_dataset.csv")
df = pd.read_csv(p)
# Create variant B: different demand profile (higher base, stronger Friday/Saturday, mild upward trend)
df2 = df.copy()
# adjust quantities deterministically
np.random.seed(42)
# scale by day-of-week pattern and add trend
date = pd.to_datetime(df2['Tanggal'])
day = date.dt.dayofweek  # Mon=0
trend = 1.0 + ((date - date.min()).dt.days / max((date.max()-date.min()).days,1)) * 0.35
dow_factor = day.map({0:0.85,1:0.9,2:1.0,3:1.05,4:1.25,5:1.35}).fillna(1.0)
noise = np.random.uniform(0.9,1.1,size=len(df2))
qty = (pd.to_numeric(df2['Kuantitas'], errors='coerce').fillna(1) * trend * dow_factor * noise).round().clip(lower=1).astype(int)
df2['Kuantitas'] = qty
# also make product mix slightly different by renaming prefix
df2['Nama_Barang'] = df2['Nama_Barang'].str.replace('DEMO ', 'DEMO B ', n=1)
# update TotalPerDay to be consistent within day (recompute)
df2['TotalPerDay'] = df2.groupby('Tanggal')['Kuantitas'].transform('sum')
# recompute TxOrder/WaktuRatio within day based on existing order
df2['TxOrder'] = df2.groupby('Tanggal').cumcount()
df2['WaktuRatio'] = df2.apply(lambda r: (r['TxOrder'] / (r['TotalPerDay']-1)) if r['TotalPerDay']>1 else 0.0, axis=1)
out = Path(r"D:\NGODING\BismarAI\backend\data\bismarai_demo_dataset_b.csv")
df2.to_csv(out, index=False)
print('rows', len(df2))
print(df2['Kuantitas'].sum(), 'vs', df['Kuantitas'].sum())
print(df2.head(2).to_csv(index=False))
