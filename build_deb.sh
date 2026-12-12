#!/bin/bash
# Run after: pyinstaller --noconfirm --windowed --name PodSwitch --paths podswitch podswitch/app.py
set -e
V=1.0.0; P=build/deb
rm -rf $P; mkdir -p $P/DEBIAN $P/opt/podswitch $P/usr/bin $P/usr/share/applications
cp -r dist/PodSwitch/* $P/opt/podswitch/
ln -s /opt/podswitch/PodSwitch $P/usr/bin/podswitch
cat > $P/DEBIAN/control <<C
Package: podswitch
Version: $V
Architecture: amd64
Maintainer: TECHYDANY2026
Recommends: libreoffice, pandoc, ffmpeg
Description: PodSwitch - convert files from one format to another, online and offline
C
cat > $P/usr/share/applications/podswitch.desktop <<D
[Desktop Entry]
Name=PodSwitch
Exec=/opt/podswitch/PodSwitch
Type=Application
Categories=Utility;
D
dpkg-deb -Zxz --build $P PodSwitch_$V\_amd64.deb
