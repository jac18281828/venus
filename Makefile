# Venus render project. Run every target from this directory: the RIBs name archives relative to
# themselves and the render script writes under renders/ and build/.
#   make shot=full                 render shots/full into the next renders/full/full_vNNN.png
#   make all                       render every shot
#   make check                     render every shot small, into build/check/, to look over
#   make shaders                   build the project's shaders into build/shaders
#   RENDERER=gmanzbuffer make shot=full   pick a renderer (default gmanraytracer)
#   make bench shot=full           render the shot with each renderer and print both times
#   make anim=turntable            render anims/turntable with gstudio into the next
#                                  renders/turntable/turntable_vNNN.mp4
GMAN ?= gman
GSTUDIO ?= gstudio
RENDERER ?= gmanraytracer
FORMAT ?= png
SHOTS := $(notdir $(wildcard shots/*))
GMAN_PREFIX ?= $(abspath $(dir $(shell command -v $(GMAN)))..)
SHADERLIB := build/shaders/libmarbleworn.so
SHADERPATH := $(CURDIR)/build/shaders

.DEFAULT_GOAL := $(if $(anim),anim,render)
.PHONY: render anim all check bench clean shaders
shaders: $(SHADERLIB)

$(SHADERLIB): shaders/CMakeLists.txt shaders/marbleworn.cpp
	cmake -S shaders -B build/shaders -DCMAKE_PREFIX_PATH=$(GMAN_PREFIX) -G "Unix Makefiles" > /dev/null
	cmake --build build/shaders

render: shaders
	@test -n "$(shot)" || { echo "usage: make shot=<$(SHOTS)>"; exit 1; }
	GMAN=$(GMAN) tools/render.sh $(shot) $(RENDERER) $(FORMAT)

anim: shaders
	@test -n "$(anim)" || { echo "usage: make anim=<name>"; exit 1; }
	DYLD_LIBRARY_PATH=$(SHADERPATH) LD_LIBRARY_PATH=$(SHADERPATH) GMAN=$(GMAN) RENDERER=$(RENDERER) \
		$(GSTUDIO) render $(anim)

all: shaders
	@for s in $(SHOTS); do GMAN=$(GMAN) tools/render.sh $$s $(RENDERER) $(FORMAT) || exit 1; done

check: shaders
	GMAN=$(GMAN) RENDERER=$(RENDERER) tools/check.sh $(shot)

bench: shaders
	@test -n "$(shot)" || { echo "usage: make bench shot=<$(SHOTS)>"; exit 1; }
	@for r in gmanzbuffer gmanraytracer; do GMAN=$(GMAN) tools/render.sh $(shot) $$r $(FORMAT) || exit 1; done

clean:
	rm -rf build
