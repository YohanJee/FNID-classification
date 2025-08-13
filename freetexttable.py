import pyodbc
import pandas as pd
from dotenv import load_dotenv
import os

load_dotenv()

#chatgpt
server = os.getenv("SQL_SERVER")
database = os.getenv("SQL_DATABASE")
username = os.getenv("SQL_USERNAME")
password = os.getenv("SQL_PASSWORD")

# Connect to SQL Server
conn = pyodbc.connect(
    'DRIVER={ODBC Driver 17 for SQL Server};'
    f'SERVER={server};'
    f'DATABASE={database};'
    f'UID={username};'
    f'PWD={password}'
)

# Step 1: Load distinct AI_category values
categories_df = pd.read_sql("""
    SELECT DISTINCT TOP 100 AI_category
    FROM dbo.partlist_master1
    WHERE AI_category IS NOT NULL AND AI_FNID IS NULL
""", conn)

# Step 2: Run FREETEXTTABLE for each AI_category
results = []
cursor = conn.cursor()

for ai_cat in categories_df['AI_category']:
    cursor.execute("""
        SELECT TOP 1 
            c.FNID,
            c.FullName,
            ft.RANK
        FROM FREETEXTTABLE(dbo.Category, (Name1, Name2, Name3, Name4, Name5, FullName), ?) ft
        JOIN dbo.Category c ON c.FNID = ft.[KEY]
        ORDER BY ft.RANK DESC;
    """, ai_cat)

    row = cursor.fetchone()
    if row:
        results.append({
            'AI_category': ai_cat,
            'Matched_FNID': row.FNID,
            'Matched_Name': row.FullName,
            'Rank': row.RANK
        })
    else:
        results.append({
            'AI_category': ai_cat,
            'Matched_FNID': None,
            'Matched_Name': None,
            'Rank': None
        })

conn.close()

# Step 3: Save results
results_df = pd.DataFrame(results)
results_df.to_csv("freetexttable_test.csv", index=False)

print("✅ Test run complete. Results saved to 'freetexttable_test.csv'")
