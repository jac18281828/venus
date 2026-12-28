#!/bin/bash
# usage: tools/check.sh [SHOT...]
# Renders each SHOT, or every shot, small enough to look over in seconds: the shot itself with its
# longer side cut to SIZE pixels, into build/check/SHOT.png over the last one. Exits 1 when a render
# fails or writes no image. Run from the project root; GMAN and RENDERER are as for the Makefile.
set -euo pipefail

SIZE=500
gman=${GMAN:-gman}
renderer=${RENDERER:-gmanraytracer}

if [ $# -eq 0 ]; then
    set -- $(basename -a shots/*)
fi

mkdir -p build/check
for shot in "$@"; do
    output="build/check/$shot.png"
    frame="build/check/$shot.rib"
    rm -f "$output"
    {
        printf 'Display "%s" "file" "rgba"\n' "$output"
        awk -v size="$SIZE" '
            $1 == "Format" { long = $2 > $3 ? $2 : $3; if (long > size) { $2 = int($2 * size / long); $3 = int($3 * size / long) } }
            { print }
        ' "shots/$shot/shot.rib"
    } > "$frame"
    "$gman" -r "$renderer" "$frame"
    if [ ! -s "$output" ]; then
        echo "no image: $output" >&2
        exit 1
    fi
    echo "$output"
done
