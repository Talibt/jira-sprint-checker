import streamlit as st
st.set_page_config(page_title="Jira Sprint Tracker", layout="wide")
from sprint_dashboard import run_dashboard
from config.tracker_config import user_capacity, sprint_config, SPRINT_NAME, user_idle_days
from config.plan_tracker_config import user_capacity as plan_user_capacity, sprint_config as plan_sprint_config, SPRINT_NAME as PLAN_SPRINT_NAME, user_idle_days as plan_user_idle_days

# Sidebar view selector
view = st.sidebar.radio("Select View", ("Main", "Plan"))

main_config = {
    "user_capacity": user_capacity,
    "sprint_config": sprint_config,
    "SPRINT_NAME": SPRINT_NAME,
    "user_idle_days": user_idle_days
}

plan_config = {
    "user_capacity": plan_user_capacity,
    "sprint_config": plan_sprint_config,
    "SPRINT_NAME": PLAN_SPRINT_NAME,
    "user_idle_days": plan_user_idle_days
}

if view == "Main":
    run_dashboard(main_config)
else:  # Plan
    run_dashboard(plan_config) 