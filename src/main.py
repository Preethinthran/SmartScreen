import sys
import cv2
from PyQt5.QtWidgets import QDialog,QApplication, QLabel,QWidget, QVBoxLayout, QPushButton
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtCore import QTimer,Qt

class CameraWidget (QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Smart Screen")
        self.resize(800,600)

        self.label = QLabel(self)
        
        layout = QVBoxLayout()
        layout.addWidget(self.label)
        self.setLayout(layout)

        self.cap = cv2.VideoCapture(0)

        self.camera_timer = QTimer(self)
        self.camera_timer.timeout.connect(self.update_frame)
        self.camera_timer.start(30)

        self.screen_time = 0
        self.break_interval = 1

        self.track_timer = QTimer(self)
        self.track_timer.timeout.connect(self.increment_screen_time)
        self.track_timer.start(60000)

    def update_frame(self):
        ret, frame = self.cap.read()
        if ret:
            rgb_frame = cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)

            h,w,ch = rgb_frame.shape
            bytes_per_line = ch*w
            qt_img = QImage(rgb_frame.data, w,h,bytes_per_line,QImage.Format_RGB888)
            
            self.label.setPixmap(QPixmap.fromImage(qt_img))
    def increment_screen_time(self):
        self.screen_time += 1
        if self.screen_time % self.break_interval == 0 :
            self.show_break_reminder()

    def show_break_reminder (self):
       dialog = QDialog()
       dialog.setWindowTitle("Eye Care Reminder.")
       dialog.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.Tool)
       dialog.setFixedSize(300,150)

       layout = QVBoxLayout()
       label = QLabel("It's time for break! Please rest your eyes or do an eye exercise.")

       layout.addWidget(label)

       snooze_btn = QPushButton("Snooze")
       dismiss_btn= QPushButton("Dismiss")

       layout.addWidget(snooze_btn)
       layout.addWidget(dismiss_btn)

       snooze_btn.clicked.connect(dialog.accept)
       dismiss_btn.clicked.connect(dialog.reject)

       dialog.setLayout(layout)

       dialog.exec()

    def closeEvent(self, event):
        self.cap.release()
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = CameraWidget()
    window.show()
    sys.exit(app.exec_())