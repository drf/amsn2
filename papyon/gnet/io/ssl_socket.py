from papyon.gnet.constants import *
from papyon.gnet.errors import *
from papyon.util.py3 import s2b, b2s
from .iochannel import GIOChannelClient

from papyon import compat as gobject
import socket
import ssl
import sys

__all__ = ['SSLSocketClient']


def _make_context():
    context = ssl.create_default_context()
    try:
        context.minimum_version = ssl.TLSVersion.TLSv1
    except (AttributeError, ValueError):
        pass
    try:
        context.set_ciphers("DEFAULT:@SECLEVEL=0")
    except ssl.SSLError:
        pass
    return context


class SSLSocketClient(GIOChannelClient):

    def __init__(self, host, port, domain=AF_INET, type=SOCK_STREAM):
        GIOChannelClient.__init__(self, host, port, domain, type)
        self._ssl_socket = None

    def _pre_open(self, sock=None):
        if sock is None:
            sock = socket.socket(self._domain, self._type)
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            except AttributeError:
                pass
        self._raw_socket = sock
        GIOChannelClient._pre_open(self, sock)

    def _post_open(self):
        GIOChannelClient._post_open(self)
        try:
            err = self._raw_socket.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
        except OSError:
            err = 1
        if err != 0:
            self.emit("error", IoConnectionFailed(self, str(err)))
            self._status = IoStatus.CLOSED
            return False
        try:
            self._ssl_socket = _make_context().wrap_socket(self._raw_socket,
                    server_hostname=self._host, do_handshake_on_connect=False)
        except (ssl.SSLError, OSError) as err:
            self.emit("error", SSLError(str(err)))
            self.close()
            return False
        self._transport = self._ssl_socket
        self._watch_set_cond(gobject.IO_IN | gobject.IO_PRI | gobject.IO_OUT |
                           gobject.IO_ERR | gobject.IO_HUP)
        return False

    def _io_channel_handler(self, chan, cond):
        if self._status == IoStatus.CLOSED:
            return False

        if self._status == IoStatus.OPENING:
            if self._ssl_socket is None:
                return True
            try:
                self._ssl_socket.do_handshake()
            except ssl.SSLWantReadError:
                self._watch_set_cond(gobject.IO_IN | gobject.IO_ERR | gobject.IO_HUP)
                return True
            except ssl.SSLWantWriteError:
                self._watch_set_cond(gobject.IO_OUT | gobject.IO_ERR | gobject.IO_HUP)
                return True
            except (ssl.SSLError, OSError) as err:
                self.emit("error", SSLError(str(err)))
                self.close()
                return False
            self._status = IoStatus.OPEN
            cond = gobject.IO_IN | gobject.IO_PRI | gobject.IO_ERR | gobject.IO_HUP
            if self._outgoing_queue:
                cond |= gobject.IO_OUT
            self._watch_set_cond(cond)
            return True

        if self._status != IoStatus.OPEN:
            return True

        if cond & (gobject.IO_IN | gobject.IO_PRI):
            while True:
                try:
                    data = self._ssl_socket.recv(65536)
                except (ssl.SSLWantReadError, ssl.SSLWantWriteError,
                        BlockingIOError, InterruptedError):
                    break
                except (ssl.SSLError, OSError):
                    self.close()
                    return False
                if data:
                    buf = b2s(data)
                    self.emit("received", buf, len(buf))
                    if self._status != IoStatus.OPEN:
                        return False
                    if not self._ssl_socket.pending():
                        break
                else:
                    self.close()
                    return False

        if cond & (gobject.IO_ERR | gobject.IO_HUP):
            self.close()
            return False

        if cond & gobject.IO_OUT:
            if len(self._outgoing_queue) > 0:
                item = self._outgoing_queue[0]
                try:
                    ret = self._ssl_socket.send(s2b(item.read(16384)))
                except (ssl.SSLWantReadError, ssl.SSLWantWriteError,
                        BlockingIOError, InterruptedError):
                    return True
                except (ssl.SSLError, OSError):
                    self.close()
                    return False
                item.sent(ret)
                if item.is_complete():
                    self.emit("sent", item.buffer, item.size)
                    item.callback()
                    del self._outgoing_queue[0]
                    del item
                if len(self._outgoing_queue) == 0:
                    self._watch_remove_cond(gobject.IO_OUT)
            else:
                self._watch_remove_cond(gobject.IO_OUT)
        return True

gobject.type_register(SSLSocketClient)
