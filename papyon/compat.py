import heapq
import itertools
import logging
import os
import selectors
import time
import weakref

logger = logging.getLogger("papyon.compat")

SIGNAL_RUN_FIRST = 1
SIGNAL_RUN_LAST = 2
SIGNAL_ACTION = 32

TYPE_NONE = None
TYPE_STRING = str
TYPE_PYOBJECT = object
TYPE_INT = int
TYPE_UINT = int
TYPE_LONG = int
TYPE_ULONG = int
TYPE_INT64 = int
TYPE_UINT64 = int
TYPE_BOOLEAN = bool
TYPE_FLOAT = float
TYPE_DOUBLE = float

PARAM_READABLE = 1
PARAM_WRITABLE = 2
PARAM_READWRITE = 3

IO_IN = 1
IO_PRI = 2
IO_OUT = 4
IO_ERR = 8
IO_HUP = 16
IO_NVAL = 32
IO_FLAG_NONBLOCK = 2

G_MAXUINT = 0xFFFFFFFF


class GError(Exception):
    pass


class ParamSpec(object):

    def __init__(self, name, spec):
        self.name = name
        self.value_type = spec[0]
        self.nick = spec[1] if len(spec) > 1 else name
        self.blurb = spec[2] if len(spec) > 2 else ""
        self.flags = spec[-1] if len(spec) > 3 else PARAM_READWRITE
        self.default_value = spec[-2] if len(spec) > 4 else None

    def __repr__(self):
        return "<ParamSpec %s>" % self.name


def _canon(name):
    return name.replace("_", "-")


class _Props(object):

    def __init__(self, obj):
        object.__setattr__(self, "_obj", obj)

    def __getattr__(self, name):
        return self._obj.get_property(name)

    def __setattr__(self, name, value):
        self._obj.set_property(name, value)


