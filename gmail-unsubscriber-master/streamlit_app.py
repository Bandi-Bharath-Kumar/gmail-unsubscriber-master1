import streamlit as st
import pandas as pd
import plotly.express as px
import subprocess
import os
from datetime import datetime

st.set_page_config(page_title="Gmail Unsubscriber", layout="wide")
st.title('Gmail Unsubscriber Streamlit App')

# --- Mail Scan Mode ---
st.header('📬 Step 3: Choose Mail Scan Mode')
scan_mode = st.radio(
    'Select which emails to scan:',
    ["Only unread / new mails", "All mails (including read)"]
)
max_emails = st.slider('How many emails should be scanned?', min_value=10, max_value=200, value=50, step=1)

# --- Unsubscribe Trigger ---
st.header('Unsubscribe Control')
if st.button('Run Gmail Unsubscriber Now'):
    with st.spinner('Running unsubscriber...'):
        # Build Gmail search query
        search_query = ''
        if scan_mode == "Only unread / new mails":
            search_query = 'is:unread'
        # Pass the search_query and max_emails to main.py via environment variables
        import os
        env = os.environ.copy()
        env['PYTHONIOENCODING'] = 'utf-8'
        env['GMAIL_SEARCH_QUERY'] = search_query
        env['GMAIL_MAX_RESULTS'] = str(max_emails)
        result = subprocess.run(
            [r'C:/Users/HP/Downloads/gmail-unsubscriber-master/gmail-unsubscriber-master/.venv/Scripts/python.exe', 'main.py'],
            capture_output=True, text=True, env=env
        )
        st.text_area('Output', result.stdout + '\n' + result.stderr, height=200)
        st.success('Unsubscribe process completed!')

# --- Dashboard Section ---
st.header('Analytics Dashboard')
def load_data():
    try:
        df = pd.read_csv('stats_log.csv', parse_dates=['timestamp'])
        return df
    except Exception:
        return pd.DataFrame(columns=['timestamp', 'total_scanned', 'unsubscribed', 'skipped', 'spam_detected'])

df = load_data()

if df.empty:
    st.warning('No stats data found. Run the unsubscriber to generate stats.')
else:
    min_date = df['timestamp'].min().date()
    max_date = df['timestamp'].max().date()
    date_range = st.date_input('Filter by date', [min_date, max_date], min_value=min_date, max_value=max_date)
    if date_range:
        start, end = date_range
        mask = (df['timestamp'].dt.date >= start) & (df['timestamp'].dt.date <= end)
        df = df.loc[mask]
    col1, col2, col3, col4 = st.columns(4)
    col1.metric('Total Processed', int(df['total_scanned'].sum()))
    col2.metric('Unsubscribed', int(df['unsubscribed'].sum()))
    col3.metric('Skipped', int(df['skipped'].sum()))
    col4.metric('Spam Detected', int(df['spam_detected'].sum()))
    pie_data = pd.DataFrame({
        'Category': ['Unsubscribed', 'Skipped', 'Spam Detected'],
        'Count': [df['unsubscribed'].sum(), df['skipped'].sum(), df['spam_detected'].sum()]
    })
    fig_pie = px.pie(pie_data, names='Category', values='Count', title='Email Actions Distribution')
    st.plotly_chart(fig_pie)
    bar_df = df.copy()
    bar_df['date'] = bar_df['timestamp'].dt.date
    bar_grouped = bar_df.groupby('date').sum(numeric_only=True).reset_index()
    fig_bar = px.bar(bar_grouped, x='date', y=['unsubscribed', 'skipped', 'spam_detected'],
                     title='Actions Over Time', barmode='group')
    st.plotly_chart(fig_bar)
    st.dataframe(df)

st.info('For Google authentication, make sure credentials.json is present and follow the browser prompts on first run.')
