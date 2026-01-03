import streamlit as st
import pandas as pd
import plotly.express as px
import tempfile
import os
import json
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

# --- UI Setup ---
st.set_page_config(page_title="📧 Gmail Smart Dashboard", layout="wide")

# --- Global Styling ---
st.markdown("""
    <style>
    /* Background & text */
    body, [class*="stAppViewContainer"], [class*="st-emotion-cache"] {
        background-color: #0E1117;
        color: #FAFAFA;
    }

    /* Title */
    .main-title {
        font-size: 2.4rem;
        font-weight: 700;
        color: #00C2A8;
        text-align: center;
        padding: 10px 0;
    }

    /* Header sections */
    .section-header {
        font-size: 1.6rem;
        font-weight: 600;
        color: #08D9D6;
        border-left: 5px solid #00C2A8;
        padding-left: 10px;
        margin-top: 2em;
    }

    /* Cards */
    .metric-card {
        background: linear-gradient(145deg, #1F1F2E, #2C2C3A);
        padding: 20px;
        border-radius: 15px;
        box-shadow: 0px 4px 10px rgba(0,0,0,0.4);
        text-align: center;
        transition: 0.3s;
    }
    .metric-card:hover {
        transform: translateY(-5px);
        box-shadow: 0px 6px 14px rgba(0,0,0,0.6);
    }

    /* Buttons */
    div.stButton > button {
        background-color: #00C2A8;
        color: #0E1117;
        border: none;
        font-weight: 600;
        padding: 0.6em 2em;
        border-radius: 10px;
        transition: 0.3s;
    }
    div.stButton > button:hover {
        background-color: #00E5BE;
        transform: scale(1.03);
    }

    /* Info box */
    .info-box {
        background-color: #1E1E2F;
        padding: 15px;
        border-radius: 10px;
        border-left: 5px solid #00C2A8;
        color: #CCCCCC;
    }

    /* Dataframe style */
    .stDataFrame {
        border-radius: 10px;
    }
    </style>
""", unsafe_allow_html=True)

# --- App Title ---
st.markdown('<div class="main-title">📧 Gmail Smart Dashboard</div>', unsafe_allow_html=True)
st.markdown('<div class="info-box">Easily scan, analyze, and auto-unsubscribe from unwanted mails using AI-powered filters.</div>', unsafe_allow_html=True)

# --- Section: Gmail Authentication ---
st.header("🔐 Connect Gmail")
creds_file = st.file_uploader("Upload your Gmail OAuth credentials.json", type=["json"])
if not creds_file:
    st.info("Please upload your credentials.json file to continue.")
    st.stop()

with tempfile.NamedTemporaryFile(delete=False, suffix=".json") as tmp:
    tmp.write(creds_file.read())
    creds_path = tmp.name

# --- Section: Filters and Controls ---
st.header("⚙️ Scan Controls & Exclusions")
scan_mode = st.radio(
    "Mail scan mode:",
    ["Only unread/new mails", "All mails (including read)"]
)
max_emails = st.slider("Number of emails to scan", min_value=10, max_value=200, value=100, step=1)
exclude_keywords = st.text_area("Exclude emails with these keywords (comma-separated)", "")
exclude_orgs = st.text_area("Exclude organization domains (comma-separated, e.g. @bank.com)", "")
exclude_senders = st.text_area("Exclude sender emails (comma-separated)", "")

exclude_rules = {
    "keywords": [k.strip().lower() for k in exclude_keywords.split(",") if k.strip()],
    "orgs": [o.strip().lower() for o in exclude_orgs.split(",") if o.strip()],
    "senders": [s.strip().lower() for s in exclude_senders.split(",") if s.strip()]
}

# --- Section: Start Analysis & Unsubscribe ---
st.header("🧠 Auto Unsubscriber")
start_btn = st.button("Start Analysis & Unsubscribe")

# --- Helper Functions ---
def build_gmail_service(token_path, creds_path):
    creds = None
    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, ["https://www.googleapis.com/auth/gmail.modify"])
    if not creds or not creds.valid:
        from google_auth_oauthlib.flow import InstalledAppFlow
        flow = InstalledAppFlow.from_client_secrets_file(creds_path, ["https://www.googleapis.com/auth/gmail.modify"])
        creds = flow.run_local_server(port=0)
        with open(token_path, "w") as token:
            token.write(creds.to_json())
    return build("gmail", "v1", credentials=creds)

def get_mail_ids(service, user_id, search_query, max_results):
    mail_ids = []
    try:
        response = service.users().messages().list(
            userId=user_id, q=search_query, labelIds=['INBOX'], maxResults=max_results
        ).execute()
        if 'messages' in response:
            mail_ids.extend([msg['id'] for msg in response['messages']])
    except Exception as e:
        st.error(f"Error fetching mail IDs: {e}")
    return mail_ids

def is_excluded(sender, subject, rules):
    sender = sender.lower()
    subject = subject.lower()
    if any(kw in subject for kw in rules["keywords"]):
        return True
    if any(org in sender for org in rules["orgs"]):
        return True
    if any(s in sender for s in rules["senders"]):
        return True
    return False

def extract_sender_subject(message):
    sender, subject = "", ""
    for header in message.get("payload", {}).get("headers", []):
        if header["name"].lower() == "from":
            sender = header["value"]
        if header["name"].lower() == "subject":
            subject = header["value"]
    return sender, subject

