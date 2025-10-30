import matplotlib.pyplot as plt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from PyQt5.QtWidgets import QWidget, QVBoxLayout, QLabel
from PyQt5.QtCore import Qt
from matplotlib.ticker import MaxNLocator
from datetime import datetime

 



class ScreenTimeChartWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        
        # Week number label
        self.week_label = QLabel()
        self.week_label.setStyleSheet("""
            QLabel {
                color: white;
                font-size: 16px;
                font-weight: bold;
                padding: 5px;
                background-color: transparent;
            }
        """)
        self.week_label.setAlignment(Qt.AlignCenter)
        
        # Use the dark theme for better aesthetics
        plt.style.use('dark_background')
        self.figure, self.ax = plt.subplots()
        self.figure.patch.set_alpha(0) # Make area around plot transparent
        self.ax.set_facecolor('#1c1c1c') # Set a dark grey background for the plot area

        self.canvas = FigureCanvas(self.figure)
        self.canvas.setStyleSheet("background-color:transparent;")

        layout = QVBoxLayout()
        layout.addWidget(self.week_label)
        layout.addWidget(self.canvas)
        self.setLayout(layout)

        self.update_chart([], [])

    def update_chart(self, days, hours):
        self.ax.clear()
        
        # Force the Y-axis to use only integer labels
        self.ax.yaxis.set_major_locator(MaxNLocator(integer=True))

        self.ax.bar(days, hours, color='#4a90e2')
        self.ax.set_title('Weekly Screen Time (Hours)', fontweight='bold', color='white')
        self.ax.set_ylabel('Hours', color='white')
        self.ax.grid(axis='y', linestyle='--', alpha=0.5, color='gray')
        
        # Style the labels and ticks
        self.ax.tick_params(axis='x', colors='white', rotation=30, labelsize=9)
        self.ax.tick_params(axis='y', colors='white')

        # Remove top and right borders for a cleaner look
        self.ax.spines['top'].set_visible(False)
        self.ax.spines['right'].set_visible(False)
        
        # --- MODIFIED: Set a fixed y-axis limit of 10 hours for consistency ---
        self.ax.set_ylim(0, 10)

        self.figure.tight_layout()
        self.canvas.draw()

    def update_from_dict(self, screen_time_data):
        from datetime import date, timedelta
        today = date.today()
        start = today - timedelta(days=today.weekday())
        
        # Calculate week number
        week_number = today.isocalendar()[1]
        year = today.year
        self.week_label.setText(f"Week {week_number}, {year}")
        
        days = []
        hours = []
        for i in range(7):
            day_date = start + timedelta(days=i)
            date_str = day_date.strftime("%Y-%m-%d")
            day_name = day_date.strftime('%A')
            days.append(day_name)
            # Convert minutes to hours for plotting
            hours.append(screen_time_data.get(date_str, 0) / 60.0)
        
        self.update_chart(days, hours)

