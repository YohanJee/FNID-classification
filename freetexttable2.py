import pyodbc
import pandas as pd
from dotenv import load_dotenv
import os

load_dotenv()


# Database connection parameters
server = os.getenv("SQL_SERVER")
database = os.getenv("SQL_DATABASE")
username = os.getenv("SQL_USERNAME")
password = os.getenv("SQL_PASSWORD")
connection_string = f'DRIVER={{ODBC Driver 17 for SQL Server}};SERVER={server};DATABASE={database};UID={username};PWD={password}'

THRESHOLD = 200  # FREETEXTTABLE RANK threshold (0–1000, ~80 in fuzzywuzzy)
OUTPUT_CSV = 'freetexttable_test2.csv'
MIN_CATEGORY_LENGTH = 2  # Skip AI_category values shorter than this

# SQL query for FREETEXTTABLE matching (100 random rows)
query = """
WITH CleanedCategories AS (
    SELECT MasterId, AI_category, AI_FNID, 
           REPLACE(REPLACE(AI_category, '"', ''), ',', '') AS Cleaned_AI_category
    FROM dbo.partlist_master1
    WHERE MasterId IN (
        SELECT TOP 100 MasterId 
        FROM dbo.partlist_master1 
        ORDER BY NEWID()
    )
)
, MatchedCategories AS (
    SELECT 
        pm.MasterId,
        pm.AI_category,
        c.FNID,
        c.FullName,
        ft.RANK AS MatchScore
    FROM CleanedCategories pm
    CROSS APPLY (
        SELECT TOP 1 FNID, FullName, RANK
        FROM FREETEXTTABLE(dbo.Category, (Name1, Name2, Name3, Name4, Name5, FullName), pm.Cleaned_AI_category) ft
        INNER JOIN dbo.Category c ON ft.[KEY] = c.FNID
        WHERE ft.RANK >= ?
    ) c
    WHERE pm.AI_category IS NOT NULL 
        AND pm.AI_category != 'Unknown' 
        AND LEN(pm.Cleaned_AI_category) >= ?
)
SELECT 
    pm.MasterId,
    pm.AI_category,
    pm.AI_FNID,
    mc.FNID AS Matched_FNID,
    mc.MatchScore,
    mc.FullName AS Matched_FullName
FROM CleanedCategories pm
LEFT JOIN MatchedCategories mc ON pm.MasterId = mc.MasterId;
"""

# Connect to the database
try:
    conn = pyodbc.connect(connection_string)
    cursor = conn.cursor()

    # Check full-text catalog status
    cursor.execute("SELECT FULLTEXTCATALOGPROPERTY('CategoryFTCatalog', 'PopulateStatus') AS CatalogStatus")
    catalog_status = cursor.fetchone()[0]
    if catalog_status != 0:
        print(f"Warning: Full-text catalog is not fully populated (Status: {catalog_status}). Results may be incomplete.")

    # Execute query for 100 rows
    cursor.execute(query, [THRESHOLD, MIN_CATEGORY_LENGTH])
    results_data = cursor.fetchall()
    results_df = pd.DataFrame(
        [(row.MasterId, row.AI_category, row.AI_FNID, row.Matched_FNID, row.MatchScore, row.Matched_FullName) 
         for row in results_data],
        columns=['MasterId', 'AI_category', 'AI_FNID', 'Matched_FNID', 'MatchScore', 'Matched_FullName']
    )

    # Log unmatched categories
    unmatched = results_df[
        (results_df['Matched_FNID'].isna()) & 
        (results_df['AI_category'].notna()) & 
        (results_df['AI_category'].str.lower() != 'unknown')
    ][['MasterId', 'AI_category']]
    print("Unmatched AI_category values:")
    for _, row in unmatched.iterrows():
        print(f"MasterId: {row['MasterId']}, AI_category: {row['AI_category']}")

    # Log short AI_category values (potential reason for no matches)
    short_categories = results_df[
        (results_df['AI_category'].notna()) & 
        (results_df['AI_category'].str.lower() != 'unknown') & 
        (results_df['AI_category'].str.len() < MIN_CATEGORY_LENGTH)
    ][['MasterId', 'AI_category']]
    if not short_categories.empty:
        print("\nShort AI_category values (length < {}):".format(MIN_CATEGORY_LENGTH))
        for _, row in short_categories.iterrows():
            print(f"MasterId: {row['MasterId']}, AI_category: {row['AI_category']}")

    # Analyze similarity (MatchScore distribution)
    print("\nMatchScore Distribution:")
    if not results_df['MatchScore'].dropna().empty:
        score_stats = results_df['MatchScore'].describe()
        print(score_stats)
        # Highlight low-scoring matches (below threshold but non-zero)
        low_scores = results_df[
            (results_df['MatchScore'].notna()) & 
            (results_df['MatchScore'] > 0) & 
            (results_df['MatchScore'] < THRESHOLD)
        ][['MasterId', 'AI_category', 'Matched_FNID', 'MatchScore', 'Matched_FullName']]
        if not low_scores.empty:
            print("\nLow-scoring matches (MatchScore < THRESHOLD):")
            for _, row in low_scores.iterrows():
                print(f"MasterId: {row['MasterId']}, AI_category: {row['AI_category']}, "
                      f"Matched_FNID: {row['Matched_FNID']}, MatchScore: {row['MatchScore']}, "
                      f"Matched_FullName: {row['Matched_FullName']}")
    else:
        print("No matches found with non-zero MatchScore.")

    # Save results to CSV
    results_df.to_csv(OUTPUT_CSV, index=False)
    print(f"\nResults saved to {OUTPUT_CSV}")

except pyodbc.Error as e:
    print(f"Database error: {e}")
finally:
    # Close connection
    cursor.close()
    conn.close()