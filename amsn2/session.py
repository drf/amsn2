import hashlib
import io
import json
import logging
import os
import time

import papyon
import papyon.escargot
import papyon.event
import papyon.errors
from papyon.p2p import MSNObject, MSNObjectType
from papyon.profile import Membership, NetworkID, Presence

from PySide6.QtCore import QObject, Signal

from amsn2 import paths

logger = logging.getLogger("amsn2")

STATE_TEXT = {
    papyon.event.ClientState.CONNECTING: "Connecting to Escargot...",
    papyon.event.ClientState.CONNECTED: "Connected",
    papyon.event.ClientState.AUTHENTICATING: "Authenticating...",
    papyon.event.ClientState.AUTHENTICATED: "Password accepted",
    papyon.event.ClientState.SYNCHRONIZING: "Downloading your contact list...",
    papyon.event.ClientState.SYNCHRONIZED: "Contact list downloaded",
    papyon.event.ClientState.OPEN: "Signed in",
    papyon.event.ClientState.CLOSED: "Signed out",
}

ERROR_TEXT = {
    papyon.errors.ClientErrorType.NETWORK: "We can't sign you in. Escargot could not be reached.",
    papyon.errors.ClientErrorType.AUTHENTICATION: "We can't sign you in. The e-mail address or password is incorrect.",
    papyon.errors.ClientErrorType.PROTOCOL: "Protocol error.",
    papyon.errors.ClientErrorType.ADDRESSBOOK: "Your contact list could not be downloaded.",
    papyon.errors.ClientErrorType.OFFLINE_MESSAGES: "Offline messages are unavailable.",
}


class _Handler(papyon.event.BaseEventInterface):

    def __init__(self, client, target):
        self._target = target
        papyon.event.BaseEventInterface.__init__(self, client)

    def _dispatch_event(self, event_name, *params):
        handler = getattr(self._target, event_name, None)
        if handler is None:
            return False
        try:
            handler(*params)
        except Exception:
            logger.exception("handler %s", event_name)
        return True


def file_sha(data):
    return hashlib.sha1(data).hexdigest()


def contact_name(contact):
    if contact is None:
        return ""
    return contact.display_name or contact.account


