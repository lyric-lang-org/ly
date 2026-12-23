# ly — the Lyric package manager

`ly build -o OUTPUT` builds a local Lyric application from `lyric.json` in
the current directory. This development prototype uses local source trees,
not pinned releases. It does not download dependencies or run manifest hooks.

## Bootstrap and check

Use an absolute `LYRIC` path to a compiler supporting `--bind FROM NAME TO`
and `--emit-c --header-out FILE` with its adjacent `stdlib`. Set `JSON` and `UTF8` to the absolute
source directories `lyric-json/json` and `lyric-utf8/utf8` respectively.
This example assumes `ly` and `lyric-libs` are siblings. Adjust `libs` for
other layouts; neither tool searches that directory. From `ly` on macOS,
choose an output directory that does not exist:

```sh
export LYRIC
libs="$(cd ../lyric-libs && pwd)"
JSON="$libs/lyric-json/json"
UTF8="$libs/lyric-utf8/utf8"
bash build.sh "$LYRIC" "$JSON" "$UTF8" build
python3 -B graders/run.py "$LYRIC" "$JSON" "$UTF8"
python3 -B graders/build.py "$PWD/build/ly" "$LYRIC" "$JSON" "$UTF8"
```

The bootstrap uses a C compiler, not an installed `ly`. The second grader
creates temporary manifests, builds the JSON summary example, and runs it.

## Local manifests

For `app` beside `lyric-libs`, with both libraries inside `lyric-libs`, put
these documents in their respective directories as `lyric.json`:

`app/lyric.json`:
```json
{"source":"src", "dependencies":{"json":"../lyric-libs/lyric-json"}}
```

`lyric-libs/lyric-json/lyric.json`:
```json
{"source":"json", "dependencies":{"utf8":"../lyric-utf8"}}
```

`lyric-libs/lyric-utf8/lyric.json`:
```json
{"source":"utf8"}
```

Put the application in `app/src/`. From `app/`, with `LYRIC` exported, run
`/absolute/path/to/build/ly build -o summary`. Choose an output path you
intend the compiler to write. Run the executable separately.

A dependency names a **project directory**, not its source directory.
Relative paths start at the declaring manifest. Each project supplies its
own import names. For the example above, `ly` passes the absolute equivalents
of `--bind src json ../lyric-libs/lyric-json/json` and
`--bind ../lyric-libs/lyric-json/json utf8 ../lyric-libs/lyric-utf8/utf8` from `app/`.
If the app also uses UTF-8 directly, add `"unicode":
"../lyric-libs/lyric-utf8"` to its dependencies. Both names select the same source
root without changing its declared package. Two different projects may not
claim the same source root.

`ly` refuses an application `lyric.lock` rather than ignoring it. Reproducible
selection, distribution, `run` and `test` are not implemented. See the
[project guidance](GUIDANCE.md) for the longer-term design.
