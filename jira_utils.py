import requests
from requests.auth import HTTPBasicAuth
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()
JIRA_URL = os.getenv('JIRA_URL')
USERNAME = os.getenv('JIRA_USERNAME')
PASSWORD = os.getenv('JIRA_PASSWORD')

def get_user_issues_dashboard(username, sprint_name):
    """Get issues for dashboard view (excluding Done status)"""
    jql = f'project = SYNC AND assignee = "{username}" AND Sprint = "{sprint_name}" AND status != Done ORDER BY priority DESC'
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

def get_user_issues_worklog(username, sprint_name):
    """Get all issues for worklog view (including Done status)"""
    jql = f'project = SYNC AND assignee = "{username}" AND Sprint = "{sprint_name}" ORDER BY priority DESC'
    url = f"{JIRA_URL}/rest/api/2/search"
    params = {
        "jql": jql,
        "fields": "summary,customfield_10004,timetracking,timeoriginalestimate,timeestimate,timespent,status,priority,issuetype,worklog",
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