class ChatSession(QObject):

    message_received = Signal(object, str, object, object)
    message_sent = Signal(str, object)
    nudge_received = Signal(object)
    nudge_sent = Signal()
    typing = Signal(object)
    user_joined = Signal(object)
    user_left = Signal(object)
    error = Signal(str)
    entry_added = Signal(object)
    entries_changed = Signal()
    closed = Signal()

    def __init__(self, session, contacts, conversation=None):
        QObject.__init__(self)
        self.session = session
        self.contacts = list(contacts)
        self.conversation = conversation
        self._handler = None
        self._last_typing = 0
        self.history = []
        self._pending_emo = {}
        self._load_history()
        if conversation is not None:
            self._bind(conversation)

    def _bind(self, conversation):
        self.conversation = conversation
        self._handler = _Handler(conversation, self)

    @property
    def key(self):
        return tuple(sorted(c.account.lower() for c in self.contacts))

    def _log_path(self):
        name = "+".join(self.key).replace("/", "_")
        return os.path.join(paths.user_dir("history", self.session.account or "_"), name + ".jsonl")

    def _load_history(self):
        try:
            with open(self._log_path(), "r", encoding="utf-8") as f:
                lines = f.readlines()[-200:]
        except OSError:
            return
        for line in lines:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            entry["old"] = True
            self.history.append(entry)

    def _add(self, entry, persist=True):
        entry.setdefault("ts", time.time())
        self.history.append(entry)
        if persist:
            try:
                data = dict((k, v) for k, v in entry.items() if k not in ("old",))
                with open(self._log_path(), "a", encoding="utf-8") as f:
                    f.write(json.dumps(data, ensure_ascii=False) + "\n")
            except OSError:
                pass
        self.entry_added.emit(entry)
        return entry

    def info(self, text, color="#6a7d96", persist=False):
        return self._add({"t": "info", "text": text, "color": color}, persist)

    @staticmethod
    def _fmt(fmt):
        if fmt is None:
            return {}
        try:
            return {"font": fmt.font or "", "color": fmt.color or "", "style": int(fmt.style or 0)}
        except Exception:
            return {}

    def _activity(self, kind, sender, text):
        self.session.chat_activity.emit(self, kind, contact_name(sender) if not isinstance(sender, str) else sender, text)

    def all_offline(self):
        return all(c.presence == Presence.OFFLINE for c in self.contacts)

    def send_message(self, text, formatting=None, emoticons=None):
        if not text:
            return
        own = self.session.profile.display_name if self.session.profile else self.session.account
        custom = self.session.custom_emoticons()
        if len(self.contacts) == 1 and self.contacts[0].presence == Presence.OFFLINE:
            self.session.send_oim(self.contacts[0], text)
            self._add({"t": "msg", "own": True, "name": own, "text": text, "fmt": self._fmt(formatting), "emo": custom})
            self.message_sent.emit(text, formatting)
            return
        objs = {}
        for shortcut in emoticons or ():
            obj = self.session.custom_emoticon_object(shortcut)
            if obj is not None and shortcut in text:
                objs[shortcut] = obj
        msg = papyon.ConversationMessage(text, formatting, objs)
        try:
            self._ensure().send_text_message(msg)
        except Exception as e:
            logger.exception("send")
            self.info(str(e), "#b3261e")
            return
        self._add({"t": "msg", "own": True, "name": own, "text": text, "fmt": self._fmt(formatting), "emo": custom})
        self.message_sent.emit(text, formatting)

    def _ensure(self):
        if self.conversation is None:
            self._bind(papyon.Conversation(self.session.client, self.contacts))
        return self.conversation

    def send_nudge(self):
        if self.all_offline():
            return
        self._ensure().send_nudge()
        self.info("You have just sent a nudge.")
        self.nudge_sent.emit()

    def send_typing(self):
        if self.all_offline():
            return
        now = time.time()
        if now - self._last_typing < 4:
            return
        self._last_typing = now
        try:
            self._ensure().send_typing_notification()
        except Exception:
            pass

    def invite(self, contact):
        if contact in self.contacts:
            return
        self._ensure().invite_user(contact)

    def leave(self):
        if self.conversation is not None:
            try:
                self.conversation.leave()
            except Exception:
                pass
        self.conversation = None
        self._handler = None

    def add_oims(self, messages):
        for m in messages:
            when = ""
            try:
                when = m.date.strftime("%d.%m.%Y %H:%M") if m.date else ""
            except Exception:
                pass
            name = m.display_name or contact_name(m.sender)
            self._add({"t": "msg", "own": False, "name": name, "text": m.text or "", "oim": when, "fmt": {}, "emo": {}})
        if messages:
            self._activity("oim", messages[-1].display_name or contact_name(messages[-1].sender), messages[-1].text or "")

    def on_conversation_state_changed(self, state):
        pass

    def on_conversation_error(self, type, error):
        self.info("The following message could not be delivered to all recipients.", "#b3261e")
        self.error.emit("The following message could not be delivered to all recipients.")

    def on_conversation_user_joined(self, contact):
        if contact not in self.contacts:
            self.contacts.append(contact)
            self.info("%s has joined the conversation." % contact_name(contact))
        self.user_joined.emit(contact)

    def on_conversation_user_left(self, contact):
        if len(self.contacts) > 1:
            self.info("%s has left the conversation." % contact_name(contact))
        self.user_left.emit(contact)

    def on_conversation_user_typing(self, contact):
        self.typing.emit(contact)

    def on_conversation_message_received(self, sender, message):
        emo = {}
        entry = {"t": "msg", "own": False, "name": contact_name(sender), "text": message.content,
                 "fmt": self._fmt(message.formatting), "emo": emo}
        for shortcut, obj in (message.msn_objects or {}).items():
            if obj is None:
                continue
            path = self.session.cached_object_path(obj)
            if path:
                emo[shortcut] = path
            else:
                emo[shortcut] = ""
                self._pending_emo.setdefault(shortcut, []).append(entry)
                self.session.fetch_object(obj, sender, lambda p, s=shortcut: self._emoticon_ready(s, p))
        self._add(entry)
        self.message_received.emit(sender, message.content, message.formatting, emo)
        self._activity("message", sender, message.content)

    def _emoticon_ready(self, shortcut, path):
        for entry in self._pending_emo.pop(shortcut, []):
            entry["emo"][shortcut] = path
        self.entries_changed.emit()

    def on_conversation_nudge_received(self, sender):
        self.info("%s has just sent you a nudge." % contact_name(sender), "#1b3d6e", True)
        self.nudge_received.emit(sender)
        self._activity("nudge", sender, "")

    def on_conversation_message_sent(self, message):
        pass

    def on_conversation_nudge_sent(self):
        pass

    def on_conversation_closed(self):
        self.conversation = None
        self._handler = None


