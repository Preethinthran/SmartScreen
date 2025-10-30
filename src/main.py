import sys
import cv2
import os
import time
import platform
from PyQt5.QtWidgets import (QDialog, QApplication, QLabel, QWidget, QVBoxLayout, 
                             QPushButton, QMainWindow, QComboBox, QHBoxLayout, QToolButton, QMenu, QAction, QListView)
from PyQt5.QtGui import QImage, QPixmap, QPainter, QFont
from PyQt5.QtCore import QTimer, Qt, QThread, pyqtSignal, QObject

# Import all controller and tracker modules
from screen_time_tracker import ScreenTimeTracker
from screen_time_chart import ScreenTimeChartWidget
from eye_closure_detector import EyeClosureDetector
from auto_brightness_controller import AutoBrightnessController
from gesture_controller import GestureController

# --- Worker Thread Setup (Handles all heavy processing) ---
class Worker(QObject):
    frame_processed = pyqtSignal(QImage)
    fatigue_alert = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.eye_closure_detector = EyeClosureDetector(closed_eye_threshold=30)
        self.brightness_controller = AutoBrightnessController()
        self.gesture_controller = GestureController()

        # Master flags for enabling/disabling entire modules
        self.fatigue_monitoring_enabled = False
        self.gesture_control_enabled = True
        self.auto_brightness_enabled = True
        
        # State for fatigue detection
        self.fatigue_alert_shown = False
        self.last_fatigue_alert_time = 0
        self.alert_cooldown = 90

    def process_frame(self, frame):
        if frame is None: return

        processed_frame = frame.copy()

        if self.gesture_control_enabled:
            processed_frame = self.gesture_controller.process_frame(processed_frame)

        if self.fatigue_monitoring_enabled:
            _eyes_open, is_fatigued, _person_present = self.eye_closure_detector.process_frame(frame)
            current_time = time.time()
            if is_fatigued and not self.fatigue_alert_shown and (current_time - self.last_fatigue_alert_time) > self.alert_cooldown:
                self.fatigue_alert.emit()
                self.fatigue_alert_shown = True
                self.last_fatigue_alert_time = current_time
        
        rgb_frame = cv2.cvtColor(processed_frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb_frame.shape
        bytes_per_line = ch * w
        qt_img = QImage(rgb_frame.data, w, h, bytes_per_line, QImage.Format_RGB888)
        self.frame_processed.emit(qt_img.scaled(320, 240, Qt.KeepAspectRatio))

    def run_brightness_adjustment(self, frame):
        if self.auto_brightness_enabled and frame is not None:
            self.brightness_controller.adjust_brightness_from_frame(frame)

def put_system_to_sleep():
    if platform.system() == "Windows": os.system("rundll32.exe powrprof.dll,SetSuspendState 0,1,0")

class CameraWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.cap = cv2.VideoCapture(0)
        if not self.cap.isOpened():
            print("Error: Could not open camera.")
            return

        self.label = QLabel(self)
        self.label.setFixedSize(320, 240)
        layout = QVBoxLayout()
        layout.addWidget(self.label, alignment=Qt.AlignCenter)
        self.setLayout(layout)
        
        self.last_frame = None
        self.thread = QThread()
        self.worker = Worker()
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.start_timers)
        self.worker.frame_processed.connect(self.set_image)
        self.worker.fatigue_alert.connect(self.show_fatigue_reminder)
        self.thread.start()

    def start_timers(self):
        self.camera_timer = QTimer()
        self.camera_timer.timeout.connect(self.update_frame)
        self.camera_timer.start(30)
        self.brightness_timer = QTimer()
        self.brightness_timer.timeout.connect(lambda: self.worker.run_brightness_adjustment(self.last_frame))
        self.brightness_timer.start(2000)

    def update_frame(self):
        ret, frame = self.cap.read()
        if ret:
            self.last_frame = frame
            self.worker.process_frame(frame)
    
    def set_image(self, image):
        self.label.setPixmap(QPixmap.fromImage(image))
    
    def show_fatigue_reminder(self):
        # --- FIX: This dialog logic is now fully implemented ---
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
        def on_timeout():
            # Reset state and start cooldown so future alerts can re-arm
            self.worker.fatigue_alert_shown = False
            self.worker.last_fatigue_alert_time = time.time()
            dialog.reject()
            put_system_to_sleep()
        timer.timeout.connect(on_timeout)
        def accept_dialog():
            timer.stop()
            dialog.close()
            # Reset state and apply post-dismiss cooldown window (~alert_cooldown)
            self.worker.fatigue_alert_shown = False
            self.worker.last_fatigue_alert_time = time.time()
        ok_btn.clicked.connect(accept_dialog)
        timer.start(timeout)
        dialog.exec_()

    def release_camera(self):
        self.thread.quit()
        self.thread.wait()
        if self.cap.isOpened(): self.cap.release()

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Smart Screen")
        self.setStyleSheet("background-color: black;")
        self.showMaximized()
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        
        self.camera_section = CameraWidget(main_widget)
        self.camera_section.setFixedSize(480, 360)
        self.camera_section.move(40, 20)
        
        self.screen_time_tracker = ScreenTimeTracker()
        self.break_interval_minutes = 1 # Set to 1 for easy testing
        self.time_since_last_break = 0
        self.snooze_counter = 0
        self.break_reminder_enabled = True
        self.screen_time_timer = QTimer(self)
        self.screen_time_timer.timeout.connect(self.update_screen_time)
        self.screen_time_timer.start(60000)
        
        self.chart_section = ScreenTimeChartWidget(main_widget)
        self.chart_section.setFixedSize(900, 420)
        self.chart_section.move(540, 20)
        
        initial_data = self.screen_time_tracker.get_weekly_data()
        self.chart_section.update_from_dict(initial_data)

        # Instructions text box
        self.instructions_label = QLabel(main_widget)
        self.instructions_label.setFixedSize(900, 375)
        self.instructions_label.move(540, 460)  # Positioned right below chart (chart ends at y=380, chart has ~20px padding)
        self.instructions_label.setStyleSheet("""
            QLabel {
                background-color: #2c3e50;
                color: white;
                padding: 20px;
                border-radius: 10px;
                font-size: 14px;
                font-weight: 500;
                line-height: 1.6;
                border: 2px solid #34495e;
            }
        """)
        self.instructions_label.setWordWrap(True)
        self.instructions_label.setAlignment(Qt.AlignTop)
        self.instructions_label.setTextFormat(Qt.RichText)
        
        instructions_text = """
<b style="font-size: 16px;">SmartScreen Usage Guide</b><br><br>
<b style="font-size: 15px;">🎮 Gesture Controls:</b><br>
• <b>Left Hand:</b> Pinky up + thumb left/right = Previous/Next track<br>
• <b>Right Hand:</b> Index+middle up (V-sign) + swipe up/down = Scroll<br>
• <b>Two Hands:</b> Distance between hands = Volume control<br>
• <b>Two Hands:</b> T-pose (one vertical, one horizontal) = Play/Pause<br><br>
<b style="font-size: 15px;">⚙️ Features:</b><br>
• <b>Sleep Monitor:</b> Detects eye fatigue and shows break reminders<br>
• <b>Auto-Brightness:</b> Adjusts screen brightness based on ambient light<br>
• <b>Break Reminder:</b> Regular eye care reminders (adjustable interval)<br>
• <b>Screen Time:</b> Tracks daily usage and displays weekly chart<br><br>
<b style="font-size: 15px;">⚠️ Fatigue Alert:</b> If no response to the fatigue alert within 10 seconds, the system will automatically go to sleep mode.<br><br>
<b style="font-size: 15px;">💡 Tips:</b> Enable features using the control buttons. Gesture controls work best with good lighting and clear hand visibility.
        """
        self.instructions_label.setText(instructions_text)

        self.setup_controls(main_widget)

    def setup_controls(self, parent):
        controls_container = QWidget(parent)
        controls_container.setFixedWidth(480)
        controls_layout = QVBoxLayout(controls_container)
        controls_layout.setContentsMargins(0, 20, 0, 0)
        controls_layout.setSpacing(10)

        # Main Toggles
        self.sleep_monitor_btn = self.create_toggle_button("Sleep Monitor: OFF")
        self.sleep_monitor_btn.setChecked(False)
        self.brightness_btn = self.create_toggle_button("Auto-Brightness: ON")
        self.break_reminder_btn = self.create_toggle_button("Break Reminder: ON")
        
        controls_layout.addWidget(self.sleep_monitor_btn)
        controls_layout.addWidget(self.brightness_btn)
        controls_layout.addWidget(self.break_reminder_btn)
        
        # Reminder Interval (moved up)
        interval_layout = QHBoxLayout()
        self.interval_label = QLabel("Reminder Interval:")
        self.interval_combo = QComboBox()
        self.interval_combo.addItems(["1 minute", "20 minutes", "30 minutes", "45 minutes", "60 minutes"])
        # Force a custom view to ensure list item colors render correctly on Windows
        self.interval_list_view = QListView(self)
        self.interval_list_view.setStyleSheet(
            "QListView {"
            "  background-color: #2c3e50;"
            "  color: white;"
            "  outline: 0;"
            "}"
            "QListView::item {"
            "  padding: 6px 10px;"
            "}"
            "QListView::item:selected {"
            "  background-color: #2980b9;"
            "  color: white;"
            "}"
        )
        self.interval_combo.setView(self.interval_list_view)
        
        interval_layout.addWidget(self.interval_label)
        interval_layout.addWidget(self.interval_combo)
        controls_layout.addLayout(interval_layout)
        
        controls_layout.addStretch()
        
        # --- Gesture Control Dropdown Button (moved down) ---
        self.gesture_btn = QToolButton()
        self.gesture_btn.setText("Gesture Control: ON")
        self.gesture_btn.setCheckable(True)
        self.gesture_btn.setChecked(True)
        self.gesture_btn.setPopupMode(QToolButton.InstantPopup)
        
        gesture_menu = QMenu(self)
        self.volume_action = self.create_checkable_action("Volume Control", self.toggle_volume_gesture)
        self.scroll_action = self.create_checkable_action("Scroll Control", self.toggle_scroll_gesture)
        self.media_action = self.create_checkable_action("Media Control", self.toggle_media_gesture)
        self.navigation_action = self.create_checkable_action("Navigation Control", self.toggle_navigation_gesture)
        gesture_menu.addAction(self.volume_action)
        gesture_menu.addAction(self.scroll_action)
        gesture_menu.addAction(self.media_action)
        gesture_menu.addAction(self.navigation_action)
        self.gesture_btn.setMenu(gesture_menu)
        controls_layout.addWidget(self.gesture_btn)

        controls_container.move(40, 380)
        self.connect_signals()
        self.update_all_button_styles()
        # Ensure worker state matches initial UI (OFF by default)
        self.camera_section.worker.fatigue_monitoring_enabled = False

    def create_checkable_action(self, text, slot):
        action = QAction(text, self)
        action.setCheckable(True)
        action.setChecked(True)
        action.triggered.connect(slot)
        return action

    def create_toggle_button(self, text):
        btn = QPushButton(text)
        btn.setCheckable(True)
        btn.setChecked(True)
        return btn

    def connect_signals(self):
        self.sleep_monitor_btn.clicked.connect(self.toggle_sleep_monitor)
        self.brightness_btn.clicked.connect(self.toggle_auto_brightness)
        self.break_reminder_btn.clicked.connect(self.toggle_break_reminder)
        self.gesture_btn.toggled.connect(self.toggle_gesture_control)
        self.interval_combo.currentTextChanged.connect(self.set_break_interval)

    def update_all_button_styles(self):
        font = QFont("Arial", 10); font.setBold(True)
        buttons = [self.sleep_monitor_btn, self.brightness_btn, self.break_reminder_btn, self.gesture_btn]
        for button in buttons: self.update_button_style(button, font)
        
        self.interval_label.setStyleSheet("color: white; font-size: 14px;")
        self.interval_combo.setFont(font)
        self.interval_combo.setStyleSheet(
            "QComboBox {"
            "  background-color: #34495e;"
            "  color: white;"
            "  padding: 5px;"
            "  border-radius: 5px;"
            "}"
            "QComboBox::drop-down { border: none; }"
            "QComboBox QAbstractItemView {"
            "  background-color: #2c3e50;"
            "  color: white;"
            "  selection-background-color: #2980b9;"
            "  selection-color: white;"
            "  outline: 0;"
            "}"
        )
        
        # --- FIX: Comprehensive styling for the menu ---
        self.gesture_btn.menu().setStyleSheet("""
            QMenu {
                background-color: #34495e; /* Dark background */
                color: white;              /* White text */
                border: 1px solid #2c3e50;
                padding: 5px;
            }
            QMenu::item {
                padding: 8px 25px 8px 25px; /* Add more padding for readability */
                border-radius: 4px;
            }
            QMenu::item:selected {
                background-color: #2980b9; /* Blue highlight for hovered/selected items */
            }
            QMenu::indicator {
                width: 15px;
                height: 15px;
                left: 5px; /* Position checkmark on the left */
            }
            QMenu::indicator:checked {
                /* A visible checkmark for dark backgrounds */
                image: url(data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='12' height='12' fill='white' stroke='white' stroke-width='2'><path d='M2 6l3 3 6-6'/></svg>);
            }
        """)

    def update_button_style(self, button, font):
        button.setFont(font)
        style = "border-radius: 5px; padding: 10px; color: white;"
        style += "background-color: #27ae60;" if button.isChecked() else "background-color: #c03B2B;"
        if isinstance(button, QToolButton):
            # This is a special combined stylesheet for QToolButton to force color and arrow
            is_checked = button.isChecked()
            bg_color = "#27ae60" if is_checked else "#c03B2B"
            style = f"""
                QToolButton {{
                    background-color: {bg_color};
                    color: white;
                    border-radius: 5px;
                    padding: 10px;
                    padding-left: 15px;
                    text-align: left;
                }}
                QToolButton::menu-arrow {{
                    image: url(data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='10' height='10' fill='white'><polygon points='0,0 10,0 5,7'/></svg>);
                    width: 10px;
                    height: 10px;
                    right: 10px;
                }}
            """
            button.setStyleSheet(style)
            return # Return early as we've set the full style
        button.setStyleSheet(style)
    
    def toggle_sleep_monitor(self):
        is_enabled = self.sleep_monitor_btn.isChecked()
        self.camera_section.worker.fatigue_monitoring_enabled = is_enabled
        self.sleep_monitor_btn.setText(f"Sleep Monitor: {'ON' if is_enabled else 'OFF'}")
        self.update_button_style(self.sleep_monitor_btn, self.sleep_monitor_btn.font())

    def toggle_auto_brightness(self):
        is_enabled = self.brightness_btn.isChecked()
        self.camera_section.worker.auto_brightness_enabled = is_enabled
        self.brightness_btn.setText(f"Auto-Brightness: {'ON' if is_enabled else 'OFF'}")
        self.update_button_style(self.brightness_btn, self.brightness_btn.font())
        # Keep controller's internal state in sync
        controller = self.camera_section.worker.brightness_controller
        if is_enabled:
            controller.start_auto_brightness()
            # Trigger an immediate adjustment using the latest frame to resume right away
            self.camera_section.worker.run_brightness_adjustment(self.camera_section.last_frame)
        else:
            controller.stop_auto_brightness()

    def toggle_gesture_control(self, is_enabled):
        self.camera_section.worker.gesture_control_enabled = is_enabled
        self.gesture_btn.setText(f"Gesture Control: {'ON' if is_enabled else 'OFF'}")
        self.update_button_style(self.gesture_btn, self.gesture_btn.font())
        for action in [self.volume_action, self.scroll_action, self.media_action, self.navigation_action]:
            action.setEnabled(is_enabled)

    def toggle_volume_gesture(self, checked): self.camera_section.worker.gesture_controller.volume_control_enabled = checked
    def toggle_scroll_gesture(self, checked): self.camera_section.worker.gesture_controller.scroll_control_enabled = checked
    def toggle_media_gesture(self, checked): self.camera_section.worker.gesture_controller.media_control_enabled = checked
    def toggle_navigation_gesture(self, checked): self.camera_section.worker.gesture_controller.palm_navigation_enabled = checked
    
    def toggle_break_reminder(self):
        self.break_reminder_enabled = self.break_reminder_btn.isChecked()
        self.break_reminder_btn.setText(f"Break Reminder: {'ON' if self.break_reminder_enabled else 'OFF'}")
        self.update_button_style(self.break_reminder_btn, self.break_reminder_btn.font())
        self.interval_combo.setEnabled(self.break_reminder_enabled)

    def set_break_interval(self, text):
        if text: self.break_interval_minutes = int(text.split()[0]); self.time_since_last_break = 0
        
    def update_screen_time(self):
        self.screen_time_tracker.increment_screen_time()
        data = self.screen_time_tracker.get_weekly_data()
        self.chart_section.update_from_dict(data)
        if self.break_reminder_enabled:
            # Handle snooze: defer reminders for N minutes
            if self.snooze_counter > 0:
                self.snooze_counter -= 1
                return
            self.time_since_last_break += 1
            if self.time_since_last_break >= self.break_interval_minutes:
                snoozed = self.show_break_reminder()
                if snoozed:
                    self.snooze_counter = 5
                else:
                    self.time_since_last_break = 0
    
    def show_break_reminder(self):
        # --- FIX: This dialog logic is now fully implemented ---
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
        layout.addWidget(snooze_btn); layout.addWidget(dismiss_btn)
        result = { 'snoozed': False }
        def snooze():
            result['snoozed'] = True
            dialog.accept()
        snooze_btn.clicked.connect(snooze)
        dismiss_btn.clicked.connect(dialog.accept)
        dialog.setLayout(layout)
        dialog.exec_()
        return result['snoozed']

    def closeEvent(self, event):
        self.camera_section.release_camera()
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())

