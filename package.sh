#!/bin/bash
# Trusted source roots. Use the deployed O2 compiler, not a source-only stdlib.
set -euo pipefail
if [[ $# != 4 || $(uname -sm) != 'Darwin arm64' ]]; then
    echo 'usage on Apple silicon: bash package.sh LYRIC_ROOT JSON_ROOT UTF8_ROOT NEW_OUTPUT' >&2
    exit 2
fi
root=$(CDPATH= cd -- "$(dirname "$0")" && pwd -P)
compiler=$(CDPATH= cd -- "$1" && pwd -P)
json=$(CDPATH= cd -- "$2" && pwd -P)
utf8=$(CDPATH= cd -- "$3" && pwd -P)
mkdir -- "$4"
out=$(CDPATH= cd -- "$4" && pwd -P)
work=$(mktemp -d "$out/.stage.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
bash "$compiler/tools/package.sh" "$compiler/build/O2" "$compiler" "$work/base"
bundle="$work/base/lyric"
bash "$root/build.sh" "$bundle/lyric" "$json/json" "$utf8/utf8" "$work/build"
install -m 755 "$work/build/ly" "$bundle/ly"
for project in ly lyric-json lyric-utf8; do
    mkdir "$bundle/third_party/$project"
done
cp "$root/LICENSE" "$bundle/third_party/ly/LICENSE"
cp "$json/LICENSE" "$bundle/third_party/lyric-json/LICENSE"
cp "$utf8/LICENSE" "$bundle/third_party/lyric-utf8/LICENSE"
# Give only a complete archive its final name.
COPYFILE_DISABLE=1 /usr/bin/tar -czf "$work/tools.tar.gz" -C "$work/base" lyric
mv "$work/tools.tar.gz" "$out/lyric-macos-arm64.tar.gz"
