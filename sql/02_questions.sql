-- name: Q1 Delivered orders after cleaning (16 weeks)
SELECT count(*) AS delivered_orders FROM orders_clean;

-- name: Q2 Net GMV by city since launch
SELECT rank() OVER (ORDER BY sum(gmv - refund_gmv) DESC) AS rnk, city,
       round(sum(gmv), 2) AS gmv, round(sum(refund_gmv), 2) AS refunds,
       round(sum(gmv - refund_gmv), 2) AS net_gmv
FROM orders_clean WHERE since_launch GROUP BY city ORDER BY rnk;

-- name: Q3 Night share of orders since launch
SELECT count(*) FILTER (band = 'night') AS night_orders, count(*) AS orders,
       round(100.0 * count(*) FILTER (band = 'night') / count(*), 2) AS night_share_pct
FROM orders_clean WHERE since_launch;

-- name: Q4 Average order value since launch
SELECT band, round(avg(gmv), 2) AS aov FROM orders_clean WHERE since_launch GROUP BY band ORDER BY band;

-- name: Q5 On-time % since launch
SELECT band, round(100.0 * avg(on_time::INT), 2) AS on_time_pct
FROM orders_clean WHERE since_launch GROUP BY band ORDER BY band;

-- name: Q6 Contribution margin per order since launch
WITH o AS (SELECT band, count(*) AS n, sum(net_revenue) AS rev, sum(rider_cost) AS rider, sum(packaging_cost) AS pack
           FROM orders_clean WHERE since_launch GROUP BY band),
     s AS (SELECT 'night' AS band, sum(store_cost) AS store FROM store_nights)
SELECT band, n AS orders, round(rev / n, 2) AS net_revenue, round(rider / n, 2) AS rider,
       round(pack / n, 2) AS packaging, round(coalesce(store, 0) / n, 2) AS night_store,
       round((rev - rider - pack - coalesce(store, 0)) / n, 2) AS cm_per_order
FROM o LEFT JOIN s USING (band) ORDER BY band;

-- name: Q7 Contribution margin per night order by city
WITH o AS (SELECT city, count(*) AS n, sum(net_revenue - rider_cost - packaging_cost) AS cm
           FROM orders_clean WHERE since_launch AND band = 'night' GROUP BY city),
     s AS (SELECT city, sum(store_cost) AS store FROM store_nights GROUP BY city)
SELECT city, n AS night_orders, round(cm / n, 2) AS cm_before_store, round(store / n, 2) AS night_store,
       round((cm - store) / n, 2) AS cm_per_night_order
FROM o JOIN s USING (city) ORDER BY cm_per_night_order;

-- name: Q8 Night repeat rate since launch
WITH c AS (SELECT customer_id, count(*) AS n FROM orders_clean
           WHERE since_launch AND band = 'night' GROUP BY 1)
SELECT count(*) AS night_customers, count(*) FILTER (n >= 2) AS repeaters,
       round(100.0 * count(*) FILTER (n >= 2) / count(*), 2) AS repeat_rate_pct FROM c;

-- name: Q9 Refund rate since launch
SELECT band, round(100.0 * sum(refund_gmv) / sum(gmv), 2) AS refund_rate_pct
FROM orders_clean WHERE since_launch GROUP BY band ORDER BY band;

-- name: Q10 Duplicate order rows removed
SELECT count(*) AS raw_rows, count(DISTINCT order_id) AS unique_rows,
       count(*) - count(DISTINCT order_id) AS duplicates_removed FROM raw_orders;

-- name: Q11 Raw rows stamped in UTC
SELECT count(*) AS utc_rows FROM raw_orders WHERE created_at LIKE '%Z';

-- name: Q12 Night orders per assigned user, by experiment group
WITH u AS (SELECT e.experiment_group AS grp, e.customer_id, count(o.order_id) AS n
           FROM experiment e LEFT JOIN orders_clean o
             ON o.customer_id = e.customer_id AND o.since_launch AND o.band = 'night'
           GROUP BY 1, 2),
     g AS (SELECT grp, count(*) AS users, sum(n) AS orders, avg(n) AS per_user FROM u GROUP BY grp)
SELECT grp, users, orders::INT AS night_orders, round(per_user, 4) AS night_orders_per_user,
       round(100 * (per_user / (SELECT per_user FROM g WHERE grp = 'control') - 1), 2) AS lift_vs_control_pct
FROM g ORDER BY grp;
