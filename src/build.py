"""Build the clean database, log row counts, and write the answer table."""
import re
import duckdb

con = duckdb.connect("data/zippto.duckdb")
con.execute(open("sql/01_clean.sql", encoding="utf8").read())
one = lambda q: con.sql(q).fetchall()[0][0]

assert one("SELECT count(*) FROM orders_dedup WHERE city IS NULL") == 0
assert one("SELECT count(*) FROM orders_clean") == one("SELECT count(DISTINCT order_id) FROM orders_clean")
assert one("SELECT count(*) FROM orders_dedup WHERE status='DELIVERED' AND NOT is_test") == one("SELECT count(*) FROM orders_clean")
assert one("SELECT count(*) FROM refunds LEFT JOIN orders_clean USING(order_id) WHERE orders_clean.order_id IS NULL") == 0

print("## Row waterfall")
for label, q in {
    "raw rows": "SELECT count(*) FROM raw_orders",
    "after dedup": "SELECT count(*) FROM orders_dedup",
    "after test orders removed": "SELECT count(*) FROM orders_dedup WHERE NOT is_test",
    "after refund rows moved out": "SELECT count(*) FROM orders_dedup WHERE NOT is_test AND status<>'REFUNDED'",
    "after cancelled removed (clean)": "SELECT count(*) FROM orders_clean",
    "raw rows, non-canonical city": "SELECT count(*) FROM orders_typed WHERE city_raw<>city",
    "store-nights / empty": "SELECT count(*)||' / '||sum((night_orders=0)::INT) FROM store_nights",
}.items():
    print(f"{label}: {one(q)}")

out = ["# Answer table\n"]
for name, sql in re.findall(r"-- name: (.+?)\n(.+?;)", open("sql/02_questions.sql", encoding="utf8").read(), re.S):
    df = con.sql(sql).df()
    print(f"\n## {name}\n{df.to_string(index=False)}")
    rows = ["| " + " | ".join(df.columns) + " |", "|" + "---|" * len(df.columns)]
    rows += ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    out.append(f"## {name}\n\n" + "\n".join(rows) + f"\n\n```sql\n{sql}\n```\n")
open("output/answer_table.md", "w", encoding="utf8").write("\n".join(out))
