"""Turn BEE's charging station PDF into a CSV, without changing any values.

Run from the project folder:  python src/parse_bee.py
"""
from pathlib import Path

import pandas as pd
import pdfplumber

OUT = Path("data/processed")
COLUMNS = ["cpo_name", "ownership", "state", "district", "city", "location",
           "latitude", "longitude", "connector_type", "charger_kw",
           "connector_kw", "connector_count"]


def clean(cell):
    """Join wrapped lines and collapse repeated spaces."""
    return " ".join((cell or "").split())


files = list(Path("data/raw").glob("bee_*.pdf"))
if len(files) != 1:
    raise SystemExit(f"Expected 1 BEE PDF in data/raw, found {len(files)}")

rows, rejects, empty_pages = [], [], []
with pdfplumber.open(files[0]) as pdf:
    total = len(pdf.pages)
    for page_no, page in enumerate(pdf.pages, start=1):
        tables = page.extract_tables()
        if not tables:
            empty_pages.append(page_no)
        for table in tables:
            for cells in table:
                values = [clean(c) for c in cells]
                if values[0] == "CPO Name":          # header row
                    continue
                if len(values) == len(COLUMNS):
                    rows.append([page_no] + values)
                else:
                    rejects.append({"page": page_no, "cells": " | ".join(values)})
        page.close()                                 # free memory
        if page_no % 100 == 0:
            print(f"Read {page_no} of {total} pages")

df = pd.DataFrame(rows, columns=["page"] + COLUMNS)

# Flag problems but keep every row
lat = pd.to_numeric(df["latitude"], errors="coerce")
lon = pd.to_numeric(df["longitude"], errors="coerce")
df["bad_coordinates"] = ~(lat.between(6, 38) & lon.between(68, 98))   # rough India box
count = pd.to_numeric(df["connector_count"], errors="coerce")
df["bad_count"] = ~((count > 0) & (count % 1 == 0))

df.to_csv(OUT / "bee_raw_rows.csv", index=False, encoding="utf-8-sig")
pd.DataFrame(rejects, columns=["page", "cells"]).to_csv(OUT / "bee_rejects.csv", index=False)

station_key = ["cpo_name", "state", "latitude", "longitude"]
print(f"\nPages: {total} | pages without a table: {empty_pages or 'none'}")
print(f"Rows kept: {len(df):,} | rows rejected: {len(rejects)}")
print(f"Bad coordinates: {df['bad_coordinates'].sum()} | bad connector counts: {df['bad_count'].sum()}")
print(f"Connectors (sum): {count[~df['bad_count']].sum():,.0f}")
print(f"Unique operator + location: {len(df.drop_duplicates(station_key)):,}")
print(f"Fully identical rows (beyond the first): {df.duplicated(COLUMNS).sum():,}")
print("\nConnector types:\n", df["connector_type"].value_counts().to_string())
print("\nStates:\n", df["state"].value_counts().to_string())