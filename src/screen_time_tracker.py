import json
from datetime import datetime, timedelta

class ScreenTimeTracker:
    DATA_FILE = 'screen_time.json'

    def __init__(self):
        self.screen_time_data = self.load_screen_time_data()

    def increment_screen_time(self, minutes=1):
        today_str = datetime.now().strftime('%Y-%m-%d')
        self.screen_time_data[today_str] = self.screen_time_data.get(today_str, 0) + minutes
        self.cleanup_old_data()
        self.save_screen_time_data()

    def cleanup_old_data(self):
        cutoff = datetime.now() - timedelta(days=7)
        # Filter keys to keep only the last 7 days of data
        keys_to_keep = [dt for dt in self.screen_time_data.keys() if datetime.strptime(dt, '%Y-%m-%d') >= cutoff]
        self.screen_time_data = {k: self.screen_time_data[k] for k in keys_to_keep}

    def load_screen_time_data(self):
        try:
            with open(self.DATA_FILE, 'r') as f:
                data = json.load(f)
                print("---Succuessfully loaded data from Json",data)
                return data
            
        # --- CORRECTED: Catch specific errors instead of a general Exception ---
        except (FileNotFoundError, json.JSONDecodeError):
            # If the file doesn't exist or is empty/corrupt, start with an empty dictionary
            print("---JSON file not found or invalid. Starting fresh.")
            return {}
        
    def save_screen_time_data(self):
        with open(self.DATA_FILE, 'w') as f:
            json.dump(self.screen_time_data, f, indent=2) # Use indent for readability
        
    def get_weekly_data(self):
        from datetime import date
        today = date.today()
        # Find the start of the current week (Monday)
        start_of_week = today - timedelta(days=today.weekday())

        result = {}
        for i in range(7):
            day = (start_of_week + timedelta(days=i)).strftime("%Y-%m-%d")
            result[day] = self.screen_time_data.get(day, 0)

        return result
