"""Standardise the BEE rows and compare car chargers with EV car registrations.

Run from the project folder:  python src/clean_bee.py
"""
from pathlib import Path

import pandas as pd

P = Path("data/processed")
FAST_KW = [25, 50]      # assumption: test two definitions of "fast"

STATE_FIX = {"UTTRAKHAND": "UTTARAKHAND"}


def connector_group(name):
    n = name.lower()
    if "ccs" in n or "chademo" in n:
        return "car_dc"
    if "type-ii" in n or "type ii" in n:
        return "car_ac"
    if "bharat dc" in n:
        return "bharat_dc"
    if "bharat ac" in n:
        return "bharat_ac"
    if n.startswith("lev"):
        return "light_ev"      # mainly two- and three-wheelers
    return "unmapped"


bee = pd.read_csv(P / "bee_raw_rows.csv", encoding="utf-8-sig")
bee["state"] = bee["state"].str.strip().str.upper().replace(STATE_FIX)
bee["group"] = bee["connector_type"].apply(connector_group)
bee["connector_count"] = pd.to_numeric(bee["connector_count"], errors="raise")
# Compare identical rows on the source columns only (ignore page and flags)
source_cols = ["cpo_name", "ownership", "state", "district", "city", "location",
               "latitude", "longitude", "connector_type", "charger_kw",
               "connector_kw", "connector_count"]
bee["repeat_row"] = bee.duplicated(source_cols)

# Ratings can be combined, for example "60+60+22": read every part
parts = bee["connector_kw"].astype(str).str.split("+").apply(
    lambda values: [float(v) for v in values])     # stops loudly on anything odd
bee["combined_rating"] = parts.str.len() > 1
bee["count_mismatch"] = bee["combined_rating"] & (parts.str.len() != bee["connector_count"])


def fast_connectors(kw):
    """Connectors rated at least kw in each row, never more than the listed count."""
    qualifying = parts.apply(lambda values: sum(v >= kw for v in values))
    single = bee["connector_count"].where(qualifying > 0, 0)
    combined = qualifying.clip(upper=bee["connector_count"])
    return single.where(~bee["combined_rating"], combined)

unmapped = bee.loc[bee["group"] == "unmapped", "connector_type"].unique()
if len(unmapped):
    raise SystemExit(f"Unmapped connector types: {unmapped}")
reg = pd.read_csv(P / "registrations_class_fuel.csv")
cars = reg[(reg["segment"] == "car") & reg["is_bev"] & (reg["year"] == 2025)]
out = cars.groupby("state")["registrations"].sum().to_frame("ev_cars_2025")

missing = set(out.index) - set(bee["state"])
if missing:
    raise SystemExit(f"States with no BEE rows (check names): {missing}")

for kw in FAST_KW:
    bee[f"dc{kw}"] = fast_connectors(kw).where(bee["group"] == "car_dc", 0)
    fast = bee[bee[f"dc{kw}"] > 0]
    for label, rows in [("all", fast), ("no_repeats", fast[~fast["repeat_row"]])]:
        total = rows.groupby("state")[f"dc{kw}"].sum()
        col = f"dc{kw}_{label}"
        out[col] = total.reindex(out.index, fill_value=0).astype(int)
        # blank, not infinity, when a state has no matching connectors
        out[f"cars_per_{col}"] = (out["ev_cars_2025"] / out[col].where(out[col] > 0)).round(1)

bee.to_csv(P / "bee_clean.csv", index=False, encoding="utf-8-sig")
out.to_csv(P / "state_car_supply.csv")

combined = bee[bee["combined_rating"] & (bee["group"] == "car_dc")]
print(f"Combined-rating car DC rows: {len(combined)} | "
      f"count does not match parts: {combined['count_mismatch'].sum()}")
print(combined["state"].value_counts().head(10).to_string(), "\n")

ratios = [c for c in out.columns if c.startswith("cars_per_")]
print("Car DC connector ratings (kW), rows per value:")
print(bee.loc[bee["group"] == "car_dc", "connector_kw"].value_counts().head(15).to_string())
print("\nConnectors by group:")
print(bee.groupby("group")["connector_count"].sum().to_string())
print("\nSupply:")
print(out[["ev_cars_2025"] + [c for c in out.columns if c.startswith("dc")]].to_string())
print("\nRank by EV cars per connector (1 = most cars per connector):")
print(out[ratios].rank(ascending=False, method="min").astype("Int64").to_string())