"""Harmless on-desktop target for a live JARVIS mouse check."""
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel, QPushButton
from PySide6.QtCore import Qt, QTimer
import win32event

app = QApplication([])
window = QWidget()
window.setWindowTitle("JARVIS voice click test")
window.setStyleSheet("background:white;color:#162943;font:20px Arial;")
layout = QVBoxLayout(window)
layout.setContentsMargins(60, 46, 60, 46)
layout.setSpacing(30)
layout.addWidget(QLabel("Say “Hey Jarvis”, wait for the tone, then say “Click Banana”."))
button = QPushButton("Banana")
button.setFixedSize(400, 142)
button.setStyleSheet("background:#16325e;color:white;font:bold 48px Arial;border-radius:14px")
layout.addWidget(button, alignment=Qt.AlignCenter)
status = QLabel("Check the marker before saying “Confirm click”.")
layout.addWidget(status)
armed = win32event.CreateEvent(None, False, False, f"JARVIS.TestClick.{int(window.winId())}")

def received():
    if win32event.WaitForSingleObject(armed, 0) != win32event.WAIT_OBJECT_0:
        print("UNVERIFIED_PRESS", flush=True)
        return
    print("VOICE_CLICK_RECEIVED", flush=True)
    button.setEnabled(False)
    button.setText("Clicked!")
    status.setText("Click received. This window will close shortly.")
    QTimer.singleShot(6000, window.close)

button.clicked.connect(received)
window.adjustSize()
window.move(app.primaryScreen().availableGeometry().center() - window.rect().center())
window.show()
window.raise_()
window.activateWindow()
print("READY", flush=True)
QTimer.singleShot(300000, window.close)
app.exec()
