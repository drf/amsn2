import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import (QApplication, QFileDialog, QMainWindow, QMenu, QMessageBox,
                               QStackedWidget, QSystemTrayIcon)

import papyon.event
from papyon.profile import Presence

from amsn2 import APP_NAME, sounds
from amsn2.session import Session, contact_name
from amsn2.ui import style
from amsn2.ui.chat import ChatWindow
from amsn2.ui.contactlist import ContactListWidget
from amsn2.ui.dialogs import (AddContactDialog, EmoticonManager, OptionsDialog,
                              PendingContactDialog, about)
from amsn2.ui.login import LoginWidget


class MainWindow(QMainWindow):

    def __init__(self, config, options):
        QMainWindow.__init__(self)
        self.config = config
        self.options = options
        self.session = Session(config)
        self.windows = {}
        self._quitting = False
        self._reconnect = None
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(style.app_icon())
        geo = config.setting("geometry")
        self.resize(320, 620)
        if geo:
            try:
                self.restoreGeometry(bytes.fromhex(geo))
            except ValueError:
                pass

        self.stack = QStackedWidget()
        self.login = LoginWidget(config)
        self.login.login_requested.connect(self._login)
        self.clist = ContactListWidget(self.session)
        self.clist.open_chat.connect(lambda c: self.session.chat_with([c]))
        self.clist.send_file.connect(self._send_file_to)
        self.clist.change_dp.connect(self._change_dp)
        self.clist.add_contact.connect(self._add_contact)
        self.stack.addWidget(self.login)
        self.stack.addWidget(self.clist)
        self.setCentralWidget(self.stack)

        self._build_menu()
        self._build_tray()

        s = self.session
        s.state_changed.connect(self._state)
        s.login_failed.connect(self._login_failed)
        s.connection_lost.connect(self._lost)
        s.signed_in.connect(self._signed_in)
        s.chat_requested.connect(self._chat_requested)
        s.chat_activity.connect(self._chat_activity)
        s.transfer_requested.connect(self._transfer_requested)
        s.oim_fetched.connect(self._oims)
        s.contact_pending.connect(self._pending)
        s.contact_online.connect(self._online)
        s.notice.connect(lambda t: self._toast(APP_NAME, t))
        s.profile_changed.connect(self._update_tray)

        if options.account:
            self.login.email.setCurrentText(options.account)
        if options.password:
            self.login.password.setText(options.password)
        if self.login.should_autologin() or (options.account and options.password):
            QTimer.singleShot(300, self.login._submit)

    def _build_menu(self):
        mb = self.menuBar()
        m = mb.addMenu("&File")
        self.status_menu = m.addMenu("My Status")
        grp = QActionGroup(self)
        for p, name, _ in style.PRESENCES:
            a = self.status_menu.addAction(style.presence_icon(p), name)
            a.triggered.connect(lambda _=False, p=p: self.session.set_status(p))
        self.signout_act = m.addAction("Sign Out")
        self.signout_act.triggered.connect(self._signout)
        m.addSeparator()
        m.addAction("Exit").triggered.connect(self.quit)

        m = mb.addMenu("&Contacts")
        self.contact_acts = [
            m.addAction("Add a Contact...", self._add_contact),
            m.addAction("Create a Group...", self.clist._new_group),
            m.addAction("Send an Instant Message...", self._chat_selected),
            m.addAction("Send a File or Photo...", self._send_file_selected),
        ]

        m = mb.addMenu("&Actions")
        self.action_acts = [
            m.addAction("Change Display Picture...", self._change_dp),
            m.addAction("Remove Display Picture", self.session.clear_display_picture),
            m.addAction("My Emoticons...", self._emoticons),
        ]

        m = mb.addMenu("&Tools")
        m.addAction("Options...", self._options)

        m = mb.addMenu("&Help")
        m.addAction("About " + APP_NAME, lambda: about(self))
        self._set_online_actions(False)

    def _set_online_actions(self, on):
        for a in self.contact_acts + self.action_acts:
            a.setEnabled(on)
        self.status_menu.setEnabled(on)
        self.signout_act.setEnabled(on)

    def _build_tray(self):
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(style.presence_icon(Presence.OFFLINE), self)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu()
        menu.addAction("Open aMSN", self._show_main)
        self.tray_status = menu.addMenu("My Status")
        for p, name, _ in style.PRESENCES:
            self.tray_status.addAction(style.presence_icon(p), name).triggered.connect(
                lambda _=False, p=p: self.session.set_status(p))
        menu.addSeparator()
        menu.addAction("Exit", self.quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda r: self._toggle_main() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()
        self._tray_menu = menu

    def _update_tray(self):
        if self.tray is None:
            return
        prof = self.session.profile
        p = prof.presence if prof is not None else Presence.OFFLINE
        self.tray.setIcon(style.presence_icon(p))
        if prof is not None:
            self.tray.setToolTip("%s - %s" % (prof.display_name, style.presence_name(p)))

    def _toast(self, title, text):
        if self.tray is not None:
            self.tray.showMessage(title, text, style.app_icon(), 5000)

    def _show_main(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _toggle_main(self):
        if self.isVisible() and self.isActiveWindow():
            self.hide()
        else:
            self._show_main()

    def _login(self, email, password, status, remember, autologin):
        email = email.strip().lower()
        self.config.data["last_account"] = email
        acc = self.config.account(email)
        self.config.set_password(email, password, remember)
        acc["auto_login"] = autologin
        acc["status"] = status
        self.config.save()
        self._last_login = (email, password, status)
        self.login.set_busy(True, "Connecting to Escargot...")
        self._start_timeout()
        self.session.login(email, password, status)

    def _start_timeout(self):
        if getattr(self, "_login_timer", None) is None:
            self._login_timer = QTimer(self)
            self._login_timer.setSingleShot(True)
            self._login_timer.timeout.connect(self._login_timeout)
        self._login_timer.start(60000)

    def _stop_timeout(self):
        if getattr(self, "_login_timer", None) is not None:
            self._login_timer.stop()

    def _login_timeout(self):
        if self.stack.currentWidget() is self.login:
            self.session.logout()
            self.login.set_error("Sign-in timed out. Escargot did not respond.")

    def _state(self, state, text):
        if self.stack.currentWidget() is self.login and text and state != papyon.event.ClientState.CLOSED:
            self.login.set_busy(True, text)

    def _login_failed(self, text):
        self._stop_timeout()
        self.session.logout()
        self.stack.setCurrentWidget(self.login)
        self.login.set_error(text)
        self._set_online_actions(False)
        self._update_tray()

    def _signed_in(self):
        self._stop_timeout()
        self.login.set_busy(False)
        self.stack.setCurrentWidget(self.clist)
        self._set_online_actions(True)
        self.setWindowTitle("%s - %s" % (APP_NAME, self.session.account))
        self.clist.rebuild()
        self._update_tray()

    def _lost(self, text):
        self._close_chats()
        self.session.logout()
        self.stack.setCurrentWidget(self.login)
        self._set_online_actions(False)
        self._update_tray()
        self.login.set_error(text + " Trying again in 30 seconds...")
        if getattr(self, "_last_login", None):
            self._reconnect = QTimer(self)
            self._reconnect.setSingleShot(True)
            self._reconnect.timeout.connect(self._retry)
            self._reconnect.start(30000)

    def _retry(self):
        if self.stack.currentWidget() is self.login and getattr(self, "_last_login", None):
            email, pw, status = self._last_login
            self.login.set_busy(True, "Reconnecting...")
            self._start_timeout()
            self.session.login(email, pw, status)

    def _signout(self):
        self._stop_timeout()
        self._last_login = None
        if self._reconnect:
            self._reconnect.stop()
        self._close_chats()
        self.session.logout()
        self.stack.setCurrentWidget(self.login)
        self.login.set_busy(False)
        self.login._account_changed(self.login.email.currentText())
        self._set_online_actions(False)
        self.setWindowTitle(APP_NAME)
        self._update_tray()

    def _close_chats(self):
        for w in list(self.windows.values()):
            w.close()
        self.windows.clear()

    def _window_for(self, chat, focus):
        w = self.windows.get(id(chat))
        if w is None:
            w = ChatWindow(self.session, chat)
            w.closed.connect(self._chat_closed)
            w.manage_emoticons.connect(self._emoticons)
            self.windows[id(chat)] = w
            if focus:
                w.show()
                w.activateWindow()
            else:
                w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
                w.show()
                w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)
        elif focus:
            w.showNormal()
            w.raise_()
            w.activateWindow()
        return w

    def _chat_requested(self, chat, focus):
        self._window_for(chat, focus)

    def _chat_closed(self, w):
        self.windows.pop(id(w.chat), None)
        self.session.forget_chat(w.chat)

    def _chat_activity(self, chat, kind, sender, text):
        w = self._window_for(chat, False)
        if w.isMinimized():
            w.showNormal()
        active = w.isActiveWindow()
        play = self.config.setting("sounds", True)
        if kind == "nudge":
            sounds.play("nudge", play)
            w.raise_()
            w.shake()
        elif not active:
            sounds.play("oim" if kind == "oim" else "message", play)
        if not active:
            QApplication.alert(w, 0)
            if self.config.setting("notify_message", True):
                if kind == "nudge":
                    self._toast(APP_NAME, "%s has just sent you a nudge." % sender)
                elif kind == "oim":
                    self._toast("%s sent you an offline message:" % sender, text[:200])
                else:
                    self._toast("%s says:" % sender, text[:200])

    def _transfer_requested(self, transfer):
        peer = transfer.peer
        chat = self.session.chat_for([peer])
        w = self._window_for(chat, False)
        if not w.isActiveWindow():
            QApplication.alert(w, 0)
            if self.config.setting("notify_message", True):
                self._toast(APP_NAME, "%s wants to send you a file." % contact_name(peer))
        w.add_transfer(transfer, True, transfer.filename, transfer.size)

    def _oims(self, messages):
        by_sender = {}
        for m in messages:
            by_sender.setdefault(m.sender.account, []).append(m)
        for account, msgs in by_sender.items():
            contact = self.session.find_contact(account) or msgs[0].sender
            self.session.chat_for([contact]).add_oims(msgs)

    def _pending(self, contact):
        dlg = PendingContactDialog(contact, self)
        dlg.exec()
        if dlg.block.isChecked():
            self.session.decline_pending(contact, True)
        else:
            self.session.accept_pending(contact, dlg.add.isChecked())

    def _online(self, contact):
        if self.config.setting("notify_online", True):
            self._toast(APP_NAME, "%s has just signed in." % contact_name(contact))
            sounds.play("online", self.config.setting("sounds", True))

    def _add_contact(self):
        dlg = AddContactDialog(self)
        if dlg.exec():
            email, msg = dlg.values()
            self.session.add_contact(email, msg)

    def _chat_selected(self):
        c = self.clist.selected_contact()
        if c is not None:
            self.session.chat_with([c])

    def _send_file_selected(self):
        c = self.clist.selected_contact()
        if c is not None:
            self._send_file_to(c)

    def _send_file_to(self, contact):
        if contact.presence == Presence.OFFLINE:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Send a File to %s" % contact_name(contact))
        if not path:
            return
        chat = self.session.chat_with([contact])
        w = self._window_for(chat, True)
        w._send_file(path)

    def _change_dp(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a Display Picture", os.path.expanduser("~"),
                                              "Pictures (*.png *.jpg *.jpeg *.gif *.bmp *.webp)")
        if path and not self.session.set_display_picture(path):
            QMessageBox.warning(self, "Display Picture", "The picture could not be loaded.")

    def _emoticons(self):
        EmoticonManager(self.session, self).exec()

    def _options(self):
        if OptionsDialog(self.config, self).exec():
            self.clist.show_dp = bool(self.config.setting("show_dp", True))
            self.clist.offline_group = bool(self.config.setting("offline_group", True))
            self.clist.rebuild()

    def closeEvent(self, e):
        self.config.set_setting("geometry", bytes(self.saveGeometry().data()).hex())
        self.config.save()
        if not self._quitting and self.tray is not None and self.config.setting("close_to_tray", True):
            e.ignore()
            self.hide()
            return
        self.quit()

    def quit(self):
        self._quitting = True
        self.config.set_setting("geometry", bytes(self.saveGeometry().data()).hex())
        self.config.save()
        self._close_chats()
        if self.session.client is not None:
            self.session.logout()
        QApplication.quit()