class Session(QObject):

    state_changed = Signal(int, str)
    login_failed = Signal(str)
    connection_lost = Signal(str)
    signed_in = Signal()
    signed_out = Signal()
    contact_list_reset = Signal()
    contact_changed = Signal(object)
    contact_added = Signal(object)
    contact_removed = Signal(object)
    contact_pending = Signal(object)
    contact_online = Signal(object)
    groups_changed = Signal()
    profile_changed = Signal()
    dp_ready = Signal(str, str)
    chat_requested = Signal(object, bool)
    chat_activity = Signal(object, str, str, str)
    transfer_requested = Signal(object)
    oim_fetched = Signal(object)
    notice = Signal(str)

    def __init__(self, config):
        QObject.__init__(self)
        self.config = config
        self.client = None
        self.account = None
        self._handler = None
        self._chats = {}
        self._pending_dp = set()
        self._object_cb = {}
        self._custom_objects = {}
        self._initial_status = Presence.ONLINE
        self._opened = False
        self._failed = False

    @property
    def profile(self):
        return self.client.profile if self.client else None

    @property
    def address_book(self):
        return self.client.address_book if self.client else None

    def acc(self):
        return self.config.account(self.account)

    def login(self, account, password, status):
        self.account = account.strip().lower()
        self._initial_status = status
        self._opened = False
        self._failed = False
        self.client = papyon.Client(papyon.escargot.NOTIFICATION_SERVER, version=15)
        self._handler = _Handler(self.client, self)
        self.client.login(self.account, password)

    def logout(self):
        for chat in list(self._chats.values()):
            chat.leave()
        self._chats.clear()
        if self.client is not None:
            try:
                self.client.logout()
            except Exception:
                logger.exception("logout")
        self.client = None
        self._handler = None
        self._opened = False
        self.signed_out.emit()

    def on_client_state_changed(self, state):
        self.state_changed.emit(state, STATE_TEXT.get(state, ""))
        if state == papyon.event.ClientState.OPEN and not self._opened:
            self._opened = True
            self._on_open()
        elif state == papyon.event.ClientState.CLOSED and self._opened:
            self._opened = False
            self.connection_lost.emit("You have been disconnected from Escargot.")
        elif state == papyon.event.ClientState.CLOSED and self.client is not None and not self._failed:
            self._failed = True
            self.login_failed.emit("We can't sign you in to Escargot right now. Please try again later.")

    def on_client_error(self, type, error):
        text = ERROR_TEXT.get(type, "Unknown error")
        if type == papyon.errors.ClientErrorType.PROTOCOL:
            code = getattr(error, "code", error)
            if code == 4:
                type = papyon.errors.ClientErrorType.AUTHENTICATION
                text = ERROR_TEXT[type]
            elif code == 1:
                text = "You have been signed out because you signed in at another location."
                if self._opened:
                    self._opened = False
                    self._failed = True
                    self.connection_lost.emit(text)
                    return
            elif code == 2:
                text = "The Escargot service is temporarily unavailable. Please try again later."
        elif type in (papyon.errors.ClientErrorType.ADDRESSBOOK, papyon.errors.ClientErrorType.NETWORK):
            detail = str(error or "").strip()
            if detail and detail not in ("None", "0"):
                text = "%s (%s)" % (text, detail[:120])
        fatal = type in (papyon.errors.ClientErrorType.AUTHENTICATION, papyon.errors.ClientErrorType.NETWORK,
                         papyon.errors.ClientErrorType.PROTOCOL, papyon.errors.ClientErrorType.ADDRESSBOOK)
        if not fatal:
            return
        if type == papyon.errors.ClientErrorType.AUTHENTICATION or not self._opened:
            if not self._failed:
                self._failed = True
                self.login_failed.emit(text)
        else:
            self.notice.emit(text)

    def _on_open(self):
        acc = self.acc()
        profile = self.client.profile
        nick = acc.get("nick") or ""
        if nick and nick != profile.display_name:
            profile.display_name = nick
        psm = acc.get("psm") or ""
        if psm and psm != profile.personal_message:
            profile.personal_message = psm
        self._load_custom_emoticons()
        dp = acc.get("dp")
        obj = None
        if dp and os.path.exists(dp):
            obj = self._make_dp_object(dp)
        if obj is not None:
            profile.presence_msn_object = self._initial_status, obj
        else:
            profile.presence = self._initial_status
        self.signed_in.emit()
        self.contact_list_reset.emit()
        for c in self.contacts():
            if c.presence != Presence.OFFLINE:
                self.request_dp(c)
        for c in self.pending_contacts():
            self.contact_pending.emit(c)

    def contacts(self):
        ab = self.address_book
        if ab is None:
            return []
        return list(ab.contacts.search_by_memberships(Membership.FORWARD))

    def pending_contacts(self):
        ab = self.address_book
        if ab is None:
            return []
        return list(ab.contacts.search_by_memberships(Membership.PENDING))

    def groups(self):
        ab = self.address_book
        if ab is None:
            return []
        return sorted(ab.groups, key=lambda g: (g.name or "").lower())

    def find_contact(self, account):
        for c in self.contacts():
            if c.account.lower() == account.lower():
                return c
        return None

    def set_status(self, presence):
        if self.profile:
            self.profile.presence = presence
            self.acc()["status"] = presence
            self.config.save()

    def set_nick(self, nick):
        if self.profile and nick:
            self.profile.display_name = nick
            self.acc()["nick"] = nick
            self.config.save()

    def set_psm(self, psm):
        if self.profile is not None:
            self.profile.personal_message = psm
            self.acc()["psm"] = psm
            self.config.save()

    def set_current_media(self, artist, title):
        if self.profile is not None:
            self.profile.current_media = (artist, title) if title else None

    def set_display_picture(self, path):
        obj = self._make_dp_object(path)
        if obj is None:
            return False
        self.acc()["dp"] = obj._amsn_path
        self.config.save()
        self.profile.msn_object = obj
        self.profile_changed.emit()
        return True

    def clear_display_picture(self):
        self.acc()["dp"] = ""
        self.config.save()
        self.profile.msn_object = None
        self.profile_changed.emit()

    def own_dp_path(self):
        if not self.account:
            return ""
        dp = self.acc().get("dp")
        return dp if dp and os.path.exists(dp) else ""

    def _make_dp_object(self, path):
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
        from PySide6.QtGui import QImage
        img = QImage(path)
        if img.isNull():
            return None
        img = img.scaled(96, 96, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                         Qt.TransformationMode.SmoothTransformation)
        if img.width() != 96 or img.height() != 96:
            img = img.copy((img.width() - 96) // 2, (img.height() - 96) // 2, 96, 96)
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        img.save(buf, "PNG")
        data = bytes(ba.data())
        stored = os.path.join(paths.user_dir("dp"), file_sha(data) + ".png")
        with open(stored, "wb") as f:
            f.write(data)
        obj = MSNObject(self.account, len(data), MSNObjectType.DISPLAY_PICTURE,
                        "amsn2.png", "\x00\x00", data=io.BytesIO(data))
        obj._amsn_path = stored
        self.client.msn_object_store.publish(obj)
        return obj

    def _object_key(self, obj):
        return hashlib.sha1(obj._data_sha.encode("latin-1")).hexdigest()

    def cached_object_path(self, obj):
        if obj is None:
            return ""
        path = os.path.join(paths.cache_dir("objects"), self._object_key(obj))
        return path if os.path.exists(path) else ""

    def dp_path(self, contact):
        obj = getattr(contact, "msn_object", None)
        return self.cached_object_path(obj)

    def fetch_object(self, obj, peer, callback):
        key = self._object_key(obj)
        cbs = self._object_cb.setdefault(key, [])
        cbs.append(callback)
        if len(cbs) > 1:
            return
        def done(msn_object):
            path = os.path.join(paths.cache_dir("objects"), key)
            try:
                data = msn_object._data
                data.seek(0)
                raw = data.read()
                if isinstance(raw, str):
                    raw = raw.encode("latin-1")
                with open(path, "wb") as f:
                    f.write(raw)
            except Exception:
                logger.exception("object store")
                path = ""
            for cb in self._object_cb.pop(key, []):
                if path:
                    cb(path)
        def fail(*args):
            self._object_cb.pop(key, None)
        try:
            self.client.msn_object_store.request(obj, (done,), (fail,), peer=peer)
        except Exception:
            self._object_cb.pop(key, None)
            logger.exception("object request")

    def request_dp(self, contact):
        obj = getattr(contact, "msn_object", None)
        if obj is None or contact.presence == Presence.OFFLINE:
            return
        if self.cached_object_path(obj):
            self.dp_ready.emit(contact.account, self.cached_object_path(obj))
            return
        self.fetch_object(obj, contact, lambda p, a=contact.account: self.dp_ready.emit(a, p))

    def _load_custom_emoticons(self):
        self._custom_objects = {}
        for shortcut, path in list(self.acc().get("emoticons", {}).items()):
            if os.path.exists(path):
                self._custom_objects[shortcut] = None

    def custom_emoticons(self):
        if not self.account:
            return {}
        return dict((k, v) for k, v in self.acc().get("emoticons", {}).items() if os.path.exists(v))

    def add_custom_emoticon(self, shortcut, path):
        from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
        from PySide6.QtGui import QImage
        img = QImage(path)
        if img.isNull() or not shortcut or len(shortcut) > 7:
            return False
        if img.width() > 50 or img.height() > 50:
            img = img.scaled(50, 50, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        img.save(buf, "PNG")
        data = bytes(ba.data())
        stored = os.path.join(paths.user_dir("emoticons"), file_sha(data) + ".png")
        with open(stored, "wb") as f:
            f.write(data)
        self.acc().setdefault("emoticons", {})[shortcut] = stored
        self.config.save()
        self._custom_objects[shortcut] = None
        return True

    def remove_custom_emoticon(self, shortcut):
        self.acc().get("emoticons", {}).pop(shortcut, None)
        self._custom_objects.pop(shortcut, None)
        self.config.save()

    def custom_emoticon_object(self, shortcut):
        path = self.custom_emoticons().get(shortcut)
        if not path:
            return None
        obj = self._custom_objects.get(shortcut)
        if obj is None:
            with open(path, "rb") as f:
                data = f.read()
            obj = MSNObject(self.account, len(data), MSNObjectType.CUSTOM_EMOTICON,
                            os.path.basename(path), "\x00\x00", data=io.BytesIO(data))
            self.client.msn_object_store.publish(obj)
            self._custom_objects[shortcut] = obj
        return obj

    def chat_with(self, contacts, focus=True):
        key = tuple(sorted(c.account.lower() for c in contacts))
        chat = self._chats.get(key)
        if chat is None:
            chat = ChatSession(self, contacts)
            self._chats[key] = chat
        self.chat_requested.emit(chat, focus)
        return chat

    def forget_chat(self, chat):
        chat.leave()

    def chat_for(self, contacts):
        key = tuple(sorted(c.account.lower() for c in contacts))
        chat = self._chats.get(key)
        if chat is None:
            chat = ChatSession(self, contacts)
            self._chats[key] = chat
        return chat

    def on_invite_conversation(self, conversation):
        contacts = list(conversation.participants)
        if not contacts:
            return
        key = tuple(sorted(c.account.lower() for c in contacts))
        chat = self._chats.get(key)
        if chat is None:
            chat = ChatSession(self, contacts, conversation)
            self._chats[key] = chat
        else:
            chat._bind(conversation)

    def on_invite_file_transfer(self, session):
        self.transfer_requested.emit(session)

    def send_file(self, contact, path):
        size = os.path.getsize(path)
        f = open(path, "rb")
        name = os.path.basename(path)
        return self.client.ft_manager.send(contact, name, size, f)

    def send_oim(self, contact, text):
        box = self.client.oim_box
        if box is None:
            self.notice.emit("Offline messages are currently unavailable.")
            return
        box.send_message(contact, text)

    def on_oim_messages_received(self, messages):
        if messages and self.client.oim_box is not None:
            self.client.oim_box.fetch_messages(messages)

    def on_oim_messages_fetched(self, messages):
        good = [m for m in messages if m.text is not None]
        if good:
            self.oim_fetched.emit(sorted(good))
            try:
                self.client.oim_box.delete_messages(good)
            except Exception:
                logger.exception("oim delete")

    def on_oim_message_sent(self, recipient, message):
        pass

    def _changed(self, contact):
        self.contact_changed.emit(contact)

    def on_contact_presence_changed(self, contact):
        was = getattr(contact, "_amsn_last", Presence.OFFLINE)
        contact._amsn_last = contact.presence
        if was == Presence.OFFLINE and contact.presence != Presence.OFFLINE:
            self.contact_online.emit(contact)
            self.request_dp(contact)
        self._changed(contact)

    def on_contact_display_name_changed(self, contact):
        self._changed(contact)

    def on_contact_personal_message_changed(self, contact):
        self._changed(contact)

    def on_contact_current_media_changed(self, contact):
        self._changed(contact)

    def on_contact_memberships_changed(self, contact):
        self._changed(contact)

    def on_contact_msn_object_changed(self, contact):
        self.request_dp(contact)
        self._changed(contact)

    def on_contact_client_capabilities_changed(self, contact):
        pass

    def on_profile_display_name_changed(self):
        self.profile_changed.emit()

    def on_profile_personal_message_changed(self):
        self.profile_changed.emit()

    def on_profile_presence_changed(self):
        self.profile_changed.emit()

    def on_profile_msn_object_changed(self):
        self.profile_changed.emit()

    def on_addressbook_messenger_contact_added(self, contact):
        self.contact_added.emit(contact)
        self.contact_list_reset.emit()

    def on_addressbook_contact_added(self, contact):
        self.contact_list_reset.emit()

    def on_addressbook_contact_pending(self, contact):
        self.contact_pending.emit(contact)

    def on_addressbook_contact_deleted(self, contact):
        self.contact_removed.emit(contact)
        self.contact_list_reset.emit()

    def on_addressbook_contact_blocked(self, contact):
        self._changed(contact)

    def on_addressbook_contact_unblocked(self, contact):
        self._changed(contact)

    def on_addressbook_group_added(self, group):
        self.contact_list_reset.emit()

    def on_addressbook_group_deleted(self, group):
        self.contact_list_reset.emit()

    def on_addressbook_group_renamed(self, group):
        self.contact_list_reset.emit()

    def on_addressbook_group_contact_added(self, group, contact):
        self.contact_list_reset.emit()

    def on_addressbook_group_contact_deleted(self, group, contact):
        self.contact_list_reset.emit()

    def add_contact(self, account, message=""):
        self.address_book.add_messenger_contact(account, self.profile.display_name, invite_message=message)

    def delete_contact(self, contact):
        self.address_book.delete_contact(contact)

    def block(self, contact):
        self.address_book.block_contact(contact)

    def unblock(self, contact):
        self.address_book.unblock_contact(contact)

    def accept_pending(self, contact, add=True):
        self.address_book.accept_contact_invitation(contact, add)

    def decline_pending(self, contact, block=False):
        self.address_book.decline_contact_invitation(contact, block)

    def add_group(self, name):
        self.address_book.add_group(name)

    def rename_group(self, group, name):
        self.address_book.rename_group(group, name)

    def delete_group(self, group):
        self.address_book.delete_group(group)

    def move_contact(self, contact, old_group, new_group):
        if new_group is not None:
            self.address_book.add_contact_to_group(new_group, contact)
        if old_group is not None:
            self.address_book.delete_contact_from_group(old_group, contact)
