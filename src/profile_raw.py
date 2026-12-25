"""Profile the raw files before deciding any cleaning rule."""
import duckdb

con = duckdb.connect()
con.sql("SET preserve_insertion_order=true")
con.sql("CREATE TABLE raw AS SELECT row_number() OVER () AS rn, * FROM read_csv('data/raw/orders.csv', all_varchar=true, header=true)")
for t in ("customers", "stores", "riders", "experiment_assignment"):
    con.sql(f"CREATE TABLE {t} AS SELECT * FROM read_csv('data/raw/{t}.csv', all_varchar=true, header=true)")


def show(title, q):
    print(f"\n## {title}")
    print(con.sql(q).df().to_string(index=False, max_rows=60))


show("nulls / distinct", "SELECT column_name, approx_unique, null_percentage, min, max FROM (SUMMARIZE raw)")
show("source x timestamp format", """SELECT source_system, regexp_replace(created_at,'[0-9]','9','g') fmt, count(*) n,
     min(created_at) mn, max(created_at) mx FROM raw GROUP BY 1,2 ORDER BY 3 DESC""")
show("status x sign", "SELECT status, sign(gmv::DOUBLE) s, count(*) n, sum(gmv::DOUBLE) gmv, sum(discount::DOUBLE) disc, sum(delivery_fee::DOUBLE) fee, count(delivered_minutes) dm FROM raw GROUP BY 1,2 ORDER BY 1,2")
show("city", "SELECT city, count(*) n FROM raw GROUP BY 1 ORDER BY 2 DESC")
show("is_test", "SELECT is_test, status, count(*) n FROM raw GROUP BY 1,2 ORDER BY 1,2")
show("test-like ids", "SELECT regexp_replace(order_id,'[0-9]+','#') o, regexp_replace(customer_id,'[0-9]+','#') c, is_test, status, count(*) n FROM raw GROUP BY 1,2,3,4 ORDER BY 5 DESC")
show("full-row duplicates", """SELECT status, count(*) - count(DISTINCT (order_id,customer_id,store_id,rider_id,city,created_at,source_system,
     gmv,discount,delivery_fee,promo_code,promised_minutes,delivered_minutes,is_test)) extra FROM raw GROUP BY 1""")
show("order_id+status repeats", "SELECT status, k, count(*) ids FROM (SELECT status, order_id, count(*) k FROM raw GROUP BY 1,2) GROUP BY 1,2 ORDER BY 1,2")
show("columns that differ inside repeats", """SELECT status, count(*) ids, sum((a>1)::INT) created_at, sum((b>1)::INT) src, sum((c>1)::INT) city, sum((d>1)::INT) gmv,
     sum((e>1)::INT) deliv, sum((f>1)::INT) test, sum((g>1)::INT) cust FROM (SELECT status, order_id, count(*) k, count(DISTINCT created_at) a,
     count(DISTINCT source_system) b, count(DISTINCT city) c, count(DISTINCT gmv) d, count(DISTINCT delivered_minutes) e, count(DISTINCT is_test) f,
     count(DISTINCT customer_id) g FROM raw GROUP BY 1,2 HAVING count(*)>1) GROUP BY 1""")
show("sample repeats", "SELECT * FROM raw WHERE (order_id,status) IN (SELECT (order_id,status) FROM raw GROUP BY order_id,status HAVING count(*)>1 ORDER BY order_id LIMIT 4) ORDER BY order_id, rn")
show("sample refunds", "SELECT * FROM raw WHERE order_id IN (SELECT order_id FROM raw WHERE status='REFUNDED' ORDER BY order_id LIMIT 4) ORDER BY order_id, rn")
show("same content, different order_id", """SELECT count(*) grp, sum(k-1) extra FROM (SELECT count(DISTINCT order_id) k FROM raw WHERE status='DELIVERED'
     GROUP BY customer_id, store_id, created_at, gmv HAVING count(DISTINCT order_id)>1)""")
