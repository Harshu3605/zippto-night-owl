"""Pack the cleaned star schema into small parquet files for the Streamlit app. Run after src/export_powerbi.py."""
import duckdb

con = duckdb.connect()
D = "powerbi/data/"
con.execute(f"""COPY (
  SELECT f.order_date, d.week_no::UTINYINT AS week, d.period, f.hour_ist::UTINYINT AS hour, h.day_night, h.hour_band,
         s.store_city AS city, f.store_id AS store, substr(f.customer_id, 2)::INT AS customer, c.experiment_group AS grp,
         f.gmv, f.refund_gmv AS refund, f.net_revenue, f.rider_cost AS rider, f.packaging_cost AS packaging,
         f.night_store_cost AS store_cost, f.on_time::UTINYINT AS on_time
  FROM '{D}fact_orders.csv' f JOIN '{D}dim_date.csv' d USING (order_date) JOIN '{D}dim_hour.csv' h USING (hour_ist)
  JOIN '{D}dim_store.csv' s USING (store_id) JOIN '{D}dim_customer.csv' c USING (customer_id)
  ORDER BY order_date, hour_ist, store_id) TO 'app_data/orders.parquet' (FORMAT parquet, COMPRESSION zstd)""")
con.execute(f"""COPY (SELECT substr(customer_id, 2)::INT AS customer, city, experiment_group AS grp FROM '{D}dim_customer.csv')
  TO 'app_data/customers.parquet' (FORMAT parquet, COMPRESSION zstd)""")
# Cancelled orders are not in the clean fact table. Only the chat page uses them, for counts and rates.
con.execute("ATTACH 'data/zippto.duckdb' AS z (READ_ONLY)")
con.execute(f"""COPY (
  SELECT o.created_ist::DATE AS order_date, d.week_no::UTINYINT AS week, d.period, h.hour_ist::UTINYINT AS hour, h.day_night, h.hour_band,
         o.city, o.store_id AS store, substr(o.customer_id, 2)::INT AS customer, c.experiment_group AS grp
  FROM z.orders_dedup o JOIN '{D}dim_date.csv' d ON d.order_date = o.created_ist::DATE JOIN '{D}dim_hour.csv' h ON h.hour_ist = hour(o.created_ist)
  JOIN '{D}dim_customer.csv' c USING (customer_id)
  WHERE o.status = 'CANCELLED' AND NOT o.is_test ORDER BY o.created_ist, o.order_id) TO 'app_data/cancelled.parquet' (FORMAT parquet, COMPRESSION zstd)""")
print("cancelled", con.sql("SELECT count(*) FROM 'app_data/cancelled.parquet'").fetchall())
print(con.sql("SELECT (SELECT count(*) FROM 'app_data/orders.parquet'), (SELECT count(*) FROM 'app_data/customers.parquet')").fetchall())
