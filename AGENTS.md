# AGENTS.md

Venus, a RenderMan render project for a marble statue, rendered with
[gman](https://github.com/jac18281828/gman). It reproduces a slow z-buffer on a dense triangle
mesh. The RIB files under `assets/` are the masters; everything generated goes to `build/` or
`renders/`. POSIX only: macOS and Linux. `README.md` holds the layout, the conventions, the
timings and how to render.

## Project facts

- **Docs root:** `VENUS_ROOT="${HOME}/OneDrive/Documents/projects/venus"`. Prompts live in
  `${VENUS_ROOT}/prompts/`, executor reports in `${VENUS_ROOT}/reports/<topic>/<RUN_TS>/`, each
  review round's `REVIEW-<N>.md` beside the report it reviews. No arcs.
- **Agenda:** `~/OneDrive/Documents/org/venus.org`. The orchestrator owns it; an executor edits no
  agenda.
- **Machine:** the owner's workstation, where gman lives.
- **gman:** `gman` on `PATH`, release 1.7.2 or later, which `full`'s portrait frame needs; `GMAN=<path>` overrides it.
- **Shader:** `shaders/marblescar.cpp`, the statue's surface, built by `make shader` into
  `build/cmake/` with CMake 3.21 or later and a C++20 compiler against gman's CMake package. Every
  render target builds it first.
- **Python:** `uv run --no-project --with numpy --with pyfqmr==0.5.0 python -I`, always with `-I`.
  `pyfqmr` 0.5.0 is the statue import's only extra dependency: `tools/stl2rib.py` imports it inside
  its decimation function, and only the tests that call that function need it. Everything else needs
  only `numpy`.

## Workflow

1. Summarize current behaviour before proposing edits.
2. **Ask each time:** new dependencies, file deletions.
3. **Always ask:** any change under `assets/`, landing on `main`, tags, force operations on any
   branch but your own `agent/`.

Branches are `agent/<topic>`, rebased onto `main`; `main` only fast-forwards. Every commit is
signed (`--gpg-sign`) and carries no attribution: no `Co-Authored-By`, no `Claude-Session`, no
"Generated with". Conventional Commits, lower-case `type: subject`; bodies are flowing paragraphs
wrapped at 100 columns.

## Python

- A module docstring says what the script does and how to call it. No other comments.
- Tests use the standard library's `unittest`, never pytest. They live in `tests/test_*.py` and
  read only files in the tree, or files they wrote to a temporary directory. `tests/test_scars.py`
  also renders with gman and the built shader, and fails when either is missing.

## Completion gates

Run from the repository root; every gate passes before work is complete:

```sh
make shader
uv run --no-project --with numpy --with pyfqmr==0.5.0 python -I -m unittest discover -s tests -v
make all
git status --porcelain -- assets
```

The last prints nothing: no build or render writes a master. A change to geometry, a shot or the
render path also renders every shot it affects with `make shot=<name>`; a render that writes no
image, or an all-black frame, fails the gate. If a gate stays red after a genuine fix attempt,
stop and report the error.
