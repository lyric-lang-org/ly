#!/bin/bash
set -euo pipefail
# Development bootstrap: supply explicit local source trees, not an installed ly.
compiler=$1
json=$2
utf8=$3
out=$4
mkdir "$out"
root=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
args=(--bind "$root/src" json "$json" --bind "$json" utf8 "$utf8")
"$compiler" --emit-c --header-out "$out/lyric_native.h" "${args[@]}" "$root/src" > "$out/client.c"
# Rename only the generated entry point. The adapter owns the process status.
cc -std=c11 -Dmain=lyric_entry -c "$out/client.c" -o "$out/client.o"
native=$(dirname "$compiler")/stdlib/native
cc -std=c11 -I "$out" "$out/client.o" "$root/entry.c" "$root/src/paths/path.c" "$root/git.c" \
    "$native/files.c" "$native/directories.c" "$native/write.c" -lm -o "$out/ly"
