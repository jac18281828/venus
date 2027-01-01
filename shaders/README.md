# marbleworn

`marbleworn` is a gman surface shader for old marble. It lays grey veins, thin pale scratches
(slivers), small chips (dings) and one hand-placed spot (the mark) over a plastic surface. It can
also roughen and darken the stone where it bends.

Every feature is procedural and lives in object space, so it needs no textures or UVs and stays put
when the object moves. The stone's base colour is the RIB's `Color`.

## Build and use

It needs gman 1.10.0 or later. From the project root:

```sh
make shaders          # builds build/shaders/libmarbleworn.so
make shot=head        # builds if needed, then renders
make check            # renders every shot small
make anim=turntable   # renders the animation
```

For another project, build it and put the build directory on the library path (`LD_LIBRARY_PATH` on
Linux):

```sh
cmake -S shaders -B build/shaders -DCMAKE_PREFIX_PATH=<gman prefix>
cmake --build build/shaders
export DYLD_LIBRARY_PATH="$PWD/build/shaders"
```

Then name it in the RIB, before the geometry:

```
Color [0.95 0.95 0.94]
Surface "marbleworn" "Ka" [0.3] "Kd" [0.85] "Ks" [0.03] "roughness" [0.45]
        "float slivers" [0.12] "float dings" [0.4] "float dingrmax" [0.02]
```

This project's settings are in `assets/venus/lookdev/statue.rib`.

## Parameters

Lengths are in object units. The defaults suit this statue, which is 20 units tall (1 unit is about
8.5 cm). For a model of height `h`, multiply every length by `h / 20`.

To size a feature, work in pixels: `shots/head` draws about 285 pixels per unit, so a length of
0.01 is about 3 pixels there. Change one parameter at a time and start high, so you can see what it
does.

### Surface

| Parameter | Default | Try | What it does |
|---|---|---|---|
| `Ka` | 1 | 0.2–0.4 | ambient light; lower gives deeper shadows |
| `Kd` | 0.5 | 0.7–0.9 | diffuse brightness |
| `Ks` | 0.5 | 0.02–0.1 | shine; keep it low for dry stone |
| `roughness` | 0.1 | 0.3–0.6 | width of the highlight; higher is more matte |
| `eta` | 1.5 | 1.5 | index of refraction, used by the path tracer |

### Veins

On by default. A second, finer and fainter set runs at 0.6 of the spacing.

| Parameter | Default | Try | What it does |
|---|---|---|---|
| `veins` | 1 | 0–1 | strength; 0 turns veins off |
| `veinspacing` | 2.5 | 1–6 | distance between veins |
| `veinwidth` | 0.06 | 0.02–0.15 | typical half-width; it varies from 0.4 to 2 times this |
| `veinwarp` | 1.8 | 0–3 | how far veins wander; 0 gives straight bands |
| `veinslope` | 0.12 | -0.3–0.3 | groove depth in the shading; negative raises a ridge, 0 is flat |
| `veincolor` | 0.68 0.69 0.71 | | colour at a vein's centre |

### Slivers

| Parameter | Default | Try | What it does |
|---|---|---|---|
| `slivers` | 0 | 0.05–0.2 | share of cells holding a sliver; 0 turns slivers off |
| `slivercell` | 0.15 | 0.1–0.3 | cell size; smaller packs more slivers |
| `sliverlmin` | 0.025 | 0.02–0.08 | shortest length |
| `sliverlmax` | 0.07 | up to 2 × `slivercell` | longest length |
| `sliveralpha` | 2 | 1–4 | higher makes long slivers rarer |
| `sliverwidth` | 0.004 | 0.004–0.01 | typical half-width |
| `sliveraspect` | 0 | 5–10 | least length-to-half-width ratio; 0 sets no limit |
| `sliverslope` | 0 | 0.2–0.5 | groove depth; near 1 the sliver seems to float |
| `sliverpale` | 0.8 | 0.3–0.8 | how far it whitens toward `dingalbedo` |
| `sliverks` | 0.3 | 0.05–0.3 | shine inside the sliver |
| `sliverrough` | 0.15 | 0.15–0.4 | roughness inside the sliver |