class GObject(object):

    __gsignals__ = {}
    __gproperties__ = {}

    _handler_ids = itertools.count(1)

    def __init__(self, *args, **kwargs):
        self.__ensure()

    def __ensure(self):
        d = self.__dict__
        if "_gobj_handlers" not in d:
            d["_gobj_handlers"] = {}
            d["_gobj_index"] = {}
            d["_gobj_frozen"] = 0
            d["_gobj_pending"] = []
            d["_gobj_data"] = {}
            d["_gobj_stop"] = False

    @classmethod
    def _signal_info(cls, name):
        cache = cls.__dict__.get("_gobj_signal_cache")
        if cache is None:
            cache = {}
            for klass in reversed(cls.__mro__):
                cache.update({_canon(k): v for k, v in klass.__dict__.get("__gsignals__", {}).items()})
            cls._gobj_signal_cache = cache
        return cache.get(name)

    @classmethod
    def _pspec(cls, name):
        cache = cls.__dict__.get("_gobj_pspec_cache")
        if cache is None:
            cache = {}
            for klass in reversed(cls.__mro__):
                for k, v in klass.__dict__.get("__gproperties__", {}).items():
                    cache[_canon(k)] = ParamSpec(_canon(k), v)
            cls._gobj_pspec_cache = cache
        return cache.get(_canon(name))

    @classmethod
    def list_properties(cls):
        cls._pspec("")
        return list(cls._gobj_pspec_cache.values())

    @property
    def props(self):
        return _Props(self)

    def _check_signal(self, detailed):
        name = detailed.split("::", 1)[0]
        name = _canon(name)
        if name == "notify":
            return name
        if self._signal_info(name) is None:
            raise TypeError("%s: unknown signal name: %s" % (type(self).__name__, detailed))
        return name

    def connect(self, detailed_signal, handler, *args):
        return self._connect(detailed_signal, handler, args, False)

    def connect_after(self, detailed_signal, handler, *args):
        return self._connect(detailed_signal, handler, args, True)

    def connect_object(self, detailed_signal, handler, gobj, *args):
        return self._connect(detailed_signal, lambda _s, *a: handler(gobj, *a), args, False)

    def _connect(self, detailed_signal, handler, args, after):
        self.__ensure()
        base = self._check_signal(detailed_signal)
        if "::" in detailed_signal:
            key = base + "::" + _canon(detailed_signal.split("::", 1)[1])
        else:
            key = base
        hid = next(GObject._handler_ids)
        entry = [hid, handler, args, after, True]
        self._gobj_handlers.setdefault(key, []).append(entry)
        self._gobj_index[hid] = key
        return hid

    def disconnect(self, handler_id):
        self.__ensure()
        key = self._gobj_index.pop(handler_id, None)
        if key is None:
            return
        handlers = self._gobj_handlers.get(key, [])
        for entry in handlers:
            if entry[0] == handler_id:
                entry[4] = False
        self._gobj_handlers[key] = [e for e in handlers if e[0] != handler_id]

    handler_disconnect = disconnect

    def handler_is_connected(self, handler_id):
        self.__ensure()
        return handler_id in self._gobj_index

    def disconnect_by_func(self, func):
        self.__ensure()
        for key, handlers in list(self._gobj_handlers.items()):
            for entry in list(handlers):
                if entry[1] == func:
                    self.disconnect(entry[0])

    def handler_block(self, handler_id):
        self.__set_blocked(handler_id, False)

    def handler_unblock(self, handler_id):
        self.__set_blocked(handler_id, True)

    def __set_blocked(self, handler_id, active):
        self.__ensure()
        key = self._gobj_index.get(handler_id)
        for entry in self._gobj_handlers.get(key, []):
            if entry[0] == handler_id:
                entry[4] = active

    def stop_emission(self, detailed_signal):
        self.__ensure()
        self.__dict__["_gobj_stop"] = True

    emit_stop_by_name = stop_emission

    def emit(self, detailed_signal, *args):
        self.__ensure()
        base = self._check_signal(detailed_signal)
        detail = None
        if "::" in detailed_signal:
            detail = _canon(detailed_signal.split("::", 1)[1])
        info = self._signal_info(base)
        flags = info[0] if info else SIGNAL_RUN_FIRST
        closure = getattr(self, "do_" + base.replace("-", "_"), None)
        handlers = list(self._gobj_handlers.get(base, []))
        if detail is not None:
            handlers += self._gobj_handlers.get(base + "::" + detail, [])
        before = [h for h in handlers if not h[3]]
        after = [h for h in handlers if h[3]]
        result = None
        d = self.__dict__
        stop_prev = d["_gobj_stop"]
        d["_gobj_stop"] = False
        try:
            if closure is not None and flags & SIGNAL_RUN_FIRST:
                result = closure(*args)
            for entry in before:
                if not entry[4]:
                    continue
                result = entry[1](self, *(args + entry[2]))
                if self._gobj_stop:
                    return result
            if closure is not None and flags & SIGNAL_RUN_LAST and not flags & SIGNAL_RUN_FIRST:
                result = closure(*args)
            for entry in after:
                if not entry[4]:
                    continue
                result = entry[1](self, *(args + entry[2]))
                if self._gobj_stop:
                    return result
        finally:
            d["_gobj_stop"] = stop_prev
        return result

    def notify(self, property_name):
        self.__ensure()
        name = _canon(property_name)
        pspec = self._pspec(name) or ParamSpec(name, (object, name, "", PARAM_READWRITE))
        if self._gobj_frozen:
            if name not in [p.name for p in self._gobj_pending]:
                self._gobj_pending.append(pspec)
            return
        self.emit("notify::" + name, pspec)

    def freeze_notify(self):
        self.__ensure()
        self.__dict__["_gobj_frozen"] += 1

    def thaw_notify(self):
        self.__ensure()
        if self._gobj_frozen > 0:
            self.__dict__["_gobj_frozen"] -= 1
        if self._gobj_frozen == 0:
            pending = self._gobj_pending
            self.__dict__["_gobj_pending"] = []
            for pspec in pending:
                self.emit("notify::" + pspec.name, pspec)

    def get_property(self, property_name):
        pspec = self._pspec(property_name)
        if pspec is None:
            raise TypeError("%s: unknown property %s" % (type(self).__name__, property_name))
        getter = getattr(self, "do_get_property", None)
        if getter is None:
            return getattr(self, "_gobj_prop_" + pspec.name.replace("-", "_"), pspec.default_value)
        return getter(pspec)

    def set_property(self, property_name, value):
        pspec = self._pspec(property_name)
        if pspec is None:
            raise TypeError("%s: unknown property %s" % (type(self).__name__, property_name))
        setter = getattr(self, "do_set_property", None)
        if setter is None:
            self.__dict__["_gobj_prop_" + pspec.name.replace("-", "_")] = value
        else:
            setter(pspec, value)
        self.notify(pspec.name)

    def set_properties(self, **kwargs):
        for k, v in kwargs.items():
            self.set_property(k, v)

    def get_data(self, key):
        self.__ensure()
        return self._gobj_data.get(key)

    def set_data(self, key, value):
        self.__ensure()
        self._gobj_data[key] = value


