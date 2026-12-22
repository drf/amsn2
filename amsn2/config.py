import base64
import json
import os

from amsn2 import paths


class Config(object):

    def __init__(self):
        self._path = os.path.join(paths.config_dir(), "config.json")
        self.data = {"accounts": {}, "last_account": "", "settings": {}}
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                self.data.update(json.load(f))
        except (OSError, ValueError):
            pass

    def save(self):
        tmp = self._path + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, self._path)

    def accounts(self):
        return sorted(self.data["accounts"].keys())

    def account(self, email):
        return self.data["accounts"].setdefault(email.lower(), {
            "remember_password": False, "password": "", "status": "NLN",
            "auto_login": False, "nick": "", "psm": "", "dp": "",
            "emoticons": {}, "font": "", "color": "#000000",
            "bold": False, "italic": False})

    def get_password(self, email):
        acc = self.data["accounts"].get(email.lower())
        if not acc or not acc.get("remember_password") or not acc.get("password"):
            return ""
        try:
            return base64.b64decode(acc["password"]).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            return ""

    def set_password(self, email, password, remember):
        acc = self.account(email)
        acc["remember_password"] = bool(remember)
        acc["password"] = base64.b64encode(password.encode("utf-8")).decode("ascii") if remember else ""

    def forget(self, email):
        self.data["accounts"].pop(email.lower(), None)
        if self.data.get("last_account") == email.lower():
            self.data["last_account"] = ""

    def setting(self, key, default=None):
        return self.data["settings"].get(key, default)

    def set_setting(self, key, value):
        self.data["settings"][key] = value
