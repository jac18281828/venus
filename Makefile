# Venus render project. Run every target from this directory: the RIBs name archives relative to
# themselves and the render script writes under renders/ and build/.
#   make shot=full                 render shots/full into the next renders/full/full_vNNN.png
#   make all                       render every shot
#   RENDERER=gmanzbuffer make shot=full   pick a renderer (default gmanraytracer)
#   make bench shot=full           render the shot with each renderer and print both times
#   make anim=turntable            render anims/turntable with gstudio into the next
#                                  renders/turntable/turntable_vNNN.mp4
#   make shader                    build the marblescar shader into build/cmake
#   GMAN_PREFIX=/prefix make shader   override the gman install CMake searches
GMAN ?= gman
GSTUDIO ?= gstudio
CMAKE ?= cmake
GMAN_PATH := $(shell command -v $(GMAN))
GMAN_PREFIX ?= $(abspath $(dir $(GMAN_PATH))..)
SHADER := build/cmake/libmarblescar.so
RENDERER ?= gmanraytracer
FORMAT ?= png
SHOTS := $(notdir $(wildcard shots/*))

.DEFAULT_GOAL := $(if $(anim),anim,render)
.PHONY: render anim all bench clean shader
shader: $(SHADER)

$(SHADER): shaders/marblescar.cpp CMakeLists.txt
	$(CMAKE) -S . -B build/cmake -DCMAKE_PREFIX_PATH=$(GMAN_PREFIX)
	$(CMAKE) --build build/cmake --parallel

render: $(SHADER)
	@test -n "$(shot)" || { echo "usage: make shot=<$(SHOTS)>"; exit 1; }
	GMAN=$(GMAN) tools/render.sh $(shot) $(RENDERER) $(FORMAT)

anim: $(SHADER)
	@test -n "$(anim)" || { echo "usage: make anim=<name>"; exit 1; }
	GMAN=$(GMAN) RENDERER=$(RENDERER) $(GSTUDIO) render $(anim)

all: $(SHADER)
	@for s in $(SHOTS); do GMAN=$(GMAN) tools/render.sh $$s $(RENDERER) $(FORMAT) || exit 1; done

bench: $(SHADER)
	@test -n "$(shot)" || { echo "usage: make bench shot=<$(SHOTS)>"; exit 1; }
	@for r in gmanzbuffer gmanraytracer; do GMAN=$(GMAN) tools/render.sh $(shot) $$r $(FORMAT) || exit 1; done

clean:
	rm -rf build
