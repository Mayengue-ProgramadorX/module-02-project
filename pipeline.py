"""Data processing pipeline for the messy employee survey."""

import os

import matplotlib
matplotlib.use("Agg")  # save charts to a file without opening a window
import matplotlib.pyplot as plt
import pandas as pd


class DataPipeline:
    """A reusable data processing pipeline."""

    # Maps each spelling variation (in lowercase) to one standard name
    DEPARTMENT_MAP = {
        "engineering": "Engineering", "eng": "Engineering",
        "marketing": "Marketing", "mktg": "Marketing",
        "finance": "Finance", "fin": "Finance",
        "hr": "HR", "h.r.": "HR", "human resources": "HR",
        "sales": "Sales",
    }

    OFFICE_MAP = {
        "new york": "New York", "nyc": "New York",
        "seattle": "Seattle", "sea": "Seattle",
        "chicago": "Chicago", "chi": "Chicago",
        "austin": "Austin", "atx": "Austin", "austin, tx": "Austin",
        "remote": "Remote", "work from home": "Remote",
    }

    # The three date formats found in the dataset
    DATE_FORMATS = ["%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y"]

    REQUIRED_COLUMNS = [
        "employee_id", "name", "department", "office_location", "salary",
        "years_experience", "satisfaction_score", "survey_date", "comments",
    ]

    def __init__(self, filepath):
        """Load the raw data from a CSV file."""
        self.filepath = filepath  # save the CSV path
        self.df = None  # data to be cleaned
        self.raw_df = None  # untouched copy of the original data
        self.stats = {}  # numbers used in the cleaning summary

        try:
            data = pd.read_csv(filepath)

            # Stop early if the file does not have the columns we need
            missing = set(self.REQUIRED_COLUMNS) - set(data.columns)
            if missing:
                print(f"Error: missing columns: {sorted(missing)}")
                return

            self.df = data
            self.raw_df = data.copy()
            print(f"Loaded {len(self.df)} rows from {filepath}")

        except FileNotFoundError:
            print(f"Error: file not found: {filepath}")
        except pd.errors.EmptyDataError:
            print(f"Error: file is empty: {filepath}")
        except (pd.errors.ParserError, UnicodeDecodeError, OSError) as error:
            print(f"Error: could not read the CSV: {error}")

    #Cleaning
    def clean(self):
        """Run all cleaning steps. Returns self for chaining."""
        if self.df is None:
            print("No data to clean")
            return self

        # Always start from the raw data, so running twice gives the same result
        self.df = self.raw_df.copy()
        self.stats = {"missing_filled": 0, "invalid_fixed": 0}

        self._remove_duplicates()
        self._standardize_text()
        self._normalize_column("department", self.DEPARTMENT_MAP)
        self._normalize_column("office_location", self.OFFICE_MAP)
        self._convert_salary()
        self._convert_numbers()
        self._convert_dates()
        self._remove_invalid_values()
        self._handle_missing_values()
        self._print_summary()
        return self

    def _remove_duplicates(self):
        """Keep only the first row for each employee_id."""
        before = len(self.df)
        # The requirement defines a duplicate by employee_id only
        self.df = self.df.drop_duplicates(subset="employee_id", keep="first").copy()
        self.stats["duplicates_removed"] = before - len(self.df)

    ## @staticmethod: this method does not use self (no object data).
    # It only receives one value and returns it cleaned.
    @staticmethod
    def _clean_text(value):
        """Strip spaces and apply title case to one value."""
        if pd.isna(value):
            return value
        # split() + join also collapses repeated spaces
        return " ".join(str(value).split()).title()

    def _standardize_text(self):
        """Apply the same text cleaning to every text column."""
        for column in ["name", "department", "office_location"]:
            # map() applies one function to each value (functional pattern)
            self.df[column] = self.df[column].map(self._clean_text)

    def _normalize_column(self, column, mapping):
        """Map spelling variations to a standard name."""
        mapped = self.df[column].map(
            lambda value: mapping.get(str(value).lower()), na_action="ignore"
        )

        # Warn about values that are not in the dictionary
        unknown = self.df.loc[mapped.isna(), column].dropna().unique()
        if len(unknown) > 0:
            print(f"Unknown values in {column}: {list(unknown)}")

        # Keep the original value when there is no mapping
        self.df[column] = mapped.fillna(self.df[column]).fillna("Unknown")

    def _convert_salary(self):
        """Remove '$' and commas, then convert salary to a number."""
        text = self.df["salary"].astype(str).str.replace(r"[$,\s]", "", regex=True)
        # errors="coerce" turns bad values into NaN instead of crashing
        self.df["salary"] = pd.to_numeric(text, errors="coerce")

    def _convert_numbers(self):
        """Make sure the other numeric columns are really numeric."""
        for column in ["years_experience", "satisfaction_score"]:
            self.df[column] = pd.to_numeric(self.df[column], errors="coerce")

    def _convert_dates(self):
        """Parse the different date formats in survey_date."""
        raw = self.df["survey_date"]
        dates = pd.Series(pd.NaT, index=self.df.index, dtype="datetime64[ns]")

        # Each format only fills the dates that are still empty
        for date_format in self.DATE_FORMATS:
            parsed = pd.to_datetime(raw, format=date_format, errors="coerce")
            dates = dates.fillna(parsed)

        self.df["survey_date"] = dates
        self.stats["invalid_dates"] = int(dates.isna().sum())

    def _remove_invalid_values(self):
        """Replace impossible values with NaN so they are filled later."""
        rules = {
            "salary": lambda s: s <= 0,
            "years_experience": lambda s: (s < 0) | (s > 50),
            "satisfaction_score": lambda s: (s < 1) | (s > 10),
        }
        for column, is_invalid in rules.items():
            mask = is_invalid(self.df[column])
            self.stats["invalid_fixed"] += int(mask.sum())
            self.df[column] = self.df[column].mask(mask)

    def _handle_missing_values(self):
        """Fill missing values instead of dropping whole rows.

        salary: median of the department (pay depends on the department)
        years_experience and satisfaction_score: overall median
        comments: "No comment"
        survey_date: left empty, because we should not invent a date

        The median is used because extreme values affect it less than the mean.
        """
        # Remember which values are estimates, to leave them out of correlation
        self.df["salary_imputed"] = self.df["salary"].isna()
        self.df["experience_imputed"] = self.df["years_experience"].isna()

        for column in ["salary", "years_experience", "satisfaction_score"]:
            self.stats["missing_filled"] += int(self.df[column].isna().sum())

        department_median = self.df.groupby("department")["salary"].transform("median")
        self.df["salary"] = self.df["salary"].fillna(department_median)
        # Backup in case a whole department has no salary
        self.df["salary"] = self.df["salary"].fillna(self.df["salary"].median())

        for column in ["years_experience", "satisfaction_score"]:
            median = self.df[column].median()
            self.df[column] = self.df[column].fillna(round(median) if pd.notna(median) else 0)

        empty = self.df["comments"].isna()
        self.stats["missing_filled"] += int(empty.sum())
        self.df["comments"] = self.df["comments"].fillna("No comment")

    def _print_summary(self):
        """Print what the cleaning changed."""
        print(
            f"Removed {self.stats['duplicates_removed']} duplicates, "
            f"fixed {self.stats['missing_filled']} missing values "
            f"(including {self.stats['invalid_fixed']} invalid ones), "
            f"{self.stats['invalid_dates']} unreadable dates"
        )

    #Analysis
    def analyze(self):
        """Perform analysis and return a summary dictionary."""
        if self.df is None or self.df.empty:
            print("No data to analyze")
            return {}

        by_department = self.df.groupby("department")

        # Use only real values (not estimates) for the correlation
        real = self.df
        if "salary_imputed" in self.df:
            real = self.df[~self.df["salary_imputed"] & ~self.df["experience_imputed"]]

        # Correlation needs at least two employees
        correlation = None
        if len(real) > 1:
            correlation = round(float(real["years_experience"].corr(real["salary"])), 3)

        return {
            "avg_salary_by_department": by_department["salary"].mean().round(2).to_dict(),
            "avg_satisfaction_by_department":
                by_department["satisfaction_score"].mean().round(2).to_dict(),
            "headcount_by_office": self.df["office_location"].value_counts().to_dict(),
            "experience_salary_correlation": correlation,
            # Extra insight: compare satisfaction between offices
            "avg_satisfaction_by_office":
                self.df.groupby("office_location")["satisfaction_score"]
                .mean().round(2).to_dict(),
        }

    #Visualization and export 
    @staticmethod
    def _create_folder(path):
        """Create the output folder if it does not exist."""
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, exist_ok=True)

    def visualize(self, output_path="output/charts.png"):
        """Generate and save visualizations."""
        if self.df is None or self.df.empty:
            print("No data to visualize")
            return

        figure, (bar, hist) = plt.subplots(1, 2, figsize=(12, 5))

        # Bar chart: average salary by department
        averages = self.df.groupby("department")["salary"].mean().sort_values()
        bar.bar(averages.index, averages.values)
        bar.set_title("Average Salary by Department")
        bar.set_ylabel("Salary (USD)")

        # Histogram: how salaries are distributed
        hist.hist(self.df["salary"].dropna(), bins=15, edgecolor="black")
        hist.set_title("Salary Distribution")
        hist.set_xlabel("Salary (USD)")
        hist.set_ylabel("Employees")

        figure.tight_layout()
        try:
            self._create_folder(output_path)
            figure.savefig(output_path)
            print(f"Charts saved to {output_path}")
        except (OSError, ValueError) as error:
            print(f"Error: could not save the charts: {error}")
        finally:
            plt.close(figure)  # free memory

    def export(self, output_path="output/clean_data.csv"):
        """Export the cleaned data to a new CSV file."""
        if self.df is None:
            print("No data to export")
            return

        try:
            self._create_folder(output_path)
            self.df.to_csv(output_path, index=False)
            print(f"Clean data saved to {output_path}")
        except OSError as error:
            # Common cause: the CSV is open in Excel
            print(f"Error: could not save the CSV: {error}")

    def run(self):
        """Execute the full pipeline: clean, analyze, visualize, export."""
        if self.df is None:
            print("Pipeline stopped: no data loaded")
            return {}

        results = self.clean().analyze()
        self.visualize()
        self.export()
        return results