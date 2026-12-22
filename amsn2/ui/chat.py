import datetime
import html
import os
import subprocess

from PySide6.QtCore import QPoint, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QDesktopServices, QFont, QIcon, QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import (QColorDialog, QFileDialog, QFontDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QMainWindow, QMenu, QMessageBox, QProgressBar,
                               QPushButton, QSplitter, QTextBrowser, QTextEdit, QToolBar,
                               QToolButton, QVBoxLayout, QWidget, QWidgetAction)

import papyon
from papyon.conversation import TextFormat
from papyon.profile import Presence

from amsn2 import emoticons, sounds
from amsn2.session import contact_name
from amsn2.ui import style


def _human(size):
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return ("%d %s" if unit == "B" else "%.1f %s") % (size, unit)
        size /= 1024.0


def _bgr_to_hex(c):
    return "#" + (c or "0").lstrip("#").rjust(6, "0")[-6:]


def _hex_to_bgr(h):
    return h.lstrip("#").rjust(6, "0")[-6:]


class InputEdit(QTextEdit):

    send = Signal()
    typing = Signal()

    def __init__(self, parent=None):
        QTextEdit.__init__(self, parent)
        self.setObjectName("input")
        self.setAcceptRichText(False)
        self.setTabChangesFocus(True)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (e.modifiers() & Qt.KeyboardModifier.ShiftModifier):
            self.send.emit()
            return
        QTextEdit.keyPressEvent(self, e)
        if e.text():
            self.typing.emit()


