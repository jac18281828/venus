# The GMAN Venus

A RenderMan project for the Birth of Venus, rendered with
[gman](https://github.com/jac18281828/gman). This example shows slow z-buffer
performance for a dense triangle mesh.  Gman's `gmanzbuffer` renders this
three times slower than it does with `gmanraytracer`.

![Venus in her red sundress on the plinth, path traced with gman](docs/full.png)

The `full` shot under the lark rig, path traced by `gmanpathtracer` in gman 1.10.3 at 256 paths a
subpixel, 1024 a pixel, at 3200 x 4000 and scaled down here. It took 2249 seconds on the 96 cores
of an AWS c8a.24xlarge.

## Render

Run every command from this directory, with gman 1.10.0 or later on `PATH`. The Python tools run
under `uv`, which installs what `pyproject.toml` and `uv.lock` name.

```sh
make shot=full                            # next renders/full/full_vNNN.png
make shot=gallery                         # three statues
make shot=head                            # the bare statue's head and shoulders
RENDERER=gmanpathtracer make shot=full   # the full shot at its best, path traced: about 5 minutes
make bench shot=zbench                    # both renderers, one after the other; each prints its seconds
RENDERER=gmanzbuffer make shot=full       # gmanraytracer by default
GMAN=/path/to/gman make shot=full         # gman on PATH by default
make all                                  # every shot
make check                                # every shot, small and quick, in build/check/
make anim=turntable                       # next renders/turntable/turntable_vNNN.mp4
```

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

gman 1.8.0, Apple M5 Max, seconds from `make bench`. Each statue is 900,000 triangles. These
times are from when her dress was 57,600 triangles; it is now a subdivision mesh of 14,400 quads:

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

## Layout

| Path | Holds |
|---|---|
| `assets/venus/venus.rib` | The asset's entry: the statue and one outfit on the plinth, two-sided |
| `assets/venus/outfits/` | What she wears, one file an outfit: `default` (the sundress, a `gaze` overskirt and a draped `garden` veil), `straight` (the same, its veil hanging plumb), `sundress` (alone), and `garden`, `gaze`, `chantilly` (both garments in one lace) |
| `assets/venus/plinth.rib` | A 10 x 1.5 x 10 box |
| `assets/venus/backdrop.rib` | The tan floor and wall behind `full` and `gallery` |
| `assets/venus/lookdev/statue.rib` | The statue's material, bound to its geometry |
| `assets/venus/lookdev/dress.rib` | The sundress: deep red, 85% opaque, bound to its geometry |
| `assets/venus/geo/statue.rib` | One `PointsPolygons` of 540,000 triangles with `"P"` and vertex `"N"`, 24 MB |
| `assets/venus/geo/dress.rib` | One Catmull-Clark `SubdivisionMesh` of 14,400 quads with `"P"`, 0.7 MB |
| `assets/venus/lookdev/overskirt_<lace>.rib`, `veil_<lace>.rib`, `veil_draped.rib` | One lace garment each: its lace, bound to its geometry |
| `assets/venus/geo/overskirt.rib`, `veil.rib`, `veil_draped.rib` | The lace garments as Catmull-Clark `SubdivisionMesh`es with `"P"` and `"st"`, about 1 MB each |
| `lights/studio.rib` | The studio rig, for `gallery`, `head`, `zbench` and `turntable` |
| `lights/dramatic.rib` | The dramatic rig, a key and a backlight, for the wallpaper animations |
| `lights/lark.rib` | The dramatic rig plus a warm area light at the camera and a hair rim, for `full` |
| `shaders/` | `marbleworn`, the statue's worn marble, and `lace`, the knitted lace, built by `make` into `build/shaders/`; its `README.md` lists the parameters |
| `prototypes/marble-wear/` | Scripts that measure the wear marks in a render |
| `shots/<shot>/shot.rib` | Camera, format, samples and what the shot reads |
| `anims/<name>/` | An animation for gstudio: `shot.ribt`, a shot template, and `anim.json`, its channels |
| `gstudio.json` | The render command gstudio runs for each frame of an animation |
| `tools/` | `render.sh`, `check.sh` (every shot, small), `frame.sh` (one gstudio frame), `stl2rib.py` (the one-time import), `verify.py` (checks it against the scan), `dress.py` (cuts the dress to the statue), `lace.py` (cuts the overskirt and veil), `drape.py` (lets the veil fall in folds) |
| `tests/` | `unittest` suites: `uv run python -I -m unittest discover -s tests -v` |
| `pyproject.toml`, `uv.lock` | The Python tools' dependencies, and their pinned versions |
| `AGENTS.md` | The project's facts, workflow and completion gates |
| `docs/full.png` | A 640 x 800 copy of a path-traced `full` render, shown at the top of this file |
| `build/`, `renders/` | Generated; not tracked |

## Conventions

- Axes are RenderMan camera space: x right, y up, z away from the camera. The statue is 20 units
  tall and stands on y 0, centred on x and z; `venus.rib` lifts it onto the plinth at y 1.5.
- `geo/` is the master and `make` never generates it. `tools/stl2rib.py` records the import: it
  welds the scan's 3.9M triangles and thins them to 540,000 triangles on 269,978 of the scan's own
  vertices, unmoved. Triangles follow the change in curvature. meshoptimizer collapses
  edges by their cost in shape and in shading, so calm skin takes large triangles; wherever a scan
  facet turns more than 8 degrees from the smooth normal, as along the hairline, lids, lips and
  ears, every scan vertex stays, with nearly all the triangles among them. Stretched triangles then
  have their edges flipped, since a long thin triangle that leans from the surface shows as a dark
  streak.
- The statue has one smooth `"N"` per vertex, solved so that shading across every triangle matches
  the scan's smooth shading. Splitting normals at creases looks sharper in numbers and worse in
  pictures: the scan is a grid of cells, and the split shades each cell along a crease flat, as a row
  of teeth.
- `tools/verify.py` holds an import to the scan, prints each measure beside its limit and exits 1
  when any fails. The surface must be closed, wound one way and unpinched, with the scan's one piece
  and Euler characteristic, -22, so it has no hole. Its vertices must be the scan's own, and it is
  measured both ways, so nothing the scan lacks can stand out from it. Its shape, its shading on
  calm skin and in carving, its worst half-unit cell, its stray shading and its slivers each have a
  limit. A third argument writes a drop-in `statue.rib` that paints the triangles behind a mark or a
  large error red. `geo/statue.rib` passes:

| Measure against the scan | `geo/statue.rib` | Limit |
|---|---|---|
| Distance from the scan, 99% within | 0.0025 | 0.004 |
| Shading on calm skin, 90% within | 0.98° | 1.2° |
| Shading in carving, 90% within | 1.81° | 2.5° |
| Shading in the worst cell, 95% within | 2.96° | 4.5° |
| Triangles that are slivers | 0.05% | 0.1% |

- `tests/test_import.py` checks what it can without the scan: every edge of `geo/statue.rib` in
  exactly two triangles, no triangle twice, Euler characteristic -22, and an upper arm that bends no
  more than 1.3 times as sharply from vertex to vertex as the scan's, for the length of its edges.
- The scan has a thin raised line where each upper arm meets the chest, and the forearm rests on a
  fold of drapery at the waist; a 3M-triangle import of the source shows both, with no flaps between
  them, so `geo/statue.rib` keeps the line and the fold.
- `geo/dress.rib` is also a master. `tools/dress.py` records its cut: it splits the skin around the
  bodice into torso, arms and hair along the creases where they meet and, where an arm joins the
  body with no crease between, as at the flanks and shoulders, by the nearer seed, a path up or
  down the figure counting for less than one around it. It finds each slice's centre and skirt
  profile from points spread evenly over the marble's surface, so the cut does not depend on where
  the mesh puts its vertices. The strapless bodice follows each slice of the torso alone, 0.07 proud of the skin, and
  comes in to meet an arm flush where the arm lies over her side. Its neckline is a sweetheart cut, one
  pattern mirrored about her midline: a plunge between rounded cups that ride a little above each
  breast, sides that drop to end at the armpits with the arms outside the dress, and a straight
  back. Each cup is fitted to its breast, since her pose holds one higher than the other. It flares
  an A-line skirt from the waist to a wavy hem that drifts toward -x, the way the hair blows. Where the
  wave hangs longest the hem is trimmed to one smooth curve, so no point drops from it. The skirt
  follows the skin without the arms: the scan fuses her forearm to her belly, and following it
  swelled the skirt round her hands. Below the hip the skirt holds the hip's width and centre, and
  both settle into it over about a unit, so the cloth turns from the hips into the A-line with no
  crease. Each grid column's rows start at the neckline and, over the top fifth of the rows,
  blend into rows spaced from the neckline smoothed around the figure and the hem, so a step in the
  neckline stays at the top and the bodice below it keeps no fold or grain. Behind her legs
  the statue's own marble drapery rises above that hem, so the hem lifts over it in a short notch,
  and the skirt eases out by a few hundredths wherever else carving below the hip would pass through
  the cloth: nothing below the hip pokes through the dress. It never edits
  the statue. `tests/dress_edges.txt` holds the cut's neckline and hem heights, and a re-cut that
  moves either by more than 0.05 fails the tests.
  The dress is a subdivision mesh, 60 rows of 240 quads. The cut is designed as a grid of points and
  the mesh's vertices are solved so that the smooth surface passes through every second row of it;
  between those rows it stays within 0.05 of the design. The neckline and hem keep their designed
  heights. The statue stays triangles: it is a scan, already denser than subdivision would help.
  Regenerate with `uv run python -I tools/dress.py assets/venus/geo/statue.rib assets/venus/geo/dress.rib`.
  To undress her, comment out the outfit line in `venus.rib`.
- To change what she wears, point the outfit line in `venus.rib` at another file in `outfits/`. Each
  garment is its own attribute block, so an outfit can drop a line or mix laces, such as
  `overskirt_gaze` with `veil_garden` in `straight`. The laces: `gaze`, needle lace with corded
  garlands and dots, the sheerest; `garden`, a bold open net with large flowers; and `chantilly`,
  shaded flowers with an eyelash fringe.
- `geo/overskirt.rib` and `geo/veil.rib` are masters that `tools/lace.py` cuts from the dress and the
  statue. The overskirt floats off the dress from the waist and stops short of its hem. The veil hangs
  from her crown, plumb past her face, to her collarbone in front and below her shoulders behind.
  Cut them again after the dress or the statue changes:
  `uv run python -I tools/lace.py assets/venus/geo/statue.rib assets/venus/geo/dress.rib assets/venus/geo/overskirt.rib assets/venus/geo/veil.rib`.
- `geo/veil_draped.rib` is the veil settled under gravity by `tools/drape.py`: it slopes from her crown
  to the tips of her blown hair and falls from there in folds, and hangs undisturbed before her face.
  `default` wears it; `straight` wears `geo/veil.rib`, which suits views from the front alone. Cut it
  again, in about a minute, with
  `uv run python -I tools/drape.py assets/venus/geo/statue.rib assets/venus/geo/veil_draped.rib`.
- Portrait formats (taller than wide) scaled the picture wrongly before gman 1.7.2: in 1.5.0 a
  sphere that fills 40 x 39 px at 200 x 200 and at 400 x 200 shrinks to 40 x 11 px at 200 x 400.
  In 1.7.2 a sphere fills 20 x 20 px in all three formats, and `full` is a 1600 x 2000 portrait.
- `full` and `gallery` resolve their samples with a 4 x 4 Catmull-Rom filter, sharper than gman's
  default 2 x 2 Gaussian, at about 2 s more to the z-buffer and 1 s more to the ray tracer.
  `head` and `zbench` keep the default, so `zbench` still measures the bare renderers.
- A new shot is a directory under `shots/` with a `shot.rib` that has no `Display`.

Re-import with
`uv run python -I tools/stl2rib.py <scan>.stl assets/venus/geo`;
a different triangle count is the third argument. It takes about 40 seconds, and two runs write the
same bytes. Check it with
`uv run python -I tools/verify.py <scan>.stl assets/venus/geo/statue.rib [overlay.rib]`;
it takes about 45 seconds.

## Credit

The statue is the public domain scan `jayden-christies-bastiani.stl`, a binary STL of 3,894,602
triangles, 195 MB, not stored here.

- sha256: `96dcb2489ef05baba542ab555603ec1187e300abae567bf649268cb45948cce1`

The dress and the scene are generated here; the scene and tools are MIT.
