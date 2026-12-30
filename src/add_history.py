"""Add 2021-2025 EV car registrations and recompute cars per fast connector.

Run from the project folder:  python src/add_history.py
"""
import re
from pathlib import Path

import pandas as pd

EV_FUELS = ["ELECTRIC(BOV)", "PURE EV"]


def read_report(path):
    """Read one State x Fuel export and check that every row adds up."""
    raw = pd.read_excel(path, header=None, dtype=str)
    fuels = [str(x).strip() for x in raw.iloc[3, 2:-1]]
    table = raw.iloc[4:].copy()
    table.columns = ["sno", "label"] + fuels + ["TOTAL"]
    for col in fuels + ["TOTAL"]:
        table[col] = pd.to_numeric(table[col].str.replace(",", "")).astype(int)
    if (table[fuels].sum(axis=1) != table["TOTAL"]).any():
        raise ValueError(f"{path.name}: rows do not add up")
    return raw.iat[0, 0], table


RAW, OUT = Path("data/raw/cars"), Path("data/processed")
YEARS = [2021, 2022, 2023, 2024, 2025]

frames = []
for path in sorted(RAW.glob("vahan_state_fuel_cars_*.xlsx")):
    title, table = read_report(path)
    year = int(re.search(r"\((\d{4})\)", title).group(1))
    table["state"] = table["label"].str.strip().str.upper()
    table["ev_cars"] = table[[f for f in EV_FUELS if f in table]].sum(axis=1)
    table["all_cars"] = table["TOTAL"]
    table["year"] = year
    frames.append(table[["state", "year", "ev_cars", "all_cars"]])

history = pd.concat(frames, ignore_index=True)
found = sorted(history["year"].unique().tolist())
if found != YEARS or history.duplicated(["state", "year"]).any():
    raise SystemExit(f"Need exactly one file for each of {YEARS}, found {found}")
history["ev_share_pct"] = (100 * history["ev_cars"] / history["all_cars"]).round(2)
history.to_csv(OUT / "car_ev_history.csv", index=False)

supply = pd.read_csv(OUT / "state_car_supply.csv").set_index("state")

# Check: the filtered 2025 file must agree with the class x fuel files
latest = history[history["year"] == 2025].set_index("state")["ev_cars"]
diff = latest.reindex(supply.index) - supply["ev_cars_2025"]
if diff.isna().any() or (diff != 0).any():
    raise SystemExit(f"2025 does not match the earlier files:\n{diff[diff != 0]}")

cumulative = history.groupby("state")["ev_cars"].sum().reindex(supply.index)
result = pd.DataFrame({"ev_cars_2021_2025": cumulative})
for col in [c for c in supply.columns if c.startswith("dc")]:
    result[f"cars_per_{col}"] = (cumulative / supply[col].where(supply[col] > 0)).round(1)
result.to_csv(OUT / "state_car_supply_cumulative.csv")

ratios = [c for c in result.columns if c.startswith("cars_per_")]
print("2025 matches the class x fuel files: yes\n")
print(result.to_string())
print("\nRank (1 = most cars per connector):")
print(result[ratios].rank(ascending=False, method="min").astype("Int64").to_string())