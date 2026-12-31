# Build from source without relying on an installed ly. package.sh stages the
# manager with its matching compiler and standard library for offline use.
SHELL := /bin/bash
.PHONY: all spin

all:
	@set -eu; \
	mkdir -p build; \
	stage=$$(mktemp -d build/.ly-make.XXXXXXXX); \
	trap 'rm -rf "$$stage"' EXIT; \
	bash package.sh ../lyric ../lyric-libs/lyric-json ../lyric-libs/lyric-utf8 "$$stage/package"; \
	tar -xzf "$$stage/package/lyric-macos-arm64.tar.gz" -C "$$stage"; \
	test -x "$$stage/lyric/ly" && test -x "$$stage/lyric/lyric" || exit 1; \
	test -d "$$stage/lyric/stdlib"; \
	touch "$$stage/lyric/.ly-make"; \
	if [[ -e build/current || -L build/current ]]; then \
	    [[ ! -L build/current && -f build/current/.ly-make ]] || { echo 'Refusing to replace unmanaged build/current' >&2; exit 1; }; \
	    mv build/current "$$stage/previous"; \
	fi; \
	if ! mv "$$stage/lyric" build/current; then \
	    trap - EXIT; echo "Build not published; staging retained at $$stage" >&2; exit 1; \
	fi; \
	printf 'export LY="%s/build/current/ly"\n' "$$PWD"

# Execute the example in the book, not a separately maintained copy.
spin: all
	@set -eo pipefail; \
	awk '/^## Take it for a Spin$$/ { spin=1 } spin && /^```bash$$/ { code=1; next } code && /^```$$/ { done=1; exit } code { print } END { if (!done) exit 1 }' book/08-collections.md | \
	    LY="$$PWD/build/current/ly" /bin/bash
