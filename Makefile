FUNCS := ingest process api

.SECONDEXPANSION:

build: $(addprefix build/,$(FUNCS))

build/%: $$(wildcard src/%/*.py)
	rm -rf $@
	mkdir -p $@
	cp src/$*/*.py $@/

clean:
	rm -rf build dist

.PHONY: build clean