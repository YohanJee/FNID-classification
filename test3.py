import pyodbc
from fuzzywuzzy import fuzz
import pandas as pd
import uuid
from dotenv import load_dotenv
import os

#grok

# Database connection parameters
load_dotenv()


server = os.getenv("SQL_SERVER")
database = os.getenv("SQL_DATABASE")
username = os.getenv("SQL_USERNAME")
password = os.getenv("SQL_PASSWORD")

# Matching threshold
THRESHOLD = 80

# Connect to the database
conn = pyodbc.connect('DRIVER={ODBC Driver 17 for SQL Server};'
    f'SERVER={server};'
    f'DATABASE={database};'
    f'UID={username};'
    f'PWD={password}')
cursor = conn.cursor()

# Fetch 100 random rows from dbo.partlist_master
cursor.execute("SELECT TOP 100 MasterId, AI_category FROM dbo.partlist_master1 ORDER BY NEWID()")
partlist_data = cursor.fetchall()
partlist_df = pd.DataFrame([(row.MasterId, row.AI_category) for row in partlist_data], columns=['MasterId', 'AI_category'])

# Fetch data from dbo.Category
cursor.execute("SELECT FNID, Name1, Name2, Name3, Name4, Name5, FullName FROM dbo.Category")
category_data = cursor.fetchall()
category_df = pd.DataFrame([(row.FNID, row.Name1, row.Name2, row.Name3, row.Name4, row.Name5, row.FullName) 
                            for row in category_data], 
                           columns=['FNID', 'Name1', 'Name2', 'Name3', 'Name4', 'Name5', 'FullName'])

# Matching function
def find_best_match(ai_category, category_df):
    if not ai_category or ai_category.lower() == 'unknown':
        return None, 0, None
    
    best_fnid = None
    best_score = 0
    best_fullname = None
    fields = ['Name3', 'Name2', 'Name1', 'FullName', 'Name4', 'Name5']  # Prioritize more specific fields
    
    for _, row in category_df.iterrows():
        for field in fields:
            field_value = row[field]
            if field_value:
                score = fuzz.partial_ratio(ai_category.lower(), field_value.lower())
                if score > best_score:
                    best_score = score
                    best_fnid = row['FNID']
                    best_fullname = row['FullName']
    
    if best_score >= THRESHOLD:
        return best_fnid, best_score, best_fullname
    return None, best_score, None

# Apply matching and collect results
results = []
unmatched = []
for _, row in partlist_df.iterrows():
    master_id = row['MasterId']
    ai_category = row['AI_category']
    fnid, score, fullname = find_best_match(ai_category, category_df)
    
    results.append({
        'MasterId': master_id,
        'AI_category': ai_category,
        'AI_FNID': fnid,
        'MatchScore': score,
        'Matched_FullName': fullname
    })
    if not fnid and ai_category and ai_category.lower() != 'unknown':
        unmatched.append((master_id, ai_category))

# Save results to CSV
results_df = pd.DataFrame(results)
results_df.to_csv('test3_result.csv', index=False)

# Log unmatched categories
print("Unmatched AI_category values:")
for master_id, ai_category in unmatched:
    print(f"MasterId: {master_id}, AI_category: {ai_category}")

# Close connection
cursor.close()
conn.close()

