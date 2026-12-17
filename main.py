
import sys
import re
from PySide6.QtGui import QPixmap
from PySide6.QtCore import Qt, QTimer

from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel, QTextEdit, QLineEdit

from gui.assistant_worker import AssistantWorker
from gui.voice_indicator import VoiceIndicator
from core.diagnostics import start_log, event


class CommandPanel(QWidget):
    def __init__(self, worker):
        super().__init__()
        self.worker = worker
        self.setWindowTitle("JARVIS 2.0")
        self.resize(480, 320)
        layout = QVBoxLayout(self)
        status = QLabel("Starting…")
        live = QLabel()
        live.setTextFormat(Qt.TextFormat.PlainText)
        live.setWordWrap(True)
        worker.partial_text.connect(live.setText)
        self.history = QTextEdit(readOnly=True)
        self.history.setPlainText("Type help for commands. Press Enter to send.")
        self.entry = QLineEdit()
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.hide()
        self.hands_free = False
        worker.hands_free.connect(self.set_hands_free)
        # A normal window activation would dismiss menus and address suggestions.
        self.marker = QLabel(self, Qt.ToolTip | Qt.FramelessWindowHint |
                             Qt.WindowDoesNotAcceptFocus | Qt.WindowStaysOnTopHint)
        self.marker.setAttribute(Qt.WA_ShowWithoutActivating)
        self.marker.setStyleSheet("border: 3px solid #148abc; background: white")
        self.expiry = QTimer(self)
        self.expiry.setSingleShot(True)
        self.expiry.timeout.connect(self.clear_preview)
        worker.target_preview.connect(self.show_preview)
        self.entry.setPlaceholderText("Say or type Start live mode to work across apps")
        for widget in (status, self.history, self.preview, live, self.entry):
            layout.addWidget(widget)
        self.entry.returnPressed.connect(self.submit)
        self.entry.setFocus()
        worker.status_changed.connect(status.setText)
        worker.user_message.connect(self.show_command)
        worker.assistant_message.connect(self.show_reply)
        worker.error_occurred.connect(self.show_reply)
        worker.progress.connect(self.show_progress)
        self.restore_after_capture = False

    def set_hands_free(self, enabled):
        self.hands_free = enabled

    def clear_preview(self):
        self.expiry.stop()
        self.marker.hide()
        self.marker.clear()
        self.preview.clear()
        self.preview.hide()

    def show_preview(self, data):
        self.clear_preview()
        if data:
            image = QPixmap()
            if image.loadFromData(data):
                if self.hands_free:
                    self.marker.setPixmap(image)
                    self.marker.adjustSize()
                    area = self.screen().availableGeometry()
                    self.marker.move(area.right()-self.marker.width()-16,
                                     area.bottom()-self.marker.height()-16)
                    self.marker.show()
                    self.expiry.start(60000)
                    return
                self.preview.setPixmap(image)
                self.preview.show()
                self.showNormal()
                self.entry.setFocus()
                self.expiry.start(60000)

    def show_progress(self, message):
        self.log(message)
        if message.endswith("· screen") and not self.isMinimized():
            self.restore_after_capture = True
            self.showMinimized()

    def log(self, text):
        cursor = self.history.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText("\n\n" + text)
        self.history.setTextCursor(cursor)

    def show_command(self, command):
        self.log("You  ·  " + command)

    def show_reply(self, response):
        if self.restore_after_capture and not self.marker.isVisible():
            self.restore_after_capture = False
            if not self.hands_free:
                self.showNormal()
        self.log("JARVIS  ·  " + response)

    def submit(self):
        command = self.entry.text().strip()
        if command:
            self.entry.clear()
            if re.match(r"^(?:please\s+)?(?:type|enter|write|paste|select|copy|cut|undo|redo|save|press|new line|maximize|minimize|switch)\b", command, re.I):
                self.showMinimized()
            self.worker.submit(command)

    def closeEvent(self, event):
        self.worker.requestInterruption()
        self.worker.submit("")
        event.accept()


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    start_log()
    event("startup", voice_test="--voice-click-test" in sys.argv, text_only="--text-only" in sys.argv)

    print("=" * 50)
    print("              J.A.R.V.I.S 2.0")
    print("=" * 50)

    app = QApplication(sys.argv)

    # Keep the application running even when the indicator is hidden
    app.setQuitOnLastWindowClosed(False)

    voice_indicator = VoiceIndicator()

    # Start the assistant in the background
    worker = AssistantWorker(text_only="--text-only" in sys.argv)
    worker.voice_click_test = "--voice-click-test" in sys.argv
    panel = CommandPanel(worker)
    if worker.voice_click_test:
        panel.entry.setDisabled(True)
        panel.entry.setPlaceholderText("Voice test only · Say Hey Jarvis, then Click Banana")
        panel.history.setPlainText("Voice-only test. Wait for LISTENING before speaking.")
    panel.show()

    # Connect assistant status to the floating indicator
    worker.status_changed.connect(
        voice_indicator.set_status
    )

    # Connect actual microphone volume to the waveform
    worker.microphone_level.connect(
        voice_indicator.set_microphone_level
    )

    # Display errors in the console
    worker.error_occurred.connect(
        lambda error: print(f"\n[JARVIS ERROR] {error}")
    )

    # Exit application when JARVIS shuts down
    worker.finished.connect(app.quit)

    print("[JARVIS] Starting background systems...")

    worker.start()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
