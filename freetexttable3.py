import pandas as pd
import pyodbc
from datetime import datetime
from dotenv import load_dotenv
import os

load_dotenv()

#deepseek
# Configuration
TEST_SIZE = 100
THRESHOLD = 50  # Start with this, adjust based on results
OUTPUT_FILE = "freetexttable_test3.csv"


server = os.getenv("SQL_SERVER")
database = os.getenv("SQL_DATABASE")
username = os.getenv("SQL_USERNAME")
password = os.getenv("SQL_PASSWORD")

# Database connection
conn = pyodbc.connect(
    'DRIVER={ODBC Driver 17 for SQL Server};'
    f'SERVER={server};'
    f'DATABASE={database};'
    f'UID={username};'
    f'PWD={password}'
)

def run_test():
    """Test FREETEXTTABLE matching on sample products"""
    print(f"Testing FREETEXTTABLE matching on {TEST_SIZE} random products...")
    
    # Get random sample of products
    sample_query = f"""
    SELECT TOP {TEST_SIZE} 
        MasterId, 
        AI_category,
        CAST(NULL AS NVARCHAR(50)) AS Matched_FNID,
        CAST(NULL AS NVARCHAR(255)) AS Matched_Name,
        CAST(NULL AS INT) AS Match_Rank,
        CAST(NULL AS FLOAT) AS Similarity_Percent
    FROM dbo.partlist_master1
    WHERE AI_category IS NOT NULL
    ORDER BY NEWID()
    """
    test_df = pd.read_sql(sample_query, conn)
    
    print("\nTesting matches (this may take a few minutes)...")
    
    # Test matching for each product
    for index, row in test_df.iterrows():
        if pd.isna(row['AI_category']):
            continue
            
        try:
            # Get top 3 matches to analyze similarity
            match_query = f"""
            SELECT 
                c.FNID,
                c.FullName,
                ft.RANK,
                (ft.RANK / 1000.0 * 100) AS Similarity_Percent  -- Convert rank to percentage
            FROM FREETEXTTABLE(
                dbo.Category, 
                (Name1, Name2, Name3, Name4, Name5, FullName),
                '{row['AI_category'].replace("'", "''")}'
            ) AS ft
            JOIN dbo.Category c ON ft.[KEY] = c.FNID
            ORDER BY ft.RANK DESC
            OFFSET 0 ROWS FETCH NEXT 3 ROWS ONLY
            """
            
            matches = pd.read_sql(match_query, conn)
            
            if not matches.empty:
                # Take the best match
                best_match = matches.iloc[0]
                test_df.at[index, 'Matched_FNID'] = best_match['FNID']
                test_df.at[index, 'Matched_Name'] = best_match['FullName']
                test_df.at[index, 'Match_Rank'] = best_match['RANK']
                test_df.at[index, 'Similarity_Percent'] = best_match['Similarity_Percent']
                
                # Print some examples to console
                if index < 5:  # Show first 5 matches for verification
                    print(f"\nExample Match {index + 1}:")
                    print(f"Original: {row['AI_category']}")
                    print(f"Matched: {best_match['FullName']}")
                    print(f"Similarity: {best_match['Similarity_Percent']:.1f}%")
                    print("Alternative matches:")
                    for _, alt in matches[1:].iterrows():
                        print(f"- {alt['FullName']} ({alt['Similarity_Percent']:.1f}%)")
            
        except Exception as e:
            print(f"Error processing MasterId {row['MasterId']}: {str(e)}")
    
    # Save results
    test_df.to_csv(OUTPUT_FILE, index=False)
    print(f"\nTest results saved to {OUTPUT_FILE}")
    
    # Generate summary statistics
    matched = test_df['Matched_FNID'].notna()
    print("\nTest Summary:")
    print(f"Products tested: {len(test_df)}")
    print(f"Products matched: {matched.sum()} ({matched.mean():.1%})")
    if matched.any():
        print("\nSimilarity Score Distribution:")
        print(test_df['Similarity_Percent'].describe())
        
        # Show borderline matches for threshold tuning
        borderline = test_df[(test_df['Similarity_Percent'] >= THRESHOLD - 10) & 
                           (test_df['Similarity_Percent'] <= THRESHOLD + 10)]
        if not borderline.empty:
            print("\nBorderline Matches (for threshold tuning):")
            for _, row in borderline.iterrows():
                print(f"{row['AI_category']} -> {row['Matched_Name']} ({row['Similarity_Percent']:.1f}%)")

if __name__ == "__main__":
    print("FREETEXTTABLE Matching Test")
    print(f"Current threshold: {THRESHOLD} (RANK score)")
    print("Note: RANK scores range from 0-1000, where 1000 is perfect match")
    
    run_test()
    conn.close()