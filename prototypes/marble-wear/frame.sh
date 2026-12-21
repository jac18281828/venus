#!/bin/bash
S=$(cd "$(dirname "$0")" && pwd); A=$(git -C "$S" rev-parse --show-toplevel)
mkdir -p $S/out
G=$A/assets/venus; R=${4:-gmanraytracer}
BASE='"Ka" [0.30] "Kd" [0.85] "Ks" [0.06] "roughness" [0.45]'
case $2 in
  head)
    HEAD='Format 1600 1600 1
PixelSamples 2 2
Projection "perspective" "fov" [7]
Clipping 1 500
Translate -0.5 -18.3 46'
    WORLD="ReadArchive \"$A/lights/studio.rib\"
AttributeBegin
Sides 2
Color [0.95 0.95 0.94]
Surface \"marbleworn\" $BASE \"float turn\" [0] \"float lift\" [0] $3
ReadArchive \"$G/geo/statue.rib\"
AttributeEnd" ;;
  full)
    HEAD='Option "pathtracer" "integer samples" [64]
Option "raytracer" "integer lightsamples" [16]
Format 1600 2000 1
PixelSamples 2 2
PixelFilter "catmull-rom" 4 4
Projection "perspective" "fov" [22]
Clipping 1 500
Translate 0 -12.45 46'
    WORLD="ReadArchive \"$A/lights/lark.rib\"
ReadArchive \"$G/backdrop.rib\"
AttributeBegin
Rotate 25 0 1 0
Sides 2
AttributeBegin
Color [0.42 0.40 0.38]
Surface \"plastic\" \"Ka\" [0.5] \"Kd\" [0.8] \"Ks\" [0.1]
ReadArchive \"$G/plinth.rib\"
AttributeEnd
AttributeBegin
Translate 0 1.5 0
AttributeBegin
Color [0.95 0.95 0.94]
Surface \"marbleworn\" $BASE \"float turn\" [25] \"float lift\" [1.5] $3
ReadArchive \"$G/geo/statue.rib\"
AttributeEnd
ReadArchive \"$G/lookdev/dress.rib\"
AttributeEnd
AttributeEnd" ;;
esac
cat > $S/out/$1.rib <<RIB
Display "$S/out/$1.pnm" "file" "rgba"
$HEAD
WorldBegin
$WORLD
WorldEnd
RIB
start=$(date +%s)
DYLD_LIBRARY_PATH=$S/build gman -r $R $S/out/$1.rib > $S/out/$1.log 2>&1; rc=$?
echo "$1 rc=$rc $(( $(date +%s) - start ))s"
