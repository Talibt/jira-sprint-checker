import requests
import matplotlib.pyplot as plt
from requests.auth import HTTPBasicAuth
from dotenv import load_dotenv
import os
import matplotlib.gridspec as gridspec
from matplotlib.widgets import Button
import matplotlib.table as mtable
import streamlit as st
from config.tracker_config import user_capacity, SPRINT_NAME
from jira_utils import get_user_issues_dashboard, get_user_issues_worklog

# Load environment variables from .env file
load_dotenv()

# Get credentials from environment variables
JIRA_URL = os.getenv('JIRA_URL')
USERNAME = os.getenv('JIRA_USERNAME')
PASSWORD = os.getenv('JIRA_PASSWORD')

# Ensure the current user is in the user_capacity dictionary (normalized check)
def normalize_name(name):
    return name.lower().replace(' ', '').replace('.', '').replace('_', '')

current_user = USERNAME
if current_user:
    norm_current = normalize_name(current_user)
    norm_keys = [normalize_name(k) for k in user_capacity.keys()]
    if norm_current not in norm_keys:
        user_capacity[current_user] = 6  # Default capacity, adjust as needed

def get_user_issues_dashboard(username):
    # For dashboards: only not Done, and only in the current sprint
    jql = f'project = SYNC AND assignee = "{username}" AND Sprint = "{SPRINT_NAME}" AND status != Done ORDER BY priority DESC'
    url = f"{JIRA_URL}/rest/api/2/search"
    params = {
        "jql": jql,
        "fields": "summary,customfield_10004,timetracking,timeoriginalestimate,timeestimate,timespent,status,priority,issuetype",
        "maxResults": 100
    }
    try:
        response = requests.get(url, params=params, auth=HTTPBasicAuth(USERNAME, PASSWORD))
        response.raise_for_status()
        data = response.json()
        return data["issues"]
    except requests.exceptions.RequestException as e:
        print(f"Error fetching data for {username}: {str(e)}")
        return []

def get_user_issues_worklog(username):
    jql = f'project = SYNC AND assignee = "{username}" AND Sprint = "{SPRINT_NAME}" ORDER BY priority DESC'
    url = f"{JIRA_URL}/rest/api/2/search"
    params = {
        "jql": jql,
        "fields": "summary,customfield_10004,timetracking,timeoriginalestimate,timeestimate,timespent,status,priority,issuetype",
        "maxResults": 100
    }
    try:
        response = requests.get(url, params=params, auth=HTTPBasicAuth(USERNAME, PASSWORD))
        response.raise_for_status()
        data = response.json()
        return data["issues"]
    except requests.exceptions.RequestException as e:
        print(f"Error fetching data for {username}: {str(e)}")
        return []

def create_workload_plot(ax, username, issues):
    total_story_points = 0
    total_time_spent = 0
    total_remaining_time = 0

    for issue in issues:
        sp = issue["fields"].get("customfield_10004")
        timetracking = issue["fields"].get("timetracking", {})

        if sp:
            time_spent = (
                timetracking.get("timeSpentSeconds", 0) or
                issue["fields"].get("timespent", 0) or
                0
            )
            remaining = (
                timetracking.get("remainingEstimateSeconds", 0) or
                issue["fields"].get("timeestimate", 0) or
                0
            )

            total_story_points += sp
            total_time_spent += time_spent
            total_remaining_time += remaining

    capacity = user_capacity.get(username, 0)
    
    # Plot workload vs capacity as vertical bars
    bar_width = 0.3
    x = [0, 1]
    labels = ['Days Left in Sprint', 'Remaining Time (days)']
    values = [total_story_points, total_remaining_time / 28800]
    colors = ['#4FC3F7', '#2EC4B6' if total_story_points <= capacity else '#FF6B6B']

    bars = ax.bar(x, values, color=colors, width=bar_width)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=10, fontweight='bold')
    
    # Add value labels
    for i, bar in enumerate(bars):
        height = bar.get_height()
        y_offset = 0.15 if i == 1 and abs(bars[0].get_height() - height) < 0.2 else 0
        ax.text(bar.get_x() + bar.get_width()/2., height + y_offset, f'{height:.1f}',
                ha='center', va='bottom', fontsize=11, fontweight='bold', color='#222', fontname='Arial')

    ax.set_title(f"Workload Analysis for {username}", pad=20, fontsize=12, fontweight='bold')
    ax.set_ylabel("Days", fontsize=11, labelpad=10)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.grid(axis='y', linestyle='--', alpha=0.7)
    ax.set_axisbelow(True)
    if total_story_points > capacity:
        ax.text(0.5, -0.15, 
                f"⚠️ Overallocated by {total_story_points - capacity} days", 
                ha="center", color="#FF6B6B", fontsize=10, fontweight='bold',
                transform=ax.transAxes)

def create_issues_table(ax, issues):
    # Prepare table data
    columns = ["Id", "Task Name", "Status", "Type", "Estimated Time"]
    table_data = []
    for issue in issues:
        fields = issue["fields"]
        table_data.append([
            issue["key"],
            fields.get("summary", ""),
            fields.get("status", {}).get("name", ""),
            fields.get("issuetype", {}).get("name", ""),
            fields.get("customfield_10004", "N/A")
        ])
    # Create table
    table = mtable.Table(ax, bbox=[0, 0, 1, 1])
    n_rows = len(table_data)
    n_cols = len(columns)
    # Add header
    for col, header in enumerate(columns):
        cell = table.add_cell(0, col, 1/n_cols, 1/(n_rows+1), text=header, loc='center', facecolor='#4FC3F7')
        cell.get_text().set_weight('bold')
    # Add data
    for row, row_data in enumerate(table_data):
        for col, cell_val in enumerate(row_data):
            table.add_cell(row+1, col, 1/n_cols, 1/(n_rows+1), text=str(cell_val), loc='center', facecolor='#F8F9FA')
    table.set_fontsize(10)
    table.auto_set_font_size(False)
    ax.add_table(table)
    ax.axis('off')

