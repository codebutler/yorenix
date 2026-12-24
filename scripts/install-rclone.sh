#!/usr/bin/env bash
# Puts one fixed rclone (Linux x86_64) into a folder, checked by its sha256.
#   install-rclone.sh <folder>
# To move to another version, change both lines; the sums are in
# https://downloads.rclone.org/<version>/SHA256SUMS.
set -euo pipefail

VERSION=v1.76.1
SHA256=76e009a1d5d9325eeec3f9e0f6140c48f7b06a8cc66cec4d8ce8f1024ffa6c31

name="rclone-$VERSION-linux-amd64"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
curl -fsSL --retry 3 -o "$work/rclone.zip" "https://downloads.rclone.org/$VERSION/$name.zip"
echo "$SHA256  $work/rclone.zip" | sha256sum --check --quiet
mkdir -p "$1"
unzip -q -j "$work/rclone.zip" "$name/rclone" -d "$1"
chmod 755 "$1/rclone"
