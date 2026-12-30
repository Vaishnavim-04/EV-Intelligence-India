"""Combine VAHAN 'Vehicle Class x Fuel' exports into one checked table.

Run from the project folder:  python src/combine_vahan.py
"""
import re
import warnings
from pathlib import Path

import pandas as pd

warnings.filterwarnings("ignore", message="Workbook contains no default style")

RAW = Path("data/raw")
OUT = Path("data/processed")
EV_FUELS = ["ELECTRIC(BOV)", "PURE EV"]


def to_int(series):
    """'3,28,262' (Indian commas, stored as text) -> 328262."""
    return pd.to_numeric(series.astype(str).str.replace(",", "")).astype(int)


def read_report(path):
    """Read one export. Return (title, wide table)."""
    raw = pd.read_excel(path, header=None, dtype=str)
    title = raw.iat[0, 0]
    fuels = [str(x).strip() for x in raw.iloc[3, 2:-1]]   # 4th row holds fuel names
    table = raw.iloc[4:].copy()
    table.columns = ["sno", "label"] + fuels + ["TOTAL"]
    for col in fuels + ["TOTAL"]:
        table[col] = to_int(table[col])
    bad = table[table[fuels].sum(axis=1) != table["TOTAL"]]
    if not bad.empty:
        raise ValueError(f"{path.name}: rows do not add up:\n{bad['label']}")
    return title, table.drop(columns="sno")


# 1. Official state totals from the State x Fuel file
state_files = list(RAW.glob("vahan_state_fuel_*.xlsx"))
if len(state_files) != 1:
    raise ValueError(f"Expected 1 state x fuel file, found {len(state_files)}")
_, states = read_report(state_files[0])
expected = states.set_index(states["label"].str.upper().str.strip())

# 2. Read every class x fuel file; take the state from the title, not the file name
mapping = pd.read_csv(OUT / "vehicle_class_mapping.csv")
segment_of = dict(zip(mapping["vehicle_class"].str.strip(), mapping["segment"]))

frames, checks, seen = [], [], {}
for path in sorted(RAW.glob("vahan_*class_fuel_*.xlsx")):
    title, table = read_report(path)
    state = re.search(r" of (.+?) \((\d{4})\)", title)
    name, year = state.group(1).strip().upper(), int(state.group(2))
    if (name, year) in seen:
        raise ValueError(f"{name} {year} appears twice: {seen[(name, year)]}, {path.name}")
    seen[(name, year)] = path.name

    fuels = [c for c in table.columns if c not in ("label", "TOTAL")]
    long = table.melt(id_vars="label", value_vars=fuels,
                      var_name="fuel", value_name="registrations")
    long = long.rename(columns={"label": "vehicle_class"})
    long["vehicle_class"] = long["vehicle_class"].str.strip()
    long.insert(0, "year", year)
    long.insert(0, "state", name)
    long["source_file"] = path.name
    frames.append(long)

    ev = long.loc[long["fuel"].isin(EV_FUELS), "registrations"].sum()
    ref = expected.loc[name]
    checks.append({"state": name, "year": year,
                   "total": long["registrations"].sum(), "expected_total": ref["TOTAL"],
                   "ev": ev, "expected_ev": ref[EV_FUELS].sum()})

data = pd.concat(frames, ignore_index=True)
data["segment"] = data["vehicle_class"].map(segment_of)
unmapped = sorted(data.loc[data["segment"].isna(), "vehicle_class"].unique())
data["segment"] = data["segment"].fillna("unmapped")
data["is_bev"] = data["fuel"].isin(EV_FUELS)

report = pd.DataFrame(checks)
report["total_diff"] = report["total"] - report["expected_total"]
report["ev_diff"] = report["ev"] - report["expected_ev"]

data.to_csv(OUT / "registrations_class_fuel.csv", index=False)
report.to_csv(OUT / "reconciliation.csv", index=False)

print(report[["state", "total", "total_diff", "ev", "ev_diff"]].to_string(index=False))
print(f"\nFiles: {len(report)} | rows: {len(data):,}")
print("Unmapped vehicle classes:", unmapped or "none")