def extract_unsubscribe_link(message):
    for header in message.get("payload", {}).get("headers", []):
        if header["name"].lower() == "list-unsubscribe":
            links = [l.strip().strip("<>") for l in header["value"].split(",")]
            for link in links:
                if link.startswith("http"):
                    return link
    return ""

def categorize_email(message, sender, subject):
    # Simple rules: can be replaced with ML model
    subject_l = subject.lower()
    sender_l = sender.lower()
    if "unread" in message.get("labelIds", []):
        return "New/Unread"
    if "spam" in message.get("labelIds", []):
        return "Spam"
    if "promotions" in message.get("labelIds", []):
        return "Promotions"
    if "important" in message.get("labelIds", []):
        return "Important"
    # Heuristic
    if any(x in subject_l for x in ["offer", "deal", "promo", "discount", "win", "prize"]):
        return "Spam/Promotions"
    if any(x in subject_l for x in ["invoice", "statement", "payment", "bank"]):
        return "Finance"
    if any(x in subject_l for x in ["meeting", "project", "deadline", "work", "team"]):
        return "Work"
    if any(x in subject_l for x in ["class", "exam", "assignment", "university", "school"]):
        return "Education"
    return "Other"

def run_analysis_and_unsubscribe(service, mail_ids, rules):
    results = []
    unsubscribed_count = 0
    chrome_options = Options()
    chrome_options.add_argument("--headless")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--log-level=3")
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)
    progress = st.progress(0)
    status_text = st.empty()
    for idx, mail_id in enumerate(mail_ids):
        message = service.users().messages().get(userId='me', id=mail_id, format='full').execute()
        sender, subject = extract_sender_subject(message)
        unsub_link = extract_unsubscribe_link(message)
        category = categorize_email(message, sender, subject)
        status = "Skipped"
        if is_excluded(sender, subject, rules):
            status = "Excluded"
        elif unsub_link:
            try:
                driver.get(unsub_link)
                status = "Unsubscribed"
                unsubscribed_count += 1
            except Exception as e:
                status = f"Failed: {e}"
        else:
            status = "No Unsubscribe Link"
        results.append({
            "Sender": sender,
            "Subject": subject,
            "Category": category,
            "Unsubscribe Link": unsub_link,
            "Status": status
        })
        progress.progress((idx + 1) / len(mail_ids))
        status_text.text(f"Processing {idx + 1} of {len(mail_ids)}: {subject[:50]}")
    driver.quit()
    progress.empty()
    status_text.empty()
    return results, unsubscribed_count

# --- Main Workflow ---
if start_btn:
    with st.spinner("Authenticating and scanning emails..."):
        token_path = os.path.join(tempfile.gettempdir(), "gmail_token.json")
        service = build_gmail_service(token_path, creds_path)
        # Build search query
        search_query = ""
        if scan_mode == "Only unread/new mails":
            search_query = "is:unread"
        mail_ids = get_mail_ids(service, "me", search_query, max_emails)
        if not mail_ids:
            st.warning("No emails found matching your criteria.")
            st.stop()
        results, unsub_count = run_analysis_and_unsubscribe(service, mail_ids, exclude_rules)
        df = pd.DataFrame(results)

    # --- Section: Email Insights ---
    st.markdown('<div class="section-header">📊 Email Insights</div>', unsafe_allow_html=True)
    total_mails = len(df)
    unread_mails = df["Category"].str.contains("New/Unread").sum()
    spam_mails = df["Category"].str.contains("Spam|Promotions", case=False).sum()
    important_mails = df["Category"].str.contains("Important", case=False).sum()

    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        st.markdown(f'<div class="metric-card"><h3>📬 Total Mails</h3><h2>{total_mails}</h2></div>', unsafe_allow_html=True)
    with col2:
        st.markdown(f'<div class="metric-card"><h3>🆕 New/Unread</h3><h2>{unread_mails}</h2></div>', unsafe_allow_html=True)
    with col3:
        st.markdown(f'<div class="metric-card"><h3>⚠️ Spam/Promotions</h3><h2>{spam_mails}</h2></div>', unsafe_allow_html=True)
    with col4:
        st.markdown(f'<div class="metric-card"><h3>⭐ Important</h3><h2>{important_mails}</h2></div>', unsafe_allow_html=True)
    with col5:
        st.markdown(f'<div class="metric-card"><h3>✅ Unsubscribed</h3><h2>{unsub_count}</h2></div>', unsafe_allow_html=True)

    # --- Section: Analytics Overview ---
    st.header("📈 Analytics Overview")
    pie_data = df["Category"].value_counts().reset_index()
    pie_data.columns = ["Category", "Count"]
    fig_pie = px.pie(pie_data, names="Category", values="Count", title="Mail Category Distribution")
    st.plotly_chart(fig_pie, use_container_width=True)

    bar_data = df["Status"].value_counts().reset_index()
    bar_data.columns = ["Status", "Count"]
    fig_bar = px.bar(bar_data, x="Status", y="Count", title="Unsubscribe Status Distribution")
    st.plotly_chart(fig_bar, use_container_width=True)

    # --- Section: Data Display ---
    st.header("📋 Scanned Email Details")
    st.dataframe(df)
    csv = df.to_csv(index=False).encode('utf-8')
    st.download_button("📥 Download CSV Report", data=csv, file_name="gmail_dashboard_report.csv", mime="text/csv")

# Clean up temp credentials file
if os.path.exists(creds_path):
    os.remove(creds_path)
