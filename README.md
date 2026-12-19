# The GMAN Venus

A RenderMan project for the Birth of Venus, rendered with
[gman](https://github.com/jac18281828/gman). This example shows slow z-buffer
performance for a dense triangle mesh.  Gman's `gmanzbuffer` renders this
three times slower than it does with `gmanraytracer`.

![Venus in her red sundress on the plinth, path traced with gman](docs/full.png)

The `full` shot under the lark rig, path traced by `gmanpathtracer` at 64 samples a subpixel: 5 m
23 s on an Apple M3 Max, gman built from main after the area light fix of issue #96.

## Render

Run every command from this directory.

```sh
make shot=full                            # next renders/full/full_vNNN.png
make shot=gallery                         # three statues
make shot=head                            # the bare statue's head and shoulders
RENDERER=gmanpathtracer make shot=full   # the full shot at its best, path traced: about 5 minutes
make bench shot=zbench                    # both renderers, one after the other; each prints its seconds
RENDERER=gmanzbuffer make shot=full       # gmanraytracer by default
GMAN=/path/to/gman make shot=full         # gman on PATH by default
make all                                  # every shot
make anim=turntable                       # next renders/turntable/turntable_vNNN.mp4
make shader                               # build the marblescar shader; every render target does it first
```

The statue's `marblescar` shader is C++ built with CMake 3.21 or later and a C++20 compiler
against gman's installed CMake package, found beside `gman` on `PATH`; `GMAN_PREFIX=/prefix`
overrides the search. `tools/render.sh` and `tools/frame.sh` load it from `build/cmake/`.

`tools/render.sh` writes a frame RIB under `build/frames/` that names the output and reads the
shot; a render never overwrites an earlier version. The seconds include gman's parse and build, which
both renderers pay alike.

## Animation

An animation is a directory `anims/<name>/` holding `shot.ribt`, a shot template, and `anim.json`,
the frame rate, the length and the named values that move over time. The template is a `shot.rib`
written as the shots are, with no `Display`, plus the Jinja2 dialect of
[gstudio](https://github.com/jac18281828/gstudio), whose `README.md` describes the dialect, the names
a template reads and the `anim.json` shape.

`make anim=<name>` runs `gstudio render <name>` from this directory: one frame RIB under
`build/frames/` and one PNG under `renders/<name>/frames/` per frame, then the next
`renders/<name>/<name>_vNNN.mp4`. `gstudio.json` names the render command, `tools/frame.sh`, which
adds the `Display` and runs gman on one frame; it declares `RENDERER` (`gmanraytracer` by default)
as the parameter an environment variable of that name replaces. `GSTUDIO=<command>` names the
command (`gstudio` by default, installed with `uv tool install --editable <gstudio checkout>`);
`GMAN` passes through.
A frame whose RIB and PNG are unchanged is skipped, so a rerun renders only what changed. A change
under `assets/` or `lights/` is not seen: delete `renders/<name>/frames/` after one.

`anims/whirl` is eight frames, one every 45 degrees, under `lights/dramatic.rib` at 960 x 1080: the
tiles of a 3840 x 2160 wallpaper, four across and two down. `anims/mosaic` and `anims/mosaic_hero`
render the same view as sixteen small frames and the large front and back for a mosaic wallpaper.

`anims/carousel` is whirl's view under the same rig at 1920 x 1080: the statue turns once about y
in 5 seconds, 120 frames at 24 fps from 0 to 357 degrees. About 7 minutes with `gmanraytracer`.

`anims/turntable` is the studio, head to plinth, at 1080 x 1080: the statue, her dress and the
plinth turn once about y in 5 seconds, 120 frames at 24 fps from 0 to 357 degrees, so the loop
repeats no frame. She starts facing the camera; the backdrop and the lights stay still.

## Timings

gman 1.8.0, Apple M5 Max, seconds from `make bench`. Each statue is 900,000 triangles and her dress
adds 57,600:

| Shot | Frame | Samples | Triangles | Backdrop | `gmanzbuffer` | `gmanraytracer` |
|---|---|---|---|---|---|---|
| `full` | 1600 x 2000 | 2 x 2 | 958k | tan wall and floor | 8 | 22 |
| `gallery` | 2000 x 2000 | 2 x 2 | 2.9M | tan wall and floor | 12 | 9 |
| `zbench` | 2400 x 2400 | 1 x 1 | 900k | none: the bare statue | 6 | 2 |

`zbench` is the shot that shows the gap: the bare statue, with no plinth, dress or backdrop. The
dress and the tan wall and floor cost the ray tracer far more than the z-buffer.

What moves the gap, measured on the bare statue at 1000 x 1000 with the parse and build time
subtracted (a 16 px render of the same file):

- The z-buffer's render time follows the frame's pixels, about 1.3 s per million, whatever the
  triangle count: 100k, 400k and 1.5M triangles cost it 1.4, 1.7 and 2.1 s.
- The ray tracer's follows samples: 0.4 s at 1 x 1, 0.6 s at 2 x 2, 1.3 s at 4 x 4. The
  z-buffer's moves from 1.4 s to 2.0 s over the same range.
- The shader changes neither: `plastic`, `matte` and a textured `paintedplastic` tie within noise.
- gman's z-buffer ignores area lights, so the studio rig is distant lights that both renderers
  light alike. The ray tracer also casts shadows; the z-buffer does not.

## Marble

Old marble is never perfectly smooth: handling, weather and birds leave it a few small white scars.
`marblescar` is `plastic` plus those scars: sparse ellipses, from a dot to a short oval, paler and
more matte than the polish, each set a little into the stone. They gather where carving stands out
and faces up and front, the top of an arm, a shoulder or a curl, and leave nearly flat stone, the
chest and the back, bare. Each scar has a fixed place on the statue, so it turns with her in every
shot and animation.

The shader places them in the statue's own frame from its `"st"`, which carries her horizontal
direction from the y axis and how far each vertex stands out of its surroundings (see
Conventions). gman gives a shader only camera and world space, so the shader takes the statue's
axis to be the world's y axis, as every shot and animation places her. A statue moved off that
axis, as `gallery`'s side statues are, still holds its scars still, about a quarter more of them.

Its parameters, after `plastic`'s, with their defaults:

| Parameter | Default | Sets |
|---|---|---|
| `density` | 1.8 | how many scars: twice the value doubles them |
| `rmin`, `rmax`, `alpha` | 0.009, 0.03, 3 | the smallest and largest radius, and how rare the large ones are |
| `elong` | 1.5 | how far the larger scars stretch into ovals |
| `curvelo`, `curvehi` | 0.3, 0.55 | the convexity below which no scar falls, and above which scars fall freely |
| `front`, `frontbias` | (0, 1, -0.25), 0.95 | the facing scars prefer, and how strongly |
| `cluster`, `clusterscale` | 0.85, 0.8 | how much scars gather in patches, and the patch size |
| `scarcolor`, `scarkd`, `scarks`, `scarrough` | white, 0.95, 0.03, 0.5 | the scar's colour, diffuse, specular and roughness |
| `depth`, `wobble` | 0.08, 0.35 | how deep a scar dips, and how ragged its edge |
| `cell` | 0.3 | the spacing of the grid the scars are scattered on |
| `showweight` | 0 | 1 shades the statue by where scars may fall, for tuning |

A custom parameter needs its type inline: `"float density" [3]`, `"color front" [0 1 0]`.

## Layout

| Path | Holds |
|---|---|
| `assets/venus/venus.rib` | The asset's entry: the statue and her dress on the plinth, two-sided |
| `assets/venus/plinth.rib` | A 10 x 1.5 x 10 box |
| `assets/venus/backdrop.rib` | The tan floor and wall behind `full` and `gallery` |
| `assets/venus/lookdev/statue.rib` | The statue's material, `marblescar`, bound to its geometry |
| `assets/venus/lookdev/dress.rib` | The sundress: burnt orange, 85% opaque, bound to its geometry |
| `assets/venus/geo/statue.rib` | One `PointsPolygons` of 900,000 triangles with `"P"`, vertex `"N"` and `"st"`, 47 MB |
| `assets/venus/geo/dress.rib` | One `PointsPolygons` of triangles with `"P"` and vertex `"N"` |
| `shaders/marblescar.cpp`, `CMakeLists.txt` | The statue's shader and its build |
| `lights/studio.rib` | The studio rig, for `gallery`, `head`, `zbench` and `turntable` |
| `lights/dramatic.rib` | The dramatic rig, a key and a backlight, for the wallpaper animations |
| `lights/lark.rib` | The dramatic rig plus a warm area light at the camera and a hair rim, for `full` |
| `shots/<shot>/shot.rib` | Camera, format, samples and what the shot reads |
| `anims/<name>/` | An animation for gstudio: `shot.ribt`, a shot template, and `anim.json`, its channels |
| `gstudio.json` | The render command gstudio runs for each frame of an animation |
| `tools/` | `render.sh`, `frame.sh` (one gstudio frame), `stl2rib.py` (the one-time import), `verify.py` (checks it against the scan), `dress.py` (cuts the dress to the statue) |
| `tests/` | `unittest` suites: `uv run --no-project --with numpy --with pyfqmr==0.5.0 python -I -m unittest discover -s tests -v` |
| `AGENTS.md` | The project's facts, workflow and completion gates |
| `docs/full.png` | A 640 x 800 copy of a path-traced `full` render, shown at the top of this file |
| `build/`, `renders/` | Generated; not tracked. `build/cmake/` holds the built shader |

## Conventions

- Axes are RenderMan camera space: x right, y up, z away from the camera. The statue is 20 units
  tall and stands on y 0, centred on x and z; `venus.rib` lifts it onto the plinth at y 1.5.
- `geo/` is the master and `make` never generates it. `tools/stl2rib.py` records the import: it
  welds the scan's 3.9M triangles, then decimates by edge collapse, with pyfqmr 0.5.0, to 900,000
  triangles and 449,978 vertices (`aggressiveness=5`, borders preserved). Collapsing edges keeps the
  surface connected: the statue has no boundary and no non-manifold edge, and its Euler
  characteristic is the scan's, -22. The earlier import clustered vertices by cell, which ignores
  connectivity: it tore and folded the surface, left 11,093 boundary and 10,249 non-manifold edges,
  and the ray tracer caught the folds, and the second sheets of triangles under them, as one- and
  two-pixel dark specks on lit skin. Normals come from the scan, not the decimated facets: each scan
  vertex goes to its nearest output vertex, and an output vertex takes the normalised sum of the
  scan normals sent to it, or its nearest scan vertex's normal when none were. A vertex's `"st"` is
  its horizontal direction from the y axis, `(x, z) / r`, scaled by 0.1 plus its convexity: how far
  it stands out of a Gaussian-weighted neighbourhood 0.6 units across, along its normal, divided by
  the statue's 75th percentile and clipped to [0, 1] at twice it. `marblescar` reads both halves.
  An import must meet these numbers, which `tests/test_import.py` checks on `geo/statue.rib`: every
  edge in exactly two triangles, no triangle twice, Euler characteristic -22, and a median umbrella
  height on the upper arm of at most 0.00068, five times the scan's 0.000136; the import measures
  0.000524 and the clustering import measured 0.00175. The umbrella height of a vertex is its
  distance from the mean of its neighbours, along the normal of its triangles.
- `tools/verify.py` checks an import against the scan in both directions: triangles farther than
  0.02 from the scan or turned more than 45 degrees from it, which are flaps, bridges and steps, and
  scan vertices farther than 0.03 from the mesh, which are holes. It prints the worst places and
  exits 1 past 0.05% flagged area or any hole; a third argument writes a drop-in `statue.rib` that
  paints flagged triangles red and holes blue. `geo/statue.rib` flags 0.03% of its area and has no
  hole; the clustering import flagged 0.16%, and the one before it, with finer cells set by hand for
  the head, sash and feet, 2.34% with 6,535 scan vertices uncovered.
- The scan has a thin raised line where each upper arm meets the chest, and the forearm rests on a
  fold of drapery at the waist; a 3M-triangle import of the source shows both, with no flaps between
  them, so `geo/statue.rib` keeps the line and the fold.
- `geo/dress.rib` is also a master. `tools/dress.py` records its cut: it splits the skin around the
  bodice into torso, arms and hair along the creases where they meet and, where an arm joins the
  body with no crease between, as at the flanks and shoulders, by the nearer seed, a path up or
  down the figure counting for less than one around it. It finds each slice's centre and skirt
  profile from the skin thinned to one vertex per 0.09 cell, so finely clustered skin does not pull
  them. The strapless bodice follows each slice of the torso alone, 0.07 proud of the skin, and
  comes in to meet an arm flush where the arm lies over her side. Its neckline is a sweetheart cut, one
  pattern mirrored about her midline: a plunge between rounded cups that ride a little above each
  breast, sides that drop to end at the armpits with the arms outside the dress, and a straight
  back. Each cup is fitted to its breast, since her pose holds one higher than the other. It flares
  an A-line skirt from the waist to a wavy hem that drifts toward -x, the way the hair blows. The skirt
  follows the skin without the arms: the scan fuses her forearm to her belly, and following it
  swelled the skirt round her hands. Below the hip the skirt holds the hip's width and centre, and
  both settle into it over about a unit, so the cloth turns from the hips into the A-line with no
  crease. Each grid column's rows start at the neckline and, over the top fifth of the rows,
  blend into rows spaced from the neckline smoothed around the figure and the hem, so a step in the
  neckline stays at the top and the bodice below it keeps no fold. Behind her legs
  the statue's own marble drapery rises above that hem, so the hem lifts over it in a short notch,
  and the skirt eases out by a few hundredths wherever else carving below the hip would pass through
  the cloth: nothing below the hip pokes through the dress. It never edits
  the statue. `tests/dress_edges.txt` holds the cut's neckline and hem heights, and a re-cut that
  moves either by more than 0.05 fails the tests.
  Regenerate with `python3 -I tools/dress.py assets/venus/geo/statue.rib assets/venus/geo/dress.rib`.
  To undress her, comment out the dress line in `venus.rib`.
- Portrait formats (taller than wide) scaled the picture wrongly before gman 1.7.2: in 1.5.0 a
  sphere that fills 40 x 39 px at 200 x 200 and at 400 x 200 shrinks to 40 x 11 px at 200 x 400.
  In 1.7.2 a sphere fills 20 x 20 px in all three formats, and `full` is a 1600 x 2000 portrait.
- `full` and `gallery` resolve their samples with a 4 x 4 Catmull-Rom filter, sharper than gman's
  default 2 x 2 Gaussian, at about 2 s more to the z-buffer and 1 s more to the ray tracer.
  `head` and `zbench` keep the default, so `zbench` still measures the bare renderers.
- A new shot is a directory under `shots/` with a `shot.rib` that has no `Display`.

Re-import with
`uv run --no-project --with numpy --with pyfqmr==0.5.0 python -I tools/stl2rib.py <scan>.stl assets/venus/geo 900000`;
a different triangle count is the third argument. It takes about 30 seconds, and two runs write the
same bytes. Check it with
`uv run --no-project --with numpy python -I tools/verify.py <scan>.stl assets/venus/geo/statue.rib [overlay.rib]`;
it takes about five minutes.

## Credit

The statue is the public domain scan `jayden-christies-bastiani.stl`, a binary STL of 3,894,602
triangles, 195 MB, not stored here.

- sha256: `96dcb2489ef05baba542ab555603ec1187e300abae567bf649268cb45948cce1`

The dress and the scene are generated here; the scene and tools are MIT.
