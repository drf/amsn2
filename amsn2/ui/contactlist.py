import html

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QAction, QColor, QFont, QFontMetrics, QPalette
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QMenu, QMessageBox, QStyle, QStyledItemDelegate, QToolButton,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from papyon.profile import Membership, Presence

from amsn2.ui import style

ROLE_KIND = Qt.ItemDataRole.UserRole
ROLE_OBJ = Qt.ItemDataRole.UserRole + 1
ROLE_GROUP = Qt.ItemDataRole.UserRole + 2


def _blocked(contact):
    try:
        return bool(contact.memberships & Membership.BLOCK)
    except Exception:
        return False


def _media(contact):
    cm = getattr(contact, "current_media", None)
    if not cm:
        return ""
    if isinstance(cm, (tuple, list)):
        return " - ".join(x for x in cm if x)
    return str(cm)


class ContactDelegate(QStyledItemDelegate):

    def __init__(self, owner):
        QStyledItemDelegate.__init__(self, owner)
        self.owner = owner

    def sizeHint(self, option, index):
        if index.data(ROLE_KIND) == "group":
            return QSize(option.rect.width(), 24)
        return QSize(option.rect.width(), 40 if self.owner.show_dp else 24)

    def paint(self, painter, option, index):
        kind = index.data(ROLE_KIND)
        painter.save()
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, QColor("#cfe2fb"))
        elif option.state & QStyle.StateFlag.State_MouseOver:
            painter.fillRect(option.rect, QColor("#e8f1fd"))
        r = option.rect
        if kind == "group":
            f = QFont(option.font)
            f.setBold(True)
            painter.setFont(f)
            painter.setPen(QColor("#1b3d6e"))
            painter.drawText(r.adjusted(4, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter, index.data(Qt.ItemDataRole.DisplayRole))
            painter.restore()
            return
        contact = index.data(ROLE_OBJ)
        x = r.x() + 2
        if self.owner.show_dp:
            pm = self.owner.dp_cache(contact, 30)
            painter.drawPixmap(x, r.y() + (r.height() - pm.height()) // 2, pm)
            x += pm.width() + 6
        icon = style.presence_icon(contact.presence, _blocked(contact))
        icon.paint(painter, QRect(x, r.y() + (r.height() - 16) // 2, 16, 16))
        x += 21
        name = contact.display_name or contact.account
        psm = contact.personal_message or ""
        media = _media(contact)
        offline = contact.presence == Presence.OFFLINE
        fm = QFontMetrics(option.font)
        avail = r.right() - x - 4
        painter.setPen(QColor("#7d8a9c") if offline else QColor("#10233f"))
        name_text = name
        if contact.presence not in (Presence.ONLINE, Presence.OFFLINE):
            name_text += " (%s)" % style.presence_name(contact.presence)
        nw = min(fm.horizontalAdvance(name_text), avail)
        painter.drawText(QRect(x, r.y(), avail, r.height()), Qt.AlignmentFlag.AlignVCenter,
                         fm.elidedText(name_text, Qt.TextElideMode.ElideRight, avail))
        extra = ("\u266b " + media) if media else psm
        if extra and nw + 20 < avail:
            f = QFont(option.font)
            f.setItalic(True)
            painter.setFont(f)
            painter.setPen(QColor("#6a7d96"))
            fm2 = QFontMetrics(f)
            rest = avail - nw - 10
            painter.drawText(QRect(x + nw + 10, r.y(), rest, r.height()), Qt.AlignmentFlag.AlignVCenter,
                             fm2.elidedText(extra, Qt.TextElideMode.ElideRight, rest))
        painter.restore()


class InlineEdit(QLineEdit):

    committed = Signal(str)

    def __init__(self, placeholder, parent=None):
        QLineEdit.__init__(self, parent)
        self.setObjectName("inline")
        self.setPlaceholderText(placeholder)
        self._value = ""
        self.editingFinished.connect(self._done)

    def set_value(self, text):
        self._value = text or ""
        if not self.hasFocus():
            self.setText(self._value)
            self.setCursorPosition(0)

    def _done(self):
        t = self.text().strip()
        if t != self._value:
            self._value = t
            self.committed.emit(t)
        self.clearFocus()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.setText(self._value)
            self.clearFocus()
            return
        QLineEdit.keyPressEvent(self, e)


class ContactListWidget(QWidget):

    open_chat = Signal(object)
    send_file = Signal(object)
    change_dp = Signal()
    add_contact = Signal()

    def __init__(self, session, parent=None):
        QWidget.__init__(self, parent)
        self.session = session
        self.show_dp = bool(session.config.setting("show_dp", True))
        self.offline_group = bool(session.config.setting("offline_group", True))
        self._dp_cache = {}
        self._collapsed = set(session.config.setting("collapsed", []))

        header = QWidget()
        header.setObjectName("header")
        self.dp = QToolButton()
        self.dp.setAutoRaise(True)
        self.dp.setIconSize(QSize(64, 64))
        self.dp.setToolTip("Change Display Picture")
        self.dp.clicked.connect(self.change_dp.emit)
        self.nick = InlineEdit("Display name")
        self.nick.setFont(QFont(self.font().family(), 12, QFont.Weight.Bold))
        self.nick.committed.connect(self.session.set_nick)
        self.status = QToolButton()
        self.status.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.status.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.status.setAutoRaise(True)
        menu = QMenu(self.status)
        for p, name, _ in style.PRESENCES:
            a = menu.addAction(style.presence_icon(p), name)
            a.triggered.connect(lambda _=False, p=p: self.session.set_status(p))
        self.status.setMenu(menu)
        self.psm = InlineEdit("<Type a personal message>")
        self.psm.committed.connect(self.session.set_psm)

        right = QVBoxLayout()
        right.setSpacing(1)
        right.addWidget(self.nick)
        right.addWidget(self.status, 0, Qt.AlignmentFlag.AlignLeft)
        right.addWidget(self.psm)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(8, 8, 8, 8)
        hl.addWidget(self.dp)
        hl.addLayout(right, 1)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search contacts...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.rebuild)
        add = QToolButton()
        add.setText("+")
        add.setToolTip("Add a Contact")
        add.clicked.connect(self.add_contact.emit)
        sl = QHBoxLayout()
        sl.setContentsMargins(8, 6, 8, 2)
        sl.addWidget(self.search, 1)
        sl.addWidget(add)

        self.tree = QTreeWidget()
        self.tree.setObjectName("contacts")
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(10)
        self.tree.setRootIsDecorated(True)
        self.tree.setMouseTracking(True)
        self.tree.setItemDelegate(ContactDelegate(self))
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.itemActivated.connect(self._activated)
        self.tree.itemCollapsed.connect(lambda it: self._toggle(it, True))
        self.tree.itemExpanded.connect(lambda it: self._toggle(it, False))

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(header)
        lay.addLayout(sl)
        lay.addWidget(self.tree, 1)

        session.contact_list_reset.connect(self.rebuild)
        session.contact_changed.connect(lambda c: self.rebuild())
        session.profile_changed.connect(self.update_profile)
        session.dp_ready.connect(self._dp_ready)

    def dp_cache(self, contact, size):
        path = self.session.dp_path(contact)
        key = (path, contact.presence, size)
        pm = self._dp_cache.get(key)
        if pm is None:
            pm = style.dp_pixmap(path, size, contact.presence)
            self._dp_cache[key] = pm
        return pm

    def _dp_ready(self, account, path):
        self.tree.viewport().update()

    def _toggle(self, item, collapsed):
        gid = item.data(0, ROLE_GROUP)
        if gid is None:
            return
        if collapsed:
            self._collapsed.add(gid)
        else:
            self._collapsed.discard(gid)
        self.session.config.set_setting("collapsed", sorted(self._collapsed))

    def update_profile(self):
        prof = self.session.profile
        if prof is None:
            return
        self.nick.set_value(prof.display_name)
        self.psm.set_value(prof.personal_message)
        self.status.setIcon(style.presence_icon(prof.presence))
        self.status.setText(style.presence_name(prof.presence) + " \u25be")
        self.dp.setIcon(style.dp_pixmap(self.session.own_dp_path(), 60, prof.presence))

    def rebuild(self):
        self.update_profile()
        flt = self.search.text().strip().lower()
        contacts = self.session.contacts()
        if flt:
            contacts = [c for c in contacts if flt in c.account.lower()
                        or flt in (c.display_name or "").lower()
                        or flt in (c.personal_message or "").lower()]
        selected = None
        cur = self.tree.currentItem()
        if cur is not None and cur.data(0, ROLE_KIND) == "contact":
            selected = cur.data(0, ROLE_OBJ).account
        scroll = self.tree.verticalScrollBar().value()
        self.tree.setUpdatesEnabled(False)
        self.tree.clear()

        def key(c):
            return ((c.display_name or c.account).lower(), c.account)

        def add_group(gid, title, members, group=None):
            if not members and gid in ("__offline__", "__nogroup__"):
                return
            online = [c for c in members if c.presence != Presence.OFFLINE]
            it = QTreeWidgetItem(self.tree)
            if gid == "__offline__":
                it.setText(0, "Offline (%d)" % len(members))
            else:
                total = len(members) if not self.offline_group else len(group_all.get(gid, members))
                it.setText(0, "%s (%d/%d)" % (title, len(online), total))
            it.setData(0, ROLE_KIND, "group")
            it.setData(0, ROLE_OBJ, group)
            it.setData(0, ROLE_GROUP, gid)
            for c in sorted(members, key=key):
                ci = QTreeWidgetItem(it)
                ci.setData(0, ROLE_KIND, "contact")
                ci.setData(0, ROLE_OBJ, c)
                ci.setData(0, ROLE_GROUP, gid)
                ci.setToolTip(0, "%s\n%s" % (c.account, style.presence_name(c.presence)))
                if selected and c.account == selected:
                    self.tree.setCurrentItem(ci)
            it.setExpanded(gid not in self._collapsed)

        group_all = {}
        offline = []
        groups = self.session.groups()
        for g in groups:
            group_all[g.id] = [c for c in contacts if g in c.groups]
        nogroup = [c for c in contacts if not c.groups]
        group_all["__nogroup__"] = nogroup
        for g in groups:
            members = group_all[g.id]
            if self.offline_group:
                members = [c for c in members if c.presence != Presence.OFFLINE]
            add_group(g.id, g.name, members, g)
        if self.offline_group:
            add_group("__nogroup__", "Other Contacts", [c for c in nogroup if c.presence != Presence.OFFLINE])
            offline = [c for c in contacts if c.presence == Presence.OFFLINE]
            add_group("__offline__", "Offline", offline)
        else:
            add_group("__nogroup__", "Other Contacts", nogroup)
        self.tree.setUpdatesEnabled(True)
        self.tree.verticalScrollBar().setValue(scroll)

    def _activated(self, item, col):
        if item.data(0, ROLE_KIND) == "contact":
            self.open_chat.emit(item.data(0, ROLE_OBJ))

    def selected_contact(self):
        it = self.tree.currentItem()
        if it is not None and it.data(0, ROLE_KIND) == "contact":
            return it.data(0, ROLE_OBJ)
        return None

    def _menu(self, pos):
        item = self.tree.itemAt(pos)
        menu = QMenu(self)
        if item is not None and item.data(0, ROLE_KIND) == "contact":
            c = item.data(0, ROLE_OBJ)
            menu.addAction("Send an Instant Message").triggered.connect(lambda: self.open_chat.emit(c))
            a = menu.addAction("Send a File or Photo...")
            a.setEnabled(c.presence != Presence.OFFLINE)
            a.triggered.connect(lambda: self.send_file.emit(c))
            menu.addSeparator()
            menu.addAction("Copy E-mail Address").triggered.connect(
                lambda: QApplication.clipboard().setText(c.account))
            move = menu.addMenu("Move to Group")
            cur_group = item.data(0, ROLE_GROUP)
            old = next((g for g in self.session.groups() if g.id == cur_group), None)
            for g in self.session.groups():
                if g in c.groups:
                    continue
                move.addAction(g.name).triggered.connect(
                    lambda _=False, g=g: self.session.move_contact(c, old, g))
            if old is not None:
                move.addSeparator()
                move.addAction("Remove from Group").triggered.connect(
                    lambda: self.session.move_contact(c, old, None))
            menu.addSeparator()
            if _blocked(c):
                menu.addAction("Unblock").triggered.connect(lambda: self.session.unblock(c))
            else:
                menu.addAction("Block").triggered.connect(lambda: self.session.block(c))
            menu.addAction("Delete Contact...").triggered.connect(lambda: self._delete(c))
        elif item is not None and item.data(0, ROLE_OBJ) is not None:
            g = item.data(0, ROLE_OBJ)
            menu.addAction("Rename Group...").triggered.connect(lambda: self._rename(g))
            menu.addAction("Delete Group").triggered.connect(lambda: self.session.delete_group(g))
        menu.addSeparator()
        menu.addAction("Add a Contact...").triggered.connect(self.add_contact.emit)
        menu.addAction("Create a Group...").triggered.connect(self._new_group)
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def _delete(self, c):
        r = QMessageBox.question(self, "Delete Contact",
                                 "Are you sure you want to delete %s from your contact list?" % c.account)
        if r == QMessageBox.StandardButton.Yes:
            self.session.delete_contact(c)

    def _rename(self, g):
        name, ok = QInputDialog.getText(self, "Rename Group", "New name:", text=g.name)
        if ok and name.strip():
            self.session.rename_group(g, name.strip())

    def _new_group(self):
        name, ok = QInputDialog.getText(self, "Create a Group", "Group name:")
        if ok and name.strip():
            self.session.add_group(name.strip())

    def set_show_dp(self, on):
        self.show_dp = on
        self.session.config.set_setting("show_dp", on)
        self.rebuild()

    def set_offline_group(self, on):
        self.offline_group = on
        self.session.config.set_setting("offline_group", on)
        self.rebuild()
