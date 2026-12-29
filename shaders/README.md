# Shaders

`marbleworn` is the statue's surface shader. It adds light grey veins and the wear of old marble to
the matte stone: rare slivers, thin pale scratches with a grooved wall, and one placed chip, a beauty mark on her
cheek. It is plastic underneath, with plastic's `Ka`, `Kd`, `Ks` and `roughness`, so with `veins` 0 and every
wear layer off it renders the matte statue.

A sliver lies where a flat cut through its centre meets the stone, so it follows her form without
hooking, and it narrows, pales and grows shallow toward both ends. A cut that would only graze the
surface leaves no mark.

Every mark lives in the statue's object space, the frame current where `statue.rib` declares her
mesh. A mark therefore stays on the same spot of her body whichever way a shot turns or lifts her,
and the three statues of the gallery shot carry the same marks. Object space needs gman built from
`main` after gman#123's first unit; gman 1.8.1 lacks it.

## Build and render

`make` builds the shader into `build/shaders/` before any render, and `tools/render.sh` puts that
directory on the library path so gman finds `libmarbleworn.so`. `make shaders` builds it alone. The
build finds gman's CMake package beside the `gman` on `PATH`; `GMAN_PREFIX=<prefix>` overrides it.

The look is the `Surface` line of `assets/venus/lookdev/statue.rib`. Edit a parameter there and
render a shot, ray traced first and path traced only once a look passes:

```sh
make shot=head
make shot=full
RENDERER=gmanpathtracer make shot=full
```

## Parameters

| Parameter | Default | Effect |
|---|---|---|
| `slivers` | 0 | share of 0.15-unit cells that hold a sliver; 0 turns slivers off |
| `sliverlmin`, `sliverlmax` | 0.025, 0.07 | shortest and longest sliver, in units (1 unit is about 8.5 cm) |
| `sliverwidth` | 0.004 | typical sliver width; each varies from 0.6 to 1.4 times it |
| `sliveraspect` | 0 | least length-to-width ratio; 0 leaves width alone |
| `sliverslope` | 0 | steepness of the groove's walls; near 1 the dark wall reads as a drop shadow and the sliver floats |
| `sliverpale`, `sliverks`, `sliverrough` | 0.8, 0.3, 0.15 | how white, how glossy and how sharp the sheen of a fresh scratch |
| `markx`, `marky`, `markz`, `markr` | 0 | centre and radius of the placed chip, in object space; `markr` 0 turns it off |
| `dingpale`, `dingslope`, `dingrim`, `dingpow`, `dingjag`, `dingocc` | | the chip's whiteness, wall depth, wall start, wall profile, ragged edge and floor shadow |
| `dings` | 0 | share of cells holding a random chip; the chosen look keeps this 0 |
| `veins` | 1 | strength of the veining, colour and groove together; 0 turns it off |
| `veinspacing` | 2.5 | distance between the main veins, in units; a finer set runs at 0.6 of it |
| `veinwidth` | 0.06 | typical half-width of a main vein, in units |
| `veinwarp` | 1.8 | how far the veins wander, in units |
| `veinslope` | 0.12 | depth of the groove in the shading normal; 0 leaves colour only, negative raises the vein |
| `veincolor` | 0.68 0.69 0.71 | colour at a vein's centre |
| `showmask` | 0 | 1 paints chips red, slivers green and veins blue; 2 paints object-space position, from `lo` across `span` |

`showmask 2` locates a point for `markx`, `marky` and `markz`: read the colour at the spot and
scale it back by `span` from `lo`.

## The chosen look

The look in `statue.rib` has sparse long slivers, shallow and a little paler than the stone, and the
beauty mark, with random chips off. A
sliver adds character, while a round pock reads as damage, so the slivers run long and thin and the
chips stay to one.

## Measuring

`prototypes/marble-wear/` holds two scripts for judging a look. `marks.py` counts the marks in a
`showmask 1` render and splits them into round and elongated. `crops.py` tiles the same box from
several renders for comparison.

## Known gman defect

gman's `cellnoise` returns values in [-1, 1], where RenderMan specifies [0, 1]. The shader remaps it
with `0.5 * (u + 1)`; without the remap half of all cells pass any density threshold.
