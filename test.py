import pyodbc
import pandas as pd
from rapidfuzz import fuzz, process
from dotenv import load_dotenv
import os


load_dotenv()


server = os.getenv("SQL_SERVER")
database = os.getenv("SQL_DATABASE")
username = os.getenv("SQL_USERNAME")
password = os.getenv("SQL_PASSWORD")

# Connect to MSSQL
conn = pyodbc.connect(
    'DRIVER={ODBC Driver 17 for SQL Server};'
    f'SERVER={server};'
    f'DATABASE={database};'
    f'UID={username};'
    f'PWD={password}'
)

# Load top 10 distinct AI_category values
test_categories_df = pd.read_sql("""
    SELECT DISTINCT TOP 100 AI_category 
    FROM dbo.partlist_master1 
    WHERE AI_category IS NOT NULL AND AI_FNID IS NULL
""", conn)

# Load Category table
cat_lookup_df = pd.read_sql("""
    SELECT FNID, Name1, Name2, Name3, Name4, Name5, FullName 
    FROM dbo.Category
""", conn)

# Combine name columns for matching
cat_lookup_df['combined'] = cat_lookup_df[['Name1', 'Name2','Name3', 'Name4', 'Name5', 'FullName']].fillna('').agg(' '.join, axis=1)

def best_column_match(ai_cat, cat_df):
    best = {'score': -1, 'matched_value': '', 'column': '', 'fnid': None}

    for col in ['FullName', 'Name1', 'Name2', 'Name3', 'Name4', 'Name5']:
        choices = cat_df[col].fillna('').tolist()
        match = process.extractOne(ai_cat, choices, scorer=fuzz.token_sort_ratio)
        
        if match and match[1] > best['score']:
            matched_idx = choices.index(match[0])
            matched_row = cat_df.iloc[matched_idx]
            best.update({
                'score': match[1],
                'matched_value': match[0],
                'column': col,
                'fnid': matched_row['FNID']
            })
    
    return best

# Perform fuzzy matching
results = []

for ai_cat in test_categories_df['AI_category']:
    best_match = best_column_match(ai_cat, cat_lookup_df)
    results.append({
        'AI_category': ai_cat,
        'Matched_FNID': best_match['fnid'],
        'Matched_Name': best_match['matched_value'],
        'Matched_Column': best_match['column'],
        'Similarity_Score': best_match['score']
    })

# Create a result DataFrame and save to CSV
results_df = pd.DataFrame(results)
results_df.to_csv('test1_result.csv', index=False)

conn.close()

print("✅ Test run complete. Results saved to 'test1_result.csv'")
