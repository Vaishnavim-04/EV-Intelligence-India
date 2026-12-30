-- Rebuild the analytics tables from staging. Safe to run again.
DROP VIEW IF EXISTS analytics.v_state_supply;
DROP TABLE IF EXISTS analytics.fact_registration, analytics.fact_car_history,
    analytics.fact_connector, analytics.dim_state, analytics.dim_vehicle_class,
    analytics.dim_fuel;

CREATE TABLE analytics.dim_state (
    state_id    int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    state_name  text NOT NULL UNIQUE
);
INSERT INTO analytics.dim_state (state_name)
SELECT state FROM staging.car_history
UNION SELECT state FROM staging.registrations
UNION SELECT state FROM staging.connectors
ORDER BY 1;

CREATE TABLE analytics.dim_vehicle_class (
    class_id    int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    class_name  text NOT NULL UNIQUE,
    segment     text NOT NULL
);
INSERT INTO analytics.dim_vehicle_class (class_name, segment)
SELECT DISTINCT vehicle_class, segment FROM staging.registrations;

CREATE TABLE analytics.dim_fuel (
    fuel_id     int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fuel_name   text NOT NULL UNIQUE,
    is_bev      boolean NOT NULL
);
INSERT INTO analytics.dim_fuel (fuel_name, is_bev)
SELECT DISTINCT fuel, is_bev FROM staging.registrations;

-- Grain: one state, year, vehicle class and fuel
CREATE TABLE analytics.fact_registration (
    state_id       int NOT NULL REFERENCES analytics.dim_state,
    year           int NOT NULL,
    class_id       int NOT NULL REFERENCES analytics.dim_vehicle_class,
    fuel_id        int NOT NULL REFERENCES analytics.dim_fuel,
    registrations  int NOT NULL CHECK (registrations >= 0),
    PRIMARY KEY (state_id, year, class_id, fuel_id)
);
INSERT INTO analytics.fact_registration
SELECT s.state_id, r.year, c.class_id, f.fuel_id, r.registrations
FROM staging.registrations r
JOIN analytics.dim_state s ON s.state_name = r.state
JOIN analytics.dim_vehicle_class c ON c.class_name = r.vehicle_class
JOIN analytics.dim_fuel f ON f.fuel_name = r.fuel;

-- Grain: one state and year (cars and cabs only). Never add to fact_registration.
CREATE TABLE analytics.fact_car_history (
    state_id  int NOT NULL REFERENCES analytics.dim_state,
    year      int NOT NULL,
    ev_cars   int NOT NULL CHECK (ev_cars >= 0),
    all_cars  int NOT NULL,
    CHECK (ev_cars <= all_cars),
    PRIMARY KEY (state_id, year)
);
INSERT INTO analytics.fact_car_history
SELECT s.state_id, h.year, h.ev_cars, h.all_cars
FROM staging.car_history h
JOIN analytics.dim_state s ON s.state_name = h.state;

-- Grain: one row of the BEE list (not one station)
CREATE TABLE analytics.fact_connector (
    row_id           int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    state_id         int NOT NULL REFERENCES analytics.dim_state,
    pdf_page         int NOT NULL,
    cpo_name         text,
    district         text,
    latitude         text,
    longitude        text,
    connector_group  text NOT NULL,
    connector_kw     text,
    connector_count  int NOT NULL CHECK (connector_count > 0),
    dc25             int NOT NULL,
    dc50             int NOT NULL,
    repeat_row       boolean NOT NULL,
    bad_coordinates  boolean NOT NULL,
    CHECK (dc50 <= dc25 AND dc25 <= connector_count)
);
INSERT INTO analytics.fact_connector (state_id, pdf_page, cpo_name, district, latitude,
    longitude, connector_group, connector_kw, connector_count, dc25, dc50,
    repeat_row, bad_coordinates)
SELECT s.state_id, c.page, c.cpo_name, c.district, c.latitude::text, c.longitude::text,
    c."group", c.connector_kw::text, c.connector_count, c.dc25, c.dc50,
    c.repeat_row, c.bad_coordinates
FROM staging.connectors c
JOIN analytics.dim_state s ON s.state_name = c.state;

CREATE INDEX ix_connector_state ON analytics.fact_connector (state_id);

-- Pre-aggregate each fact to one row per state BEFORE joining
CREATE VIEW analytics.v_state_supply AS
WITH demand AS (
    SELECT state_id, SUM(ev_cars) AS ev_cars_2021_2025
    FROM analytics.fact_car_history
    GROUP BY state_id
), supply AS (
    SELECT state_id,
           SUM(dc50) AS dc50_all,
           SUM(dc50) FILTER (WHERE NOT repeat_row) AS dc50_no_repeats
    FROM analytics.fact_connector
    GROUP BY state_id
)
SELECT s.state_name, d.ev_cars_2021_2025, p.dc50_all, p.dc50_no_repeats,
       ROUND(d.ev_cars_2021_2025::numeric / NULLIF(p.dc50_all, 0), 1) AS cars_per_dc50,
       ROUND(d.ev_cars_2021_2025::numeric / NULLIF(p.dc50_no_repeats, 0), 1)
           AS cars_per_dc50_no_repeats
FROM demand d
JOIN supply p USING (state_id)
JOIN analytics.dim_state s USING (state_id)
WHERE d.state_id IN (SELECT state_id FROM analytics.fact_registration);