"""把 tej_export/<prefix>_*.xlsx 合併成一張長表 (去重), 存成 <prefix>_long.pkl"""
import sys, glob, os, openpyxl, pandas as pd
src, prefix = sys.argv[1], sys.argv[2]
dfs = []
for f in sorted(glob.glob(os.path.join(src, f"{prefix}_*.xlsx"))):
    if os.path.basename(f).startswith("~$"): continue
    it = openpyxl.load_workbook(f, read_only=True).worksheets[0].iter_rows(values_only=True)
    hdr = next(it); d = pd.DataFrame(list(it), columns=hdr); d["_file"] = os.path.basename(f); dfs.append(d)
    print(f, d.shape, flush=True)
d = pd.concat(dfs, ignore_index=True)
d["code"] = d["代號"].astype(str).str.strip()
d["date"] = pd.to_datetime(d["年月日"])
n0 = len(d); d = d.drop_duplicates(["code", "date"]); print("dup removed", n0 - len(d))
d.to_pickle(f"{prefix}_long.pkl")
print(d.groupby("_file").agg(n=("date", "size"), a=("date", "min"), b=("date", "max"), k=("code", "nunique")))
print("codes", d.code.nunique(), "dates", d.date.nunique(), d.date.min().date(), d.date.max().date())
