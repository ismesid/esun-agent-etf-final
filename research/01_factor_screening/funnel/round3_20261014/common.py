"""共用: 載入所有因子檔 (factors.pkl + factors_*.pkl) 與分組表"""
import glob, pandas as pd

def load_factors():
    F = {}
    for f in ["factors.pkl"] + sorted(glob.glob("factors_*.pkl")):
        F.update(pd.read_pickle(f))
    return F

def load_meta():
    return pd.concat([pd.read_csv(f) for f in ["factor_meta.csv"] + sorted(glob.glob("factor_meta_*.csv"))],
                     ignore_index=True).drop_duplicates("factor")
