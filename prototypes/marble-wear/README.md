# Marble wear prototype

`marbleworn` is a gman surface shader that adds the wear of old marble to the matte statue: rare
slivers, thin pale scratches with a grooved wall, and one placed chip, a beauty mark on her cheek. It
is plastic underneath, with the matte base's `Ka`, `Kd`, `Ks` and `roughness`, so with every wear
layer off it renders the statue as `main` does.

The prototype is parked until gman can transform a point into object space (gman#123). Until then
the shader rebuilds the statue's object frame from two parameters, `turn` (the shot's Y rotation in
degrees) and `lift` (its Y translation), so a mark stays on the same spot of her body in every shot:
`turn 0, lift 0` in the head shot and `turn 25, lift 1.5` in the full shot.

## Chosen settings

The chosen look, U1, has sparse long slivers and the beauty mark, with random dings off. More
slivers and fewer round pocks: a sliver adds character, while a pock reads as damage.

```
"float slivers" [0.1] "float sliverwidth" [0.008] "float sliverlmin" [0.05]
"float sliverlmax" [0.1] "float sliverslope" [1.0] "float sliveraspect" [7]
"float markx" [1.0475] "float marky" [18.1285] "float markz" [-1.4141] "float markr" [0.02]
"float dingpow" [1.5] "float dingrim" [0.93] "float dingjag" [0.3] "float dingpale" [0.45]
"float dingslope" [0.5] "float dingocc" [0.15]
```

## Build and render

```sh
cmake -S . -B build -DCMAKE_PREFIX_PATH=$HOME/.local -G "Unix Makefiles"
cmake --build build
./frame.sh NAME VIEW 'PARAMS' [RENDERER]
```

`VIEW` is `head` (the head shot: studio rig, bare statue) or `full` (the full shot: lark rig,
plinth, backdrop and dress). `PARAMS` are `marbleworn` parameters added after the matte base;
`frame.sh` sets `turn` and `lift` for the view. `RENDERER` defaults to `gmanraytracer`; render with
the ray tracer first and path-trace only a look that passes. The frame goes to `out/NAME.pnm`, with
its RIB and log beside it.

`"float showmask" [1]` renders the ding mask in red and the sliver mask in green. `[2]` renders
object-space position as colour, from `"color lo"` across `"float span"`, which locates a point for
`markx`, `marky` and `markz`.

## Measuring

The scripts run with `uv run --no-project --with numpy --with pillow --with scipy python -I` from
this directory and read `out/NAME.pnm`.

- `count.py NAME [CH]` counts the marks in a showmask render, channel 0 for dings, 1 for slivers.
- `shape.py NAME [CH]` splits those marks into round and elongated.
- `pairs.py`, `side.py` and `zoom.py` crop the same region from several renders and tile them for
  comparison.

## Known gman defect

gman's `cellnoise` returns values in [-1, 1], where RenderMan specifies [0, 1]. The shader remaps it
with `0.5 * (u + 1)`; without the remap half of all cells pass any density threshold.
