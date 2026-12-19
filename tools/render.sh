#!/bin/bash
# usage: tools/render.sh SHOT [RENDERER [FORMAT]]
# Renders shots/SHOT into the next free renders/SHOT/SHOT_vNNN.FORMAT. Run from the project root.
set -euo pipefail

if [ $# -lt 1 ]; then
    echo "usage: tools/render.sh SHOT [RENDERER [FORMAT]]" >&2
    exit 2
fi

shot=$1
renderer=${2:-gmanraytracer}
format=${3:-png}
gman=${GMAN:-gman}
shaders=$PWD/build/cmake

if [ ! -f "shots/$shot/shot.rib" ]; then
    echo "no shot: shots/$shot/shot.rib" >&2
    exit 1
fi

if ! command -v "$gman" > /dev/null; then
    echo "gman not found: $gman" >&2
    exit 1
fi

if ! "$gman" --version | grep '^drivers:' | grep -qw "$format"; then
    echo "$gman has no $format driver" >&2
    exit 1
fi

if [ ! -f "$shaders/libmarblescar.so" ]; then
    echo "no $shaders/libmarblescar.so: run make shader" >&2
    exit 1
fi

mkdir -p "renders/$shot" build/frames

version=1
while compgen -G "renders/$shot/${shot}_v$(printf '%03d' "$version").*" > /dev/null; do
    version=$((version + 1))
done
name="${shot}_v$(printf '%03d' "$version")"
output="renders/$shot/$name.$format"
frame="build/frames/$name.rib"

cat > "$frame" <<RIB
Display "$output" "file" "rgba"
ReadArchive "../../shots/$shot/shot.rib"
RIB

start=$(date +%s)
DYLD_LIBRARY_PATH=$shaders LD_LIBRARY_PATH=$shaders "$gman" -r "$renderer" "$frame"
echo "$output ($renderer, $(($(date +%s) - start)) s)"
