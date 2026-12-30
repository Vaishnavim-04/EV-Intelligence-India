"""Load the processed CSV files into PostgreSQL and build the analytics tables.

Run from the project folder:  python src/load_postgres.py
"""
from getpass import getpass
from pathlib import Path

import pandas as pd
from sqlalchemy import URL, create_engine, text

P = Path("data/processed")

# BEE spells these differently from VAHAN
STATE_FIX = {
    "ANDAMAN & NICOBAR": "ANDAMAN & NICOBAR ISLAND",
    "JAMMU & KASHMIR": "JAMMU AND KASHMIR",
    "UT OF D&NH AND D&D": "UT OF DNH AND DD",
}

tables = {
    "registrations": pd.read_csv(P / "registrations_class_fuel.csv"),
    "car_history": pd.read_csv(P / "car_ev_history.csv"),
    "connectors": pd.read_csv(P / "bee_clean.csv", encoding="utf-8-sig"),
}
tables["connectors"]["state"] = tables["connectors"]["state"].replace(STATE_FIX)

url = URL.create("postgresql+psycopg", username="postgres",
                 password=getpass("PostgreSQL password (typing is hidden): "),
                 host="localhost", port=5432, database="ev_intelligence")
engine = create_engine(url)

with engine.begin() as con:        # all or nothing
    con.execute(text("CREATE SCHEMA IF NOT EXISTS staging"))
    con.execute(text("CREATE SCHEMA IF NOT EXISTS analytics"))
    for name, df in tables.items():
        df.to_sql(name, con, schema="staging", if_exists="replace", index=False)
    con.exec_driver_sql(Path("sql/build_analytics.sql").read_text(encoding="utf-8"))

    # Every CSV row must arrive in its fact table
    for name, fact in [("registrations", "fact_registration"),
                       ("car_history", "fact_car_history"),
                       ("connectors", "fact_connector")]:
        loaded = con.execute(text(f"SELECT COUNT(*) FROM analytics.{fact}")).scalar()
        print(f"{fact}: CSV {len(tables[name]):,} | database {loaded:,}")
        if loaded != len(tables[name]):
            raise SystemExit("Row counts differ; nothing was saved")

    print()
    print(pd.read_sql(text("SELECT * FROM analytics.v_state_supply "
                           "ORDER BY cars_per_dc50 DESC"), con).to_string(index=False))