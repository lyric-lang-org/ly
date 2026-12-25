# ly — the Lyric package manager

`ly` builds [Lyric](https://github.com/lyric-lang-org/lyric) programs from
editable projects and tagged snapshots in trusted local Git repositories.
It reads `lyric.json` in the current directory and follows dependencies
through their own manifests. It does not fetch hosted repositories or run
manifest hooks.

- `ly build -o OUTPUT` builds a program. The first build with Git dependencies
  records the selected commits and trees in `lyric.lock`. Later builds reuse
  those decisions even if a tag moves.
- `ly update` deliberately reselects Git dependencies without compiling.
  If a dependency fails, the previous lock stays in place.

## Bootstrap and check

On macOS, use Git, a C compiler, Python 3 and a native Lyric compiler with
`--bind FROM NAME TO` and `--emit-c --header-out FILE`. Keep its matching
`stdlib/` beside it. No installed `ly` is needed.

Place the [JSON](https://github.com/lyric-lang-org/lyric-json) and
[UTF-8](https://github.com/lyric-lang-org/lyric-utf8) repositories side by
side under `lyric-libs`, next to this repository. From the `ly` root in Bash,
set `LYRIC` to your absolute compiler path. Choose a fresh output directory.

```bash
export LYRIC=/absolute/path/to/lyric
libs="$(cd ../lyric-libs && pwd)"
JSON="$libs/lyric-json/json"
UTF8="$libs/lyric-utf8/utf8"
bash build.sh "$LYRIC" "$JSON" "$UTF8" build
LY="$PWD/build/ly"
python3 -B graders/run.py "$LYRIC" "$JSON" "$UTF8" "$PWD/src"
python3 -B graders/build.py "$LY" "$LYRIC" "$JSON" "$UTF8"
python3 -B graders/lock.py "$LY"
python3 -B graders/revisions.py "$LY" "$LYRIC"
python3 -B graders/identity.py "$LY" "$LYRIC"
python3 -B graders/replay.py "$LY" "$LYRIC"
python3 -B graders/transitive.py "$LY" "$LYRIC" "$JSON" "$UTF8"
```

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

## Pin a local Git dependency

For a sibling Git repository named `reader` with a `v1` tag and a project
manifest at that revision, use this application manifest:

```json
{"source":"src","dependencies":{"ruler":{"git":"../reader","tag":"v1"}}}
```

The tag selects committed bytes, not uncommitted edits. To use the working
copy instead, specify `"ruler":"../reader"` and run `ly update` to refresh
an existing lock. Editable dependencies are not pinned.

Keep `lyric.lock` with your application. The cache under `$HOME/.ly/objects.git`
can supply locked snapshots offline. If a commit is missing, `ly` tries to
recover that exact commit from the recorded local repository. It won't
substitute the current tag. A cache is not a backup.

## Build it yourself

1. [Build a program from local projects](book/01-local-build.md) — discover
   each project once and bind every incoming dependency.
2. [Build from the same sources tomorrow](book/02-git.md) — move a tag,
   disconnect the repository and see why only an explicit update changes
   the answer.

Each chapter includes a standalone walkthrough. See the [project guidance](GUIDANCE.md)
for longer-term plans.

## License

[Apache License, Version 2.0](LICENSE).
