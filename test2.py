import pandas as pd
import pyodbc
from sqlalchemy import create_engine
from fuzzywuzzy import fuzz, process

from dotenv import load_dotenv
import os

load_dotenv()

#deepseek
# Configuration
SAMPLE_SIZE = 100  # Number of products to test
THRESHOLD = 70     # Fuzzy matching threshold (adjust as needed)
OUTPUT_FILE = "test2_result.csv"

# Database connection
server = os.getenv("SQL_SERVER")
database = os.getenv("SQL_DATABASE")
username = os.getenv("SQL_USERNAME")
password = os.getenv("SQL_PASSWORD")


def create_connection():
    """Create database connection using pyodbc"""
    try:
        conn = pyodbc.connect(
            'DRIVER={ODBC Driver 17 for SQL Server};'
            f'SERVER={server};'
            f'DATABASE={database};'
            f'UID={username};'
            f'PWD={password}'
        )
        print("Connection successful!")
        return conn
    except pyodbc.Error as e:
        print(f"Connection failed: {str(e)}")
        return None

def load_sample_data(conn):
    """Load sample data from database"""
    try:
        # Load random sample of partlist_master
        sample_query = f"""
        SELECT TOP {SAMPLE_SIZE} MasterId, AI_category 
        FROM dbo.partlist_master1 
        WHERE AI_category IS NOT NULL
        ORDER BY NEWID()  -- Random sampling
        """
        partlist_df = pd.read_sql(sample_query, conn)
        
        # Load all category data
        category_query = "SELECT FNID, FullName FROM dbo.Category"
        category_df = pd.read_sql(category_query, conn)
        
        return partlist_df, category_df
    except Exception as e:
        print(f"Error loading data: {str(e)}")
        raise

def find_matches(ai_category, category_df, threshold):
    """Find matches with scoring information"""
    if pd.isna(ai_category):
        return None, None, None, 0
    
    # Get all possible category options
    choices = category_df['FullName'].dropna().unique()
    
    # Find best matches with scores
    matches = process.extract(ai_category, choices, 
                            scorer=fuzz.token_set_ratio, 
                            limit=5)  # Get top 5 matches
    
    # Prepare results
    best_match, best_score = matches[0]
    potential_matches = " | ".join([f"{m[0]} ({m[1]})" for m in matches])
    
    # Only consider it a match if above threshold
    matched_fnid = None
    if best_score >= threshold:
        matched_fnid = category_df[category_df['FullName'] == best_match].iloc[0]['FNID']
    
    return matched_fnid, best_match, potential_matches, best_score

def test_matching():
    """Run matching test and save results"""
    conn = create_connection()
    if not conn:
        return
    
    try:
        partlist_df, category_df = load_sample_data(conn)
        
        # Apply matching to each row
        results = []
        for _, row in partlist_df.iterrows():
            matched_fnid, matched_name, potential_matches, score = find_matches(
                row['AI_category'], 
                category_df,
                THRESHOLD
            )
            
            results.append({
                'MasterId': row['MasterId'],
                'AI_category': row['AI_category'],
                'Matched_FNID': matched_fnid,
                'Matched_Name': matched_name,
                'Matching_Score': score,
                'Potential_Matches': potential_matches,
                'Threshold_Used': THRESHOLD,
                'Is_Match': score >= THRESHOLD
            })
        
        # Create results DataFrame
        results_df = pd.DataFrame(results)
        
        # Save to CSV
        results_df.to_csv(OUTPUT_FILE, index=False)
        print(f"Results saved to {OUTPUT_FILE}")
        
        # Print summary
        matched_count = results_df['Is_Match'].sum()
        print(f"\nMatching Summary:")
        print(f"Tested {len(results_df)} products")
        print(f"Matched {matched_count} products ({matched_count/len(results_df):.1%})")
        print(f"Unmatched {len(results_df) - matched_count} products")
        
        # Show some examples
        print("\nSample matches:")
        print(results_df.head(5).to_string(index=False))
        
        return results_df
    finally:
        conn.close()

if __name__ == "__main__":
    results = test_matching()