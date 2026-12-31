# 8. Can we build the same collection offline?

```text
Manifest  ··· track (root only for selection)
Requirement ··· Library(id) alternative of DependencySource
Build ··· track, revision, validated collection rows
Pin ··· library ID, track, revision (library requests only)
```

Dotted lines describe stored values. Build owns these values for one invocation.
The manifest requests a track. A collection names exact releases. Each Pin
records what one importing project selected under one local name.

## Introduction

Gateway and Noise both need Crypto. Suppose each asks for the current
Testing release, and Testing changes between those two lookups. Which
combination did we test? Instead, pick the collection once. If its maintainer
included a Stable release during testing, use that exact release. Never fill
a hole by looking up today's Stable recommendation.

## TL;DR

Use a trusted local file to select one collection on the first build or
`ly update`. Keep a separate binding for each importer, even when they share
one source snapshot. On replay consult the lock, not the collection.

## Three names, three jobs

```json
{"source":"src","track":"Testing","dependencies":{"wire":{"library":"net"}}}
```

`wire` is the name this importer uses. `net` identifies a library in the
collection. `Testing` is the root project's choice for the entire graph.
In the example below `import wire` makes `answer()` available directly.
Neither `wire.answer()` nor `net.answer()` worked in that example. Test an
import with the compiler and `--bind` before blaming the resolver.

Extend the common manifest values and the parser in `src/manifest/read.ly`.
Accept one optional track: Testing, Stable or Legacy, case sensitive. A
library request must contain only the library key with a usable nonempty
string. Keep rejecting `{}` and partial Git requests. Do not reinterpret a
local path. In a Git snapshot, `../lyric-crypto` still cannot reach a sibling
repository outside that snapshot. A portable Noise manifest can instead
request `{"library":"crypto"}` under its crypto binding.

Cover the new alternative in every match, including the supplied manifest
and directory probes. In `Build()` initialize the track, revision and member
rows to empty. In `admit`, copy the track only from the root (identity `.`).
Require it when a Library request occurs. A child cannot switch tracks.

## Select once

Discovery answers a question. A build can execute native code. Do not silently
promote a search result into a trusted build input. In `entry.c` share the
bounded regular-file reader with discovery, but give `collection_read` its
own policy: require an absolute path in `LY_COLLECTION`, never a URL fallback.
Pass a writable byte buffer and capacity; return a negative count on failure.

On the first unlocked Library request call `Build.read_collection`. Reuse
Chapter 7's row decoder, not its catalog schema. Keep its size, printable
string, row and trailing-input checks. Require this shape (illustrative):

```json
[
  ["lyric-collection-v1", "Testing", "first"],
  ["net", "/absolute/path/to/repo", "probe", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"]
]
```

Require the exact three-field header with the root track and a revision
label, then at least one four-field row: unique ID, absolute local or approved
HTTPS Git location, tag, full lowercase commit ID. Validate all rows before
saving the revision and rows on Build. Only resolve members actually needed.
A missing member is an error; show the dependency route. The label is not a
signature, and this reader does not prove anyone tested the combination.

In `resolve_library`, look up the ID and pass repository, tag, library ID and
expected commit to `resolve_git`. Explicit Git requests pass empty ID and
expectation. Preserve hosted-origin restrictions and existing graph conflict
checks. Compare the returned commit with the expected one even when another
edge already selected that snapshot. An explicit Git request may have
selected the same tag first without checking the collection at all.
A tag locates a candidate; it cannot
overrule the collection. Only then record the pin. Continue with ordinary
snapshot admission and emit the binding from the importing source root.

## Lock each request

Keep seven fields for an explicit Git row: owner, local name, repository,
tag, normalized origin, commit and tree. Append library ID, track and revision
for a collection row. The decoder must accept exactly seven or ten nonempty
fields. Keep the existing type, origin and duplicate-edge checks. Reject
unknown tracks, mixed track or revision values, and repeated IDs that
disagree on repository, tag, origin, commit or tree. The first check spans
all library rows: they must describe one collection. The second compares
only rows for the same library: they must select one source. Repeated IDs alone
are normal: three projects can bind Crypto to the same bytes.

On locked builds match owner, local name, library ID and root track before
using the stored repository and tag. An explicit Git request must not consume
a library row. Reuse normal locked commit recovery and tree verification.
Do not reopen the collection or ask what the tag means today. The complete
lock still needs every edge accounted for. Publish through `finish_pins`
only after planning succeeds. An update can enlarge the cache on failure
but must not replace a working lock with a partial selection.

## Exercises

Start with Chapter 7 and the supplied updated probes. Build and package as
in Chapter 4. From the manager root on macOS arm64 use the extracted absolute
LY and LYRIC paths, Git and Python 3.7 or later for this check. In confinement,
export an absolute writable workspace `TMPDIR` as in Chapter 2.

Keep Chapter 4's paths separate. `package.sh` and `graders/archive.py`
need the project roots (`compiler`, `j`, `u`). The manifest and build probes
use the module directories (`JSON=$j/json`, `UTF8=$u/utf8`). For the
collection check below, `LY` and `LYRIC` are the two executable files
in the extracted bundle, not directories.

Run all seventeen retained checks through Chapter 7, including the disk and
memory manifest checks. Add this retained check (local disposable Git only):

```bash
python3 -B graders/collection.py "$LY" "$LYRIC"
```

`LY-COLLECTION` must exit zero and print `LY-COLLECTION passed`. The grader
compares manager output as bytes without normalization. Each successful
update exits zero with empty streams and the expected ten-field row after
JSON decoding. Move probe from A to B. With the first collection, require
exit 1, empty stdout and this stderr line, substituting full IDs and ending
with LF:

