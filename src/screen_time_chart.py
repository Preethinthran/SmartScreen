import matplotlib.pyplot as plt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from PyQt5.QtWidgets import QWidget, QVBoxLayout
from datetime import datetime

class ScreenTimeChartWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        
        # --- UI Improvement: Use a dark theme for the chart ---
        plt.style.use('dark_background')
        
        # Create the figure with a transparent background
        self.figure, self.ax = plt.subplots()
        self.figure.patch.set_alpha(0) # Make the figure background transparent
        self.ax.set_facecolor('#1c1c1c') # Set a dark grey background for the plot area

        self.canvas = FigureCanvas(self.figure)
        self.canvas.setStyleSheet("background-color: transparent;")

        layout = QVBoxLayout()
        layout.addWidget(self.canvas)
        self.setLayout(layout)

        # Initialize with an empty chart
        self.update_chart([], [])

    def update_chart(self, days, hours):
        self.ax.clear()
        
        # --- UI Improvement: Nicer bar color and add border ---
        bar_color = '#4a90e2' # A nice blue color
        self.ax.bar(days, hours, color=bar_color, edgecolor='white', linewidth=0.5)
        
        # --- UI Improvement: Styling for better readability ---
        self.ax.set_title('Weekly Screen Time (Hours)', color='white', fontsize=14, fontweight='bold')
        self.ax.set_ylabel('Hours', color='white', fontsize=10)
        
        # Make grid lines more subtle
        self.ax.grid(axis='y', linestyle='--', alpha=0.4)
        
        # Style the ticks (the numbers and labels on the axes)
        self.ax.tick_params(axis='x', colors='white', rotation=30)
        self.ax.tick_params(axis='y', colors='white')
        
        # Remove the top and right spines for a cleaner look
        self.ax.spines['top'].set_visible(False)
        self.ax.spines['right'].set_visible(False)
        
        # Ensure tight layout to prevent labels from being cut off
        self.figure.tight_layout()
        self.ax.set_ylim(bottom=0)
        self.canvas.draw()

    def update_from_dict(self, screen_time_data):
        from datetime import date, timedelta
        today = date.today()
        start_of_week = today - timedelta(days=today.weekday())
        
        days = []
        hours = []
        for i in range(7):
            day_date = start_of_week + timedelta(days=i)
            date_str = day_date.strftime("%Y-%m-%d")
            day_name = day_date.strftime('%A')
            days.append(day_name)
            # Convert minutes to hours for the chart
            hours.append(screen_time_data.get(date_str, 0) / 60.0)
            
        self.update_chart(days, hours)