class TransferWidget(QFrame):

    finished = Signal(object)

    def __init__(self, session, transfer, incoming, filename, size, path=None, parent=None):
        QFrame.__init__(self, parent)
        self.setObjectName("transfer")
        self.session = session
        self.transfer = transfer
        self.incoming = incoming
        self.filename = filename
        self.size = size or 0
        self.path = path
        self.done = 0
        self.file = None
        self._handles = []

        self.label = QLabel()
        self.label.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setRange(0, max(1, self.size))
        self.bar.setTextVisible(True)
        self.bar.hide()
        self.accept_btn = QPushButton("Accept")
        self.decline_btn = QPushButton("Decline")
        self.cancel_btn = QPushButton("Cancel")
        self.open_btn = QPushButton("Open")
        self.folder_btn = QPushButton("Open Folder")
        self.close_btn = QToolButton()
        self.close_btn.setText("\u2715")
        self.close_btn.setAutoRaise(True)
        for b in (self.open_btn, self.folder_btn, self.cancel_btn, self.close_btn):
            b.hide()
        self.accept_btn.clicked.connect(self._accept)
        self.decline_btn.clicked.connect(self._decline)
        self.cancel_btn.clicked.connect(self._cancel)
        self.open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.path)))
        self.folder_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(self.path))))
        self.close_btn.clicked.connect(lambda: self.finished.emit(self))

        top = QHBoxLayout()
        top.addWidget(QLabel("\U0001f4c4"))
        top.addWidget(self.label, 1)
        top.addWidget(self.close_btn)
        btns = QHBoxLayout()
        btns.addStretch()
        for b in (self.accept_btn, self.decline_btn, self.cancel_btn, self.open_btn, self.folder_btn):
            btns.addWidget(b)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.addLayout(top)
        lay.addWidget(self.bar)
        lay.addLayout(btns)

        for sig, cb in (("accepted", self._on_accepted), ("rejected", self._on_rejected),
                        ("progressed", self._on_progress), ("completed", self._on_completed),
                        ("canceled", self._on_canceled)):
            try:
                self._handles.append(transfer.connect(sig, lambda *a, cb=cb: cb(*a[1:])))
            except TypeError:
                pass

        if incoming:
            self.label.setText("Do you want to accept <b>%s</b> (%s)?" % (
                html.escape(filename), _human(self.size)))
        else:
            self.accept_btn.hide()
            self.decline_btn.hide()
            self.cancel_btn.show()
            self.label.setText("Waiting for the contact to accept <b>%s</b> (%s)..." % (
                html.escape(filename), _human(self.size)))

    def _accept(self):
        default = os.path.join(os.path.expanduser("~/Downloads") if os.path.isdir(os.path.expanduser("~/Downloads"))
                               else os.path.expanduser("~"), os.path.basename(self.filename))
        path, _ = QFileDialog.getSaveFileName(self, "Save As", default)
        if not path:
            return
        self.path = path
        try:
            self.file = open(path, "wb")
        except OSError as e:
            QMessageBox.warning(self, "File Transfer", str(e))
            return
        self.transfer.accept(self.file)
        self.accept_btn.hide()
        self.decline_btn.hide()
        self.cancel_btn.show()
        self.bar.show()
        self.label.setText("Receiving <b>%s</b>..." % html.escape(self.filename))

    def _decline(self):
        self.transfer.reject()
        self._end("You have declined to receive <b>%s</b>." % html.escape(self.filename))

    def _cancel(self):
        try:
            self.transfer.cancel()
        except Exception:
            pass
        self._end("You have cancelled the transfer of <b>%s</b>." % html.escape(self.filename))

    def _on_accepted(self, *a):
        if not self.incoming:
            self.bar.show()
            self.label.setText("Sending <b>%s</b>..." % html.escape(self.filename))

    def _on_rejected(self, *a):
        self._end("The transfer of <b>%s</b> was declined." % html.escape(self.filename))

    def _on_canceled(self, *a):
        self._end("The transfer of <b>%s</b> has been cancelled." % html.escape(self.filename))

    def _on_progress(self, size=0, *a):
        try:
            self.done += int(size)
        except (TypeError, ValueError):
            return
        self.bar.setValue(min(self.done, self.bar.maximum()))
        self.bar.setFormat("%s / %s" % (_human(self.done), _human(self.size)))

    def _on_completed(self, *a):
        if self.file is not None:
            try:
                self.file.close()
            except OSError:
                pass
        sounds.play("transfer", self.session.config.setting("sounds", True))
        if self.incoming:
            self._end("You have successfully received <b>%s</b>." % html.escape(self.filename), True)
        else:
            self._end("Transfer of <b>%s</b> is complete." % html.escape(self.filename))

    def _end(self, text, show_open=False):
        if self.file is not None and not self.file.closed:
            try:
                self.file.close()
            except OSError:
                pass
            if not show_open and self.path and os.path.exists(self.path) and self.done < self.size:
                try:
                    os.remove(self.path)
                except OSError:
                    pass
        for b in (self.accept_btn, self.decline_btn, self.cancel_btn):
            b.hide()
        self.bar.hide()
        self.close_btn.show()
        self.open_btn.setVisible(show_open)
        self.folder_btn.setVisible(show_open)
        self.label.setText(text)
        for h in self._handles:
            try:
                self.transfer.disconnect(h)
            except Exception:
                pass
        self._handles = []


