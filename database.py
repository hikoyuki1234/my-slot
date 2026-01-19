import sqlite3
import pandas as pd
import os
import gdown
import datetime
import streamlit as st

# Google Drive File ID
GOOGLE_DRIVE_FILE_ID = '1N5yXJbBD8YuEfa1NG-DhV-2rUCqAL2Q-' 

def get_db_connection():
    db_file = 'All_data.db'
    if not os.path.exists(db_file):
        url = f'https://drive.google.com/uc?id={GOOGLE_DRIVE_FILE_ID}'
        try:
            gdown.download(url, db_file, quiet=False)
        except Exception as e:
            st.error(f"DB連携エラー: {e}")
    return sqlite3.connect(db_file)

@st.cache_data(ttl=3600)
def get_table_names():
    conn = get_db_connection()
    query = "SELECT name FROM sqlite_master WHERE type='table';"
    tables = pd.read_sql_query(query, conn)
    conn.close()
    return sorted(tables['name'].tolist())

@st.cache_data(ttl=3600)
def get_data_from_table(table_name):
    conn = get_db_connection()
    df = pd.read_sql_query(f'SELECT * FROM "{table_name}"', conn)
    conn.close()
    # 日付整形
    df['日付'] = df['日付'].str.replace(r'\(.\)', '', regex=True).str.replace('/', '-')
    df['日付'] = pd.to_datetime(df['日付'], errors='coerce')
    df['日'] = df['日付'].dt.day
    # 数値変換と整数化
    for col in ['台番号', 'G数', '差枚', 'BB', 'RB']:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0).astype(int)
    df['末尾'] = df['台番号'] % 10
    
    # 1台設置集約ロジック
    counts = df.groupby('機種名')['台番号'].nunique()
    single_units = counts[counts == 1].index
    df['表示機種名'] = df['機種名'].apply(lambda x: '1台設置（バラ）' if x in single_units else x)
    
    return df

@st.cache_data(ttl=3600)
def get_today_recommendations():
    today_day = datetime.datetime.now().day
    shops = get_table_names()
    shop_scores = []
    for shop in shops:
        try:
            df = get_data_from_table(shop)
            day_avg = df[df['日'] == today_day]['差枚'].mean()
            if pd.notna(day_avg):
                shop_scores.append({"店舗名": shop, "期待度": int(day_avg)})
        except: continue
    top_shops = pd.DataFrame(shop_scores).sort_values("期待度", ascending=False).head(5)
    if not top_shops.empty:
        best_shop = top_shops.iloc[0]['店舗名']
        df_best = get_data_from_table(best_shop)
        recent_dates = sorted(df_best['日付'].unique(), reverse=True)[:5]
        recent_df = df_best[df_best['日付'].isin(recent_dates)]
        top_models = recent_df.groupby('表示機種名')['差枚'].mean().sort_values(ascending=False).head(5).index.tolist()
        top_numbers = recent_df.groupby(['台番号', '機種名'])['差枚'].mean().reset_index().sort_values('差枚', ascending=False).head(10)
        return top_shops, top_models, top_numbers
    return pd.DataFrame(), [], pd.DataFrame()

@st.cache_data(ttl=3600)
def get_clump_analysis(table_name, target_date, min_units=3):
    df = get_data_from_table(table_name)
    target_dt = pd.to_datetime(target_date).date()
    day_df = df[df['日付'].dt.date == target_dt].copy().sort_values('台番号')
    day_df['is_plus'] = day_df['差枚'] > 0
    clumps, temp = [], []
    rows = day_df.to_dict('records')
    for i in range(len(rows)):
        if rows[i]['is_plus']:
            if not temp or rows[i]['台番号'] == temp[-1]['台番号'] + 1:
                temp.append(rows[i])
            else:
                if len(temp) >= min_units: clumps.extend(temp)
                temp = [rows[i]]
        else:
            if len(temp) >= min_units: clumps.extend(temp)
            temp = []
    if len(temp) >= min_units: clumps.extend(temp)
    return pd.DataFrame(clumps)

@st.cache_data(ttl=3600)
def get_diff_analysis(table_name, target_date):
    df = get_data_from_table(table_name)
    t_date = pd.to_datetime(target_date)
    y_date = t_date - datetime.timedelta(days=1)
    current = df[df['日付'] == t_date][['台番号', '機種名', '表示機種名', '差枚', 'G数']].copy()
    yesterday = df[df['日付'] == y_date][['台番号', '差枚']].copy()
    analysis = pd.merge(current, yesterday, on='台番号', how='left', suffixes=('', '_前日'))
    def judge(row):
        if pd.isna(row['差枚_前日']): return "データ無"
        if row['差枚_前日'] < -1000 and row['差枚'] > 500: return "上げ狙い成功"
        if row['差枚_前日'] > 1000 and row['差枚'] < -500: return "下げ"
        if abs(row['差枚_前日']) < 300 and abs(row['差枚']) < 300: return "据え置き疑い"
        return "普通"
    analysis['判定'] = analysis.apply(judge, axis=1)
    return analysis

@st.cache_data(ttl=3600)
def get_all_shops_ranking(target_date):
    shops = get_table_names()
    results = []
    t_str = pd.to_datetime(target_date).strftime('%Y-%m-%d')
    for shop in shops:
        try:
            df = get_data_from_table(shop)
            day_df = df[df['日付'].dt.strftime('%Y-%m-%d') == t_str]
            if not day_df.empty:
                results.append({
                    "店舗名": shop, 
                    "総差枚": int(day_df['差枚'].sum()), 
                    "1台平均": int(day_df['差枚'].mean()), 
                    "勝率": int(len(day_df[day_df['差枚']>0])/len(day_df)*100)
                })
        except: continue
    
    if not results:
        return pd.DataFrame(columns=["店舗名", "総差枚", "1台平均", "勝率"])
    
    return pd.DataFrame(results).sort_values("1台平均", ascending=False)