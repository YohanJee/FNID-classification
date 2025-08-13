import azure.functions as func
import pyodbc
import pandas as pd
from rapidfuzz import process, fuzz
import time
import logging
import os
from dotenv import load_dotenv

load_dotenv()

# MSSQL configuration
server = os.getenv("SQL_SERVER")
database = os.getenv("SQL_DATABASE")
username = os.getenv("SQL_USERNAME")
password = os.getenv("SQL_PASSWORD")

app = func.FunctionApp()

@app.timer_trigger(schedule="0 */1 * * * *", arg_name="myTimer1", run_on_startup=True)
def categorize_partlist1(myTimer1: func.TimerRequest) -> None:
    process_table("dbo.partlist_master1")

@app.timer_trigger(schedule="0 */1 * * * *", arg_name="myTimer2", run_on_startup=True)
def categorize_partlist2(myTimer2: func.TimerRequest) -> None:
    process_table("dbo.partlist_master2")

@app.timer_trigger(schedule="0 */1 * * * *", arg_name="myTimer3", run_on_startup=True)
def categorize_partlist3(myTimer3: func.TimerRequest) -> None:
    process_table("dbo.partlist_master3")

@app.timer_trigger(schedule="0 */1 * * * *", arg_name="myTimer4", run_on_startup=True)
def categorize_partlist4(myTimer4: func.TimerRequest) -> None:
    process_table("dbo.partlist_master4")

@app.timer_trigger(schedule="0 */1 * * * *", arg_name="myTimer5", run_on_startup=True)
def categorize_partlist5(myTimer5: func.TimerRequest) -> None:
    process_table("dbo.partlist_master5")

@app.timer_trigger(schedule="0 */1 * * * *", arg_name="myTimer6", run_on_startup=True)
def categorize_partlist6(myTimer6: func.TimerRequest) -> None:
    process_table("dbo.partlist_master6")

@app.timer_trigger(schedule="0 */1 * * * *", arg_name="myTimer7", run_on_startup=True)
def categorize_partlist7(myTimer7: func.TimerRequest) -> None:
    process_table("dbo.partlist_master7")

@app.timer_trigger(schedule="0 */1 * * * *", arg_name="myTimer8", run_on_startup=True)
def categorize_partlist8(myTimer8: func.TimerRequest) -> None:
    process_table("dbo.partlist_master8")

@app.timer_trigger(schedule="0 */1 * * * *", arg_name="myTimer9", run_on_startup=True)
def categorize_partlist9(myTimer9: func.TimerRequest) -> None:
    process_table("dbo.partlist_master9")

@app.timer_trigger(schedule="0 */1 * * * *", arg_name="myTimer10", run_on_startup=True)
def categorize_partlist10(myTimer10: func.TimerRequest) -> None:
    process_table("dbo.partlist_master10")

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

def process_table(table_name):
    start_time = time.time()
    total_updated = 0
    failed = 0

    try:
        conn = pyodbc.connect(
            'DRIVER={ODBC Driver 17 for SQL Server};'
            f'SERVER={server};'
            f'DATABASE={database};'
            f'UID={username};'
            f'PWD={password}'
        )
        cursor = conn.cursor()

        # Load distinct categories needing matching
        category_df = pd.read_sql(f"""
            SELECT TOP 1000 MasterId, AI_category
            FROM {table_name}
            WHERE AI_category IS NOT NULL 
            AND AI_FNID IS NULL
            AND LOWER(LTRIM(RTRIM(AI_category))) NOT LIKE '%Unknown%'
        """, conn)

        if category_df.empty:
            logging.info(f"✅ No products to update in {table_name}")
            return

        # Load category reference
        cat_df = pd.read_sql("""
            SELECT FNID, Name1, Name2, Name3, Name4, Name5, FullName
            FROM dbo.Category
        """, conn)


        

        log = []

        for row in category_df.itertuples():
            master_id = row.MasterId
            ai_cat = row.AI_category
            matched_fnid = None
            method = None
            score = None
            fuzzy_info = {'score': None, 'column': None, 'matched_value': None}

            try:
                # Try fuzzy column match
                best_fuzzy = best_column_match(ai_cat, cat_df)

                if best_fuzzy['score'] >= 70:
                    matched_fnid = best_fuzzy['fnid']
                    method = f"fuzzy:{best_fuzzy['column']}"
                    score = best_fuzzy['score']
                    fuzzy_info = best_fuzzy
                    print(f"   Fuzzy matched [{best_fuzzy['column']}]: '{best_fuzzy['matched_value']}' → FNID {matched_fnid} (score={score})")

                else:
                    # Try FREETEXT if fuzzy fails
                    cursor.execute("""
                        SELECT TOP 1 c.FNID, ft.RANK 
                        FROM FREETEXTTABLE(dbo.Category, (Name1, Name2, Name3, Name4, Name5, FullName), ?) ft
                        JOIN dbo.Category c ON c.FNID = ft.[KEY]
                        ORDER BY ft.RANK DESC
                    """, ai_cat)
                    ft_row = cursor.fetchone()
                    if ft_row and ft_row.RANK >= 150:
                        matched_fnid = ft_row.FNID
                        method = 'freetext'
                        score = ft_row.RANK
                        matched_cat_row = cat_df[cat_df['FNID'] == matched_fnid]
                        if not matched_cat_row.empty:
                            fuzzy_info['matched_value'] = matched_cat_row.iloc[0]['FullName']  # or choose best column
                            fuzzy_info['column'] = 'FullName'
                    else:
                        print("   No strong match found.")

                # Update
                update_fnid = matched_fnid if matched_fnid else -1
                cursor.execute(f"""
                    UPDATE {table_name}
                    SET AI_FNID = ?
                    WHERE MasterId = ?
                """, (update_fnid, master_id))
                conn.commit()

                log.append({
                    'MasterId': master_id,
                    'AI_category': ai_cat,
                    'Matched_FNID': matched_fnid,
                    'Method': method,
                    'Score': score,
                    'Matched_Value': fuzzy_info['matched_value'] if method and method.startswith('fuzzy') else None,
                    'Matched_Column': fuzzy_info['column'] if method and method.startswith('fuzzy') else None
                })

            except Exception as e:
                print(f"   Error: {e}")
                log.append({
                    'MasterId': master_id,
                    'AI_category': ai_cat,
                    'Matched_FNID': None,
                    'Method': 'error',
                    'Score': str(e),
                    'Fuzzy_Column': None,
                    'Fuzzy_Match': None,
                    'Fuzzy_Score': None
                })


        conn.commit()

    except Exception as e:
        logging.error(f"Critical error in {table_name}: {e}")

    finally:
        try:
            cursor.close()
            conn.close()
        except:
            pass

        elapsed = time.time() - start_time
        logging.info(f"{table_name} processed. Matched: {total_updated}, Failed: {failed}, Time: {elapsed:.2f}s")
