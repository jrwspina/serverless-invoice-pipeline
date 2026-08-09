FUNCS := ingest process api

build: $(addprefix build/,$(FUNCS))

build/%: src/%/handler.py
	rm -rf $@
	mkdir -p $@
	cp src/$*/handler.py $@/

clean:
	rm -rf build dist

.PHONY: build clean