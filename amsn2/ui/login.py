from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit,
                               QProgressBar, QPushButton, QVBoxLayout, QWidget)

from papyon.profile import Presence

from amsn2.ui import style


class LoginWidget(QWidget):

    login_requested = Signal(str, str, str, bool, bool)

    def __init__(self, config, parent=None):
        QWidget.__init__(self, parent)
        self.config = config

        self.dp = QLabel()
        self.dp.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel("aMSN 2")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub = QLabel("Windows Live Messenger on Escargot")
        sub.setObjectName("hint")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.email = QComboBox()
        self.email.setEditable(True)
        self.email.lineEdit().setPlaceholderText("example@escargot.chat")
        self.email.addItems(config.accounts())
        self.email.currentTextChanged.connect(self._account_changed)

        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText("Password")
        self.password.returnPressed.connect(self._submit)

        self.status = QComboBox()
        for p, name, _ in style.PRESENCES:
            self.status.addItem(style.presence_icon(p), name, p)

        self.remember = QCheckBox("Remember my password")
        self.autologin = QCheckBox("Sign me in automatically")
        self.remember.toggled.connect(lambda on: self.autologin.setEnabled(on))
        self.forget = QPushButton("Forget me")
        self.forget.setFlat(True)
        self.forget.clicked.connect(self._forget)

        self.button = QPushButton("Sign In")
        self.button.setObjectName("primary")
        self.button.clicked.connect(self._submit)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setMaximumHeight(8)
        self.progress.hide()
        self.info = QLabel("")
        self.info.setObjectName("hint")
        self.info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.info.setWordWrap(True)

        hint = QLabel('Don\'t have an account? <a href="https://escargot.chat">Sign up at escargot.chat</a>')
        hint.setObjectName("hint")
        hint.setOpenExternalLinks(True)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)

        form = QVBoxLayout()
        form.setSpacing(6)
        form.addWidget(QLabel("E-mail address:"))
        form.addWidget(self.email)
        form.addWidget(QLabel("Password:"))
        form.addWidget(self.password)
        form.addWidget(QLabel("Sign in as:"))
        form.addWidget(self.status)
        form.addWidget(self.remember)
        form.addWidget(self.autologin)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(self.button)
        row.addStretch()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(36, 24, 36, 18)
        lay.addStretch(1)
        lay.addWidget(self.dp)
        lay.addWidget(title)
        lay.addWidget(sub)
        lay.addSpacing(14)
        lay.addLayout(form)
        lay.addSpacing(10)
        lay.addLayout(row)
        lay.addWidget(self.progress)
        lay.addWidget(self.info)
        lay.addStretch(2)
        lay.addWidget(self.forget, 0, Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(hint)

        last = config.data.get("last_account", "")
        if last:
            self.email.setCurrentText(last)
        self._account_changed(self.email.currentText())

    def _account_changed(self, text):
        email = text.strip().lower()
        known = email in self.config.data["accounts"]
        self.forget.setVisible(known)
        acc = self.config.data["accounts"].get(email, {})
        self.password.setText(self.config.get_password(email) if known else "")
        self.remember.setChecked(bool(acc.get("remember_password")))
        self.autologin.setChecked(bool(acc.get("auto_login")))
        self.autologin.setEnabled(self.remember.isChecked())
        idx = self.status.findData(acc.get("status", Presence.ONLINE))
        self.status.setCurrentIndex(max(0, idx))
        self.dp.setPixmap(style.dp_pixmap(acc.get("dp", ""), 96, Presence.ONLINE if known else None))

    def _forget(self):
        email = self.email.currentText().strip().lower()
        self.config.forget(email)
        self.config.save()
        idx = self.email.findText(email)
        if idx >= 0:
            self.email.removeItem(idx)
        self.email.setCurrentText("")
        self._account_changed("")

    def _submit(self):
        email = self.email.currentText().strip()
        pw = self.password.text()
        if "@" not in email or not pw:
            self.info.setObjectName("error")
            self.info.setStyleSheet("color:#b3261e")
            self.info.setText("Please type your e-mail address and password.")
            return
        self.login_requested.emit(email, pw, self.status.currentData(),
                                  self.remember.isChecked(),
                                  self.autologin.isChecked() and self.remember.isChecked())

    def set_busy(self, busy, text=""):
        for w in (self.email, self.password, self.status, self.remember, self.autologin, self.button):
            w.setEnabled(not busy)
        if not busy:
            self.autologin.setEnabled(self.remember.isChecked())
        self.progress.setVisible(busy)
        self.info.setStyleSheet("")
        self.info.setText(text)

    def set_error(self, text):
        self.set_busy(False)
        self.info.setStyleSheet("color:#b3261e")
        self.info.setText(text)

    def should_autologin(self):
        email = self.email.currentText().strip().lower()
        acc = self.config.data["accounts"].get(email, {})
        return bool(acc.get("auto_login") and self.password.text())
