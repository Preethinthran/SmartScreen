import sys
import cv2
from PyQt5.QtWidgets import QApplication, QLabel,QWidget, QVBoxLayout
from PyQt5.QtGui import QImage, QPixmap
from PyQt5.QtCore import QTimer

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

        self.timer = QTimer()
        self.timer.timeout.connect(self.update_frame)
        self.timer.start(30)

    def update_frame(self):
        ret, frame = self.cap.read()
        if ret:
            rgb_frame = cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)

            h,w,ch = rgb_frame.shape
            bytes_per_line = ch*w
            qt_img = QImage(rgb_frame.data, w,h,bytes_per_line,QImage.Format_RGB888)
            
            self.label.setPixmap(QPixmap.fromImage(qt_img))

    def closeEvent(self, event):
        self.cap.release()
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = CameraWidget()
    window.show()
    sys.exit(app.exec_())