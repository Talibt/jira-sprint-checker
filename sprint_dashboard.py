import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
import requests
import os
from dotenv import load_dotenv
from requests.auth import HTTPBasicAuth
import datetime
import pytz
import matplotlib.ticker as mticker
import re
from collections import Counter

# --- CONSTANTS ---
WORKDAY_SECONDS = 8 * 60 * 60  # 8 hours, to match JIRA's workday length
ISRAEL_TZ = pytz.timezone('Asia/Jerusalem')
JIRA_BASE_URL = "https://jira.tipalti.com:7000/browse/"

# --- HELPER FUNCTIONS ---
def extract_sprint_name_from_string(sprint_str):
    """Extract sprint name from JIRA sprint string representation
    Example: com.atlassian.greenhopper.service.sprint.Sprint@...name=Sync_Tesla_2025_26,... -> Sync_Appsolute_2025_26
    """
    if not sprint_str:
        return ""
    # Look for name= pattern
    match = re.search(r'name=([^,]+)', str(sprint_str))
    if match:
        return match.group(1).strip()
    return ""

# --- DASHBOARD MAIN FUNCTION ---
def run_dashboard(config):
    user_capacity = config["user_capacity"]
    sprint_config = config["sprint_config"]
    SPRINT_NAME = config["SPRINT_NAME"]
    user_idle_days = config["user_idle_days"]

    load_dotenv()
    JIRA_URL = os.getenv('JIRA_URL')
    USERNAME = os.getenv('JIRA_USERNAME')
    PASSWORD = os.getenv('JIRA_PASSWORD')
    
    # Status icon mapping based on actual statuses from JIRA
    # Fetched once: Abandoned, Backlog, Code Review, Deployed to Production, 
    # Deployed to Sandbox, Development done, In Development, Track
    STATUS_ICON_MAP = {
        "Development done": "✅",
        "Backlog": "🔵",
        "In Development": "🟡",
        "Code Review": "🟡",
        "Deployed to Production": "✅",
        "Deployed to Sandbox": "",
        "Abandoned": "❌",
        "Track": "🟡",
        "DONE": "✅",
        "To Do": "🔵"
    }

    def get_user_issues(username):
        # Fetch both parent issues and subtasks assigned to the user
        jql = f'assignee = "{username}" AND Sprint = "{SPRINT_NAME}" AND status not in ("Deployed to Production", Abandoned, DONE, Verified, "Development done") ORDER BY rank ASC'
        url = f"{JIRA_URL}/rest/api/2/search"
        params = {
            "jql": jql,
            "fields": "summary,customfield_10004,timetracking,timeoriginalestimate,timeestimate,timespent,status,priority,issuetype,rank,worklog,customfield_10500,parent",
            "maxResults": 100
        }
        try:
            response = requests.get(url, params=params, auth=HTTPBasicAuth(USERNAME, PASSWORD), timeout=10)
            response.raise_for_status()
            return response.json()["issues"]
        except requests.exceptions.Timeout:
            st.error(f"Timeout: JIRA request for {username} took too long.")
            return []
        except Exception as e:
            st.error(f"Error fetching data for {username}: {e}")
            return []

    def get_initiatives():
        """Fetch all Initiatives with customfield_16800 = 'Tesla' and Created > '2025-05-01', excluding Done and Abandoned"""
        # Base JQL query - fetch all initiatives without quarter filtering, excluding Done and Abandoned
        jql = 'project = SYNC AND issuetype = Initiative AND cf[16800] = "Tesla" AND created >= "2024-01-01" AND status not in (Done, Abandoned)'
        jql += ' ORDER BY created DESC'
        
        url = f"{JIRA_URL}/rest/api/2/search"
        params = {
            "jql": jql,
            "fields": "summary,status,created,updated,assignee,reporter,issuetype,customfield_16800,customfield_16900",
            "maxResults": 500
        }
        try:
            response = requests.get(url, params=params, auth=HTTPBasicAuth(USERNAME, PASSWORD), timeout=30)
            response.raise_for_status()
            return response.json()["issues"]
        except requests.exceptions.Timeout:
            st.error("Timeout: JIRA request took too long. Please try again.")
            return []
        except Exception as e:
            st.error(f"Error fetching Initiatives: {e}")
            return []

    def get_issues_for_epic(epic_key):
        """Fetch all issues (all types) linked to an Epic via Epic Link custom field (cf[10500])"""
        url = f"{JIRA_URL}/rest/api/2/search"
        
        # All issues are linked via Epic Link custom field (cf[10500])
        jql_options = [
            f'project = SYNC AND cf[10500] = "{epic_key}" ORDER BY key ASC',
            f'project = SYNC AND "Epic Link" = "{epic_key}" ORDER BY key ASC',
            f'project = SYNC AND customfield_10500 = "{epic_key}" ORDER BY key ASC',
        ]
        
        params = {
            "fields": "summary,status,customfield_10007,issuetype",
            "maxResults": 100
        }
        
        for jql in jql_options:
            try:
                params["jql"] = jql
                response = requests.get(url, params=params, auth=HTTPBasicAuth(USERNAME, PASSWORD), timeout=10)
                response.raise_for_status()
                issues = response.json()["issues"]
                if issues:
                    return issues
            except Exception as e:
                # Try next option
                continue
        
        # If JQL doesn't work, try fetching all issues and filter by custom field
        try:
            jql = 'project = SYNC ORDER BY key ASC'
            params = {
                "jql": jql,
                "fields": "summary,status,customfield_10500,customfield_10007,issuetype",
                "maxResults": 500
            }
            response = requests.get(url, params=params, auth=HTTPBasicAuth(USERNAME, PASSWORD), timeout=30)
            response.raise_for_status()
            all_issues = response.json()["issues"]
            
            # Filter issues where Epic Link matches epic_key
            filtered_issues = []
            for issue in all_issues:
                epic_link = issue.get("fields", {}).get("customfield_10500")
                if epic_link:
                    # customfield_10500 can be a string or a dict with 'key' or 'value'
                    if isinstance(epic_link, dict):
                        link_key = epic_link.get("key") or epic_link.get("value")
                    else:
                        link_key = str(epic_link)
                    
                    if link_key == epic_key or link_key.upper() == epic_key.upper():
                        filtered_issues.append(issue)
            
            if filtered_issues:
                return filtered_issues
        except Exception as e:
            pass
        
        return []

    def get_epics_for_initiative(initiative_key):
        """Fetch epics linked to an Initiative via Parent Link custom field (cf[17001])"""
        url = f"{JIRA_URL}/rest/api/2/search"
        
        # The Epics are linked via Parent Link custom field (cf[17001])
        # Try different formats for the custom field
        jql_options = [
            f'project = SYNC AND issuetype = Epic AND cf[17001] = "{initiative_key}" ORDER BY key ASC',
            f'project = SYNC AND issuetype = Epic AND "Parent Link" = "{initiative_key}" ORDER BY key ASC',
            f'project = SYNC AND issuetype = Epic AND customfield_17001 = "{initiative_key}" ORDER BY key ASC',
        ]
        
        params = {
            "fields": "summary,status",
            "maxResults": 100
        }
        
        for jql in jql_options:
            try:
                params["jql"] = jql
                response = requests.get(url, params=params, auth=HTTPBasicAuth(USERNAME, PASSWORD), timeout=10)
                response.raise_for_status()
                issues = response.json()["issues"]
                if issues:
                    return issues
            except Exception as e:
                # Try next option
                continue
        
        # If JQL doesn't work, try fetching all epics and filter by custom field
        try:
            jql = 'project = SYNC AND issuetype = Epic ORDER BY key ASC'
            params = {
                "jql": jql,
                "fields": "summary,status,customfield_17001",
                "maxResults": 500
            }
            response = requests.get(url, params=params, auth=HTTPBasicAuth(USERNAME, PASSWORD))
            response.raise_for_status()
            all_epics = response.json()["issues"]
            
            # Filter epics where Parent Link matches initiative_key
            filtered_epics = []
            for epic in all_epics:
                parent_link = epic.get("fields", {}).get("customfield_17001")
                if parent_link:
                    # customfield_17001 can be a string or a dict with 'key' or 'value'
                    if isinstance(parent_link, dict):
                        parent_key = parent_link.get("key") or parent_link.get("value")
                    else:
                        parent_key = str(parent_link)
                    
                    if parent_key == initiative_key:
                        filtered_epics.append(epic)
            
            if filtered_epics:
                return filtered_epics
        except Exception as e:
            pass
        
        return []

    def extract_quarter_from_issue(issue):
        """Extract quarter from customfield_16900 only"""
        fields = issue["fields"]
        
        # Get quarter directly from customfield_16900
        quarter_field = fields.get("customfield_16900", "")
        if quarter_field:
            # customfield_16900 can be a string or a dict with 'value' key
            if isinstance(quarter_field, dict):
                quarter = quarter_field.get("value", "") or str(quarter_field)
            else:
                quarter = str(quarter_field)
            
            if quarter and quarter.strip():
                return quarter.strip()
        
        # Return empty string if customfield_16900 is not available
        return ""

    def initiatives_to_df(issues):
        """Convert Initiatives to DataFrame"""
        rows = []
        for issue in issues:
            fields = issue["fields"]
            
            # Extract quarter
            quarter = extract_quarter_from_issue(issue)
            
            issue_key = issue["key"]
            issue_link = f'<a href="{JIRA_BASE_URL}{issue_key}" target="_blank">{issue_key}</a>'
            
            rows.append({
                "Key": issue_link,
                "Summary": fields.get("summary", ""),
                "Status": fields.get("status", {}).get("name", ""),
                "Quarter": quarter
            })
        
        if not rows:
            return pd.DataFrame()
        
        df = pd.DataFrame(rows)
        return df

    def get_worklog_df(issues, username):
        rows = []
        sprint_start = datetime.datetime.strptime(sprint_config["start_date"], "%Y-%m-%d").date()
        sprint_end = datetime.datetime.strptime(sprint_config["end_date"], "%Y-%m-%d").date()
        
        for issue in issues:
            issue_key = issue["key"]
            issue_summary = issue["fields"].get("summary", "")
            worklogs = issue["fields"].get("worklog", {}).get("worklogs", [])
            
            for worklog in worklogs:
                # Only include worklogs by the assigned user
                if worklog.get("author", {}).get("displayName") != username:
                    continue
                    
                # Parse worklog date
                worklog_date = datetime.datetime.strptime(
                    worklog.get("started", "").split("T")[0], 
                    "%Y-%m-%d"
                ).date()
                
                # Only include worklogs within sprint dates
                if sprint_start <= worklog_date <= sprint_end:
                    # Convert seconds to days
                    seconds = worklog.get("timeSpentSeconds", 0)
                    days = round((seconds / WORKDAY_SECONDS) * 2) / 2
                    
                    rows.append({
                        "Date": worklog_date,
                        "Issue": f'<a href="{JIRA_BASE_URL}{issue_key}" target="_blank">{issue_key}</a>',
                        "Summary": issue_summary,
                        "Time Spent (days)": days
                    })
        
        if not rows:
            return pd.DataFrame()
            
        df = pd.DataFrame(rows)
        # Sort by date and group by date to show total per day
        df = df.sort_values(by="Date")
        daily_totals = df.groupby("Date")["Time Spent (days)"].sum().reset_index()
        daily_totals["Issue"] = "Total"
        daily_totals["Summary"] = ""
        
        # Combine original rows with daily totals
        final_df = pd.concat([df, daily_totals]).sort_values(by=["Date", "Issue"])
        return final_df

    def issues_to_df(issues):
        rows = []
        epic_summary_cache = {}
        for issue in issues:
            fields = issue["fields"]
            # Filter out issues with status 'Verified' or 'Development done'
            status_name = fields.get("status", {}).get("name", "").lower()
            if status_name in ["verified", "development done"]:
                continue
            icon_url = fields.get("issuetype", {}).get("iconUrl", "")
            icon_md = f'<img src="{icon_url}" width="24">' if icon_url else ""
            # Try time tracking fields first, then fall back to story points
            remaining_seconds = (
                fields.get("timetracking", {}).get("remainingEstimateSeconds", 0)
                or fields.get("timeestimate", 0)
                or 0
            )
            
            # If no time tracking data, use story points as days (customfield_10004)
            if remaining_seconds == 0:
                story_points = fields.get("customfield_10004", 0)
                if story_points and story_points > 0:
                    remaining_seconds = story_points * WORKDAY_SECONDS  # Convert story points to seconds
            
            issue_key = issue["key"]
            remaining_days = round((remaining_seconds / WORKDAY_SECONDS) * 2) / 2
            
            issue_link = f'<a href="{JIRA_BASE_URL}{issue_key}" target="_blank">{issue_key}</a>'

            # Extract Epic Key from customfield_10500
            epic_key = fields.get("customfield_10500", "")
            epic_summary = ""
            epic_link = ""
            print(f"[DEBUG] Issue {issue_key} - Epic key: {epic_key}")
            if epic_key:
                if epic_key in epic_summary_cache:
                    epic_summary = epic_summary_cache[epic_key]
                    print(f"[DEBUG] Epic summary from cache for {epic_key}: {epic_summary}")
                else:
                    # Fetch Epic summary from Jira
                    try:
                        url = f"{JIRA_BASE_URL.replace('/browse/', '')}/rest/api/2/issue/{epic_key}"
                        print(f"[DEBUG] Fetching epic summary from: {url}")
                        from requests.auth import HTTPBasicAuth
                        import os
                        from dotenv import load_dotenv
                        load_dotenv()
                        JIRA_USERNAME = os.getenv('JIRA_USERNAME')
                        JIRA_PASSWORD = os.getenv('JIRA_PASSWORD')
                        import requests
                        response = requests.get(url, auth=HTTPBasicAuth(JIRA_USERNAME, JIRA_PASSWORD), timeout=10)
                        print(f"[DEBUG] Epic fetch status code: {response.status_code}")
                        if response.status_code == 200:
                            epic_data = response.json()
                            epic_summary = epic_data["fields"].get("summary", epic_key)
                            print(f"[DEBUG] Epic summary fetched for {epic_key}: {epic_summary}")
                            epic_summary_cache[epic_key] = epic_summary
                        else:
                            print(f"[DEBUG] Epic fetch failed for {epic_key}, using key as summary.")
                            epic_summary = epic_key
                    except Exception as e:
                        print(f"Error fetching epic summary for {epic_key}: {e}")
                        epic_summary = epic_key
                # Create hyperlink
                epic_link = f'<a href="{JIRA_BASE_URL}{epic_key}" target="_blank">{epic_summary}</a>'
            else:
                epic_link = ""

            rows.append({
                "Type": icon_md,
                "Id": issue_link,
                "Task Name": fields.get("summary", ""),
                "Status": fields.get("status", {}).get("name", ""),
                "Epic": epic_link,
                "Estimated Time": fields.get("customfield_10004", "N/A"),
                "Remaining Days": remaining_days,
                "_rank": fields.get("rank", "")  # Hidden column for sorting
            })
        df = pd.DataFrame(rows)
        if not df.empty:
            df = df.sort_values(by="_rank").drop(columns=["_rank"])
        return df

    def get_idle_fraction_for_day(d, team_idle_days, user_days):
        team_fraction = team_idle_days.get(d, 0.0)
        user_fraction = user_days.get(d, 0.0)
        return min(team_fraction + user_fraction, 1.0)

    def calculate_days_left(username):
        sprint_start = datetime.datetime.strptime(sprint_config["start_date"], "%Y-%m-%d").date()
        sprint_end = datetime.datetime.strptime(sprint_config["end_date"], "%Y-%m-%d").date()
        now = datetime.datetime.now(ISRAEL_TZ)
        today = now.date()
        
        # Only consider up to sprint_end (not today if after sprint_end)
        last_date = min(today, sprint_end)
        
        print(f"\nDebug for {username}:")
        print(f"Today: {today}, Current hour: {now.hour}")
        print(f"Sprint start: {sprint_start}")
        print(f"Sprint end: {sprint_end}")
        
        # Get idle days configuration
        team_idle_days_raw = sprint_config.get("team_idle_days", [])
        team_idle_days = {}
        for entry in team_idle_days_raw:
            if isinstance(entry, dict):
                d = datetime.datetime.strptime(entry["date"], "%Y-%m-%d").date()
                team_idle_days[d] = entry.get("fraction", 1.0)
            else:
                d = datetime.datetime.strptime(entry, "%Y-%m-%d").date()
                team_idle_days[d] = 1.0
        
        user_days_raw = user_idle_days.get(username, [])
        user_days = {}
        for entry in user_days_raw:
            if isinstance(entry, dict):
                d = datetime.datetime.strptime(entry["date"], "%Y-%m-%d").date()
                user_days[d] = entry.get("fraction", 1.0)
            else:
                d = datetime.datetime.strptime(entry, "%Y-%m-%d").date()
                user_days[d] = 1.0

        print(f"Team idle days: {team_idle_days}")
        print(f"User idle days: {user_days}")

        # Start with user's capacity
        user_capacity_days = user_capacity.get(username, 0.0)
        print(f"User capacity: {user_capacity_days} days")
        
        # Calculate remaining days
        remaining_days = user_capacity_days
        current_date = sprint_start
        while current_date <= last_date:
            if current_date.weekday() < 5:  # Only count weekdays
                # Don't subtract work from the first day of sprint if it's today
                # (the first day hasn't passed yet)
                is_first_day_and_today = (current_date == sprint_start and current_date == today)
                
                team_idle = team_idle_days.get(current_date, 0.0)
                user_idle = user_days.get(current_date, 0.0)
                total_idle = min(team_idle + user_idle, 1.0)
                
                # Subtract (1 - total_idle) to handle half days
                # Skip subtraction for the first day of sprint if it's today
                if total_idle < 1.0 and not is_first_day_and_today:
                    days_to_subtract = 1.0 - total_idle
                    remaining_days -= days_to_subtract
                    if total_idle == 0.5:
                        print(f"[DEBUG] Day {current_date}: half idle, subtract {days_to_subtract}, remaining={remaining_days}")
                    else:
                        print(f"[DEBUG] Day {current_date}: not idle, subtract {days_to_subtract}, remaining={remaining_days}")
                elif is_first_day_and_today:
                    print(f"[DEBUG] Day {current_date}: first day of sprint (today), skip subtraction, remaining={remaining_days}")
                else:
                    print(f"[DEBUG] Day {current_date}: full idle, subtract 0, remaining={remaining_days}")
                print(f"Date {current_date} (weekday {current_date.weekday()}): team_idle={team_idle}, user_idle={user_idle}, total_idle={total_idle}, remaining={remaining_days}")
            current_date += datetime.timedelta(days=1)
        
        print(f"Total remaining days before rounding: {remaining_days}")
        # Round to nearest half day
        result = round(remaining_days * 2) / 2
        print(f"Final result before cap: {result}\n")
        result = max(0, result)
        print(f"Final result after cap: {result}\n")
        return result

    def calculate_total_sprint_capacity(username):
        sprint_start = datetime.datetime.strptime(sprint_config["start_date"], "%Y-%m-%d").date()
        sprint_end = datetime.datetime.strptime(sprint_config["end_date"], "%Y-%m-%d").date()
        team_idle_days_raw = sprint_config.get("team_idle_days", [])
        team_idle_days = {}
        for entry in team_idle_days_raw:
            if isinstance(entry, dict):
                d = datetime.datetime.strptime(entry["date"], "%Y-%m-%d").date()
                team_idle_days[d] = entry.get("fraction", 1.0)
            else:
                d = datetime.datetime.strptime(entry, "%Y-%m-%d").date()
                team_idle_days[d] = 1.0
        user_days_raw = user_idle_days.get(username, [])
        user_days = {}
        for entry in user_days_raw:
            if isinstance(entry, dict):
                d = datetime.datetime.strptime(entry["date"], "%Y-%m-%d").date()
                user_days[d] = entry.get("fraction", 1.0)
            else:
                d = datetime.datetime.strptime(entry, "%Y-%m-%d").date()
                user_days[d] = 1.0

        total_workdays = 0.0
        for i in range((sprint_end - sprint_start).days + 1):
            d = sprint_start + datetime.timedelta(days=i)
            if d.weekday() < 5:
                idle_fraction = get_idle_fraction_for_day(d, team_idle_days, user_days)
                total_workdays += 1.0 - idle_fraction
        return total_workdays

    def plot_workload_bar(ax, labels, values, colors, capacity_line, capacity_label="Capacity", show_capacity_line=True):
        bars = ax.bar(labels, values, color=colors, width=0.5)
        for i, bar in enumerate(bars):
            height = bar.get_height()
            y_offset = 0.15 if i == 1 and abs(bars[0].get_height() - height) < 0.2 else 0
            ax.text(
                bar.get_x() + bar.get_width() / 2.,
                height + y_offset,
                f"{height:.1f}",
                ha="center",
                va="bottom",
                fontsize=11,
                fontweight="bold",
                color="#222",
                fontname="Arial"
            )
        ax.set_ylabel("Days", fontsize=11, labelpad=10)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.grid(axis="y", linestyle="--", alpha=0.7)
        ax.set_axisbelow(True)
        ax.yaxis.set_major_locator(mticker.MaxNLocator(integer=False))
        if show_capacity_line:
            ax.axhline(capacity_line, color="black", linewidth=2, label=capacity_label)
            ax.legend(loc="upper right", fontsize=9, frameon=False)
        else:
            blue_bar = bars[0]
            bar_x = blue_bar.get_x()
            bar_width = blue_bar.get_width()
            ax.plot([bar_x, bar_x + bar_width], [capacity_line, capacity_line], color="black", linewidth=2)

    def get_sprint_history_data(username):
        """Get story points data for a user from sprint 11 onwards"""
        load_dotenv()
        JIRA_URL = os.getenv('JIRA_URL')
        USERNAME = os.getenv('JIRA_USERNAME')
        PASSWORD = os.getenv('JIRA_PASSWORD')
        
        # Get all sprints from sprint 11 onwards
        sprints_data = {}
        
        # We'll search for sprints that contain "11" or higher in their name
        # This is a simplified approach - you might need to adjust based on your sprint naming convention
        for sprint_num in range(11, 25):  # Assuming we go up to sprint 24
            sprint_name = f"Sync_Appsolute_2025_{sprint_num}"
            
            jql = f'project = SYNC AND assignee = "{username}" AND Sprint = "{sprint_name}" AND status = Done'
            url = f"{JIRA_URL}/rest/api/2/search"
            params = {
                "jql": jql,
                "fields": "summary,customfield_10004,status",
                "maxResults": 100
            }
            
            try:
                response = requests.get(url, params=params, auth=HTTPBasicAuth(USERNAME, PASSWORD), timeout=10)
                if response.status_code == 200:
                    data = response.json()
                    issues = data["issues"]
                    
                    total_story_points = 0
                    for issue in issues:
                        story_points = issue["fields"].get("customfield_10004", 0)
                        if story_points:
                            total_story_points += story_points
                    
                    if total_story_points > 0:
                        sprints_data[sprint_name] = total_story_points
                        
            except Exception as e:
                print(f"Error fetching data for {username} in sprint {sprint_name}: {e}")
                continue
                
        return sprints_data

    def run_storypoints_history_dashboard(config):
        """Display story points history for all users from sprint 11 onwards"""
        user_capacity = config["user_capacity"]
        
        st.header('📈 Story Points History - Sprint 11+')
        st.markdown("Showing completed story points for each developer from sprint 11 onwards")
        
        # Create a container for the data
        data_container = st.container()
        
        with data_container:
            # Get data for all users
            all_users_data = {}
            progress_bar = st.progress(0)
            total_users = len(user_capacity)
            
            for i, username in enumerate(user_capacity.keys()):
                st.text(f"Loading data for {username}...")
                all_users_data[username] = get_sprint_history_data(username)
                progress_bar.progress((i + 1) / total_users)
            
            # Create a summary table
            st.subheader("Summary Table")
            
            # Get all unique sprints
            all_sprints = set()
            for user_data in all_users_data.values():
                all_sprints.update(user_data.keys())
            all_sprints = sorted(all_sprints)
            
            # Create summary DataFrame
            summary_data = []
            for username in user_capacity.keys():
                user_data = all_users_data[username]
                row = {"Developer": username}
                total_points = 0
                
                for sprint in all_sprints:
                    points = user_data.get(sprint, 0)
                    row[sprint] = points
                    total_points += points
                
                row["Total"] = total_points
                summary_data.append(row)
            
            if summary_data:
                summary_df = pd.DataFrame(summary_data)
                st.dataframe(summary_df, use_container_width=True)
                
                # Create a chart
                st.subheader("Story Points Chart")
                
                # Prepare data for plotting
                chart_data = []
                for username in user_capacity.keys():
                    user_data = all_users_data[username]
                    for sprint, points in user_data.items():
                        chart_data.append({
                            "Developer": username,
                            "Sprint": sprint,
                            "Story Points": points
                        })
                
                if chart_data:
                    chart_df = pd.DataFrame(chart_data)
                    
                    # Create a bar chart
                    fig, ax = plt.subplots(figsize=(12, 6))
                    
                    # Group by sprint and create stacked bars
                    sprint_groups = chart_df.groupby('Sprint')
                    developers = list(user_capacity.keys())
                    colors = plt.cm.Set3(range(len(developers)))
                    
                    bottom = [0] * len(sprint_groups)
                    x_pos = range(len(sprint_groups))
                    
                    for i, dev in enumerate(developers):
                        dev_points = []
                        for sprint in sprint_groups.groups.keys():
                            dev_sprint_data = chart_df[(chart_df['Developer'] == dev) & (chart_df['Sprint'] == sprint)]
                            points = dev_sprint_data['Story Points'].sum() if not dev_sprint_data.empty else 0
                            dev_points.append(points)
                        
                        ax.bar(x_pos, dev_points, bottom=bottom, label=dev, color=colors[i])
                        bottom = [b + p for b, p in zip(bottom, dev_points)]
                    
                    ax.set_xlabel('Sprint')
                    ax.set_ylabel('Story Points')
                    ax.set_title('Story Points Completed by Developer per Sprint')
                    ax.legend(bbox_to_anchor=(1.05, 1), loc='upper left')
                    ax.set_xticks(x_pos)
                    ax.set_xticklabels(sprint_groups.groups.keys(), rotation=45)
                    
                    plt.tight_layout()
                    st.pyplot(fig)
                else:
                    st.info("No story points data found for the selected sprints.")
            else:
                st.info("No completed story points found for any developer in the selected sprints.")

    def plot_tiny_horizontal_workload_bar(ax, labels, values, colors, capacity_line, capacity_label="User Capacity"):
        bars = ax.barh(labels, values, color=colors, height=0.16)
        for bar in bars:
            width = bar.get_width()
            ax.text(capacity_line + 0.7, bar.get_y() + bar.get_height()/2., f'{width:.1f}',
                    ha='left', va='center', fontsize=6, color='#222', fontname='Arial')
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.grid(axis='x', linestyle='--', alpha=0.7)
        ax.set_axisbelow(True)
        ax.xaxis.set_major_locator(mticker.MaxNLocator(integer=False))
        ax.set_xlabel("")
        ax.set_xticks([])
        ax.set_yticks([0, 1])
        ax.set_yticklabels(labels, fontsize=5, color='#222', fontname='Arial')
        # Use a fixed scale based on capacity_line to ensure consistent blue bar lengths
        max_value = max(capacity_line + 2, max(values) + 1)
        ax.set_xlim(0, max_value)
        blue_bar = bars[0]
        ax.plot([capacity_line, capacity_line], 
                [blue_bar.get_y(), blue_bar.get_y() + blue_bar.get_height()], 
                color='black', linewidth=1)
        plt.subplots_adjust(left=0.32, right=0.98, top=0.95, bottom=0.15)

    st.markdown(
        f"""
        <div style='display: flex; align-items: flex-start; justify-content: space-between;'>
            <h1 style='margin-bottom: 0; margin-right: 18px; text-align: left;'>📊 Jira Sprint Tracker</h1>
            <div style='text-align: right;'>
                <span style='background-color:#e3f2fd; color:#222; padding:6px 18px; border-radius:8px; font-size:1.1em;'>{SPRINT_NAME}</span><br>
                <span style='background-color:#f5f6fa; color:#222; padding:3px 12px; border-radius:8px; font-size:0.95em; margin-top:10px; display:inline-block;'>{sprint_config['start_date']} - {sprint_config['end_date']}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )
    st.markdown("""
    <style>
        .stDataFrame thead tr th {background-color: #e3f2fd; font-weight: bold;}
    </style>
    """, unsafe_allow_html=True)

    usernames = list(user_capacity.keys())
    tabs = st.tabs(["Team Dashboard"] + usernames + ["Initiatives"])
    for i, tab in enumerate(tabs):
        with tab:
            if i == 0:
                st.header('Team Workload Overview')
                for username in usernames:
                    issues = get_user_issues(username)
                    st.text(username)
                    planned_work = calculate_days_left(username)
                    total_remaining_time = sum(
                        (issue["fields"].get("timetracking", {}).get("remainingEstimateSeconds", 0) or
                         issue["fields"].get("timeestimate", 0) or 0)
                        for issue in issues
                    ) / WORKDAY_SECONDS
                    remaining_time = round(total_remaining_time * 2) / 2
                    labels = ["Days Left in Sprint", "Remaining Time (days)"]
                    rem_color = "#2EC4B6" if remaining_time <= planned_work else "#FF6B6B"
                    colors = ["#4FC3F7", rem_color]
                    fig, ax = plt.subplots(figsize=(1.2, 0.4))
                    plot_tiny_horizontal_workload_bar(ax, labels, [planned_work, remaining_time], colors, user_capacity[username], capacity_label="User Capacity")
                    st.pyplot(fig, use_container_width=False)
            elif i == len(tabs) - 1:  # Initiatives tab
                st.header('📋 Initiatives - SyncEngine')
                
                # Fetch initiatives first to extract quarters from actual data
                with st.spinner("Loading initiatives..."):
                    try:
                        initiatives = get_initiatives()
                        
                        if not initiatives:
                            st.info("No initiatives found.")
                        else:
                            df = initiatives_to_df(initiatives)
                            
                            if df.empty:
                                st.info("No initiatives found.")
                            else:
                                # Extract unique quarters directly from cf[16900] in initiatives
                                quarters_set = set()
                                for issue in initiatives:
                                    fields = issue["fields"]
                                    quarter_field = fields.get("customfield_16900", "")
                                    if quarter_field:
                                        if isinstance(quarter_field, dict):
                                            quarter = quarter_field.get("value", "") or str(quarter_field)
                                        else:
                                            quarter = str(quarter_field)
                                        
                                        if quarter and str(quarter).strip():
                                            quarters_set.add(str(quarter).strip())
                                
                                # Also add quarters from DataFrame (in case some were extracted differently)
                                for quarter in df["Quarter"]:
                                    if quarter and str(quarter).strip():
                                        quarters_set.add(str(quarter).strip())
                                
                                # Sort quarters (convert to list and sort)
                                quarters_list = sorted(list(quarters_set))
                                
                                # Determine current quarter based on today's date
                                now = datetime.datetime.now(ISRAEL_TZ)
                                current_month = now.month
                                current_year = now.year
                                current_year_short = current_year % 100  # Get last 2 digits (25 for 2025)
                                
                                # Determine current quarter (Q1: Jan-Mar, Q2: Apr-Jun, Q3: Jul-Sep, Q4: Oct-Dec)
                                if current_month <= 3:
                                    current_quarter = 1
                                elif current_month <= 6:
                                    current_quarter = 2
                                elif current_month <= 9:
                                    current_quarter = 3
                                else:
                                    current_quarter = 4
                                
                                # Build current quarter pattern (e.g., "25Q4")
                                current_quarter_pattern = f"{current_year_short}Q{current_quarter}"
                                current_quarter_str = None
                                default_index = 0  # Default to "All Quarters"
                                
                                # Try to find current quarter in the list
                                if quarters_list:
                                    # Find all quarters that match current quarter pattern (e.g., "25Q4")
                                    matching_quarters = [q for q in quarters_list if current_quarter_pattern.upper() in q.upper()]
                                    
                                    if matching_quarters:
                                        # Sort to get the first one (lowest PI number) - this should be the current active quarter
                                        # Sort by PI number if available, otherwise by quarter string
                                        def sort_key(q):
                                            # Extract PI number if exists (e.g., "26Q1-PI1" -> 1)
                                            pi_match = re.search(r'PI(\d+)', q.upper())
                                            if pi_match:
                                                return int(pi_match.group(1))
                                            return 0
                                        
                                        matching_quarters_sorted = sorted(matching_quarters, key=sort_key, reverse=False)
                                        current_quarter_str = matching_quarters_sorted[0]
                                
                                # Check if we found any quarters
                                if not quarters_list:
                                    st.warning("⚠️ No quarters found in initiatives. Please check the quarter extraction logic.")
                                    
                                    # Debug: Show sample issue data
                                    with st.expander("🔍 Debug: Show sample issue data"):
                                        if initiatives:
                                            sample_issue = initiatives[0]
                                            fields = sample_issue["fields"]
                                            
                                            # Find all custom fields that might contain quarter
                                            custom_fields_with_quarter = {}
                                            for key, value in fields.items():
                                                if key.startswith("customfield_") or "quarter" in key.lower() or "q1" in str(value).lower() or "q2" in str(value).lower() or "q3" in str(value).lower() or "q4" in str(value).lower():
                                                    custom_fields_with_quarter[key] = str(value)[:200]
                                            
                                            st.json({
                                                "key": sample_issue.get("key", ""),
                                                "summary": fields.get("summary", ""),
                                                "description_type": str(type(fields.get("description", ""))),
                                                "description": str(fields.get("description", ""))[:500],
                                                "all_fields": list(fields.keys()),
                                                "custom_fields_with_quarter_hint": custom_fields_with_quarter
                                            })
                                    
                                    st.info("Showing all initiatives without quarter filtering.")
                                    quarters_list = ["All Quarters"]
                                else:
                                    quarters_list.insert(0, "All Quarters")
                                    
                                    # Try to find current quarter in the list
                                    if current_quarter_str:
                                        for idx, quarter in enumerate(quarters_list):
                                            if quarter != "All Quarters" and current_quarter_str.upper() == quarter.upper():
                                                default_index = idx
                                                break
                                            # Also try partial match
                                            elif quarter != "All Quarters" and current_quarter_str.upper() in quarter.upper():
                                                default_index = idx
                                                break
                                
                                # Quarter selector - default to current quarter if found, otherwise "All Quarters"
                                selected_quarter = st.selectbox("Select Quarter", quarters_list, index=default_index)
                                
                                # Filter by quarter if selected
                                if selected_quarter != "All Quarters":
                                    # Try exact match first
                                    filtered_df = df[df["Quarter"].str.strip().str.upper() == selected_quarter.upper()]
                                    if filtered_df.empty:
                                        # Fallback to contains
                                        filtered_df = df[df["Quarter"].str.contains(selected_quarter, case=False, na=False)]
                                    df = filtered_df
                                
                                if not df.empty:
                                    # Sort by status: In Progress (0), Backlog (1), Done (2), Abandoned (3), others (4)
                                    def get_status_order(status):
                                        if pd.isna(status) or status == "":
                                            return 4
                                        status_lower = str(status).lower()
                                        if "in progress" in status_lower or "inprogress" in status_lower:
                                            return 0
                                        elif "backlog" in status_lower:
                                            return 1
                                        elif "done" in status_lower:
                                            return 2
                                        elif "abandoned" in status_lower:
                                            return 3
                                        else:
                                            return 4
                                    
                                    # Create status order column and sort
                                    df = df.copy()  # Make sure we're working with a copy
                                    df["_status_order"] = df["Status"].apply(get_status_order)
                                    # Sort by status order first, then by Status name for consistent ordering within same status
                                    df = df.sort_values(by=["_status_order", "Status"], ascending=[True, True]).reset_index(drop=True)
                                    df = df.drop(columns=["_status_order"])
                                    
                                    st.markdown(f"**Total Initiatives: {len(df)}**")
                                    
                                    # Create mapping from initiative key to initiative object
                                    initiatives_dict = {issue["key"]: issue for issue in initiatives}
                                    
                                    # Display initiatives with epics
                                    for idx, row in df.iterrows():
                                        # Extract initiative key from the HTML link
                                        key_html = row["Key"]
                                        key_match = re.search(r'>(SYNC-\d+)<', key_html)
                                        if key_match:
                                            initiative_key = key_match.group(1)
                                            initiative = initiatives_dict.get(initiative_key)
                                            
                                            # Display initiative in an expander with all details in the header
                                            status = row['Status']
                                            quarter = row['Quarter'] if row['Quarter'] else 'N/A'
                                            
                                            # Determine background color based on status
                                            status_lower = status.lower()
                                            if "backlog" in status_lower:
                                                bg_color = "#9e9e9e"  # Gray
                                            elif "in progress" in status_lower or "inprogress" in status_lower:
                                                bg_color = "#ffc107"  # Yellow
                                            elif "done" in status_lower:
                                                bg_color = "#4caf50"  # Green
                                            elif "paused" in status_lower:
                                                bg_color = "#9c27b0"  # Purple
                                            else:
                                                bg_color = None  # No background
                                            
                                            # Create clickable link for the initiative key
                                            initiative_link = f'<a href="{JIRA_BASE_URL}{initiative_key}" target="_blank">{initiative_key}</a>'
                                            
                                            # Create title with colored background - display as HTML before expander
                                            if bg_color:
                                                expander_title_html = f'<div style="background-color: {bg_color}; padding: 8px 12px; border-radius: 4px; margin-bottom: 4px;">🔷 {initiative_link} - {row["Summary"]} | Status: {status} | Quarter: {quarter}</div>'
                                                st.markdown(expander_title_html, unsafe_allow_html=True)
                                                # Use simple title for expander since we already displayed the full title above
                                                expander_title = f"🔷 {initiative_key}"
                                            else:
                                                expander_title = f"🔷 {initiative_link} - {row['Summary']} | Status: {status} | Quarter: {quarter}"
                                            
                                            with st.expander(expander_title, expanded=True):
                                                # Fetch and display epics
                                                with st.spinner(f"Loading epics for {initiative_key}..."):
                                                    epics = get_epics_for_initiative(initiative_key)
                                                if epics:
                                                    st.markdown("**Epics:**")
                                                    for epic in epics:
                                                        epic_key = epic["key"]
                                                        epic_summary = epic["fields"].get("summary", "")
                                                        epic_status = epic["fields"].get("status", {}).get("name", "")
                                                        epic_link = f'<a href="{JIRA_BASE_URL}{epic_key}" target="_blank">{epic_key}</a>'
                                                        
                                                        # Set color based on status
                                                        status_lower = epic_status.lower()
                                                        if "deployed" in status_lower:
                                                            status_color = "#28a745"  # Green
                                                        elif "in development" in status_lower or "development" in status_lower:
                                                            status_color = "#ffc107"  # Yellow
                                                        elif "backlog" in status_lower:
                                                            status_color = "#6c757d"  # Gray
                                                        else:
                                                            status_color = "#000000"  # Black (default)
                                                        
                                                        st.markdown(f"  • {epic_link} - {epic_summary} (<span style='color: {status_color}; font-weight: bold;'>{epic_status}</span>)", unsafe_allow_html=True)
                                                        
                                                        # Add expander for all issues - collapsed if status is "Deployed Archive"
                                                        epic_expanded = epic_status.lower() != "deployed archive"
                                                        with st.expander(f"📖 Issues for {epic_key}", expanded=epic_expanded):
                                                            with st.spinner(f"Loading issues for {epic_key}..."):
                                                                issues = get_issues_for_epic(epic_key)
                                                            if issues:
                                                                st.markdown("**Issues:**")
                                                                for issue in issues:
                                                                    issue_key = issue["key"]
                                                                    issue_summary = issue["fields"].get("summary", "")
                                                                    issue_status = issue["fields"].get("status", {}).get("name", "")
                                                                    issue_type = issue["fields"].get("issuetype", {}).get("name", "")
                                                                    issue_link = f'<a href="{JIRA_BASE_URL}{issue_key}" target="_blank">{issue_key}</a>'
                                                                    
                                                                    # Get status icon from mapping
                                                                    status_icon = STATUS_ICON_MAP.get(issue_status, "")
                                                                    
                                                                    # Get sprint name from cf[10007] - extract name from string representation
                                                                    sprint_field = issue["fields"].get("customfield_10007")
                                                                    sprint_name = ""
                                                                    if sprint_field:
                                                                        # Handle list of sprints
                                                                        if isinstance(sprint_field, list) and len(sprint_field) > 0:
                                                                            sprint_name = extract_sprint_name_from_string(str(sprint_field[0]))
                                                                        else:
                                                                            # Extract name from string representation
                                                                            sprint_name = extract_sprint_name_from_string(str(sprint_field))
                                                                    
                                                                    # Display issue with type, sprint name and status icon
                                                                    if status_icon:
                                                                        status_display = f"{status_icon} {issue_status}"
                                                                    else:
                                                                        status_display = issue_status
                                                                    if sprint_name:
                                                                        st.markdown(f"  - {issue_link} - [{issue_type}] {issue_summary} ({status_display}) | {sprint_name}", unsafe_allow_html=True)
                                                                    else:
                                                                        st.markdown(f"  - {issue_link} - [{issue_type}] {issue_summary} ({status_display})", unsafe_allow_html=True)
                                                            else:
                                                                st.info("No issues found for this epic")
                                                else:
                                                    st.info("No epics found")
                                else:
                                    st.info(f"No initiatives found for quarter {selected_quarter}.")
                    except Exception as e:
                        st.error(f"Error loading initiatives: {e}")
                        st.info("Please check the JIRA query and try again.")
            else:
                selected_user = usernames[i-1]
                issues = get_user_issues(selected_user)
                df = issues_to_df(issues)
                st.markdown(f"### {selected_user}'s Workload & Issues")
                col1, col2 = st.columns([1, 2], gap="large")
                with col1:
                    # Filter out issues with status 'Verified' or 'Development done' for blue bar calculation
                    filtered_issues = [issue for issue in issues if issue["fields"].get("status", {}).get("name", "").lower() not in ["verified", "development done"]]
                    planned_work = calculate_days_left(selected_user)
                    total_remaining_time = sum(
                        (issue["fields"].get("timetracking", {}).get("remainingEstimateSeconds", 0) or
                         issue["fields"].get("timeestimate", 0) or 0)
                        for issue in filtered_issues
                    ) / WORKDAY_SECONDS
                    remaining_time = round(total_remaining_time * 2) / 2
                    labels = ["Days Left in Sprint", "Remaining Time (days)"]
                    rem_color = "#2EC4B6" if remaining_time <= planned_work else "#FF6B6B"
                    colors = ["#4FC3F7", rem_color]
                    fig, ax = plt.subplots(figsize=(4, 4))
                    plot_workload_bar(ax, labels, [planned_work, remaining_time], colors, user_capacity[selected_user], capacity_label="User Capacity", show_capacity_line=False)
                    st.pyplot(fig)
                with col2:
                    st.subheader("Jira Issues Table")
                    st.markdown("""
                    <style>
                        .stDataFrame tbody tr td {
                            font-family: Arial, sans-serif !important;
                            font-size: 11px !important;
                            font-weight: bold !important;
                            color: #222 !important;
                        }
                        .stDataFrame thead tr th {
                            font-family: Arial, sans-serif !important;
                            font-size: 11px !important;
                            font-weight: bold !important;
                            color: #222 !important;
                            background-color: #e3f2fd !important;
                        }
                    </style>
                    """, unsafe_allow_html=True)
                    st.write(df.to_html(escape=False, index=False), unsafe_allow_html=True) 