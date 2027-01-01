#!/bin/bash
# usage: tools/frame.sh INPUT OUTPUT [RENDERER]
# Renders the gstudio frame file INPUT (a RIB under build/frames/) to the PNG OUTPUT. Run from the
# project root; GMAN names gman.
set -euo pipefail

if [ $# -lt 2 ]; then
    echo "usage: tools/frame.sh INPUT OUTPUT [RENDERER]" >&2
    exit 2
fi

input=$1
output=$2
renderer=${3:-gmanraytracer}
gman=${GMAN:-gman}

if [ ! -f build/shaders/libmarbleworn.so ]; then
    echo "no shaders: build/shaders/libmarbleworn.so; run make shaders" >&2
    exit 1
fi

if [ ! -f build/shaders/liblace.so ]; then
    echo "no shaders: build/shaders/liblace.so; run make shaders" >&2
    exit 1
fi

export DYLD_LIBRARY_PATH="$PWD/build/shaders${DYLD_LIBRARY_PATH:+:$DYLD_LIBRARY_PATH}"
export LD_LIBRARY_PATH="$PWD/build/shaders${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

mkdir -p "$(dirname "$output")"
wrapper="${input%.rib}.display.rib"
{
    printf 'Display "%s" "file" "rgba"\n' "$output"
    printf 'ReadArchive "%s"\n' "$(basename "$input")"
} > "$wrapper"
start=$(date +%s)
"$gman" -r "$renderer" "$wrapper"
echo "$output ($renderer, $(($(date +%s) - start)) s)"
