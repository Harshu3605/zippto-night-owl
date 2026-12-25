"""Pack the cleaned star schema into two small parquet files for the Streamlit app."""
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
print(con.sql("SELECT (SELECT count(*) FROM 'app_data/orders.parquet'), (SELECT count(*) FROM 'app_data/customers.parquet')").fetchall())
