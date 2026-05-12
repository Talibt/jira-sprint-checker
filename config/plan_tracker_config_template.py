#User Capacity + Team Idle Days (workdays only) + User Idle Days (workdays only) = Total Sprint Workdays (excluding weekends)
user_capacity = {
    "Noam Fishman": 10,  # Planned capacity in days
    "Ella Ben Atia": 10,
    "Chana Smotni": 10,
    "Ori Deri": 10,
    "Tali Betzalel": 10
}

sprint_config = {
    "start_date": "2025-12-29",
    "end_date": "2026-01-11",
    "team_idle_days": [
        #"2025-06-02",  # full idle day
        #{"date": "2025-06-01", "fraction": 0.5}  # half idle day for all
    ]
}

# team_capacity = 9  # Removed, no longer used

SPRINT_NAME = "Sync_Appsolute_2026_01"

user_idle_days = {
    "Tali Betzalel": [
        #"2025-05-22"
        ],
    "Noam Fishman": [
        #{"date": "2025-06-09"},
        #{"date": "2025-06-01", "fraction": 0.5}
    ],
    "Chana Smotni": [
        #{"date": "2025-05-29", "fraction": 0.5},
        #{"date": "2025-06-01", "fraction": 0.5}
        ], # half idle day
    "Ori Deri": [
                #{"date": "2025-06-01", "fraction": 0.5}
    ],
    "Yair Sultan": [
        #{"date": "2025-06-03"},
        #{"date": "2025-06-04"},
        #{"date": "2025-06-05"}
    ]
}