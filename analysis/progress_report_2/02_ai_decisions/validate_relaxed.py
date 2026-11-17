"""02 步驟 8-5：放寬版驗證器（不改比賽程式）。

做法：取比賽 `competition/src/events/validate.py` 的 validate() 原始碼，只做下列替換後在同一模組命名空間執行，
其餘規則（逐字引用、時點、不得用技術面、判決主張、候選資格、已有限制）完全不變。
  B1 第 131 行：一手證據要求 → 一手公告「或」引用至少兩個不同 publisher 的新聞
  B2 第 132 行：時間要求不放寬——一手證據仍須時間已知；只有新聞時，引用文件須在窗口內（in_window）
  B3 第 141 行：同時生效最多 5 檔 → 取消
  A1 第 152 行：證據強度 weak 門檻 → 取消
  A2 第 155 行：每日 3 檔上限 → 取消
"""
import inspect
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "competition/src"))
import events.validate as V  # noqa: E402

REPL = [
    ('if not c["info"]["primary"]: rej.append(("B", t, "只有新聞, 減碼/出場需要一手證據")); continue',
     'if not c["info"]["primary"] and _n_publishers(c, pack) < 2: rej.append(("B", t, "新聞證據需至少兩個不同媒體")); continue'),
    ('if not c["info"]["primary_known_time"]: rej.append(("B", t, "一手證據時間不明或不在事件窗口")); continue',
     'if c["info"]["primary"] and not c["info"]["primary_known_time"]: rej.append(("B", t, "一手證據時間不明或不在事件窗口")); continue\n'
     '        if not c["info"]["primary"] and not c["info"].get("in_window"): rej.append(("B", t, "新聞證據不在事件窗口")); continue'),
    ('if ex is None and n_active >= R["max_active"]: rej.append(("B", t, f"同時生效限制上限 {R[\'max_active\']} 檔已滿 (未解風險)")); continue',
     'pass  # 放寬：取消同時生效上限'),
    ('if STRENGTH.get(c["card"].get("evidence_strength"), 0) < 1: rej.append(("A", t, "證據強度 weak 不足以暫緩買進")); continue',
     'pass  # 放寬：取消 weak 門檻'),
    ('if t not in q["A_codes"] and len(q["A_codes"]) >= capA: rej.append(("A", t, f"超過每日 {capA} 檔上限 (已用 {q[\'A_codes\']})")); continue',
     'pass  # 放寬：取消每日檔數上限'),
]


def _n_publishers(c, pack):
    sids = {f.get("source_id") for f in c["card"].get("facts", []) if isinstance(f, dict)}
    pubs = {d.get("publisher") for x in pack["companies"] for d in x["documents"] if d["source_id"] in sids}
    return len({p for p in pubs if p})


src = inspect.getsource(V.validate)
for a, b in REPL:
    assert src.count(a) == 1, f"找不到要替換的程式：{a[:60]}"
    src = src.replace(a, b)
src = src.replace("def validate(", "def validate_relaxed(", 1)
ns = dict(vars(V))
ns["_n_publishers"] = _n_publishers
exec(compile(src, "validate_relaxed<generated>", "exec"), ns)
validate_relaxed = ns["validate_relaxed"]
validate_original = V.validate
SOURCE = src
