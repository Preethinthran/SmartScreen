import sys
import cv2
import os
import time
import platform 
from PyQt5.QtWidgets import QDialog, QApplication, QLabel, QWidget, QVBoxLayout, QPushButton, QMainWindow, QComboBox
from PyQt5.QtGui import QImage, QPixmap, QPainter
from PyQt5.QtCore import QTimer, Qt
from screen_time_tracker import ScreenTimeTracker
from screen_time_chart import ScreenTimeChartWidget
from eye_closure_detector import EyeClosureDetector
from autobrightness_controller import AutoBrightnessController


def put_system_to_sleep():
    """
    Puts the system to sleep. This implementation is for Windows only.
    """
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

        # Eye closure detector with fatigue threshold
        self.eye_closure_detector = EyeClosureDetector(closed_eye_threshold=16)
        
        self.fatigue_alert_shown = False
        self.last_fatigue_alert_time = 0
        self.alert_cooldown = 30
        self.fatigue_monitoring_enabled = True

        self.label = QLabel(self)
        self.label.setFixedSize(320, 240)
        self.label.setStyleSheet("background-color: black;")
        layout = QVBoxLayout()
        layout.addWidget(self.label, alignment=Qt.AlignCenter)
        self.setLayout(layout)

        # --- Screen Time Tracking Logic ---
        self.screen_time_tracker = ScreenTimeTracker()
        self.break_interval_minutes = 20
        self.time_since_last_break = 0
        self.break_reminder_enabled = True

        # --- Auto-Brightness Logic ---
        self.auto_brightness_controller = AutoBrightnessController(
            camera_capture=self.cap, 
            enabled=True
        )
        self.auto_brightness_enabled = True

        self.tracking_timer = QTimer(self)
        self.tracking_timer.timeout.connect(self.update_tracking_and_reminders)
        self.tracking_timer.start(60000)

        self.camera_timer = QTimer(self)
        self.camera_timer.timeout.connect(self.update_frame)
        self.camera_timer.start(30)

    def update_frame(self):
        ret, frame = self.cap.read()
        if ret:
            if self.fatigue_monitoring_enabled:
                # FIX: process_frame now returns 3 values
                eyes_open, is_fatigued, person_present = self.eye_closure_detector.process_frame(frame)
                current_time = time.time()

                # Treat "no person" same as fatigue
                if (is_fatigued or not person_present) and not self.fatigue_alert_shown and (current_time - self.last_fatigue_alert_time) > self.alert_cooldown:
                    self.show_fatigue_reminder()
                    self.fatigue_alert_shown = True
                    self.last_fatigue_alert_time = current_time

            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            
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
        
        # Only check for breaks if the reminder is enabled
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
        label = QLabel("Excessive eye closure OR no person detected!\nPlease take a break.")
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
    
    def toggle_fatigue_monitoring(self):
        self.fatigue_monitoring_enabled = not self.fatigue_monitoring_enabled
        return self.fatigue_monitoring_enabled

    def toggle_break_reminder(self):
        self.break_reminder_enabled = not self.break_reminder_enabled
        self.time_since_last_break = 0
        return self.break_reminder_enabled

    def set_break_interval(self, minutes):
        self.break_interval_minutes = minutes
        self.time_since_last_break = 0
        print(f"Break interval set to {minutes} minutes.")

    def toggle_auto_brightness(self):
        """Toggle auto-brightness on/off."""
        self.auto_brightness_enabled = self.auto_brightness_controller.toggle_auto_brightness()
        return self.auto_brightness_enabled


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
        
        # --- Fatigue Monitor Button ---
        self.fatigue_button = QPushButton("Sleep Monitor: ON", main_widget)
        self.fatigue_button.setFixedSize(200, 40)
        button_x = self.camera_section.x() + (self.camera_section.width() - self.fatigue_button.width()) // 2
        button_y = self.camera_section.y() + self.camera_section.height() + 20
        self.fatigue_button.move(button_x, button_y)
        self.fatigue_button.clicked.connect(self.toggle_monitor_and_update_button)
        self.update_fatigue_button_style()

        # --- Break Reminder On/Off Button ---
        self.reminder_button = QPushButton("Break Reminder: ON", main_widget)
        self.reminder_button.setFixedSize(200, 40)
        reminder_button_x = self.fatigue_button.x()
        reminder_button_y = self.fatigue_button.y() + self.fatigue_button.height() + 10
        self.reminder_button.move(reminder_button_x, reminder_button_y)
        self.reminder_button.clicked.connect(self.toggle_reminder_and_update_button)

        # --- Break Reminder Interval Dropdown ---
        self.interval_label = QLabel("Reminder Interval:", main_widget)
        self.interval_label.setStyleSheet("color: white; font-size: 14px;")
        label_x = self.reminder_button.x()
        label_y = self.reminder_button.y() + self.reminder_button.height() + 20
        self.interval_label.move(label_x, label_y)
        self.interval_label.setFixedSize(150, 20)

        self.interval_dropdown = QComboBox(main_widget)
        self.interval_dropdown.addItems(["2 minutes","20 minutes", "30 minutes", "45 minutes", "60 minutes"])
        dropdown_x = label_x
        dropdown_y = label_y + self.interval_label.height()
        self.interval_dropdown.move(dropdown_x, dropdown_y)
        self.interval_dropdown.setFixedSize(200, 30)
        self.interval_dropdown.setStyleSheet("""
            QComboBox { 
                background-color: #34495e; color: white; padding-left: 10px; border-radius: 5px;
            }
            QComboBox::drop-down { border: none; }
            QComboBox QAbstractItemView { background-color: #34495e; color: white; selection-background-color: #4a90e2; }
        """)
        default_index = self.interval_dropdown.findText(f"{self.camera_section.break_interval_minutes} minutes")
        if default_index != -1:
            self.interval_dropdown.setCurrentIndex(default_index)
        self.interval_dropdown.currentIndexChanged.connect(self.on_interval_changed)
        
        self.update_reminder_button_style()

        # --- Auto-Brightness Controls ---
        self.brightness_button = QPushButton("Auto-Brightness: ON", main_widget)
        self.brightness_button.setFixedSize(200, 40)
        brightness_button_x = self.interval_dropdown.x()
        brightness_button_y = self.interval_dropdown.y() + self.interval_dropdown.height() + 20
        self.brightness_button.move(brightness_button_x, brightness_button_y)
        self.brightness_button.clicked.connect(self.toggle_brightness_and_update_button)

        # Update brightness button style
        self.update_brightness_button_style()

        # --- Initial Chart Update ---
        initial_data = self.camera_section.screen_time_tracker.get_weekly_data()
        self.chart_section.update_from_dict(initial_data)

        self.setCentralWidget(main_widget)

    def toggle_monitor_and_update_button(self):
        self.camera_section.toggle_fatigue_monitoring()
        self.update_fatigue_button_style()

    def update_fatigue_button_style(self):
        is_enabled = self.camera_section.fatigue_monitoring_enabled
        if is_enabled:
            self.fatigue_button.setText("Sleep Monitor: ON")
            self.fatigue_button.setStyleSheet(
                "background-color: #27ae60; color: white; font-weight: bold; border-radius: 5px;"
            )
        else:
            self.fatigue_button.setText("Sleep Monitor: OFF")
            self.fatigue_button.setStyleSheet(
                "background-color: #c0392b; color: white; font-weight: bold; border-radius: 5px;"
            )

    def toggle_reminder_and_update_button(self):
        self.camera_section.toggle_break_reminder()
        self.update_reminder_button_style()

    def update_reminder_button_style(self):
        is_enabled = self.camera_section.break_reminder_enabled
        self.interval_dropdown.setEnabled(is_enabled)
        if is_enabled:
            self.reminder_button.setText("Break Reminder: ON")
            self.reminder_button.setStyleSheet(
                "background-color: #27ae60; color: white; font-weight: bold; border-radius: 5px;"
            )
        else:
            self.reminder_button.setText("Break Reminder: OFF")
            self.reminder_button.setStyleSheet(
                "background-color: #c0392b; color: white; font-weight: bold; border-radius: 5px;"
            )

    def on_interval_changed(self, index):
        selected_text = self.interval_dropdown.itemText(index)
        minutes = int(selected_text.split()[0])
        self.camera_section.set_break_interval(minutes)

    def toggle_brightness_and_update_button(self):
        """Toggle auto-brightness and update button appearance."""
        self.camera_section.toggle_auto_brightness()
        self.update_brightness_button_style()

    def update_brightness_button_style(self):
        """Update auto-brightness button appearance based on current state."""
        is_enabled = self.camera_section.auto_brightness_enabled
        
        if is_enabled:
            self.brightness_button.setText("Auto-Brightness: ON")
            self.brightness_button.setStyleSheet(
                "background-color: #27ae60; color: white; font-weight: bold; border-radius: 5px;"
            )
        else:
            self.brightness_button.setText("Auto-Brightness: OFF")
            self.brightness_button.setStyleSheet(
                "background-color: #c0392b; color: white; font-weight: bold; border-radius: 5px;"
            )

    def closeEvent(self, event):
        print("Closing application and releasing camera...")
        if self.camera_section:
            if hasattr(self.camera_section, 'auto_brightness_controller'):
                self.camera_section.auto_brightness_controller.stop_auto_brightness()
            if self.camera_section.cap.isOpened():
                self.camera_section.cap.release()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())
