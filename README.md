# aMSN 2 Escargot

A fork of [aMSN 2](https://github.com/amsn/amsn2), the last native MSN client for Linux, brought back to life for current Linux distributions and preconfigured for the [Escargot](https://escargot.chat) servers.

Fork by **FemBoysAreCut3**
Original: aMSN team, papyon (emesene fork). License: GPL 2.

## What's new

- Python 3 instead of Python 2
- Qt 6 (PySide6) instead of GTK 2 / Qt 4 / EFL
- papyon (MSN protocol library) ported to Python 3, no longer needs PyGObject, pyOpenSSL or farsight
- Escargot built in: `msnmsgr.escargot.chat` for sign-in, contact list, offline messages and storage
- MSNP15 with SSO sign-in, HTTP/1.1 for the Escargot web services
- Original MSN/aMSN interface texts, own light theme independent of the system theme

## Features

- Sign in with status selection, remember password, sign in automatically
- Contact list with groups, offline group, search, display pictures, personal messages and "What I'm listening to"
- Change display name and personal message directly in the contact list
- Status: Online, Busy, Be Right Back, Away, On The Phone, Out To Lunch, Appear Offline
- Own display picture (cropped to 96×96)
- Conversations with font, color, bold and italic, multiple participants, invites
- Standard emoticons and custom emoticons (sent along and downloaded on receipt)
- Nudges (window shake, Ctrl+G)
- "is typing a message" notifications
- File transfers (send, receive, progress, cancel, drag & drop)
- Sending and receiving offline messages
- Conversation history saved per contact and shown again when a conversation is reopened
- Add, delete, block and unblock contacts, manage groups, accept or decline contact requests
- Tray icon, notifications and sounds

Voice and video calls and webcam are not supported (based on the old farsight/GStreamer 0.10 stack and not supported by Escargot).

## Running from source

```
pip install --user -r requirements.txt
python3 amsn2.py
```

On Arch/CachyOS the system packages are enough: `sudo pacman -S pyside6 python-pycryptodome`

Options: `-a EMAIL`, `-p PASSWORD`, `-d` (debug), `--debug-protocol` (protocol log)

## Arch / CachyOS

Download the `PKGBUILD` from the release and run:

```
makepkg -si
```

Then start "aMSN 2 Escargot" from the application menu or run `amsn2-escargot`.

## Debian / antiX

Works on 64-bit Debian 11 or newer and antiX 22/23. 32-bit systems are not supported because PySide6 (Qt 6) is only available for x86_64 and ARM64. Python 3.9 or newer is required.

Debian 12 does not package PySide6 and blocks system-wide `pip install`, so use a virtual environment. Qt 6 also needs `libxcb-cursor0` on X11, which is often missing on minimal systems like antiX (without it the program exits with an error about the "xcb" platform plugin).

Run these commands inside the extracted source folder:

```
sudo apt install python3-venv python3-pycryptodome libxcb-cursor0 libegl1 libxkbcommon-x11-0
python3 -m venv --system-site-packages ~/.local/share/amsn2-venv
~/.local/share/amsn2-venv/bin/pip install PySide6-Essentials
~/.local/share/amsn2-venv/bin/python amsn2.py
```

Sounds are played with `aplay`, which antiX ships by default. The tray icon works with IceWM and JWM.
The AppImage also runs on Debian as long as `python3`, `libxcb-cursor0` and `libfuse2` are installed.

## AppImage

```
packaging/build-appimage.sh
./aMSN2-Escargot-2.0.0-x86_64.AppImage
```

The script bundles PySide6 and pycryptodome and downloads `appimagetool` if it is not installed. The AppImage uses the system `python3` (3.9 or newer).

## Account

You can get an Escargot account at https://escargot.chat.

Settings are stored in `~/.config/amsn2-escargot/`, display pictures, custom emoticons and conversation history in `~/.local/share/amsn2-escargot/`.
`~/.cache/amsn2-escargot/amsn2.log` is rewritten on every start (protocol log without your password, but it contains session tokens and contact data).
Saved passwords are only Base64 encoded in the config file (permissions 600), this is not encryption.
