import pandas as pd
from app.database import SessionLocal
from app.services.expense_service import spend_report_by_vendor_and_month

# CSV monthly totals
df = pd.read_csv("03_Data/csv/expenses.csv")
df["month"] = pd.to_datetime(df["expense_date"]).dt.strftime("%Y-%m")

csv_totals = df.groupby("month")["total_amount"].sum()

# Database monthly totals
db = SessionLocal()

try:
    report = spend_report_by_vendor_and_month(db)

    report_df = pd.DataFrame(report)
    api_totals = report_df.groupby("month")["total_spend"].sum()

    comparison = pd.DataFrame({
        "CSV Total": csv_totals,
        "API Total": api_totals,
    }).fillna(0)

    comparison["Difference"] = (
        comparison["API Total"] - comparison["CSV Total"]
    ).round(2)

    print(comparison.round(2).to_string())
    print("\nAll months match:", (comparison["Difference"] == 0).all())

finally:
    db.close()