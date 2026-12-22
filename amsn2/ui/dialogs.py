import html
import os

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QPushButton, QRadioButton, QVBoxLayout)

from amsn2 import APP_NAME, VERSION
from amsn2.session import contact_name


class _Dialog(QDialog):

    def __init__(self, title, parent=None):
        QDialog.__init__(self, parent)
        self.setObjectName("amsnDialog")
        self.setWindowTitle(title)


class AddContactDialog(_Dialog):

    def __init__(self, parent=None):
        _Dialog.__init__(self, "Add a Contact", parent)
        self.email = QLineEdit()
        self.email.setPlaceholderText("name@escargot.chat")
        self.message = QLineEdit()
        self.message.setPlaceholderText("Optional")
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Please type your contact's complete e-mail address:"))
        lay.addWidget(self.email)
        lay.addWidget(QLabel("Invitation message:"))
        lay.addWidget(self.message)
        lay.addWidget(bb)
        self.resize(360, 0)

    def _ok(self):
        if "@" in self.email.text():
            self.accept()

    def values(self):
        return self.email.text().strip(), self.message.text().strip()


class PendingContactDialog(_Dialog):

    def __init__(self, contact, parent=None):
        _Dialog.__init__(self, "New Contact", parent)
        self.contact = contact
        text = QLabel("<b>%s</b> (%s) has added you to his or her contact list." % (
            html.escape(contact_name(contact)), html.escape(contact.account)))
        text.setWordWrap(True)
        self.allow = QRadioButton("Allow this person to see when you are online and contact you")
        self.block = QRadioButton("Block this person from seeing when you are online and contacting you")
        self.allow.setChecked(True)
        self.add = QCheckBox("Add this person to my contact list")
        self.add.setChecked(True)
        self.allow.toggled.connect(self.add.setEnabled)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        bb.accepted.connect(self.accept)
        lay = QVBoxLayout(self)
        lay.addWidget(text)
        lay.addWidget(self.allow)
        lay.addWidget(self.add)
        lay.addWidget(self.block)
        lay.addWidget(bb)
        self.resize(420, 0)


class EmoticonManager(_Dialog):

    def __init__(self, session, parent=None):
        _Dialog.__init__(self, "My Emoticons", parent)
        self.session = session
        self.list = QListWidget()
        self.list.setIconSize(QSize(32, 32))
        add = QPushButton("Add...")
        add.clicked.connect(self._add)
        rem = QPushButton("Entfernen")
        rem.clicked.connect(self._remove)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addWidget(add)
        row.addWidget(rem)
        row.addStretch()
        row.addWidget(close)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Your custom emoticons are sent automatically when you use them."))
        lay.addWidget(self.list)
        lay.addLayout(row)
        self.resize(380, 360)
        self._fill()

    def _fill(self):
        self.list.clear()
        for code, path in sorted(self.session.custom_emoticons().items()):
            it = QListWidgetItem(QIcon(path), code)
            it.setData(Qt.ItemDataRole.UserRole, code)
            self.list.addItem(it)

    def _add(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a Picture", "",
                                              "Pictures (*.png *.gif *.jpg *.jpeg *.bmp *.webp)")
        if not path:
            return
        dlg = _Dialog("Shortcut", self)
        edit = QLineEdit()
        edit.setMaxLength(7)
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        l = QVBoxLayout(dlg)
        l.addWidget(QLabel("Type a keyboard shortcut (up to 7 characters), e.g. [cat]:"))
        l.addWidget(edit)
        l.addWidget(bb)
        if dlg.exec() and edit.text().strip():
            if not self.session.add_custom_emoticon(edit.text().strip(), path):
                QMessageBox.warning(self, "Emoticon", "The picture could not be used.")
            self._fill()

    def _remove(self):
        it = self.list.currentItem()
        if it is not None:
            self.session.remove_custom_emoticon(it.data(Qt.ItemDataRole.UserRole))
            self._fill()


class OptionsDialog(_Dialog):

    def __init__(self, config, parent=None):
        _Dialog.__init__(self, "Options", parent)
        self.config = config
        self.sounds = QCheckBox("Play sounds")
        self.sounds.setChecked(bool(config.setting("sounds", True)))
        self.notify_online = QCheckBox("Display alerts when contacts come online")
        self.notify_online.setChecked(bool(config.setting("notify_online", True)))
        self.notify_msg = QCheckBox("Display alerts when an instant message is received")
        self.notify_msg.setChecked(bool(config.setting("notify_message", True)))
        self.show_dp = QCheckBox("Show display pictures in the contact list")
        self.show_dp.setChecked(bool(config.setting("show_dp", True)))
        self.offline_group = QCheckBox("Show offline contacts in a separate group")
        self.offline_group.setChecked(bool(config.setting("offline_group", True)))
        self.tray = QCheckBox("Minimize to the notification area when closed")
        self.tray.setChecked(bool(config.setting("close_to_tray", True)))
        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        for w in (self.sounds, self.notify_online, self.notify_msg, self.show_dp, self.offline_group, self.tray):
            lay.addWidget(w)
        lay.addWidget(bb)

    def _save(self):
        c = self.config
        c.set_setting("sounds", self.sounds.isChecked())
        c.set_setting("notify_online", self.notify_online.isChecked())
        c.set_setting("notify_message", self.notify_msg.isChecked())
        c.set_setting("show_dp", self.show_dp.isChecked())
        c.set_setting("offline_group", self.offline_group.isChecked())
        c.set_setting("close_to_tray", self.tray.isChecked())
        c.save()
        self.accept()


def about(parent):
    QMessageBox.about(parent, "About " + APP_NAME,
                      "<h3>%s %s</h3>"
                      "<p>Fork of aMSN 2 and papyon, ported to Python 3 and Qt 6, "
                      "preconfigured for the Escargot servers (msnmsgr.escargot.chat).</p>"
                      "<p>Fork by FemBoysAreCut3<br>"
                      "Original: aMSN team, papyon/emesene team. License: GPL 2.</p>" % (APP_NAME, VERSION))
