import sys
import cv2
import os
import time
import platform # Import platform to check OS
from PyQt5.QtWidgets import QDialog, QApplication, QLabel, QWidget, QVBoxLayout, QPushButton, QMainWindow
from PyQt5.QtGui import QImage, QPixmap, QPainter
from PyQt5.QtCore import QTimer, Qt

# Assuming these files are in the same directory
from screen_time_tracker import ScreenTimeTracker
from screen_time_chart import ScreenTimeChartWidget
from eye_closure_detector import EyeClosureDetector


def put_system_to_sleep():
    """
    Puts the system to sleep. This implementation is for Windows only.
    """
    # This command is specific to Windows.
    if platform.system() == "Windows":
        os.system("rundll32.exe powrprof.dll,SetSuspendState 0,1,0")
    else:
        print(f"Sleep command is not supported on {platform.system()}.")


class CameraWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.cap = cv2.VideoCapture(0)
        if not self.cap.isOpened():
            print("Error: Could not open camera.")
            # You might want to display an error message in the UI here
            return
            
        self.setStyleSheet("background-color: black; border-radius: 20px;")

        self.eye_closure_detector = EyeClosureDetector(closed_eye_threshold=6)
        self.fatigue_alert_shown = False
        self.last_fatigue_alert_time = 0
        self.alert_cooldown = 30  # seconds cooldown between fatigue alerts

        self.label = QLabel(self)
        self.label.setFixedSize(320, 240)
        self.label.setStyleSheet("background-color: black;")
        layout = QVBoxLayout()
        layout.addWidget(self.label, alignment=Qt.AlignCenter)
        self.setLayout(layout)

        # --- Screen Time Tracking Logic ---
        self.screen_time_tracker = ScreenTimeTracker()
        self.break_interval_minutes = 20 # Set a reasonable break interval (e.g., 20 minutes)
        self.time_since_last_break = 0

        self.tracking_timer = QTimer(self)
        self.tracking_timer.timeout.connect(self.update_tracking_and_reminders)
        self.tracking_timer.start(60000) # 1 minute interval

        # --- Camera Frame Update Timer ---
        self.camera_timer = QTimer(self)
        self.camera_timer.timeout.connect(self.update_frame)
        self.camera_timer.start(30) # Approx 33 FPS

    def update_frame(self):
        ret, frame = self.cap.read()
        if ret:
            eyes_open, is_fatigued = self.eye_closure_detector.process_frame(frame)
            current_time = time.time()

            if is_fatigued and not self.fatigue_alert_shown and (current_time - self.last_fatigue_alert_time) > self.alert_cooldown:
                self.show_fatigue_reminder()
                self.fatigue_alert_shown = True
                self.last_fatigue_alert_time = current_time

            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            
            # --- Aspect Ratio Resizing Logic ---
            label_width = self.label.width()
            label_height = self.label.height()
            frame_height, frame_width, _ = rgb_frame.shape

            aspect_ratio = frame_width / frame_height
            if label_width / label_height > aspect_ratio:
                new_height = label_height
                new_width = int(aspect_ratio * new_height)
            else:
                new_width = label_width
                new_height = int(new_width / aspect_ratio)

            resized_frame = cv2.resize(rgb_frame, (new_width, new_height), interpolation=cv2.INTER_AREA)

            # --- Displaying Frame in QLabel ---
            bytes_per_line = 3 * new_width
            qt_img = QImage(resized_frame.data, new_width, new_height, bytes_per_line, QImage.Format_RGB888)

            pixmap = QPixmap(label_width, label_height)
            pixmap.fill(Qt.black)
            painter = QPainter(pixmap)
            x_offset = (label_width - new_width) // 2
            y_offset = (label_height - new_height) // 2
            painter.drawImage(x_offset, y_offset, qt_img)
            painter.end()

            self.label.setPixmap(pixmap)

    def update_tracking_and_reminders(self):
        # 1. Increment screen time and save data
        self.screen_time_tracker.increment_screen_time()

        # 2. Update the weekly chart
        weekly_screen_time = self.screen_time_tracker.get_weekly_data()
        parent = self.parent()
        if parent and hasattr(parent, 'chart_section'):
            parent.chart_section.update_from_dict(weekly_screen_time)
        print("Updating chart with data:", weekly_screen_time)

        # 3. Check for break reminder
        self.time_since_last_break += 1
        if self.time_since_last_break >= self.break_interval_minutes:
            self.show_break_reminder()
            self.time_since_last_break = 0 # Reset counter after showing reminder
    
    def show_break_reminder(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Eye Care Reminder")
        dialog.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.Tool)
        dialog.setFixedSize(300, 150)
        dialog.setStyleSheet("background-color: #2c3e50; color: white;")

        layout = QVBoxLayout()
        label = QLabel("It's time for a break! Please rest your eyes.")
        label.setStyleSheet("color: white; font-size: 14px;")
        layout.addWidget(label)

        snooze_btn = QPushButton("Snooze (5 mins)")
        snooze_btn.setStyleSheet("color: white; background-color: #34495e; padding: 5px;")
        dismiss_btn = QPushButton("Dismiss")
        dismiss_btn.setStyleSheet("color: white; background-color: #c0392b; padding: 5px;")

        layout.addWidget(snooze_btn)
        layout.addWidget(dismiss_btn)

        # Snooze functionality: Reset the break timer to 5 minutes before the interval
        snooze_btn.clicked.connect(lambda: self.snooze_break(dialog))
        dismiss_btn.clicked.connect(dialog.accept)

        dialog.setLayout(layout)
        dialog.exec_()

    def snooze_break(self, dialog):
        self.time_since_last_break = self.break_interval_minutes - 5
        dialog.accept()

    def show_fatigue_reminder(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Fatigue Alert")
        dialog.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.Tool)
        dialog.setFixedSize(300, 150)
        dialog.setStyleSheet("background-color: #2c3e50; color: white;")

        layout = QVBoxLayout()
        label = QLabel("Excessive eye closure detected!\nPlease take a break.")
        label.setStyleSheet("color: white; font-size: 14px;")
        layout.addWidget(label)
        
        ok_btn = QPushButton("OK")
        ok_btn.setStyleSheet("color: white; background-color: #34495e; padding: 5px;")
        layout.addWidget(ok_btn)
        dialog.setLayout(layout)

        timeout = 10000  # 10 seconds
        timer = QTimer(dialog)
        timer.setSingleShot(True)
        
        # Use a lambda to ensure put_system_to_sleep is called after the dialog is handled
        timer.timeout.connect(lambda: (dialog.reject(), put_system_to_sleep()))

        def accept_dialog():
            timer.stop()
            dialog.close()
            self.fatigue_alert_shown = False

        ok_btn.clicked.connect(accept_dialog)

        timer.start(timeout)
        dialog.show()

        # Store a reference to the dialog to prevent it from being garbage collected
        self.current_fatigue_dialog = dialog


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Smart Screen")
        self.setStyleSheet("background-color: black;")
        self.showMaximized()

        main_widget = QWidget()
        main_widget.setStyleSheet("background-color: black;")
        
        # Using absolute positioning for simplicity as in the original code
        self.camera_section = CameraWidget(main_widget)
        self.camera_section.setFixedSize(480, 360)
        self.camera_section.move(40, 20)

        self.chart_section = ScreenTimeChartWidget(main_widget)
        # --- MODIFIED: Increased the width of the chart ---
        self.chart_section.setFixedSize(900, 360) 
        self.chart_section.move(540, 20)
        
        # Trigger the first chart update on startup
        initial_data = self.camera_section.screen_time_tracker.get_weekly_data()
        self.chart_section.update_from_dict(initial_data)

        self.setCentralWidget(main_widget)

    def closeEvent(self, event):
        """
        This event is triggered when the main window is closed.
        It ensures that the camera resource is properly released.
        """
        print("Closing application and releasing camera...")
        if self.camera_section and self.camera_section.cap.isOpened():
            self.camera_section.cap.release()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())