class EmoticonPicker(QWidget):

    picked = Signal(str)

    def __init__(self, custom, parent=None):
        QWidget.__init__(self, parent)
        grid = QGridLayout(self)
        grid.setSpacing(1)
        grid.setContentsMargins(4, 4, 4, 4)
        items = [(code, path) for _, code, path in emoticons.ORDERED]
        items += sorted(custom.items())
        cols = 10
        for i, (code, path) in enumerate(items):
            b = QToolButton()
            b.setAutoRaise(True)
            b.setIcon(QIcon(path))
            b.setIconSize(QSize(22, 22))
            b.setToolTip(code)
            b.clicked.connect(lambda _=False, c=code: self.picked.emit(c))
            grid.addWidget(b, i // cols, i % cols)


class ChatWindow(QMainWindow):

    closed = Signal(object)
    manage_emoticons = Signal()

    def __init__(self, session, chat, parent=None):
        QMainWindow.__init__(self, parent)
        self.session = session
        self.chat = chat
        self._messages = []
        self._custom_pending = {}
        self._last_sender = None
        self.setWindowIcon(style.app_icon())
        self.resize(680, 520)

        self.to_label = QLabel()
        self.to_label.setObjectName("nick")
        self.to_label.setTextFormat(Qt.TextFormat.RichText)
        self.psm_label = QLabel()
        self.psm_label.setObjectName("psm")
        head = QWidget()
        head.setObjectName("header")
        hl = QVBoxLayout(head)
        hl.setContentsMargins(10, 6, 10, 6)
        hl.setSpacing(0)
        hl.addWidget(self.to_label)
        hl.addWidget(self.psm_label)

        self.history = QTextBrowser()
        self.history.setObjectName("history")
        self.history.setOpenLinks(False)
        self.history.anchorClicked.connect(QDesktopServices.openUrl)
        self.typing_label = QLabel(" ")
        self.typing_label.setObjectName("hint")
        self._typing_timer = QTimer(self)
        self._typing_timer.setSingleShot(True)
        self._typing_timer.timeout.connect(lambda: self.typing_label.setText(" "))

        self.transfers = QVBoxLayout()
        self.transfers.setSpacing(4)

        bar = QToolBar()
        bar.setObjectName("chatbar")
        bar.setIconSize(QSize(18, 18))
        self.font_act = bar.addAction("Font")
        self.font_act.triggered.connect(self._pick_font)
        self.color_act = bar.addAction("Color")
        self.color_act.triggered.connect(self._pick_color)
        self.emo_btn = QToolButton()
        self.emo_btn.setIcon(QIcon(emoticons.SMILEYS.get(":)", "")))
        self.emo_btn.setToolTip("Emoticons")
        self.emo_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.emo_btn.setAutoRaise(True)
        self.emo_menu = QMenu(self.emo_btn)
        self.emo_menu.aboutToShow.connect(self._fill_emoticons)
        self.emo_btn.setMenu(self.emo_menu)
        bar.addWidget(self.emo_btn)
        bar.addSeparator()
        self.nudge_act = bar.addAction("Nudge")
        self.nudge_act.setToolTip("Send a nudge")
        self.nudge_act.triggered.connect(self._send_nudge)
        self.file_act = bar.addAction("Send a File")
        self.file_act.triggered.connect(self._send_file)
        self.invite_act = bar.addAction("Invite")
        self.invite_act.setToolTip("Invite someone to this conversation")
        self.invite_act.triggered.connect(self._invite)

        self.input = InputEdit()
        self.input.send.connect(self._send)
        self.input.typing.connect(self.chat.send_typing)
        self.input.setMinimumHeight(60)
        self.send_btn = QPushButton("Send")
        self.send_btn.setObjectName("primary")
        self.send_btn.clicked.connect(self._send)

        in_row = QHBoxLayout()
        in_row.addWidget(self.input, 1)
        in_row.addWidget(self.send_btn, 0, Qt.AlignmentFlag.AlignBottom)
        bottom = QWidget()
        bl = QVBoxLayout(bottom)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(2)
        bl.addLayout(self.transfers)
        bl.addWidget(bar)
        bl.addLayout(in_row)

        split = QSplitter(Qt.Orientation.Vertical)
        top = QWidget()
        tl = QVBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(0)
        tl.addWidget(self.history, 1)
        tl.addWidget(self.typing_label)
        split.addWidget(top)
        split.addWidget(bottom)
        split.setStretchFactor(0, 4)
        split.setStretchFactor(1, 1)

        self.their_dp = QLabel()
        self.their_dp.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.my_dp = QLabel()
        self.my_dp.setAlignment(Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignHCenter)
        side = QVBoxLayout()
        side.addWidget(self.their_dp)
        side.addStretch()
        side.addWidget(self.my_dp)

        body = QHBoxLayout()
        body.setContentsMargins(8, 8, 8, 8)
        body.addWidget(split, 1)
        body.addLayout(side)

        central = QWidget()
        cl = QVBoxLayout(central)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(head)
        cl.addLayout(body, 1)
        self.setCentralWidget(central)

        QShortcut(QKeySequence("Escape"), self, self.close)
        QShortcut(QKeySequence("Ctrl+G"), self, self._send_nudge)

        chat.message_received.connect(self._on_message)
        chat.message_sent.connect(self._on_sent)
        chat.nudge_received.connect(self._on_nudge)
        chat.nudge_sent.connect(lambda: self._info("You have just sent a nudge."))
        chat.typing.connect(self._on_typing)
        chat.user_joined.connect(lambda c: (self._info("%s has joined the conversation." % contact_name(c)), self.refresh()))
        chat.user_left.connect(lambda c: (self._info("%s has left the conversation." % contact_name(c)), self.refresh()))
        chat.error.connect(lambda t: self._info(t, "#b3261e"))
        chat.emoticon_ready.connect(self._emoticon_ready)
        session.contact_changed.connect(self._contact_changed)
        session.dp_ready.connect(lambda a, p: self.refresh())
        session.profile_changed.connect(self.refresh)
        self._apply_input_format()
        self.refresh()
        self._offline_notice_shown = False

    def _acc(self):
        return self.session.acc()

    def refresh(self):
        cs = self.chat.contacts
        if len(cs) == 1:
            c = cs[0]
            self.to_label.setText("%s <span style='font-weight:normal;font-size:10pt;color:#4d6585'>&lt;%s&gt; (%s)</span>" % (
                html.escape(contact_name(c)), html.escape(c.account), style.presence_name(c.presence)))
            self.psm_label.setText(c.personal_message or "")
            self.their_dp.setPixmap(style.dp_pixmap(self.session.dp_path(c), 96, c.presence))
            self.setWindowTitle("%s - Conversation" % contact_name(c))
            self.setWindowIcon(style.presence_icon(c.presence))
        else:
            names = ", ".join(contact_name(c) for c in cs)
            self.to_label.setText(html.escape(names))
            self.psm_label.setText("%d participants" % len(cs))
            self.their_dp.setPixmap(style.dp_pixmap("", 96, Presence.ONLINE))
            self.setWindowTitle("%s - Conversation" % names)
        prof = self.session.profile
        if prof is not None:
            self.my_dp.setPixmap(style.dp_pixmap(self.session.own_dp_path(), 72, prof.presence))
        offline = self.chat.all_offline()
        self.nudge_act.setEnabled(not offline)
        self.file_act.setEnabled(not offline)
        self.invite_act.setEnabled(not offline)
        if offline and len(cs) == 1 and not getattr(self, "_offline_notice_shown", True):
            self._offline_notice_shown = True
            self._info("%s appears to be offline. Messages you send will be delivered when they sign in." % contact_name(cs[0]))

    def _contact_changed(self, contact):
        if contact in self.chat.contacts:
            self.refresh()

    def _format(self):
        acc = self._acc()
        style_bits = 0
        if acc.get("bold"):
            style_bits |= TextFormat.BOLD
        if acc.get("italic"):
            style_bits |= TextFormat.ITALIC
        return TextFormat(font=acc.get("font") or "Segoe UI", style=style_bits,
                          color=_hex_to_bgr(acc.get("color") or "#000000"))

    def _apply_input_format(self):
        acc = self._acc()
        f = QFont(acc.get("font") or self.font().family())
        f.setBold(bool(acc.get("bold")))
        f.setItalic(bool(acc.get("italic")))
        self.input.setFont(f)
        self.input.setTextColor(QColor(acc.get("color") or "#000000"))
        self.input.setStyleSheet("QTextEdit#input { color: %s; }" % (acc.get("color") or "#000000"))

    def _pick_font(self):
        acc = self._acc()
        ok, f = QFontDialog.getFont(self.input.font(), self, "Font")
        if isinstance(ok, QFont):
            ok, f = f, ok
        if ok:
            acc["font"] = f.family()
            acc["bold"] = f.bold()
            acc["italic"] = f.italic()
            self.session.config.save()
            self._apply_input_format()

    def _pick_color(self):
        acc = self._acc()
        c = QColorDialog.getColor(QColor(acc.get("color") or "#000000"), self, "Text Color")
        if c.isValid():
            acc["color"] = c.name()
            self.session.config.save()
            self._apply_input_format()

    def _fill_emoticons(self):
        self.emo_menu.clear()
        picker = EmoticonPicker(self.session.custom_emoticons(), self.emo_menu)
        picker.picked.connect(self._insert_emoticon)
        act = QWidgetAction(self.emo_menu)
        act.setDefaultWidget(picker)
        self.emo_menu.addAction(act)
        self.emo_menu.addSeparator()
        self.emo_menu.addAction("Create Emoticon...").triggered.connect(self.manage_emoticons.emit)

    def _insert_emoticon(self, code):
        self.emo_menu.close()
        self.input.insertPlainText(code)
        self.input.setFocus()

    def _sender_html(self, name, own):
        color = "#6a7d96"
        return "<div style='color:%s;margin-top:6px'>%s says (%s):</div>" % (
            color, html.escape(name), datetime.datetime.now().strftime("%H:%M"))

    def _body_html(self, text, fmt, custom):
        body = emoticons.to_html(text, custom)
        css = []
        if fmt is not None:
            try:
                if fmt.font:
                    css.append("font-family:'%s'" % html.escape(fmt.font, quote=True).replace("'", ""))
                if fmt.color:
                    css.append("color:%s" % _bgr_to_hex(fmt.color))
                if fmt.style & TextFormat.BOLD:
                    css.append("font-weight:bold")
                if fmt.style & TextFormat.ITALIC:
                    css.append("font-style:italic")
                if fmt.style & TextFormat.UNDERLINE:
                    css.append("text-decoration:underline")
            except Exception:
                pass
        return "<div style='margin-left:12px'><span style=\"%s\">%s</span></div>" % (";".join(css), body)

    def _append(self, frag):
        self._messages.append(frag)
        sb = self.history.verticalScrollBar()
        at_end = sb.value() >= sb.maximum() - 4
        cur = self.history.textCursor()
        cur.movePosition(QTextCursor.MoveOperation.End)
        cur.insertHtml(frag)
        cur.insertBlock()
        if at_end:
            sb.setValue(sb.maximum())

    def _rerender(self):
        self.history.clear()
        cur = self.history.textCursor()
        for frag in self._messages:
            cur.movePosition(QTextCursor.MoveOperation.End)
            cur.insertHtml(frag)
            cur.insertBlock()
        self.history.verticalScrollBar().setValue(self.history.verticalScrollBar().maximum())

    def _info(self, text, color="#6a7d96"):
        self._append("<div style='color:%s;font-style:italic;margin-top:4px'>%s</div>" % (color, html.escape(text)))

    def _on_message(self, sender, text, fmt, emo):
        self.typing_label.setText(" ")
        idx = len(self._messages)
        self._append(self._sender_html(contact_name(sender), False) + self._body_html(text, fmt, emo))
        for shortcut, path in emo.items():
            if not path:
                self._custom_pending.setdefault(shortcut, []).append((idx, sender, text, fmt, emo))
        self._attention()
        sounds.play("message", self.session.config.setting("sounds", True))

    def _emoticon_ready(self, shortcut, path):
        pend = self._custom_pending.pop(shortcut, [])
        for idx, sender, text, fmt, emo in pend:
            emo[shortcut] = path
            if idx < len(self._messages):
                self._messages[idx] = self._sender_html(contact_name(sender), False) + self._body_html(text, fmt, emo)
        if pend:
            self._rerender()

    def _on_sent(self, text, fmt):
        name = self.session.profile.display_name if self.session.profile else self.session.account
        self._append(self._sender_html(name, True) + self._body_html(text, fmt, self.session.custom_emoticons()))

    def _send(self):
        text = self.input.toPlainText().rstrip()
        if not text:
            return
        self.input.clear()
        self.chat.send_message(text, self._format(), list(self.session.custom_emoticons().keys()))

    def _on_typing(self, contact):
        self.typing_label.setText("%s is typing a message." % contact_name(contact))
        self._typing_timer.start(6000)

    def _send_nudge(self):
        if self.chat.all_offline():
            return
        self.chat.send_nudge()
        self.shake()

    def _on_nudge(self, sender):
        self._info("%s has just sent you a nudge." % contact_name(sender), "#1b3d6e")
        sounds.play("nudge", self.session.config.setting("sounds", True))
        self.show()
        self.raise_()
        self.shake()

    def shake(self):
        if self.isMaximized() or self.isFullScreen():
            return
        origin = self.pos()
        offsets = [(10, 0), (-10, 4), (8, -6), (-8, 6), (6, -4), (-6, 2), (4, 0), (-2, 0), (0, 0)] * 2
        def step(i=0):
            if i >= len(offsets):
                self.move(origin)
                return
            dx, dy = offsets[i]
            self.move(origin + QPoint(dx, dy))
            QTimer.singleShot(30, lambda: step(i + 1))
        step()

    def _attention(self):
        if not self.isActiveWindow():
            from PySide6.QtWidgets import QApplication
            QApplication.alert(self, 0)

    def show_oims(self, messages):
        for m in messages:
            when = ""
            try:
                when = m.date.strftime("%d.%m.%Y %H:%M") if m.date else ""
            except Exception:
                pass
            name = m.display_name or contact_name(m.sender)
            self._append("<div style='color:#6a7d96;margin-top:6px'>%s sent you an offline message (%s):</div>%s" % (
                html.escape(name), when, self._body_html(m.text or "", None, {})))
        sounds.play("oim", self.session.config.setting("sounds", True))
        self._attention()

    def _send_file(self, path=None):
        if self.chat.all_offline():
            return
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "Send a File")
        if not path or not os.path.isfile(path):
            return
        for c in self.chat.contacts:
            if c.presence == Presence.OFFLINE:
                continue
            try:
                t = self.session.send_file(c, path)
            except Exception as e:
                self._info("The file could not be sent: %s" % e, "#b3261e")
                continue
            self.add_transfer(t, False, os.path.basename(path), os.path.getsize(path), path)

    def add_transfer(self, transfer, incoming, filename, size, path=None):
        w = TransferWidget(self.session, transfer, incoming, filename, size, path)
        w.finished.connect(self._remove_transfer)
        self.transfers.addWidget(w)
        if incoming:
            sounds.play("transfer", self.session.config.setting("sounds", True))
            self._attention()
        return w

    def _remove_transfer(self, w):
        self.transfers.removeWidget(w)
        w.deleteLater()

    def _invite(self):
        menu = QMenu(self)
        for c in sorted(self.session.contacts(), key=lambda c: contact_name(c).lower()):
            if c.presence == Presence.OFFLINE or c in self.chat.contacts:
                continue
            menu.addAction(style.presence_icon(c.presence), contact_name(c)).triggered.connect(
                lambda _=False, c=c: self.chat.invite(c))
        if menu.isEmpty():
            menu.addAction("No other contacts online").setEnabled(False)
        menu.exec(self.cursor().pos())

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        for url in e.mimeData().urls():
            if url.isLocalFile():
                self._send_file(url.toLocalFile())

    def showEvent(self, e):
        self.setAcceptDrops(True)
        QMainWindow.showEvent(self, e)
        self.input.setFocus()

    def closeEvent(self, e):
        self.closed.emit(self)
        QMainWindow.closeEvent(self, e)
