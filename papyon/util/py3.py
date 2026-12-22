import base64 as _base64
import hashlib as _hashlib
import hmac as _hmac
import struct as _struct
import types


def s2b(s):
    if s is None:
        return None
    if isinstance(s, (bytes, bytearray)):
        return bytes(s)
    return s.encode('latin-1')


def b2s(b):
    if b is None:
        return None
    if isinstance(b, str):
        return b
    return bytes(b).decode('latin-1')


def u2w(u, encoding='utf-8'):
    if u is None:
        return None
    if isinstance(u, (bytes, bytearray)):
        return bytes(u).decode('latin-1')
    if not isinstance(u, str):
        u = str(u)
    return u.encode(encoding, 'replace').decode('latin-1')


def wire(s):
    if s is None:
        return None
    if isinstance(s, (bytes, bytearray)):
        return bytes(s).decode('latin-1')
    try:
        s.encode('latin-1')
        return s
    except UnicodeEncodeError:
        return s.encode('utf-8').decode('latin-1')


def w2u(w, encoding='utf-8', errors='replace'):
    if w is None:
        return None
    if isinstance(w, (bytes, bytearray)):
        return bytes(w).decode(encoding, errors)
    try:
        raw = w.encode('latin-1')
    except UnicodeEncodeError:
        return w
    try:
        return raw.decode(encoding or 'utf-8', errors)
    except LookupError:
        return raw.decode('utf-8', errors)


def _ret(v):
    if isinstance(v, (bytes, bytearray)):
        return b2s(v)
    return v


def _arg(v):
    if isinstance(v, str):
        return s2b(v)
    return v


wstruct = types.ModuleType('wstruct')
wstruct.error = _struct.error
wstruct.calcsize = _struct.calcsize
wstruct.pack = lambda fmt, *a: b2s(_struct.pack(fmt, *[_arg(x) for x in a]))
wstruct.unpack = lambda fmt, data: tuple(_ret(x) for x in _struct.unpack(fmt, s2b(data)))
wstruct.unpack_from = lambda fmt, data, offset=0: tuple(_ret(x) for x in _struct.unpack_from(fmt, s2b(data), offset))


wbase64 = types.ModuleType('wbase64')
wbase64.b64encode = lambda s, altchars=None: b2s(_base64.b64encode(s2b(s), _arg(altchars)))
wbase64.b64decode = lambda s, altchars=None: b2s(_base64.b64decode(s2b(s), _arg(altchars)))
wbase64.standard_b64encode = lambda s: b2s(_base64.standard_b64encode(s2b(s)))
wbase64.standard_b64decode = lambda s: b2s(_base64.standard_b64decode(s2b(s)))
wbase64.urlsafe_b64encode = lambda s: b2s(_base64.urlsafe_b64encode(s2b(s)))
wbase64.urlsafe_b64decode = lambda s: b2s(_base64.urlsafe_b64decode(s2b(s)))
wbase64.encodestring = lambda s: b2s(_base64.encodebytes(s2b(s)))
wbase64.decodestring = lambda s: b2s(_base64.decodebytes(s2b(s)))
wbase64.encodebytes = wbase64.encodestring
wbase64.decodebytes = wbase64.decodestring
wbase64.b16encode = lambda s: b2s(_base64.b16encode(s2b(s)))
wbase64.b16decode = lambda s, casefold=False: b2s(_base64.b16decode(s2b(s), casefold))


class _Hash(object):

    def __init__(self, h):
        self._h = h

    def update(self, data):
        self._h.update(s2b(data))

    def digest(self):
        return b2s(self._h.digest())

    def hexdigest(self):
        return self._h.hexdigest()

    def copy(self):
        return _Hash(self._h.copy())

    @property
    def digest_size(self):
        return self._h.digest_size

    @property
    def block_size(self):
        return self._h.block_size


def _hasher(name):
    def make(data=None):
        h = _Hash(_hashlib.new(name))
        if data is not None:
            h.update(data)
        return h
    make.__name__ = name
    return make


whashlib = types.ModuleType('whashlib')
whashlib.md5 = _hasher('md5')
whashlib.sha1 = _hasher('sha1')
whashlib.sha256 = _hasher('sha256')
whashlib.new = lambda name, data=None: _hasher(name)(data)


def _digestmod(d):
    if d is None:
        return _hashlib.md5
    if isinstance(d, str):
        return d
    name = getattr(d, '__name__', '')
    if name in ('md5', 'sha1', 'sha256'):
        return name
    return d


class _Hmac(object):

    def __init__(self, key, msg=None, digestmod=None):
        self._h = _hmac.new(s2b(key), None, _digestmod(digestmod))
        if msg is not None:
            self.update(msg)

    def update(self, msg):
        self._h.update(s2b(msg))

    def digest(self):
        return b2s(self._h.digest())

    def hexdigest(self):
        return self._h.hexdigest()

    def copy(self):
        c = _Hmac.__new__(_Hmac)
        c._h = self._h.copy()
        return c


whmac = types.ModuleType('whmac')
whmac.new = _Hmac


def image_type(data):
    h = s2b(data[:16]) if data else b""
    if h.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if h[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if h[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if h[:2] == b"BM":
        return "bmp"
    if h[:4] == b"RIFF" and h[8:12] == b"WEBP":
        return "webp"
    return None
