import streamlit as st
import pandas as pd
import altair as alt
import datetime
import database as db
import extra_streamlit_components as stx

st.set_page_config(page_title="スロ分析AI Pro-Max", layout="wide")

cookie_manager = stx.CookieManager()
if "auth" not in st.session_state: st.session_state["auth"] = False

def color_diff(val):
    if isinstance(val, (int, float)):
        color = 'red' if val > 0 else 'blue' if val < 0 else 'black'
        return f'color: {color}'
    return ''

def login_ui():
    saved = cookie_manager.get(cookie="slot_auth")
    if saved == "true": st.session_state["auth"] = True
    if st.session_state["auth"]: return True

    st.markdown("<h1 style='text-align: center;'>🔐 LOGIN</h1>", unsafe_allow_html=True)
    if "pin" not in st.session_state: st.session_state["pin"] = ""
    st.markdown(f"<h2 style='text-align: center; color: red;'>{'●' * len(st.session_state['pin'])}</h2>", unsafe_allow_html=True)
    
    for r in [["1","2","3"],["4","5","6"],["7","8","9"]]:
        cols = st.columns(3)
        for i, n in enumerate(r):
            if cols[i].button(n, key=f"btn_{n}", width="stretch"):
                st.session_state["pin"] += n; st.rerun()
    if st.columns(3)[1].button("0", width="stretch"): st.session_state["pin"] += "0"; st.rerun()
    
    if len(st.session_state["pin"]) >= 4:
        if st.session_state["pin"] == "7777":
            st.session_state["auth"] = True
            cookie_manager.set("slot_auth", "true", expires_at=datetime.datetime.now() + datetime.timedelta(days=1))
            st.rerun()
        else:
            st.error("PIN不一致"); st.session_state["pin"] = ""; st.rerun()
    return False