def type_register(cls):
    return cls


def threads_init():
    pass


class _SelectBackend(object):

    def __init__(self):
        self._ids = itertools.count(1)
        self._timers = []
        self._timer_info = {}
        self._watches = {}
        self._selector = selectors.DefaultSelector()
        self._fd_map = {}

    def timeout_add(self, interval, callback, args):
        sid = next(self._ids)
        info = [interval / 1000.0, callback, args, True]
        self._timer_info[sid] = info
        heapq.heappush(self._timers, (time.monotonic() + info[0], sid))
        return sid

    def io_add_watch(self, fd, condition, callback):
        sid = next(self._ids)
        self._watches[sid] = [fd, condition, callback]
        self._rebuild(fd)
        return sid

    def _rebuild(self, fd):
        events = 0
        for w in self._watches.values():
            if w[0] == fd:
                if w[1] & (IO_IN | IO_PRI | IO_HUP | IO_ERR):
                    events |= selectors.EVENT_READ
                if w[1] & IO_OUT:
                    events |= selectors.EVENT_WRITE
        try:
            self._selector.unregister(fd)
        except (KeyError, ValueError, OSError):
            pass
        if events:
            try:
                self._selector.register(fd, events)
            except (ValueError, OSError):
                pass

    def source_remove(self, sid):
        if sid in self._timer_info:
            self._timer_info.pop(sid)[3] = False
            return True
        w = self._watches.pop(sid, None)
        if w is not None:
            self._rebuild(w[0])
            return True
        return False

    def iterate(self, block=True):
        now = time.monotonic()
        timeout = None
        while self._timers and self._timers[0][1] not in self._timer_info:
            heapq.heappop(self._timers)
        if self._timers:
            timeout = max(0.0, self._timers[0][0] - now)
        if not block:
            timeout = 0
        if not self._watches and timeout is None:
            timeout = 0.05
        if self._selector.get_map():
            events = self._selector.select(timeout)
        else:
            if timeout:
                time.sleep(min(timeout, 0.05))
            events = []
        for key, mask in events:
            cond = 0
            if mask & selectors.EVENT_READ:
                cond |= IO_IN
            if mask & selectors.EVENT_WRITE:
                cond |= IO_OUT
            for sid, w in list(self._watches.items()):
                if w[0] == key.fd and sid in self._watches and w[1] & cond:
                    keep = w[2](key.fd, cond & (w[1] | IO_IN))
                    if not keep:
                        self.source_remove(sid)
        now = time.monotonic()
        while self._timers and self._timers[0][0] <= now:
            _, sid = heapq.heappop(self._timers)
            info = self._timer_info.get(sid)
            if info is None:
                continue
            keep = info[1](*info[2])
            if keep and info[3] and sid in self._timer_info:
                heapq.heappush(self._timers, (time.monotonic() + info[0], sid))
            else:
                self._timer_info.pop(sid, None)


