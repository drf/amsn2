import os

from amsn2 import APP_ID

BASE = os.path.dirname(os.path.abspath(__file__))


def _xdg(var, default):
    path = os.environ.get(var) or os.path.expanduser(default)
    path = os.path.join(path, APP_ID)
    os.makedirs(path, exist_ok=True)
    return path


def config_dir():
    return _xdg("XDG_CONFIG_HOME", "~/.config")


def data_dir():
    return _xdg("XDG_DATA_HOME", "~/.local/share")


def cache_dir(*sub):
    path = os.path.join(_xdg("XDG_CACHE_HOME", "~/.cache"), *sub)
    os.makedirs(path, exist_ok=True)
    return path


def user_dir(*sub):
    path = os.path.join(data_dir(), *sub)
    os.makedirs(path, exist_ok=True)
    return path


def asset(*parts):
    return os.path.join(BASE, *parts)


def theme(*parts):
    return asset("themes", *parts)


def status_icon(name):
    return theme("status_icons", "default", name + ".png")


def smiley(name):
    return asset("smileys", "default", name)
