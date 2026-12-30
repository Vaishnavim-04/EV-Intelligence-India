# EV Intelligence India

**Which states should a charging company investigate first for fast charging?**

A screening analysis of 10 Indian states using public vehicle registration and charging station data, built with Python, PostgreSQL and Power BI.

![Shortlist page](powerbi/screenshots/shortlist.png)

## Findings

**1. Delhi, Kerala and Karnataka have the most EV cars per fast connector.**
They stay in the top three whether "fast" means 25 kW+ or 50 kW+, and whether repeated rows are kept or removed.

| State | EV cars registered 2021–2025 | Cars per 50 kW+ connector | Same, repeated rows removed |
|---|---|---|---|
| Delhi | 37,304 | 147.4 | 259.1 |
| Kerala | 46,050 | 114.6 | 116.3 |
| Karnataka | 53,004 | 73.7 | 101.9 |

**2. Total EV counts can point to the wrong car-charging market.**
In 2025, Uttar Pradesh ranked 1st of 10 for all EVs but 7th for EV cars. Kerala moved from 7th to 3rd, and Telangana from 8th to 4th.

**3. The EV share of new cars rose in all 10 states from 2021 to 2025.**
Telangana rose most, by 9.73 percentage points (see the limitations below).

![Adoption page](powerbi/screenshots/adoption.png)

## Data

| Source | Used for |
|---|---|
| [VAHAN dashboard](https://vahan.parivahan.gov.in/vahan4dashboard/) | Registrations by state, vehicle class and fuel (2025); EV cars (2021–2025) |
| [BEE public charging station list](http://beeindia.gov.in/WriteReadData/RTF1984/EV_PCS_Data_29277.pdf) | Charging connectors, up to 26 October 2025 |

VAHAN files were downloaded on 26–27 December 2026. See `docs/source_register.csv`.

## Pipeline

VAHAN Excel files and BEE PDF → Python cleaning and checks → PostgreSQL (staging and star schema) → SQL analysis → Power BI

## Data quality work

- State totals from the class-level files match a separately exported VAHAN report, with zero difference for all 10 states.
- Extracted 39,641 rows from a 1,159-page PDF, with none rejected.
- Found that combined ratings such as `60+60+22` were being silently left out of fast-charger counts, and fixed it (258 rows).
- Flagged 117 rows with implausible coordinates.
- Found 8,428 repeated rows. With no station ID, results are tested with and without them.

## Definitions

- **EV:** VAHAN fuel types `ELECTRIC(BOV)` and `PURE EV`. Hybrids are excluded.
- **Car:** Motor Car, Motor Cab and Luxury Cab.
- **Fast connector:** car DC connector (CCS or CHAdeMO) of 50 kW or more. This threshold is an assumption.

## Limitations

- This is a shortlist for further study, not proof of a charger shortage.
- Registrations are not the number of cars currently on the road.
- Registrations run to December 2025, while the charger list stops at October 2025.
- Charger usage, uptime, grid capacity and site economics are not measured.
- Listed chargers may be incomplete or no longer working.
- Telangana's history needs caution because of its move to the central VAHAN system.
- Only 10 states are covered.

## How to run

Raw data is not included in this repository. Download it from the sources above:

| Files | Folder |
|---|---|
| State x Fuel report (2025) and one Vehicle Class x Fuel report per state | `data/raw/` |
| State x Fuel reports filtered to cars, 2021–2025 (`vahan_state_fuel_cars_*`) | `data/raw/cars/` |
| BEE PDF (`bee_*.pdf`) | `data/raw/` |

Create a PostgreSQL database named `ev_intelligence`, then run from the project folder:

```bash
pip install -r requirements.txt
python src/combine_vahan.py
python src/parse_bee.py
python src/clean_bee.py
python src/add_history.py
python src/load_postgres.py
```

The Power BI report is `powerbi/EV_Intelligence.pbix`.