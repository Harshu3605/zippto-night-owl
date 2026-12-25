# Answer table

## Q1 Delivered orders after cleaning (16 weeks)

| delivered_orders |
|---|
| 316981 |

```sql
SELECT count(*) AS delivered_orders FROM orders_clean;
```

## Q2 Net GMV by city since launch

| rnk | city | gmv | refunds | net_gmv |
|---|---|---|---|---|
| 1 | Bengaluru | 32768928.7 | 645156.96 | 32123771.74 |
| 2 | Mumbai | 29750190.0 | 586162.51 | 29164027.49 |
| 3 | Gurugram | 17351666.92 | 334294.26 | 17017372.66 |
| 4 | Hyderabad | 17133019.82 | 317167.3 | 16815852.52 |

```sql
SELECT rank() OVER (ORDER BY sum(gmv - refund_gmv) DESC) AS rnk, city,
       round(sum(gmv), 2) AS gmv, round(sum(refund_gmv), 2) AS refunds,
       round(sum(gmv - refund_gmv), 2) AS net_gmv
FROM orders_clean WHERE since_launch GROUP BY city ORDER BY rnk;
```

## Q3 Night share of orders since launch

| night_orders | orders | night_share_pct |
|---|---|---|
| 29343 | 173726 | 16.89 |

```sql
SELECT count(*) FILTER (band = 'night') AS night_orders, count(*) AS orders,
       round(100.0 * count(*) FILTER (band = 'night') / count(*), 2) AS night_share_pct
FROM orders_clean WHERE since_launch;
```

## Q4 Average order value since launch

| band | aov |
|---|---|
| day | 575.3 |
| night | 475.08 |

```sql
SELECT band, round(avg(gmv), 2) AS aov FROM orders_clean WHERE since_launch GROUP BY band ORDER BY band;
```

## Q5 On-time % since launch

| band | on_time_pct |
|---|---|
| day | 66.58 |
| night | 80.31 |

```sql
SELECT band, round(100.0 * avg(on_time::INT), 2) AS on_time_pct
FROM orders_clean WHERE since_launch GROUP BY band ORDER BY band;
```

## Q6 Contribution margin per order since launch

| band | orders | net_revenue | rider | packaging | night_store | cm_per_order |
|---|---|---|---|---|---|---|
| day | 144383 | 138.99 | 34.81 | 7.0 | 0.0 | 97.17 |
| night | 29343 | 113.71 | 58.0 | 7.0 | 70.23 | -21.52 |

```sql
WITH o AS (SELECT band, count(*) AS n, sum(net_revenue) AS rev, sum(rider_cost) AS rider, sum(packaging_cost) AS pack
           FROM orders_clean WHERE since_launch GROUP BY band),
     s AS (SELECT 'night' AS band, sum(store_cost) AS store FROM store_nights)
SELECT band, n AS orders, round(rev / n, 2) AS net_revenue, round(rider / n, 2) AS rider,
       round(pack / n, 2) AS packaging, round(coalesce(store, 0) / n, 2) AS night_store,
       round((rev - rider - pack - coalesce(store, 0)) / n, 2) AS cm_per_order
FROM o LEFT JOIN s USING (band) ORDER BY band;
```

## Q7 Contribution margin per night order by city

| city | night_orders | cm_before_store | night_store | cm_per_night_order |
|---|---|---|---|---|
| Hyderabad | 5061 | 49.65 | 101.8 | -52.14 |
| Gurugram | 5239 | 47.68 | 98.34 | -50.65 |
| Mumbai | 8973 | 48.01 | 57.42 | -9.41 |
| Bengaluru | 10070 | 49.39 | 51.16 | -1.77 |

```sql
WITH o AS (SELECT city, count(*) AS n, sum(net_revenue - rider_cost - packaging_cost) AS cm
           FROM orders_clean WHERE since_launch AND band = 'night' GROUP BY city),
     s AS (SELECT city, sum(store_cost) AS store FROM store_nights GROUP BY city)
SELECT city, n AS night_orders, round(cm / n, 2) AS cm_before_store, round(store / n, 2) AS night_store,
       round((cm - store) / n, 2) AS cm_per_night_order
FROM o JOIN s USING (city) ORDER BY cm_per_night_order;
```

## Q8 Night repeat rate since launch

| night_customers | repeaters | repeat_rate_pct |
|---|---|---|
| 8968 | 7687 | 85.72 |

```sql
WITH c AS (SELECT customer_id, count(*) AS n FROM orders_clean
           WHERE since_launch AND band = 'night' GROUP BY 1)
SELECT count(*) AS night_customers, count(*) FILTER (n >= 2) AS repeaters,
       round(100.0 * count(*) FILTER (n >= 2) / count(*), 2) AS repeat_rate_pct FROM c;
```

## Q9 Refund rate since launch

| band | refund_rate_pct |
|---|---|
| day | 1.81 |
| night | 2.72 |

```sql
SELECT band, round(100.0 * sum(refund_gmv) / sum(gmv), 2) AS refund_rate_pct
FROM orders_clean WHERE since_launch GROUP BY band ORDER BY band;
```

## Q10 Duplicate order rows removed

| raw_rows | unique_rows | duplicates_removed |
|---|---|---|
| 340249 | 336547 | 3702 |

```sql
SELECT count(*) AS raw_rows, count(DISTINCT order_id) AS unique_rows,
       count(*) - count(DISTINCT order_id) AS duplicates_removed FROM raw_orders;
```

## Q11 Raw rows stamped in UTC

| utc_rows |
|---|
| 102224 |

```sql
SELECT count(*) AS utc_rows FROM raw_orders WHERE created_at LIKE '%Z';
```

## Q12 Night orders per assigned user, by experiment group

| grp | users | night_orders | night_orders_per_user | lift_vs_control_pct |
|---|---|---|---|---|
| control | 20902 | 13589 | 0.6501 | 0.0 |
| free_delivery | 21098 | 15754 | 0.7467 | 14.85 |

```sql
WITH u AS (SELECT e.experiment_group AS grp, e.customer_id, count(o.order_id) AS n
           FROM experiment e LEFT JOIN orders_clean o
             ON o.customer_id = e.customer_id AND o.since_launch AND o.band = 'night'
           GROUP BY 1, 2),
     g AS (SELECT grp, count(*) AS users, sum(n) AS orders, avg(n) AS per_user FROM u GROUP BY grp)
SELECT grp, users, orders::INT AS night_orders, round(per_user, 4) AS night_orders_per_user,
       round(100 * (per_user / (SELECT per_user FROM g WHERE grp = 'control') - 1), 2) AS lift_vs_control_pct
FROM g ORDER BY grp;
```