class _QtBackend(object):

    def __init__(self):
        from PySide6.QtCore import QTimer, QSocketNotifier
        self._QTimer = QTimer
        self._QSocketNotifier = QSocketNotifier
        self._ids = itertools.count(1)
        self._sources = {}

    def timeout_add(self, interval, callback, args):
        sid = next(self._ids)
        timer = self._QTimer()
        timer.setInterval(int(interval))

        def fire():
            if sid not in self._sources:
                return
            try:
                keep = callback(*args)
            except Exception:
                logger.exception("timeout callback failed")
                keep = False
            if not keep:
                self.source_remove(sid)

        timer.timeout.connect(fire)
        self._sources[sid] = (timer,)
        timer.start()
        return sid

    def io_add_watch(self, fd, condition, callback):
        sid = next(self._ids)
        notifiers = []

        def make(kind, cond):
            notifier = self._QSocketNotifier(fd, kind)

            def activated(*_):
                if sid not in self._sources:
                    return
                try:
                    keep = callback(fd, cond)
                except Exception:
                    logger.exception("io callback failed")
                    keep = False
                if not keep:
                    self.source_remove(sid)

            notifier.activated.connect(activated)
            notifiers.append(notifier)

        if condition & (IO_IN | IO_PRI | IO_HUP | IO_ERR):
            make(self._QSocketNotifier.Type.Read, IO_IN)
        if condition & IO_OUT:
            make(self._QSocketNotifier.Type.Write, IO_OUT)
        self._sources[sid] = tuple(notifiers)
        return sid

    def source_remove(self, sid):
        objs = self._sources.pop(sid, None)
        if objs is None:
            return False
        for obj in objs:
            try:
                if hasattr(obj, "stop"):
                    obj.stop()
                else:
                    obj.setEnabled(False)
                obj.deleteLater()
            except RuntimeError:
                pass
        return True

    def iterate(self, block=True):
        from PySide6.QtCore import QCoreApplication, QEventLoop
        flags = QEventLoop.ProcessEventsFlag.AllEvents
        if block:
            flags |= QEventLoop.ProcessEventsFlag.WaitForMoreEvents
        QCoreApplication.processEvents(flags)


_backend = None


def _get_backend():
    global _backend
    if _backend is None:
        _backend = _SelectBackend()
    return _backend


def use_qt():
    global _backend
    _backend = _QtBackend()
    return _backend


def idle_add(callback, *args, **kwargs):
    return _get_backend().timeout_add(0, callback, args)


def timeout_add(interval, callback, *args, **kwargs):
    return _get_backend().timeout_add(interval, callback, args)


def timeout_add_seconds(interval, callback, *args, **kwargs):
    return _get_backend().timeout_add(interval * 1000, callback, args)


def source_remove(source_id):
    if source_id is None:
        return False
    return _get_backend().source_remove(source_id)


def io_add_watch(fd, condition, callback, *args):
    if hasattr(fd, "fileno"):
        fd = fd.fileno()
    return _get_backend().io_add_watch(fd, condition, lambda f, c: callback(f, c, *args))


class IOChannel(object):

    def __init__(self, fd):
        if hasattr(fd, "fileno"):
            fd = fd.fileno()
        self._fd = fd
        self._flags = 0

    def fileno(self):
        return self._fd

    def get_flags(self):
        return self._flags

    def set_flags(self, flags):
        self._flags = flags

    def set_encoding(self, encoding):
        pass

    def set_buffered(self, buffered):
        pass

    def add_watch(self, condition, handler, *args):
        return _get_backend().io_add_watch(self._fd, condition,
                lambda fd, cond: handler(self, cond, *args))

    def close(self):
        pass


class MainLoop(object):

    def __init__(self, *args):
        self._running = False

    def run(self):
        self._running = True
        backend = _get_backend()
        while self._running:
            backend.iterate(True)

    def quit(self):
        self._running = False

    def is_running(self):
        return self._running
