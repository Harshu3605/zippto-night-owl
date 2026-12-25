# Zippto Night Owl

Does midnight-to-4 AM delivery burn cash or build a habit? Analysis of about 340,000 raw orders over 16 weeks.

**Live dashboard:** https://zippto-night-owl-harshu3605.streamlit.app

| What | Where |
|---|---|
| Report: CFO memo, analysis and AI judgment (PDF) | [report/Zippto_Night_Owl_Report.pdf](report/Zippto_Night_Owl_Report.pdf) |
| Answers to the 12 questions, with queries | [output/answer_table.md](output/answer_table.md) |
| Cleaning SQL | [sql/01_clean.sql](sql/01_clean.sql) |
| Question SQL | [sql/02_questions.sql](sql/02_questions.sql) |
| Independent pandas check | [src/verify.py](src/verify.py) |
| Streamlit dashboard | [streamlit_app.py](streamlit_app.py), metrics in [metrics.py](metrics.py) |
| Bonus: day orders and 4-week forecast | [bonus.py](bonus.py) |
| Bonus: ask-the-data chat (rules, no AI model) | [ask.py](ask.py) |
| Power BI project | [powerbi/ZipptoNightOwl.pbip](powerbi/ZipptoNightOwl.pbip) |

## Run the dashboard

```
pip install -r requirements.txt
streamlit run streamlit_app.py
```

## Rebuild everything from the raw data

```
pip install -r requirements.txt duckdb scipy pytest
python src/build.py
python src/export_powerbi.py
python src/export_streamlit.py
python src/build_report.py
python -m pytest tests
```

For Power BI, set the `DataFolder` parameter to the full path of `powerbi/data/` on your machine, ending with a backslash.
