#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
NAME=amsn2-escargot
VER=2.0.0
ARCH=${ARCH:-x86_64}
WORK=build/appimage
APPDIR=$WORK/AppDir
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/lib/$NAME" "$APPDIR/usr/lib/deps" "$APPDIR/usr/share/applications" "$APPDIR/usr/share/icons/hicolor/256x256/apps"
cp -r amsn2 papyon amsn2.py "$APPDIR/usr/lib/$NAME/"
find "$APPDIR" -name '__pycache__' -prune -exec rm -rf {} +
python3 -m pip install --quiet --no-compile --target "$APPDIR/usr/lib/deps" -r requirements.txt
cp packaging/$NAME.desktop "$APPDIR/$NAME.desktop"
cp packaging/$NAME.desktop "$APPDIR/usr/share/applications/"
cp amsn2/themes/$NAME.png "$APPDIR/$NAME.png"
cp amsn2/themes/$NAME.png "$APPDIR/usr/share/icons/hicolor/256x256/apps/"
cp amsn2/themes/$NAME.png "$APPDIR/.DirIcon"
cat > "$APPDIR/AppRun" <<'SH'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
PY="$(command -v python3 || true)"
if [ -z "$PY" ] || ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)'; then
  echo "aMSN 2 Escargot braucht Python 3.9 oder neuer (python3)." >&2
  exit 1
fi
export PYTHONPATH="$HERE/usr/lib/deps${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONNOUSERSITE=1
exec "$PY" "$HERE/usr/lib/amsn2-escargot/amsn2.py" "$@"
SH
chmod +x "$APPDIR/AppRun"
if [ "${NO_PACK:-0}" = "1" ]; then
  echo "$APPDIR"
  exit 0
fi
TOOL=$(command -v appimagetool || true)
if [ -z "$TOOL" ]; then
  TOOL="$WORK/appimagetool-$ARCH.AppImage"
  if [ ! -x "$TOOL" ]; then
    curl -fL -o "$TOOL" "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$ARCH.AppImage"
    chmod +x "$TOOL"
  fi
fi
ARCH=$ARCH "$TOOL" --no-appstream "$APPDIR" "aMSN2-Escargot-$VER-$ARCH.AppImage"
echo "aMSN2-Escargot-$VER-$ARCH.AppImage"
