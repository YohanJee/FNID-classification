import pyodbc
import pandas as pd
from rapidfuzz import fuzz, process

# Connect to MSSQL
conn = pyodbc.connect(
    'DRIVER={ODBC Driver 17 for SQL Server};'
    'SERVER=your_server;'
    'DATABASE=your_db;'
    'UID=your_user;'
    'PWD=your_password'
)
cursor = conn.cursor()

# Load unique AI_category values
categories_df = pd.read_sql("""
    SELECT DISTINCT AI_category 
    FROM dbo.partlist_master 
    WHERE AI_category IS NOT NULL AND AI_FNID IS NULL
""", conn)

# Load Category table
cat_lookup_df = pd.read_sql("""
    SELECT FNID, Name3, Name4, FullName 
    FROM dbo.Category
""", conn)

# Combine all candidate name columns into one string per row
cat_lookup_df['combined'] = cat_lookup_df[['Name3', 'Name4', 'FullName']].fillna('').agg(' '.join, axis=1)

# Build mapping: AI_category → best FNID
ai_to_fnid = {}

for ai_cat in categories_df['AI_category']:
    best_match = process.extractOne(ai_cat, cat_lookup_df['combined'], scorer=fuzz.token_sort_ratio)
    if best_match:
        best_index = best_match[2]  # index in cat_lookup_df
        best_fnid = cat_lookup_df.iloc[best_index]['FNID']
        ai_to_fnid[ai_cat] = best_fnid

# Apply updates
for ai_cat, fnid in ai_to_fnid.items():
    cursor.execute("""
        UPDATE dbo.partlist_master
        SET AI_FNID = ?
        WHERE AI_category = ? AND AI_FNID IS NULL
    """, fnid, ai_cat)

conn.commit()
conn.close()
print("AI_FNID column updated with best fuzzy matches.")
