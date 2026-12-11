from pipeline import DataPipeline

pipeline = DataPipeline("data/messy_employee_survey.csv")

#test
#if pipeline.df is not None:
 #   print(pipeline.df.head())
 #   pipeline.df.info()
 #   print(pipeline.df.isnull().sum())

#pipeline.clean() #use method clean
#print(pipeline.df[["name", "department", "office_location"]].head(10))
#print(pipeline.df)
#print(pipeline.df["department"].value_counts())
#print(pipeline.df["office_location"].value_counts())

results = pipeline.run()
 
# Print each analysis result
print("\n=== Analysis Results ===")
for key, value in results.items():
    print(f"{key}: {value}")