# ly — the Lyric package manager

`ly` builds [Lyric](https://github.com/lyric-lang-org/lyric) programs from
editable projects and tagged Git snapshots, local or over HTTPS. It reads
`lyric.json` in the current directory and follows dependencies through their
own manifests. It does not run manifest hooks.

**Review native code before building.** Every declared project can contribute
C files, including transitive dependencies and projects you never import.
Lyric's memory checks do not protect you inside C. Native initializers can
run when the program starts. A lock pins Git content, not its safety.

- `ly build` writes `a.out` in the current directory. Use `ly build -o OUTPUT`
  to choose another path. The first build with Git dependencies
  records the selected commits and trees in `lyric.lock`. Later builds reuse
  those decisions even if a tag moves.
- `ly run` builds the current local project to a private path and runs it.
  It leaves `a.out` alone. Run only projects whose code and dependencies
  you trust. There is no `ly run URL`.
- `ly update` deliberately reselects Git dependencies without compiling.
  If a dependency fails, the previous lock stays in place.

## Build `ly` with `make`

On Apple silicon macOS, start in the `ly` checkout. You need Apple's command
line tools, a built Stable compiler in `../lyric/build/O2/` and the
`../lyric-libs/lyric-json` and `../lyric-libs/lyric-utf8` checkouts.
You don't need an installed `ly`.

```bash
make
export LY="$PWD/build/current/ly"
```

`make` prints the export line for you to run in your shell. From another
project, use `"$LY" run` to invoke this build. Unset `LYRIC` to use the
bundled compiler instead of an override.

| Artifact | Location |
| --- | --- |
| Package manager | `build/current/ly` |
| Matching compiler | `build/current/lyric` |
| Standard library | `build/current/stdlib/` |

Keep the bundle together. Repeating `make` replaces the managed bundle,
not `build/ly` or an installed tool. The packaging archive is temporary;
see [Chapter 4](book/04-bundle.md#exercises) to keep a distribution archive.

To rebuild and run [Chapter 8's offline example](book/08-collections.md#take-it-for-a-spin)
in one step, use `make spin` from the `ly` checkout. It needs Git and
Python 3, sets `LY` for the example, and prints the export line followed by `42`.

## Run with the matched tools

On Apple silicon macOS with Apple command line tools, extract a trusted
`lyric-macos-arm64.tar.gz` into a fresh directory. Keep `ly`, `lyric`,
`stdlib/` and the notices together. From a trusted local project containing
`lyric.json`, substitute the extracted directory below:

```bash
(
  unset LYRIC
  export PATH="/absolute/path/to/extracted/lyric:$PATH"
  ly run
)
```

The shell finds `ly` on `PATH`. The manager follows symlinks to its real
location and uses the compiler beside it, not one from `PATH` or the project.
An absolute `LYRIC` overrides that choice; a relative or empty value is an
error for `build` and `run`. `update` needs no compiler. Hosted dependencies
may need network access on the first build.

To **make** the archive from source, follow [Chapter 4](book/04-bundle.md#exercises).
Only the packager needs the compiler and library checkouts.

## Alternative: bootstrap manually and check

On macOS, use Git, a C compiler, Python 3 and a native Lyric compiler with
`--bind FROM NAME TO` and `--emit-c --header-out FILE`. Keep its matching
`stdlib/` beside it. No installed `ly` is needed.

Place the [JSON](https://github.com/lyric-lang-org/lyric-json) and
[UTF-8](https://github.com/lyric-lang-org/lyric-utf8) repositories side by
side under `lyric-libs`, next to this repository. From the `ly` root in Bash,
set `LYRIC` to your absolute compiler path. Choose a fresh output directory.

```bash
export LYRIC=/absolute/path/to/lyric
libs="$(CDPATH= cd ../lyric-libs && pwd -P)"
JSON="$libs/lyric-json/json"
UTF8="$libs/lyric-utf8/utf8"
out=$(mktemp -d "${TMPDIR:-/private/tmp}/ly-bootstrap.XXXXXXXX")
bash build.sh "$LYRIC" "$JSON" "$UTF8" "$out/bin"
LY="$out/bin/ly"
python3 -B graders/run.py "$LYRIC" "$JSON" "$UTF8" "$PWD/src"
python3 -B graders/build.py "$LY" "$LYRIC" "$JSON" "$UTF8"
python3 -B graders/lock.py "$LY"
python3 -B graders/scratch.py "$LY"
python3 -B graders/revisions.py "$LY" "$LYRIC"
python3 -B graders/identity.py "$LY" "$LYRIC"
python3 -B graders/replay.py "$LY" "$LYRIC"
python3 -B graders/transitive.py "$LY" "$LYRIC" "$JSON" "$UTF8"
```

Chapter 3 also needs Python TLS support, `/usr/bin/openssl`, Git’s
`http-backend` and a loopback listener for its temporary HTTPS server.

```bash
python3 -B graders/https.py "$LY" "$LYRIC"
python3 -B graders/snapshot.py "$LY"
python3 -B graders/loopback.py "$LY" "$LYRIC"
python3 -B graders/cli.py "$LY" "$LYRIC"
```

## Native sources

With a Chapter 5 manager, a library can supply its own C implementation:

```json
{"source":"net","c_sources":["native/socket.c","native/wait.c"]}
```

The optional array lists regular `.c` files relative to that `lyric.json`,
not to `net/`. Use one spelling per file, without empty, `.` or `..` path
components or symlinks. `ly` passes the files in list order once per project,
even when two parents share it. Consumers declare only the dependency.

Use a compiler that accepts repeated `--c-source PATH` pairs. Building `ly`
alone does not test that option. Run the retained native check with the newly
built tools from above:

```bash
python3 -B graders/native.py "$LY" "$LYRIC"
```

## Installed libraries

With a Chapter 6 manager, the project that needs OpenSSL adds this member
alongside `c_sources` in its `lyric.json`:

```json
"c_libraries": {"libcrypto": ">=3.0"}
```

The application still declares only its Lyric dependency. Put `pkg-config`
on PATH and make the installed package visible to it. `ly` checks each
minimum before publishing pins, including on `update`. It supports one
include directory, one library directory and one link name. On macOS it
prefers the archive and can use a dynamic library when static selection
is unavailable. It does not install anything. `lyric.lock` pins Git sources,
not local libraries. Rebuild after a static library security update.

```bash
python3 -B graders/installed.py "$LY" "$LYRIC"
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

Put the application in `app/src/`. From `app/`, for the separate
development build above, keep `LYRIC` exported and run
`"$LY" build -o summary`. Choose an output path you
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
recover that exact commit from the recorded origin. It won't
substitute the current tag. A cache is not a backup.

## Hosted Git dependencies

Replace the local `git` value with a direct public HTTPS repository URL
and name an existing tag. Use the [Chapter 3 URL subset](book/03-https.md):
no credentials, ports, redirects, query strings or fragments. A hosted
project must name its Git dependencies by HTTPS too. Relative source and
editable project paths in a snapshot must stay inside that snapshot.
An editable sibling outside the repository does not become a download.

## Build it yourself

1. [Build a program from local projects](book/01-local-build.md) — discover
   each project once and bind every incoming dependency.
2. [Build from the same sources tomorrow](book/02-git.md) — move a tag,
   disconnect the repository and see why only an explicit update changes
   the answer.
3. [Build a program you don’t have yet](book/03-https.md) — fetch over HTTPS, replay offline and run a local project.
4. [Move the tools together](book/04-bundle.md) — package the matched tools and try them without `LYRIC`.
5. [Who brings the C files?](book/05-native.md) — build a networking client with library-supplied native code.
6. [Who finds the installed library?](book/06-installed.md) — let the library declare its OpenSSL requirement.
7. [Discover libraries](book/07-discovery.md) — search the catalog without opening a project.
8. [Build from a collection](book/08-collections.md) — replay a locked build offline and [write the Makefile](book/08-collections.md#write-the-makefile).

Each completed chapter includes a standalone walkthrough. See the [project guidance](GUIDANCE.md)
for longer-term plans.

## License

[Apache License, Version 2.0](LICENSE).