### Dings

`dings` scatters chips. The shape parameters below it also shape the mark.

| Parameter | Default | Try | What it does |
|---|---|---|---|
| `dings` | 0 | 0.05–0.4 | share of cells holding a chip; 0 turns dings off |
| `dingcell` | 0.25 | 0.15–0.5 | cell size; smaller packs more chips |
| `dingrmin` | 0.012 | 0.008–0.02 | smallest radius |
| `dingrmax` | 0.05 | up to `dingcell` | largest radius; your main size control |
| `dingalpha` | 2 | 1–4 | higher makes large chips rarer |
| `dingaspect` | 2 | 1–3 | greatest elongation; 1 is round |
| `dingslope` | 0.9 | 0.3–0.9 | wall depth; high values read as dark pits |
| `dingpow` | 1 | 1–2 | wall profile; higher flattens the floor |
| `dingrim` | 0.8 | 0.6–0.95 | where the edge starts to fade, as a share of the radius |
| `dingjag` | 0 | 0–0.5 | raggedness of the edge |
| `dingpale` | 0.5 | 0.3–0.6 | how far it whitens toward `dingalbedo` |
| `dingalbedo` | 0.99 | 0.9–0.99 | whiteness of fresh stone, for dings and slivers |
| `dingocc` | 0.25 | 0–0.3 | shadow on the chip's floor |

### Mark

| Parameter | Default | Try | What it does |
|---|---|---|---|
| `markx`, `marky`, `markz` | 0 | | centre in object space |
| `markr` | 0 | 0.01–0.05 | radius; 0 turns the mark off |

### Curvature

The shader estimates curvature from the angle between the smooth and facet normals. The estimate
depends on the mesh: on this 540,000-triangle statue it shows the facets, so keep the strengths low.

| Parameter | Default | Try | What it does |
|---|---|---|---|
| `curverough` | 0 | 0–0.3 | roughness added on curves |
| `curvedark` | 0 | 0–0.2 | share of brightness removed on curves |
| `curvemin` | 0.08 | 0.02–0.1 | angle in radians where the effect starts |
| `curvemax` | 0.35 | 0.15–0.4 | angle where it reaches full strength |

### Inspection

| Parameter | Default | What it does |
|---|---|---|
| `showmask` | 0 | 1 shows dings red, slivers green and veins blue; 2 shows position; 3 shows curvature |
| `lo` | -3 15 -3 | with `showmask` 2, the position drawn black |
| `span` | 6 | with `showmask` 2, the distance from black to full colour |

To place the mark, render with `"float showmask" [2]` and read the colour at the spot; the position
is `lo + colour × span`. To count or compare features, use the scripts in
`prototypes/marble-wear/`.

# lace

`lace` is a gman surface shader for knitted lace. Threads are opaque and the holes between them are
clear, so what lies behind shows through and the lace casts its own pattern as a shadow. It draws in
`"st"`, counted in net cells, as `tools/lace.py` writes it: below 1000 `t` is the field of the cloth,
from 1000 the edging, from 2000 the waistband. `Color` is the thread.

| Parameter | Default | Sets |
|---|---|---|
| `float pattern` | 2 | 1 garden, 2 gaze, 3 chantilly |
| `float mesh` | 0.35 | Size of a hole in the net, in cells |
| `float thread` | 0.022 | Half the width of a net thread, in cells |
| `float clear` | 0 | Keeps large motifs this many cells from the centre of the field, which leaves her face clear under the veil |
| `float scale` | 1 | Net cells in one unit of `"st"`; for `st` that is not counted in cells |
| `color accent` | 0.50 0.62 0.38 | The leaves and some cords; old lace green unless set |
| `Ka`, `Kd`, `float Kt` | 0.5, 0.75, 0.22 | Ambient, reflected and transmitted light |
