import matplotlib.pyplot as plt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from PyQt5.QtWidgets import QWidget, QVBoxLayout

class ScreenTimeChartWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.figure, self.ax = plt.subplots()
        self.canvas = FigureCanvas(self.figure)

        layout = QVBoxLayout()
        layout.addWidget(self.canvas)
        self.setLayout(layout)

        # Example data
        days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
        screen_time_hours = [6, 5.5, 6.5, 7, 6, 4, 3]
        self.update_chart(days, screen_time_hours)

    def update_chart(self, days, hours):
        self.ax.clear()
        self.ax.bar(days, hours, color='royalblue')
        self.ax.set_title('Weekly Screen Time (Hours)')
        self.ax.set_xlabel('Day of the Week')
        self.ax.set_ylabel('Hours')
        self.ax.grid(axis='y', linestyle='--', alpha=0.7)
        self.figure.tight_layout()
        self.canvas.draw()
