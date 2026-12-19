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
shaders=$PWD/build/cmake

if [ ! -f "$shaders/libmarblescar.so" ]; then
    echo "no $shaders/libmarblescar.so: run make shader" >&2
    exit 1
fi

mkdir -p "$(dirname "$output")"
wrapper="${input%.rib}.display.rib"
{
    printf 'Display "%s" "file" "rgba"\n' "$output"
    printf 'ReadArchive "%s"\n' "$(basename "$input")"
} > "$wrapper"
start=$(date +%s)
DYLD_LIBRARY_PATH=$shaders LD_LIBRARY_PATH=$shaders "$gman" -r "$renderer" "$wrapper"
echo "$output ($renderer, $(($(date +%s) - start)) s)"
