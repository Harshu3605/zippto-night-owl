import duckdb
c=duckdb.connect()
c.sql("""CREATE TABLE r AS SELECT row_number() OVER () rn,*, CASE WHEN created_at LIKE '%Z' THEN replace(replace(created_at,'T',' '),'Z','')::TIMESTAMP+INTERVAL 330 MINUTE ELSE created_at::TIMESTAMP END ist,
 replace(order_id,'-R','') pid, gmv::DOUBLE g, discount::DOUBLE dsc FROM read_csv('data/raw/orders.csv',all_varchar=true)""")
c.sql("CREATE TABLE u AS SELECT DISTINCT ON(order_id) * FROM r ORDER BY order_id,rn")
def s(t,q): print('\n##',t); print(c.sql(q).df().to_string(index=False))
s('order_id with >1 status','SELECT count(*) FROM (SELECT order_id FROM r GROUP BY 1 HAVING count(DISTINCT status)>1)')
s('dup instants differ after IST / other cols differ','''SELECT count(*) dup_ids, sum(k-1) extra, sum((i>1)::INT) inst, sum((o>1)::INT) other FROM (SELECT order_id,count(*) k,count(DISTINCT ist) i,
 count(DISTINCT (customer_id,store_id,rider_id,gmv,discount,delivery_fee,coalesce(promo_code,''),coalesce(delivered_minutes,''),is_test,promised_minutes)) o FROM r GROUP BY 1 HAVING count(*)>1)''')
s('dups by test/status','SELECT is_test,status,count(*)-count(DISTINCT order_id) extra,count(DISTINCT order_id) uniq FROM r GROUP BY 1,2 ORDER BY 1,2')
s('utc rows','SELECT is_test,status,count(*) FROM r WHERE source_system=\'legacy_pos\' GROUP BY 1,2 ORDER BY 1,2')
s('refund parent','''SELECT p.status,p.is_test,count(*) n,sum((-f.g>p.g+0.01)::INT) over_parent,sum((abs(-f.g-p.g)<0.01)::INT) full_, min(-f.g/p.g) mn,max(-f.g/p.g) mx, sum((hour(p.ist)<4)::INT) parent_night, sum((hour(f.ist)<4)::INT) refund_night,
 min(f.ist-p.ist) lag0,max(f.ist-p.ist) lag1, sum((p.ist<'2026-09-28' AND f.ist>='2026-09-28')::INT) straddle FROM u f LEFT JOIN u p ON p.order_id=f.pid WHERE f.status='REFUNDED' GROUP BY 1,2''')
s('low gmv',"SELECT is_test,status,g,count(*) n FROM u WHERE g BETWEEN 0 AND 40 GROUP BY 1,2,3 ORDER BY n DESC LIMIT 8")
s('disc>gmv non-test',"SELECT promo_code,count(*) n,min(g),max(g),max(dsc) FROM u WHERE dsc>g AND status<>'REFUNDED' AND NOT is_test::BOOL GROUP BY 1")
s('gmv percentiles delivered',"SELECT quantile_cont(g,[0,.001,.01,.5,.99,.999,1]) q FROM u WHERE status='DELIVERED' AND NOT is_test::BOOL")
s('discount rule',"SELECT promo_code,hour(ist)<4 night,ist>='2026-09-28' post,count(*) n,min(dsc/g),max(dsc/g),max(dsc) FROM u WHERE promo_code IS NOT NULL AND status='DELIVERED' AND NOT is_test::BOOL AND g>5 GROUP BY 1,2,3")
s('customer city vs store city, order before signup',"SELECT sum((k.city<>s.city)::INT) city_mis, sum((k.signup_date::DATE>u.ist::DATE)::INT) pre_signup FROM u JOIN read_csv('data/raw/customers.csv') k USING(customer_id) JOIN read_csv('data/raw/stores.csv') s USING(store_id)")
s('store-nights with no delivered',"SELECT 16*56-count(DISTINCT (store_id,ist::DATE)) empty FROM u WHERE status='DELIVERED' AND NOT is_test::BOOL AND hour(ist)<4")