def plot_workload_bar(ax, labels, values, colors, capacity_line=None, capacity_label="Capacity", show_capacity_line=True):
    bar_width = 0.3
    x = [0, 1]
    bars = ax.bar(x, values, color=colors, width=bar_width)
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=10, fontweight='bold')
    
    # Add value labels
    for i, bar in enumerate(bars):
        height = bar.get_height()
        y_offset = 0.15 if i == 1 and abs(bars[0].get_height() - height) < 0.2 else 0
        ax.text(bar.get_x() + bar.get_width()/2., height + y_offset, f'{height:.1f}',
                ha='center', va='bottom', fontsize=11, fontweight='bold', color='#222', fontname='Arial')

    ax.set_title(f"Workload Analysis for {username}", pad=20, fontsize=12, fontweight='bold')
    ax.set_ylabel("Days", fontsize=11, labelpad=10)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.grid(axis='y', linestyle='--', alpha=0.7)
    ax.set_axisbelow(True)
    if values[0] > capacity_line:
        ax.text(0.5, -0.15, 
                f"⚠️ Overallocated by {values[0] - capacity_line} days", 
                ha="center", color="#FF6B6B", fontsize=10, fontweight='bold',
                transform=ax.transAxes)

    if show_capacity_line and capacity_line is not None:
        ax.axhline(capacity_line, color="black", linewidth=2, label=capacity_label)
        ax.legend(loc="upper right", fontsize=9, frameon=False)

def main():
    # Create the main figure
    plt.style.use('seaborn-v0_8')
    fig = plt.figure(figsize=(12, 8), facecolor='#f8f9fa')
    
    # Create a grid for the layout
    gs = gridspec.GridSpec(1, 2, width_ratios=[1, 4])
    
    # Create the tabs area
    tabs_ax = plt.subplot(gs[0])
    tabs_ax.axis('off')
    
    # Create the main content area
    content_ax = plt.subplot(gs[1])
    
    # Get all users' data for dashboard
    all_issues_dashboard = {}
    for username in user_capacity.keys():
        all_issues_dashboard[username] = get_user_issues_dashboard(username)

    # Get all users' data for worklog
    all_issues_worklog = {}
    for username in user_capacity.keys():
        all_issues_worklog[username] = get_user_issues_worklog(username)

    # Dynamically calculate tab height and spacing
    n_users = len(user_capacity)
    top_margin = 0.05
    bottom_margin = 0.05
    available_height = 1.0 - top_margin - bottom_margin
    tab_height = available_height / (n_users + (n_users - 1) * 0.5)
    tab_spacing = tab_height * 0.5
    current_tab = 0
    
    def on_tab_click(event):
        nonlocal current_tab
        if event.inaxes == tabs_ax:
            y = event.ydata
            if y is not None:
                for i in range(n_users):
                    y_start = 1.0 - top_margin - i * (tab_height + tab_spacing)
                    y_end = y_start - tab_height
                    if y_end < y <= y_start:
                        current_tab = i
                        update_plot()
                        break
    
    def update_plot():
        content_ax.clear()
        tabs_ax.clear()
        tabs_ax.axis('off')
        username = list(user_capacity.keys())[current_tab]
        issues = all_issues_dashboard[username]
        # Create two vertically stacked axes: top for graph, bottom for table
        gs_content = content_ax.get_subplotspec().subgridspec(2, 1, height_ratios=[2, 3])
        ax_graph = fig.add_subplot(gs_content[0])
        ax_table = fig.add_subplot(gs_content[1])
        create_workload_plot(ax_graph, username, issues)
        create_issues_table(ax_table, issues)
        # Redraw tabs with dynamic positioning
        for i, uname in enumerate(user_capacity.keys()):
            y_pos = 1.0 - top_margin - i * (tab_height + tab_spacing)
            tab = plt.Rectangle((0.1, y_pos - tab_height), 0.8, tab_height, 
                              facecolor='#4FC3F7' if i == current_tab else '#E0E0E0',
                              edgecolor='#2196F3',
                              alpha=0.8,
                              linewidth=2)
            tabs_ax.add_patch(tab)
            tabs_ax.text(0.5, y_pos - tab_height/2, uname,
                        ha='center', va='center',
                        fontsize=11, fontweight='bold',
                        color='#000000' if i == current_tab else '#666666')
        plt.draw()
        
        if username.strip().lower() == "adrian zuckerberger":
            print(f"[Worklog Debug] Adrian Zuckerberger DataFrame shape: {worklog_df.shape}")
            print(f"[Worklog Debug] Adrian Zuckerberger DataFrame head:\n{worklog_df.head()}")
            print(f"[Worklog Debug] Adrian Zuckerberger DataFrame columns: {worklog_df.columns}")
            print(f"[Worklog Debug] Adrian Zuckerberger DataFrame content:\n{worklog_df}")
    
    # Connect the click event
    fig.canvas.mpl_connect('button_press_event', on_tab_click)
    
    # Show initial plot
    update_plot()
    
    # For example, you can add a worklog summary section:
    print("\n--- Worklog Summary (all statuses) ---")
    for username in user_capacity.keys():
        issues = all_issues_worklog[username]
        print(f"{username}: {len(issues)} issues fetched for worklog summary.")
        for issue in issues:
            print(f"  - {issue['key']}: {issue['fields'].get('summary', '')} (Status: {issue['fields'].get('status', {}).get('name', '')})")
    
    plt.tight_layout()
    plt.show()

if __name__ == "__main__":
    main()
