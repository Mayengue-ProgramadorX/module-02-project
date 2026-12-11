# Employee Survey Data Pipeline

Cleans, analyzes and visualizes a messy employee survey.

## How to run

```bash
pip install -r requirements.txt
python main.py
```

Run it from the project folder. The input file is `data/messy_employee_survey.csv`.
The results are saved to `output/clean_data.csv` and `output/charts.png`.

## Cleaning decisions

- Duplicates: the first row of each `employee_id` is kept. Some repeated IDs belong
  to different names, so in a real project this should be checked with the data owner.
- Invalid values (salary <= 0, experience outside 0-50, satisfaction outside 1-10)
  are treated as missing.
- Missing salary: department median. Missing experience and satisfaction: overall median.
- Missing comments: "No comment".
- Dates: `-` dates starting with the day are read as day-month-year, and `/` dates
  as month/day/year. This is an assumption for ambiguous dates.
- Estimated salaries and experience are flagged and left out of the correlation.