```text
ly: app -> wire: collection expects A, but probe selected B
```

The lock must remain byte-identical. A second revision naming B must then
succeed. Otherwise a manager that writes the first lock but refuses every
later update could pass. Remove the collection and disable Git transport.
Change only the library ID, then only the track. Each build must preserve the lock and fail as above with
its respective single stderr line:

```text
ly: lyric.lock does not match app -> wire (other, Testing)
ly: lyric.lock does not match app -> wire (net, Stable)
```

### Write the Makefile

Create `Makefile` at the manager root. A reader shouldn't need an installed
`ly` or have to remember Chapter 4's packaging command to rebuild the tool.

1. Make the default target phony so plain `make` rebuilds every time.
   Run `bash package.sh` with `../lyric`, `../lyric-libs/lyric-json`,
   `../lyric-libs/lyric-utf8` and a new output path inside a private staging
   directory under `build/`. Extract `lyric-macos-arm64.tar.gz` there.
2. Check the extracted `lyric/` for executable `ly` and `lyric` and a
   `stdlib/` directory before replacing `build/current` with that bundle.
   Mark your bundle with `.ly-make`. Never replace an unmarked directory or
   a symlink, and leave `build/ly` alone. Clean up staging on success.
   Print just `export LY="/absolute/path/to/ly/build/current/ly"` with the
   actual absolute path. Quote paths throughout: checkouts can contain spaces.
3. Make `spin` phony and depend on the default build. Read this file's first
   fenced Bash block after the exact heading `## Take it for a Spin`. Pass
   its contents to Bash with `LY` set to the new executable's absolute path.
   Fail on a missing or incomplete block or a failed script. With `awk` and
   a pipe, use Bash's `pipefail` so an empty successful shell can't hide an
   extraction error. In recipes, double dollar signs destined for the shell.
   Don't copy the example into the Makefile: the book owns it.

Run the nineteenth retained check from the `ly` root, with Chapter 4's
three **project roots** and the manager source root, not the executables:

```bash
python3 -B graders/makefile.py "$PWD" "$compiler" "$j" "$u"
```

Require exit zero and `LY-MAKE passed`. The grader builds in a temporary
checkout with spaces in its path, removes the manager, then requires
`make spin` to rebuild it and run the example. It changes the example's
answer to 43 in the temporary copy and runs again. All three commands must
exit zero with empty stderr and exactly the export line on stdout, followed
for `spin` by `42` and then `43` on the respective runs (LF after each line).

## Rebuild `ly` and run the example

From the `ly` project root on Apple silicon macOS, run:

```bash
make spin
```

This rebuilds `ly` and runs the Bash example below. Expect an `export LY=...`
line followed by `42`. You don't need to set `LY` yourself for this shortcut.
The Makefile reads the example straight from this chapter.

To try the steps yourself instead, run these commands from the same directory:

```bash
make
export LY="$PWD/build/current/ly"
```

`make` prints the export command because it can't set a variable in your
shell. Use the absolute path so `"$LY"` still works after you change directories.

Both commands use Chapter 4's packaging script. They expect the built Stable
compiler in `../lyric/build/O2` and the `lyric-json` and `lyric-utf8` projects
under `../lyric-libs`. The new manager, compiler and standard library go in
`build/current/`. Your installed `ly` stays untouched.

## Take it for a Spin

If you already have a Chapter 4 bundle, you can skip the rebuild and set
`LY` to the absolute path of its `ly` executable.
Use Bash on macOS with Git and Python 3. This example creates a temporary
repository, executes its tiny program, and removes the temporary files. It
needs neither network access nor credentials. Only run code you trust.

```bash
(
set -euo pipefail
export PATH=/opt/homebrew/bin:/usr/bin:/bin
unset LYRIC
work=$(mktemp -d "${TMPDIR:-/private/tmp}/ly-spin.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
cd "$work"
export HOME="$PWD" GIT_CONFIG_NOSYSTEM=1 GIT_ALLOW_PROTOCOL=file
mkdir -p repo/net app/src
printf '%s\n' '{"source":"net"}' > repo/lyric.json
printf '%s\n' 'pub func answer() -> i32 { return 42i32 }' > repo/net/net.ly
git -C repo init -q
git -C repo add .
git -C repo -c user.name=Example -c user.email=demo@example.invalid commit -qm first
git -C repo tag probe
export LY_COLLECTION="$PWD/collection.json"
python3 -B - <<'PY'
import json, pathlib, subprocess
repo = pathlib.Path('repo').resolve()
commit = subprocess.check_output(['git', '-C', repo, 'rev-parse', 'HEAD'], text=True).strip()
rows = [['lyric-collection-v1', 'Testing', 'first'], ['net', str(repo), 'probe', commit]]
pathlib.Path('collection.json').write_text(json.dumps(rows))
PY
cd app
cat > lyric.json <<'JSON'
{"source":"src","track":"Testing","dependencies":{"wire":{"library":"net"}}}
JSON
printf '%s\n' 'import wire' 'func main() { println(answer()) }' > src/main.ly
"$LY" update
cp lyric.lock ../saved
mv ../repo ../away
rm "$LY_COLLECTION"
unset LY_COLLECTION
export GIT_ALLOW_PROTOCOL=''
"$LY" run
cmp lyric.lock ../saved
)
```

Expect `42` and a silent comparison. No executable existed before we took
away the repository. The lock identified the source; the cache supplied it.
