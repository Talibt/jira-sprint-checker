import streamlit as st
import pandas as pd
import requests
import os
from dotenv import load_dotenv
from requests.auth import HTTPBasicAuth
import datetime
import pytz
from jira_utils import get_user_issues_worklog

# --- CONSTANTS ---
WORKDAY_SECONDS = 8 * 60 * 60  # 8 hours, to match JIRA's workday length
ISRAEL_TZ = pytz.timezone('Asia/Jerusalem')
JIRA_BASE_URL = "https://jira.tipalti.com:7000/browse/"

def round_to_workday_fraction(seconds):
    """Round seconds to nearest workday fraction
    Examples:
        57600 (8h) -> 2.0 days
        46800 (6.5h) -> 1.5 days
        36000 (10h) -> 1.25 days
        10800 (1.5h) -> 0.3 days
        21600 (3h) -> 0.6 days
    """
    # Convert to days first
    days = seconds / WORKDAY_SECONDS
    
    # Define the rounding intervals
    intervals = [0.0, 0.3, 0.5, 0.6, 1.0, 1.25, 1.5, 2.0]
    
    # Find the closest interval
    closest = min(intervals, key=lambda x: abs(x - days))
    return closest

def run_worklog_dashboard(config):
    user_capacity = config["user_capacity"]
    sprint_config = config["sprint_config"]
    SPRINT_NAME = config["SPRINT_NAME"]
    user_idle_days = config["user_idle_days"]

    load_dotenv()
    JIRA_URL = os.getenv('JIRA_URL')
    USERNAME = os.getenv('JIRA_USERNAME')
    PASSWORD = os.getenv('JIRA_PASSWORD')

    def get_worklog_df(issues, username):
        rows = []
        sprint_start = datetime.datetime.strptime(sprint_config["start_date"], "%Y-%m-%d").date()
        sprint_end = datetime.datetime.strptime(sprint_config["end_date"], "%Y-%m-%d").date()
        username_clean = username.strip().lower()

        for issue in issues:
            issue_key = issue["key"]
            issue_summary = issue["fields"].get("summary", "")
            worklogs = issue["fields"].get("worklog", {}).get("worklogs", [])

            for worklog in worklogs:
                author_name = worklog.get("author", {}).get("displayName", "").strip().lower()
                if author_name != username_clean:
                    continue
                worklog_date = datetime.datetime.strptime(
                    worklog.get("started", "").split("T")[0], "%Y-%m-%d"
                ).date()
                if sprint_start <= worklog_date <= sprint_end:
                    seconds = worklog.get("timeSpentSeconds", 0)
                    days = round_to_workday_fraction(seconds)
                    rows.append({
                        "Date": worklog_date,
                        "Issue": f'<a href="{JIRA_BASE_URL}{issue_key}" target="_blank">{issue_key}</a>',
                        "Summary": issue_summary,
                        "Time Spent (days)": days
                    })
        if not rows:
            return pd.DataFrame(columns=["Date", "Issue", "Summary", "Time Spent (days)"])
        df = pd.DataFrame(rows)
        df = df.sort_values(by=["Date", "Issue"])
        total_days = df["Time Spent (days)"].sum()
        total_row = {
            "Date": "",
            "Issue": "Total",
            "Summary": "",
            "Time Spent (days)": total_days
        }
        final_df = pd.concat([df, pd.DataFrame([total_row])], ignore_index=True)
        return final_df

    st.header('Worklog Overview')
    usernames = list(user_capacity.keys())
    for username in usernames:
        st.subheader(username)
        try:
            issues = get_user_issues_worklog(username, SPRINT_NAME)
            worklog_df = get_worklog_df(issues, username)
            if worklog_df is not None and len(worklog_df) > 0:
                st.write(worklog_df.to_html(escape=False, index=False), unsafe_allow_html=True)
            else:
                st.write("No worklog entries found for this user in the current sprint.")
        except Exception as e:
            st.error(f"Error for {username}: {e}") 