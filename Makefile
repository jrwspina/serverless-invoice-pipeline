FUNCS := ingest process api

build: $(addprefix build/,$(FUNCS))

build/%:
	rm -rf $@
	mkdir -p $@
	cp src/$*/handler.py $@/

clean:
	rm -rf build dist

.PHONY: build clean