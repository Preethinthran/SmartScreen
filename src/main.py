import sys
import cv2
import os
import time
import platform 
from PyQt5.QtWidgets import QDialog, QApplication, QLabel, QWidget, QVBoxLayout, QPushButton, QMainWindow, QComboBox, QHBoxLayout
from PyQt5.QtGui import QImage, QPixmap, QPainter, QFont
from PyQt5.QtCore import QTimer, Qt

from screen_time_tracker import ScreenTimeTracker
from screen_time_chart import ScreenTimeChartWidget
from eye_closure_detector import EyeClosureDetector
from auto_brightness_controller import AutoBrightnessController
from gesture_controller import GestureController


def put_system_to_sleep():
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
            return
            
        self.setStyleSheet("background-color: black; border-radius: 20px;")

        self.eye_closure_detector = EyeClosureDetector(closed_eye_threshold=165)
        self.fatigue_monitoring_enabled = True
        self.fatigue_alert_shown = False
        self.last_fatigue_alert_time = 0
        self.alert_cooldown = 30 

        self.label = QLabel(self)
        self.label.setFixedSize(320, 240)
        self.label.setStyleSheet("background-color: black;")
        layout = QVBoxLayout()
        layout.addWidget(self.label, alignment=Qt.AlignCenter)
        self.setLayout(layout)

        # --- Screen Time Tracking ---
        self.screen_time_tracker = ScreenTimeTracker()
        self.break_interval_minutes = 20
        self.time_since_last_break = 0
        self.break_reminder_enabled = True

        self.tracking_timer = QTimer(self)
        self.tracking_timer.timeout.connect(self.update_tracking_and_reminders)
        self.tracking_timer.start(60000)

        # --- Camera Frame Update ---
        self.camera_timer = QTimer(self)
        self.camera_timer.timeout.connect(self.update_frame)
        self.camera_timer.start(30)

        # --- Controllers ---
        self.brightness_controller = AutoBrightnessController()
        self.gesture_controller = GestureController()
        self.gesture_control_enabled = True
        
        # --- FIX: Add a separate timer for brightness adjustment ---
        self.brightness_timer = QTimer(self)
        self.brightness_timer.timeout.connect(self.run_brightness_adjustment)
        self.brightness_timer.start(2000) # Check every 2 seconds
        self.last_frame = None

    def run_brightness_adjustment(self):
        # This new method is called by the brightness timer
        if self.last_frame is not None:
            self.brightness_controller.adjust_brightness_from_frame(self.last_frame)

    def update_frame(self):
        ret, frame = self.cap.read()
        if ret:
            # --- FIX: Store the latest frame for the brightness controller to use ---
            self.last_frame = frame.copy()
            processed_frame = frame.copy()

            if self.gesture_control_enabled:
                processed_frame = self.gesture_controller.process_frame(processed_frame)

            if self.fatigue_monitoring_enabled:
                is_fatigued = self.eye_closure_detector.process_frame(frame)
                current_time = time.time()
                if is_fatigued and not self.fatigue_alert_shown and (current_time - self.last_fatigue_alert_time) > self.alert_cooldown:
                    self.show_fatigue_reminder()
                    self.fatigue_alert_shown = True
                    self.last_fatigue_alert_time = current_time
            
            rgb_frame = cv2.cvtColor(processed_frame, cv2.COLOR_BGR2RGB)
            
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
        self.screen_time_tracker.increment_screen_time()
        weekly_screen_time = self.screen_time_tracker.get_weekly_data()
        parent = self.parent()
        if parent and hasattr(parent, 'chart_section'):
            parent.chart_section.update_from_dict(weekly_screen_time)
        
        if self.break_reminder_enabled:
            self.time_since_last_break += 1
            if self.time_since_last_break >= self.break_interval_minutes:
                self.show_break_reminder()
                self.time_since_last_break = 0
    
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

        timeout = 10000 
        timer = QTimer(dialog)
        timer.setSingleShot(True)
        
        timer.timeout.connect(lambda: (dialog.reject(), put_system_to_sleep()))

        def accept_dialog():
            timer.stop()
            dialog.close()
            self.fatigue_alert_shown = False

        ok_btn.clicked.connect(accept_dialog)
        timer.start(timeout)
        dialog.show()
        self.current_fatigue_dialog = dialog
    
    def set_break_interval(self, interval_text):
        self.break_interval_minutes = int(interval_text.split()[0])
        self.time_since_last_break = 0
        print(f"Break interval set to {self.break_interval_minutes} minutes")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Smart Screen")
        self.setStyleSheet("background-color: black;")
        self.showMaximized()

        main_widget = QWidget()
        main_widget.setStyleSheet("background-color: black;")
        
        self.camera_section = CameraWidget(main_widget)
        self.camera_section.setFixedSize(480, 360)
        self.camera_section.move(40, 20)

        self.chart_section = ScreenTimeChartWidget(main_widget)
        self.chart_section.setFixedSize(900, 360) 
        self.chart_section.move(540, 20)
        
        initial_data = self.camera_section.screen_time_tracker.get_weekly_data()
        self.chart_section.update_from_dict(initial_data)

        controls_container = QWidget(main_widget)
        controls_container.setFixedWidth(480)
        controls_layout = QVBoxLayout(controls_container)
        controls_layout.setContentsMargins(0, 20, 0, 0)
        controls_layout.setSpacing(15)

        self.sleep_monitor_btn = QPushButton("Sleep Monitor: ON")
        self.sleep_monitor_btn.setCheckable(True)
        self.sleep_monitor_btn.setChecked(True)
        self.sleep_monitor_btn.clicked.connect(self.toggle_sleep_monitor)
        controls_layout.addWidget(self.sleep_monitor_btn)
        
        self.brightness_btn = QPushButton("Auto-Brightness: ON")
        self.brightness_btn.setCheckable(True)
        self.brightness_btn.setChecked(True)
        self.brightness_btn.clicked.connect(self.toggle_auto_brightness)
        controls_layout.addWidget(self.brightness_btn)

        self.gesture_btn = QPushButton("Gesture Control: ON")
        self.gesture_btn.setCheckable(True)
        self.gesture_btn.setChecked(True)
        self.gesture_btn.clicked.connect(self.toggle_gesture_control)
        controls_layout.addWidget(self.gesture_btn)
        
        self.break_reminder_btn = QPushButton("Break Reminder: ON")
        self.break_reminder_btn.setCheckable(True)
        self.break_reminder_btn.setChecked(True)
        self.break_reminder_btn.clicked.connect(self.toggle_break_reminder)
        controls_layout.addWidget(self.break_reminder_btn)
        
        interval_layout = QHBoxLayout()
        interval_label = QLabel("Reminder Interval:")
        interval_label.setStyleSheet("color: white; font-size: 14px;")
        self.interval_combo = QComboBox()
        # --- FIX: Add "1 minute" for testing ---
        self.interval_combo.addItems(["1 minute", "20 minutes", "30 minutes", "45 minutes", "60 minutes"])
        self.interval_combo.currentTextChanged.connect(self.camera_section.set_break_interval)
        interval_layout.addWidget(interval_label)
        interval_layout.addWidget(self.interval_combo)
        controls_layout.addLayout(interval_layout)

        controls_layout.addStretch()
        controls_container.move(40, 380)
        self.set_button_styles()

        self.setCentralWidget(main_widget)

    def set_button_styles(self):
        font = QFont("Arial", 10)
        font.setBold(True)
        common_style = "border-radius: 5px; padding: 10px; color: white;"

        for button in [self.sleep_monitor_btn, self.brightness_btn, self.gesture_btn, self.break_reminder_btn]:
            button.setFont(font)
            style = common_style + ("background-color: #27ae60;" if button.isChecked() else "background-color: #c0392b;")
            button.setStyleSheet(style)

        self.interval_combo.setFont(font)
        # --- FIX: Add styles for the dropdown list itself ---
        self.interval_combo.setStyleSheet("""
            QComboBox { 
                background-color: #34495e; 
                color: white; 
                padding: 5px; 
                border-radius: 5px; 
            }
            QComboBox::drop-down { 
                border: none; 
            }
            /* Style for the dropdown list items */
            QComboBox QAbstractItemView { 
                background-color: #34495e; 
                color: white; 
                selection-background-color: #2980b9; /* Color for hovered/selected item */
            }
        """)

    def toggle_sleep_monitor(self):
        is_enabled = self.sleep_monitor_btn.isChecked()
        self.camera_section.fatigue_monitoring_enabled = is_enabled
        self.sleep_monitor_btn.setText(f"Sleep Monitor: {'ON' if is_enabled else 'OFF'}")
        self.set_button_styles()

    def toggle_auto_brightness(self):
        is_enabled = self.brightness_btn.isChecked()
        self.camera_section.brightness_controller.toggle_auto_brightness()
        self.brightness_btn.setText(f"Auto-Brightness: {'ON' if is_enabled else 'OFF'}")
        self.set_button_styles()

    def toggle_gesture_control(self):
        is_enabled = self.gesture_btn.isChecked()
        self.camera_section.gesture_control_enabled = is_enabled
        self.gesture_btn.setText(f"Gesture Control: {'ON' if is_enabled else 'OFF'}")
        self.set_button_styles()

    def toggle_break_reminder(self):
        is_enabled = self.break_reminder_btn.isChecked()
        self.camera_section.break_reminder_enabled = is_enabled
        self.break_reminder_btn.setText(f"Break Reminder: {'ON' if is_enabled else 'OFF'}")
        self.interval_combo.setEnabled(is_enabled)
        self.set_button_styles()

    def closeEvent(self, event):
        print("Closing application and releasing camera...")
        if self.camera_section and self.camera_section.cap.isOpened():
            self.camera_section.cap.release()
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())

