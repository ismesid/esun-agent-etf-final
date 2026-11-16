import sys
import numpy as np

sys.stdout.reconfigure(encoding="utf-8")

names = [f"A{i}" for i in range(1, 11)]
z = np.array([1.6, 1.2, 0.8, 0.5, 0.2, -0.2, -0.5, -0.8, -1.2, -1.6])
IC, SIG = 0.02, 0.06            # IC, 10-day idiosyncratic vol
alpha = IC * SIG * z * 100      # in % over the holding horizon
CASH, CAP, COST = 0.05, 0.25, 0.585  # cash, single-name cap, round-trip cost in %


def solve(alpha, c, invest=1 - CASH, cap=CAP):
    """max sum(alpha*w) - (c/2) sum(w^2)   s.t. sum w = invest, 0 <= w <= cap  (water-filling)"""
    lo, hi = -1e4, 1e4
    for _ in range(200):
        nu = (lo + hi) / 2
        w = np.clip((alpha - nu) / c, 0, cap)
        if w.sum() > invest:
            lo = nu
        else:
            hi = nu
    return np.clip((alpha - nu) / c, 0, cap), nu


print("alpha(%):", np.round(alpha, 3))
for c in (0.2, 0.3, 0.4, 0.5, 0.7, 1.0, 1.5):
    w, nu = solve(alpha, c)
    print(f"c={c}: held={int((w > 1e-9).sum())}  w(%)={np.round(w * 100, 1)}  nu={nu:.3f}")

# chosen setting
c = 0.5
w, nu = solve(alpha, c)
print("\nCHOSEN c =", c)
print("unconstrained-by-cap weights (cap=1):", np.round(solve(alpha, c, cap=1.0)[0] * 100, 1))
print("final w(%):", np.round(w * 100, 2), "sum", round(w.sum() * 100, 2))

# rounding to lots
NAV = 1e9
price = np.array([600, 480, 250, 120, 95, 80, 70, 60, 50, 40], dtype=float)
lots = np.floor(w * NAV / price / 1000)
actual = lots * 1000 * price / NAV
print("lots:", lots.astype(int))
print("actual w(%):", np.round(actual * 100, 2), "sum", round(actual.sum() * 100, 2))

# next day: A5 and A6 swap rank
z2 = z.copy()
z2[4], z2[5] = z2[5], z2[4]
alpha2 = IC * SIG * z2 * 100
w2, _ = solve(alpha2, c)
turn = np.abs(w2 - w).sum() / 2
gain = float(alpha2 @ w2 - alpha2 @ w)     # in % of NAV
cost = turn * COST                          # in % of NAV
print("\nDAY2 (A5,A6 swap): new w(%):", np.round(w2 * 100, 2))
print(f"replaced fraction={turn*100:.2f}% of NAV; gain={gain:.4f}% ; cost={cost:.4f}% ; ratio gain/cost={gain/cost if cost else float('inf'):.2f}")

# bigger move: A1 and A10 swap
z3 = z.copy(); z3[0], z3[9] = z3[9], z3[0]
alpha3 = IC * SIG * z3 * 100
w3, _ = solve(alpha3, c)
turn3 = np.abs(w3 - w).sum() / 2
gain3 = float(alpha3 @ w3 - alpha3 @ w)
print(f"DAY2b (A1,A10 swap): replaced={turn3*100:.2f}% ; gain={gain3:.4f}% ; cost={turn3*COST:.4f}% ; ratio={gain3/(turn3*COST):.2f}")
