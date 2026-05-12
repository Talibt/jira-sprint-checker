# JIRA Sprint Tracker

A Streamlit-based dashboard for tracking sprint progress and team workload in JIRA.

## Features

- Team workload overview
- Individual user workload tracking
- Sprint progress visualization
- JIRA issue tracking
- Support for idle days and partial workdays
- Real-time updates

## Setup

1. Clone this repository
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Create a `.env` file with your JIRA credentials:
   ```
   JIRA_URL=your_jira_url
   JIRA_USERNAME=your_username
   JIRA_PASSWORD=your_password
   ```
4. Configure user capacities and sprint settings in `tracker_config.py`

## Usage

Run the app locally:
```bash
streamlit run app.py
```

## Configuration

Edit `tracker_config.py` to:
- Set user capacities
- Configure sprint dates
- Set team idle days
- Set user-specific idle days

## Security

This app is configured for organization-only access. Contact your administrator for access credentials. 