show("numeric ranges", """SELECT status, min(gmv::DOUBLE) g0, median(gmv::DOUBLE) g50, max(gmv::DOUBLE) g1, max(discount::DOUBLE) d1, sum((discount::DOUBLE>gmv::DOUBLE)::INT) disc_gt_gmv,
     min(delivered_minutes::DOUBLE) m0, max(delivered_minutes::DOUBLE) m1, count(DISTINCT promised_minutes) p FROM raw GROUP BY 1""")
show("fee / promo / promised values", "SELECT delivery_fee, promised_minutes, count(*) n FROM raw GROUP BY 1,2 ORDER BY 3 DESC")
show("promo", "SELECT promo_code, count(*) n, avg(discount::DOUBLE) d, avg(discount::DOUBLE/gmv::DOUBLE) pct FROM raw GROUP BY 1 ORDER BY 2 DESC")
show("orphans", """SELECT sum((c.customer_id IS NULL)::INT) no_cust, sum((s.store_id IS NULL)::INT) no_store, sum((r.rider_id IS NULL)::INT) no_rider,
     sum((e.customer_id IS NULL)::INT) no_exp FROM raw o LEFT JOIN customers c USING(customer_id) LEFT JOIN stores s USING(store_id)
     LEFT JOIN riders r USING(rider_id) LEFT JOIN experiment_assignment e USING(customer_id)""")
show("refund linkage", """SELECT count(*) refunds, sum((d.order_id IS NULL)::INT) no_delivered_parent, sum((d.gmv::DOUBLE = -f.gmv::DOUBLE)::INT) full_refund,
     sum((d.created_at=f.created_at)::INT) same_ts, sum((d.source_system=f.source_system)::INT) same_src
     FROM (SELECT DISTINCT * EXCLUDE rn FROM raw WHERE status='REFUNDED') f
     LEFT JOIN (SELECT DISTINCT ON(order_id) * FROM raw WHERE status='DELIVERED') d USING(order_id)""")
show("experiment", "SELECT experiment_group, assigned_at, count(*) n, count(DISTINCT customer_id) ids FROM experiment_assignment GROUP BY 1,2 ORDER BY 3 DESC LIMIT 20")
show("dims", "SELECT (SELECT count(DISTINCT customer_id) FROM customers) cust, (SELECT count(DISTINCT city) FROM customers) ccity, (SELECT string_agg(DISTINCT city, ',') FROM stores) scity, (SELECT min(signup_date)||' '||max(signup_date) FROM customers) signup")

con.sql("""CREATE TABLE d AS SELECT *, CASE WHEN created_at LIKE '%Z' THEN replace(replace(created_at,'T',' '),'Z','')::TIMESTAMP + INTERVAL 330 MINUTE
   ELSE replace(created_at,'T',' ')::TIMESTAMP END ist FROM (SELECT DISTINCT ON (order_id,status) * FROM raw)""")
show("hour profile after Z -> IST", "SELECT source_system, " + ",".join(f"sum((hour(ist)={h})::INT) h{h}" for h in range(24)) + " FROM d WHERE status='DELIVERED' GROUP BY 1")
show("night by week", "SELECT date_diff('day', DATE '2026-08-03', ist::DATE)//7+1 wk, count(*) n, sum((hour(ist)<4)::INT) night, min(ist) mn, max(ist) mx FROM d WHERE status='DELIVERED' GROUP BY 1 ORDER BY 1")
show("night at non-night stores / fee by group", """SELECT s.night_enabled, e.experiment_group, hour(ist)<4 night, ist>='2026-09-28' post, d.delivery_fee, count(*) n FROM d JOIN stores s USING(store_id)
     JOIN experiment_assignment e USING(customer_id) WHERE status='DELIVERED' GROUP BY ALL ORDER BY ALL""")
show("store city vs order city vs cust city", """SELECT sum((lower(left(trim(d.city),3))<>lower(left(s.city,3)))::INT) order_vs_store, sum((c.city<>s.city)::INT) cust_vs_store
     FROM d JOIN stores s USING(store_id) JOIN customers c USING(customer_id)""")
