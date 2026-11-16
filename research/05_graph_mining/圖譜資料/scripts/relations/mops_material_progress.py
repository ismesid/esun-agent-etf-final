"""Count how many T0 priority<=3 announcements still lack a cached detail (the fetch queue left). Run: python -X utf8 mops_material_progress.py"""
import sys, pandas as pd
from pathlib import Path; sys.path.insert(0, str(Path(__file__).resolve().parent))
from mops_material_common import RAW, cached
c = pd.read_csv(RAW / "candidates.csv", dtype=str, keep_default_na=False)
c = c[(c.fetch == "Y") & (c.tier == "T0") & (c.priority.astype(int) <= 3)].copy()
def have(r):
    pl = cached("t05st01_detail", {"companyId": r.company_id, "marketKind": r.market_kind, "enterDate": r.enter_date, "serialNumber": str(r.serial)})
    return pl is not None
c["have"] = [have(r) for r in c.itertuples()]
print("T0 priority<=3:", len(c), "cached:", int(c.have.sum()), "missing:", int((~c.have).sum()))
print(c.groupby("priority").agg(n=("have", "size"), cached=("have", "sum")).assign(missing=lambda d: d.n - d.cached))
m = c[~c.have]
print("missing by company (top):", m.company_id.value_counts().head(6).to_dict())
