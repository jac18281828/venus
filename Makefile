# Venus render project. Run every target from this directory: the RIBs name archives relative to
# themselves and the render script writes under renders/ and build/.
#   make shot=full                 render shots/full into the next renders/full/full_vNNN.png
#   make all                       render every shot
#   make check                     render every shot small, into build/check/, to look over
#   RENDERER=gmanzbuffer make shot=full   pick a renderer (default gmanraytracer)
#   make bench shot=full           render the shot with each renderer and print both times
#   make anim=turntable            render anims/turntable with gstudio into the next
#                                  renders/turntable/turntable_vNNN.mp4
GMAN ?= gman
GSTUDIO ?= gstudio
RENDERER ?= gmanraytracer
FORMAT ?= png
SHOTS := $(notdir $(wildcard shots/*))

.DEFAULT_GOAL := $(if $(anim),anim,render)
.PHONY: render anim all check bench clean
render:
	@test -n "$(shot)" || { echo "usage: make shot=<$(SHOTS)>"; exit 1; }
	GMAN=$(GMAN) tools/render.sh $(shot) $(RENDERER) $(FORMAT)

anim:
	@test -n "$(anim)" || { echo "usage: make anim=<name>"; exit 1; }
	GMAN=$(GMAN) RENDERER=$(RENDERER) $(GSTUDIO) render $(anim)

all:
	@for s in $(SHOTS); do GMAN=$(GMAN) tools/render.sh $$s $(RENDERER) $(FORMAT) || exit 1; done

check:
	GMAN=$(GMAN) RENDERER=$(RENDERER) tools/check.sh $(shot)

bench:
	@test -n "$(shot)" || { echo "usage: make bench shot=<$(SHOTS)>"; exit 1; }
	@for r in gmanzbuffer gmanraytracer; do GMAN=$(GMAN) tools/render.sh $(shot) $$r $(FORMAT) || exit 1; done

clean:
	rm -rf build