if login_ui():
    shops = db.get_table_names()
    sel_shop = st.sidebar.selectbox("店舗選択", shops)
    df_all = db.get_data_from_table(sel_shop)
    dates = sorted(df_all['日付'].dropna().unique(), reverse=True)
    sel_date = st.sidebar.date_input("分析日", value=pd.to_datetime(dates[0]).date())

    tabs = st.tabs(["🎯 予測", "📅 日付傾向", "🔍 全台/末尾分析", "🔥 塊チェッカー", "📈 台分析", "🔄 上げ下げ", "🏆 全店ランク"])

    # --- 🎯 予測 ---
    with tabs[0]:
        st.header("🎯 本日の勝負所予測")
        t_s, t_m, t_n = db.get_today_recommendations()
        if not t_s.empty:
            c1, c2 = st.columns(2)
            with c1:
                st.subheader("🏢 おすすめ店舗 TOP5")
                st.table(t_s.style.applymap(color_diff, subset=['期待度']))
                st.subheader("🎰 おすすめ機種 TOP5")
                for m in t_m: st.success(f"🔥 {m}")
            with c2:
                st.subheader("📍 注目台番号 TOP10 (No.1店舗内)")
                st.dataframe(t_n.rename(columns={'差枚': '期待平均'}).style.applymap(color_diff, subset=['期待平均']), hide_index=True, width="stretch")

    # --- 📅 日付傾向 ---
    with tabs[1]:
        st.header(f"📅 {sel_shop} 日付別平均差枚")
        rep = df_all.groupby('日')['差枚'].mean().round(0).reset_index()
        chart = alt.Chart(rep).mark_bar().encode(
            x='日:O', y='差枚:Q', 
            color=alt.condition(alt.datum['差枚']>0, alt.value('red'), alt.value('blue'))
        ).properties(height=350)
        st.altair_chart(chart, width="stretch")
        best_day = rep.loc[rep['差枚'].idxmax()]
        st.markdown(f"""
        <div style="background-color: #ffebee; padding: 20px; border-radius: 10px; border-left: 5px solid red;">
            <h3 style="margin:0; color: #d32f2f;">🔥 最強の日: {int(best_day['日'])}日</h3>
            <p style="margin:0; font-size: 1.2rem;">平均差枚: <b style="color: red;">+{int(best_day['差枚'])}枚</b></p>
        </div>
        """, unsafe_allow_html=True)

    # --- 🔍 全台/末尾分析 ---
    with tabs[2]:
        day_df = df_all[df_all['日付'].dt.date == sel_date]
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("🎰 機種別平均 (バラ集約)")
            m_avg = day_df.groupby('表示機種名')['差枚'].mean().round(0).sort_values(ascending=False).reset_index()
            st.dataframe(m_avg.style.applymap(color_diff, subset=['差枚']), width="stretch", hide_index=True)
        with c2:
            st.subheader("🔢 末尾別平均")
            e_avg = day_df.groupby('末尾')['差枚'].mean().round(0).sort_values(ascending=False).reset_index()
            st.dataframe(e_avg.style.applymap(color_diff, subset=['差枚']), width="stretch", hide_index=True)

    # --- 🔥 塊チェッカー ---
    with tabs[3]:
        st.header("🔥 並び（塊）分析")
        cl_df = db.get_clump_analysis(sel_shop, sel_date)
        if not cl_df.empty:
            st.dataframe(cl_df[['台番号','機種名','差枚','G数']].style.applymap(color_diff, subset=['差枚']), hide_index=True, width="stretch")
        else: st.info("3台以上のプラス並びは見つかりませんでした。")

    # --- 📈 台分析 (詳細表示 & 7日間グラフ) ---
    with tabs[4]:
        st.header("📈 台別詳細 & 過去7日間スランプ")
        day_df = df_all[df_all['日付'].dt.date == sel_date]
        models = sorted(day_df['表示機種名'].unique())
        sel_m = st.multiselect("機種絞り込み（バラ集約）", models)
        f_df = day_df[day_df['表示機種名'].isin(sel_m)] if sel_m else day_df
        
        st.info("👇 下の表から台番号を選択してください。詳細データとグラフが表示されます。")
        evt = st.dataframe(
            f_df[['台番号','機種名','差枚','G数']].style.applymap(color_diff, subset=['差枚']), 
            on_select="rerun", selection_mode="multi-row", hide_index=True, width="stretch"
        )
        
        if evt.selection.rows:
            selected_units = f_df.iloc[evt.selection.rows]
            for index, row in selected_units.iterrows():
                unit = row['台番号']
                unit_name = row['機種名']
                total_bonus = row['BB'] + row['RB']
                prob = f"1/{round(row['G数']/total_bonus, 1)}" if total_bonus > 0 else "---"
                
                st.markdown(f"### 📍 台番号: {unit} ({unit_name})")
                c1, c2, c3, c4, c5 = st.columns(5)
                c1.metric("G数", f"{row['G数']} G")
                c2.metric("差枚", f"{row['差枚']} 枚", delta=int(row['差枚']))
                c3.metric("BB", f"{row['BB']} 回")
                c4.metric("RB", f"{row['RB']} 回")
                c5.metric("合成確率", prob)
                
                h_df = df_all[df_all['台番号'] == unit].sort_values('日付', ascending=False).head(7).sort_values('日付')
                line = alt.Chart(h_df).mark_line(point=True, color='red').encode(
                    x=alt.X('日付:T', axis=alt.Axis(format='%m/%d')), y='差枚:Q', tooltip=['日付:T', '差枚:Q']
                ).properties(height=300)
                rule = alt.Chart(pd.DataFrame({'y': [0]})).mark_rule(color='black', strokeDash=[3,3]).encode(y='y')
                st.altair_chart(line + rule, width="stretch")
                st.divider()

    # --- 🔄 上げ下げ ---
    with tabs[5]:
        st.header("🔄 前日比較分析")
        diff = db.get_diff_analysis(sel_shop, sel_date)
        st.dataframe(diff[['台番号','機種名','差枚_前日','差枚','判定']].sort_values('差枚', ascending=False).style.applymap(color_diff, subset=['差枚_前日', '差枚']), hide_index=True, width="stretch")

    # --- 🏆 全店ランク ---
    with tabs[6]:
        st.header(f"🏆 {sel_date} 全店舗ランキング")
        rank_df = db.get_all_shops_ranking(sel_date)
        if not rank_df.empty:
            st.dataframe(rank_df.style.applymap(color_diff, subset=['1台平均', '総差枚']), width="stretch", hide_index=True)
        else:
            st.info("選択された日付のデータはありません。")