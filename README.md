# aMSN 2 Escargot

Fork von [aMSN 2](https://github.com/amsn/amsn2), dem letzten nativen MSN-Client für Linux, wiederbelebt für aktuelle Linux-Systeme und fest eingestellt auf die [Escargot](https://escargot.chat)-Server.

Autor des Forks: **FemBoysAreCut3**
Original: aMSN-Team, papyon (emesene-Fork). Lizenz: GPL 2.

## Was ist neu

- Python 3 statt Python 2
- Qt 6 (PySide6) statt GTK 2 / Qt 4 / EFL
- papyon (MSN-Protokollbibliothek) auf Python 3 portiert, ohne PyGObject, pyOpenSSL oder farsight
- Escargot fest eingebaut: `msnmsgr.escargot.chat` für Anmeldung, Kontaktliste, Offline-Nachrichten und Speicher
- MSNP15 mit SSO-Anmeldung, HTTP/1.1 für die Escargot-Dienste
- Oberfläche mit den originalen englischen MSN/aMSN-Texten, eigenes helles Design unabhängig vom System-Theme

## Funktionen

- Anmelden mit Status-Auswahl, Kennwort speichern, automatisch anmelden
- Kontaktliste mit Gruppen, Offline-Gruppe, Suche, Anzeigebildern, persönlicher Nachricht und „Was ich höre“
- Anzeigename und persönliche Nachricht direkt in der Kontaktliste ändern
- Status: Online, Busy, Be Right Back, Away, On The Phone, Out To Lunch, Appear Offline
- Eigenes Anzeigebild (wird auf 96×96 zugeschnitten)
- Unterhaltungen mit Schriftart, Farbe, fett und kursiv, mehrere Teilnehmer, Einladen
- Standard-Emoticons und eigene Emoticons (werden mitübertragen und beim Empfang nachgeladen)
- Nudges (Fenster wackelt, Strg+G)
- „... schreibt gerade“-Anzeige
- Dateiübertragung (senden, empfangen, Fortschritt, abbrechen, Drag & Drop)
- Offline-Nachrichten senden und empfangen
- Kontakte hinzufügen, löschen, blockieren und freigeben, Gruppen verwalten, Anfragen annehmen oder ablehnen
- Symbol im Infobereich, Benachrichtigungen und Sounds

Sprach- und Videoanrufe sowie Webcam sind nicht enthalten (alte farsight/GStreamer-0.10-Basis, von Escargot nicht unterstützt).

## Starten aus dem Quellcode

```
pip install --user -r requirements.txt
python3 amsn2.py
```

Unter Arch/CachyOS reichen die Systempakete: `sudo pacman -S pyside6 python-pycryptodome`

Optionen: `-a E-MAIL`, `-p KENNWORT`, `-d` (Debug), `--debug-protocol` (Protokoll-Log)

## Arch / CachyOS

Im Build-Ordner liegen `PKGBUILD` und `amsn2-escargot-2.0.0.tar.gz` nebeneinander:

```
makepkg -si
```

Danach im Startmenü „aMSN 2 Escargot“ oder im Terminal `amsn2-escargot`.

## AppImage

```
packaging/build-appimage.sh
./aMSN2-Escargot-2.0.0-x86_64.AppImage
```

Das Skript packt PySide6 und pycryptodome mit ein und lädt `appimagetool` herunter, falls es nicht installiert ist. Das AppImage nutzt das `python3` des Systems (ab 3.9).

## Konto

Ein Escargot-Konto bekommst du auf https://escargot.chat.

Einstellungen liegen in `~/.config/amsn2-escargot/`, Anzeigebilder und eigene Emoticons in `~/.local/share/amsn2-escargot/`.
Bei jedem Start wird `~/.cache/amsn2-escargot/amsn2.log` neu geschrieben (Protokoll-Log ohne Kennwort, enthält aber Sitzungs-Tokens und Kontaktdaten).
Gespeicherte Kennwörter stehen nur Base64-kodiert in der Konfigurationsdatei (Rechte 600), das ist keine Verschlüsselung.
