-- Zippto Night Owl: raw CSVs -> clean tables (DuckDB). Run from the repo root.

CREATE OR REPLACE TABLE raw_orders AS
SELECT row_number() OVER () AS rn, *
FROM read_csv('data/raw/orders.csv', header = true, all_varchar = true);

CREATE OR REPLACE TABLE stores     AS SELECT * FROM read_csv('data/raw/stores.csv', header = true);
CREATE OR REPLACE TABLE customers  AS SELECT * FROM read_csv('data/raw/customers.csv', header = true);
CREATE OR REPLACE TABLE experiment AS SELECT * FROM read_csv('data/raw/experiment_assignment.csv', header = true);
CREATE OR REPLACE TABLE rider_cost AS SELECT * FROM read_csv('data/raw/cost_rider_by_hour.csv', header = true);
CREATE OR REPLACE TABLE costs      AS SELECT * FROM read_json('data/raw/cost_sheet.json');

-- 1. Types, IST timestamps, canonical city.
-- legacy_pos rows are ISO strings ending in Z (UTC): add 5h30m. app rows are already IST.
CREATE OR REPLACE TABLE orders_typed AS
SELECT
  rn, order_id, replace(order_id, '-R', '') AS parent_order_id,
  customer_id, store_id, rider_id, source_system, status,
  city AS city_raw,
  CASE lower(trim(city))
    WHEN 'bengaluru' THEN 'Bengaluru' WHEN 'bangalore' THEN 'Bengaluru' WHEN 'blr' THEN 'Bengaluru'
    WHEN 'mumbai'    THEN 'Mumbai'    WHEN 'bombay'    THEN 'Mumbai'
    WHEN 'gurugram'  THEN 'Gurugram'  WHEN 'gurgaon'   THEN 'Gurugram'
    WHEN 'hyderabad' THEN 'Hyderabad' WHEN 'hyd'       THEN 'Hyderabad'
  END AS city,
  created_at AS created_at_raw,
  created_at LIKE '%Z' AS was_utc,
  CASE WHEN created_at LIKE '%Z'
       THEN replace(replace(created_at, 'T', ' '), 'Z', '')::TIMESTAMP + INTERVAL 330 MINUTE
       ELSE created_at::TIMESTAMP END AS created_ist,
  gmv::DOUBLE AS gmv, discount::DOUBLE AS discount, delivery_fee::DOUBLE AS delivery_fee,
  promo_code, promised_minutes::DOUBLE AS promised_minutes,
  delivered_minutes::DOUBLE AS delivered_minutes, is_test::BOOLEAN AS is_test
FROM raw_orders;

-- 2. One row per order_id. Copies agree on everything except city spelling and timestamp format.
CREATE OR REPLACE TABLE orders_dedup AS
SELECT * FROM orders_typed QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY rn) = 1;

-- 3. Refunds, one row per original order. They are stamped 6h after the order,
--    so they take the ORIGINAL order's time, not their own.
CREATE OR REPLACE TABLE refunds AS
SELECT parent_order_id AS order_id, -sum(gmv) AS refund_gmv
FROM orders_dedup WHERE status = 'REFUNDED' AND NOT is_test GROUP BY 1;

-- 4. Fact table: delivered, non-test, deduplicated.
CREATE OR REPLACE TABLE orders_clean AS
SELECT
  o.order_id, o.customer_id, o.store_id, o.rider_id, o.city, o.created_ist,
  o.created_ist::DATE AS order_date, hour(o.created_ist) AS hour_ist,
  date_diff('day', DATE '2026-08-03', o.created_ist::DATE) // 7 + 1 AS week_no,
  CASE WHEN hour(o.created_ist) < 4 THEN 'night' ELSE 'day' END AS band,
  o.created_ist >= TIMESTAMP '2026-09-28 00:00:00' AS since_launch,
  e.experiment_group, o.gmv, o.discount, o.delivery_fee, o.promo_code,
  coalesce(r.refund_gmv, 0) AS refund_gmv,
  o.promised_minutes, o.delivered_minutes,
  o.delivered_minutes <= o.promised_minutes AS on_time,
  c.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
  rc.rider_cost_per_order AS rider_cost, c.packaging_cost_per_order AS packaging_cost
FROM orders_dedup o
CROSS JOIN costs c
JOIN rider_cost rc ON rc.hour = hour(o.created_ist)
LEFT JOIN refunds r USING (order_id)
LEFT JOIN experiment e USING (customer_id)
WHERE o.status = 'DELIVERED' AND NOT o.is_test;

-- 5. Fixed night cost: every night-enabled store x every night since launch, orders or not.
CREATE OR REPLACE TABLE store_nights AS
SELECT s.store_id, s.city, n.night_date::DATE AS night_date,
       date_diff('day', DATE '2026-08-03', n.night_date::DATE) // 7 + 1 AS week_no,
       c.night_store_cost_per_store_per_night_inr AS store_cost,
       (SELECT count(*) FROM orders_clean o
        WHERE o.store_id = s.store_id AND o.order_date = n.night_date::DATE AND o.band = 'night') AS night_orders
FROM stores s CROSS JOIN costs c
CROSS JOIN generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL 1 DAY) n(night_date)
WHERE s.night_enabled;
