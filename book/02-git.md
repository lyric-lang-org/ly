# 2. Build from the same sources tomorrow

```text
Requirement.origin : DependencySource
Build.selections   : [Selection]
Build.pins         : [Pin]
```

These are the three additions to Chapter 1's relationship inventory. All
three are stored values. The project index and pending queue haven't changed.

- **Requirement** keeps its local name. In place of a path it now stores a
  **DependencySource**: either `Local(path)` or `Git(repository, tag)`.
  These byte strings say what the author asked for, not what we found.
- **Selection** remembers what this build learned about one repository
  and tag: the commit, its root tree, the first route that asked for it,
  and the directory where the compiler can read it. The directory name
  belongs to the value. The directory itself belongs to the process.
- **Pin** remembers one declaring project's decision under one local name.
  It carries the original request and the selected repository, commit and
  tree. Only its `used` flag is temporary. A pin never names an extraction.

**Project** now keeps two more byte strings alongside its physical directory:
`identity` names the project relative to the application, and `extraction`
is the physical root of its snapshot, empty for an editable project. Neither
string owns a directory. The index still uses the physical directory.

## Introduction

We made a library with three answers. The tag `v1` said 42. The latest
commit said 43. The file on disk said 44. Which answer should we get?

```json
{"source":"src","dependencies":{"ruler":{"git":"../reader","tag":"v1"}}}
```

The answer is 42. Change the value of `ruler` to the string `"../reader"`
and the answer is 44. Both requests name the same directory. One asks Git
for a snapshot. The other asks to work on the library while we use it.

Now move the tag to 43. What should a second build print?

## TL;DR

Still 42. `ly build -o answer` chooses once and records the decision in
`lyric.lock`. `ly update` deliberately chooses again, without compiling.
Only after a successful update should the next build print 43. Editable
files remain editable throughout.

Use trusted local Git repositories in this chapter. No hosting service,
credentials or network access are needed. We are reproducing Git inputs,
not pinning the compiler, system libraries or the application's own files.

## Two names, one library

Add a second name, `stick`, for the same request. Fetching twice isn't
just slow. Our first attempt gave the compiler two directories containing
the same definition of `width`. The compiler quite reasonably complained
about a duplicate declaration.

There are three different questions here:

1. Have we already resolved this repository and tag? Reuse that answer.
   Even during an update, don't give a moving tag two votes in one build.
2. Have we already extracted this repository and commit? Two different
   tags can select the same commit. Keep both selections but share the
   directory. Chapter 1's index will then admit just one project.
3. Who needs to import it? Emit a binding for **each** requesting name,
   even on a hit. Keep a pin for each Git edge so replay can check both
   requests independently.

What if two tags select different commits of the same repository? Stop
before a second extraction or a compiler invocation. Report the repository,
both routes from the application, both tags and both commit IDs. Keep the
first route on admission; FIFO expansion finds a shortest one without
walking every path through a cycle. The route explains the error. It isn't
an identity: reordering the manifest could change which route we saw first.

Suppose JSON and XML ask for different revisions of UTF-8. The application
might compile today just because it hasn't imported XML yet. Check the
whole declared graph, not the subset of files the compiler happens to load.
Changing an alias doesn't isolate two revisions in Lyric's package space.
This rule is about one target built from source, not the private internals
of separately built native libraries.

## Read the request before choosing a revision

Keep the Chapter 1 parser in the manifest spoke. Declare the tagged value
in Common so the parser, planner and public clients agree on what it means.
After reading the dependency name and colon, skip JSON whitespace. Peek
without advancing. An opening brace starts a Git request; otherwise let
`json.string_value` diagnose a bad local path. Don't treat a string like
`"git ../reader v1"` as a command. It is a perfectly good path.

Read exactly one `git` and one `tag`, in either order. Compare decoded keys:
`"git"` and `"g\u0069t"` are duplicates. Save the byte offset of the opening
quote before `member_name` consumes the key and colon. Report an unknown
or repeated field there, as `duplicate or unknown git key`. Require nonempty
strings without NUL. Reject a bad value immediately at its key (`invalid git
repository` or `invalid git tag`); only then is an empty buffer a reliable
sign that the field hasn't appeared. For a missing field report `expected
git and tag` at the dependency name. Keep JSON's own location for syntax
errors. Store owned bytes in the finished requirement. Don't fetch anything
while the rest of the document could still invalidate it.

## Which project is asking?

Keep Chapter 1's physical directory lookup. Two aliases that reach the same
directory reuse one project. For a new directory, also compare the stable
identity during the existing scan for conflicting source roots. If another
copy claims it, reject the graph with both routes and the identity. An
editable library and its pinned copy are competing implementations, even
if today's files happen to match. Check both arrival orders. Checking for
duplicate lock rows instead misses a library with no dependencies of its own.

The application is `.`. An editable project uses its canonical directory
relative to the application. A snapshot root uses the recorded repository
location. For a local project inside it, resolve the directory in the
extraction, require it to stay inside, and append its path **from the
extraction root** to the repository identity. Inherit that same extraction
root. Don't append to the immediate parent's name a second time.

Suppose `../reader` contains `helper`. The compiler reads the extracted
helper, but its lock rows belong to `../reader/helper`. It may not even
exist in the working copy. On fresh selection, if the helper requests Git
`../../codec`, consume the first ascent inside the snapshot. Resolve the
remaining `../codec` from the real reader repository. Keep host filesystem
resolution for the external part: collapsing arbitrary components before
following symlinks can select a different directory. On replay, match the
stable owner without visiting the working copy at all.

## Look in the lock before looking on disk

Suppose the application asks for `../origins/reader` under the name `json`.
That repository asks for `../codec` under the name `utf8`. The second request
is relative to the reader repository, not to the application and not to the
private directory into which we extracted the reader. Keep the repository
location available when the queue gets around to expanding that project.

Here are the first five columns of the two decisions, assuming no symlinks:

```text
owner              name  git                tag  origin
.                  json  ../origins/reader  v1   ../origins/reader
../origins/reader  utf8  ../codec           v1   ../origins/codec
```

Append the full commit and root tree IDs, in that order. Write `lyric.lock`
as a JSON array of these seven-string arrays. Use `json.quote` for every
string. Never serialize the route, the extraction directory or `used`.

On first selection resolve real directories before computing relative names.
Compare the canonical application and target paths one whole component at a
time. Remove their common prefix, emit one `..` per remaining application
component, then the remaining target components. Use `.` for equality.
`app` and `apple` are not a common component. Keep the request spelling in
`git`, even when it contains `./`. Only `owner` and `origin` use the relative
form. This supports moving a group of projects together; it doesn't make an
arbitrary directory layout on another machine equivalent.

Start `Build.arguments` by reading the application lock, even before admitting
the application. Give `read_lock` a writable 1,048,576-byte array. Zero means
absent, negative means stop, positive means truncate to that many bytes and
decode. An empty file is an error. An empty JSON array is a decision with no
Git edges. Treating these three cases alike would let a damaged file authorize
new selections.

Use `begin_array` and `next_element` at both levels and `finish` after the
outer array. Require seven nonempty strings without decoded NUL, a unique
`(owner, name)` pair, and two lowercase hexadecimal IDs of equal length,
either 40 or 64 digits. This syntax check doesn't establish that the objects
exist. Validate owner and origin without opening them: accept `.` alone or
leading `..` components followed by ordinary names. No empty components,
embedded `.` or ascent after descent. Report `lyric.lock at byte N:` with
the reason. Save the opening quote for a bad path or NUL, just as you saved
the opening quote of a manifest key.

On replay find the pin for the declaring owner and local name. Require the
same Git spelling and tag. Mark the row used and use its recorded origin and
commit. Do **not** resolve the origin directory first: that was exactly why
our first offline build failed. When the queue empties reject any unused
row. Matching every current request catches additions and changes; checking
in the other direction catches removals. Never rewrite a replayed lock.

## Give the compiler the committed bytes

We committed a 15-byte source file and asked Git to use CRLF line endings
on checkout. Git gave us 16 bytes. The program still printed 42. Running
it couldn't tell us which file the compiler read.

Use the supplied `git.c` adapter. On fresh selection fetch the exact tag
into a private ref, not a shared `FETCH_HEAD` that another fetch can change.
Keep the selected commit reachable in `$HOME/.ly/objects.git`. On replay
ask `ensure_commit` for the locked object. If missing, fetch that exact ID
from the recorded origin. Never try the tag instead. Report the requesting
route, commit and origin if recovery fails.

The commit identifies a revision. Its root tree describes the snapshot;
two commits can have the same tree. `checkout_local` reads the actual tree
from the commit, lists entries with NUL separators and writes raw blobs,
not filtered working files. It checks each file with `git hash-object
--no-filters`. This chapter accepts directories and regular files, not
symlinks or submodules. Verify the exact commit object, not just that Git
can derive a tree: a tree resolves to itself, and an annotated tag can peel
to a different object. Require the resolved commit ID to equal the input.
Compare the returned tree with the locked tree on
every replayed edge, including a hit on a previous selection. Two valid
IDs need not belong together. Stop before compilation if they disagree.

## Publish one decision for the whole graph

Finish the lock after the last project leaves the queue and its requirements
have been processed, but **before** starting the compiler. A conflict in
the last dependency must not publish the first half of a graph. Conversely,
fixing a syntax error in the application tomorrow shouldn't change today's
selection.

For `ly update`, validate an existing lock before discarding the decoded
rows. Remember that you're replacing a decision. Traverse the graph afresh.
If the last Git edge disappeared, replace the old lock with `[]`. A new
local-only project needs no lock. Reject output over the reader's size limit.

`entry.c` writes a temporary file completely and syncs it. First publication
uses a link, so a competing build cannot overwrite the winner. Update uses
rename, so there's no interval with the old lock missing. Cooperating builds
hold shared locks on the project directory; update requires an exclusive
one. Locking the file itself would leave us guarding the old inode after a
rename. A failed update can add objects to the cache without changing the
project's decision.

Chapter 1 could replace the process with the compiler. Now somebody must
remove the temporary files afterward. Keep `Build` short-lived: take its
owned argument list and destroy it as before. On successful update call
`update_finished` and return without packing arguments or running a compiler.
For a build, `project_compile` starts a child and waits for its status. The
native parent owns the private extraction directory until planning fails or
the compiler exits. Clean up only that directory, never an editable project
or the persistent object store.

## Exercises

Start with Chapter 1's Lyric sources. Use the supplied Chapter 2 `build.sh`,
`entry.c`, `git.c`, unchanged directory adapter and public graders. Implement
the new tagged requests, queue expansion, lock reader and writer, and update
path in Lyric. Keep the native sources and grader clients unchanged.

**Scratch ownership.** Set `TMPDIR` to an absolute writable directory in
your workspace for confined execution. The supplied `entry.c` uses that base
or `/private/tmp` when it is absent or relative. An unusable absolute path
must fail, not silently send work elsewhere. `mkdtemp` uses the template
we give it; it does not consult the environment itself. Keep the private
`ly-build` directory alive through compilation and execution, then remove
only that directory. Git needs it even for an update that never compiles.

Resolve the base with `realpath` before creating the directory. On macOS,
`/var` can name `/private/var`. Resolving a helper but not its snapshot root
made an in-tree dependency look like an escape. Compare canonical paths;
keep rejecting dependencies that really do leave the snapshot.

Use the two generated names (`ly-build` and `source`, each with its random
suffix) in the temporary fetch ref. The caller's path can contain spaces or
other characters Git forbids in refs. Keep the full path for file operations.

1. Run the manifest and directory probes first. Distinguish a local path
   containing spaces from a Git request. Exercise the disk reader as well
   as the in-memory parser.
2. Resolve one tag per distinct request. Pass the absolute repository and
   `refs/tags/` plus the tag as separate NUL-terminated byte arrays to
   `fetch_local`. Give it writable path and commit buffers of 1024 and 66
   bytes. The result is the path length, zero on failure. Trim the commit
   at its first zero. Don't repeat a fetch to resize a buffer: the tag
   could move between calls.
3. On a locked miss use `replay_directory` for a private path and
   `ensure_commit` for the object. NUL-terminate the recorded origin and
   commit for that call. Neither path allocator populates the directory.
   For both a fresh fetch and locked replay, unless an existing extraction
   already supplies this snapshot, pass a terminated directory and commit to
   `checkout_local` with a writable tree buffer one byte longer than the
   commit digits. Drop the terminators before storing values. Lyric supplies
   each array's length; don't pass a second size. Check both IDs even when
   sharing the extraction. Try the conflicting diamond before the happy case.
4. Wire in publication and update. Check that a failed update leaves the
   previous lock byte-for-byte intact. Explain why removing the old lock
   before fetching would make the next ordinary build unsafe.

From the project root in Bash, adjust the three prerequisite paths for
Chapter 1's compiler with adjacent standard library and both library source
roots. You also need Git, a C compiler and Python 3. Use your own `src`
under this root. The Python graders make the comparisons; Lyric probes
only expose observations. Don't change the public tests or run Python with
assertions disabled.

```bash
(
set -euo pipefail
compiler=$HOME/projects/lyric-candidate/build/O2/lyric
json=$HOME/projects/lyric-libs/lyric-json/json
utf8=$HOME/projects/lyric-libs/lyric-utf8/utf8
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
export HOME="$work" GIT_CONFIG_NOSYSTEM=1 GIT_ALLOW_PROTOCOL=file
bash build.sh "$compiler" "$json" "$utf8" "$work/out"
ly=$work/out/ly
python3 -B graders/run.py "$compiler" "$json" "$utf8" "$PWD/src"
python3 -B graders/build.py "$ly" "$compiler" "$json" "$utf8"
python3 -B graders/lock.py "$ly"
python3 -B graders/scratch.py "$ly"
python3 -B graders/revisions.py "$ly" "$compiler"
python3 -B graders/identity.py "$ly" "$compiler"
python3 -B graders/replay.py "$ly" "$compiler"
python3 -B graders/transitive.py "$ly" "$compiler" "$json" "$utf8"
)
```

All eight grader commands are required and retained. LY-SCRATCH uses a
compiler stand-in to observe the output and binding paths under a long
absolute directory containing spaces. Require zero exit, empty stderr and
`executed` from the generated program after the path reports for a local
run, a fresh Git fetch and offline replay. Check the live binding contains
the fixture file and cleanup leaves only the caller's original marker.
The old program exited zero but used `/private/tmp` instead. LY2-IDENTITY checks
both mixed-project orders and offline replay from a nested helper. Keep Chapter 1's manifest,
directory and build checks. LY2-LOCK checks malformed rows and stale
selections. LY2-REVISIONS checks both paths through a diamond. LY2-REPLAY
checks the actual blob bytes, tree mismatch, overlapping builds and moved
application. LY2-TRANSITIVE checks both library inputs, cold recovery,
offline replay and update. Each grader must exit zero. Its public assertions
specify exact streams, byte offsets, diagnostic fragments and artifacts;
a crash or unrelated refusal isn't the intended diagnostic.

## Take it for a Spin

Run this block alone in Bash from the `ly` project root. Adjust the first
three paths if needed. It builds a temporary tool and creates its own Git
repository and cache. No network, credentials or changes to your libraries
are needed. The subshell removes its temporary directory on exit.

Watch for **42, 42, 42, 43**. The tag moves after the first build. The
repository disappears before the third. Only the fourth build follows an
explicit update.

```bash
(
set -euo pipefail
export LYRIC=$HOME/projects/lyric-candidate/build/O2/lyric
json=$HOME/projects/lyric-libs/lyric-json/json
utf8=$HOME/projects/lyric-libs/lyric-utf8/utf8
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
export HOME="$work" GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null
export GIT_ALLOW_PROTOCOL=file
bash build.sh "$LYRIC" "$json" "$utf8" "$work/out"
ly=$work/out/ly
mkdir -p "$work/reader/src" "$work/app/src"
cd "$work/reader"
git init -q --template=
echo '{"source":"src"}' > lyric.json
for n in 42 43; do
    printf 'package measure\npub func width() -> i32 { return %s }\n' "$n" > src/lib.ly
    git add lyric.json src/lib.ly
    git -c user.name=Example -c user.email=test@example.invalid commit -qm "$n"
    if [ "$n" = 42 ]; then git tag v1; fi
done
cd ../app
echo '{"source":"src","dependencies":{"ruler":{"git":"../reader","tag":"v1"}}}' > lyric.json
printf 'import ruler\nfunc main() { println(measure.width()) }\n' > src/main.ly
"$ly" build -o first
./first
cp lyric.lock original.lock
git -C ../reader tag -f v1 >/dev/null
"$ly" build -o moved
./moved
mv ../reader ../hidden
GIT_ALLOW_PROTOCOL='' "$ly" build -o offline
./offline
cmp lyric.lock original.lock
mv ../hidden ../reader
"$ly" update
"$ly" build -o updated
./updated
)
```

`cmp` says nothing when the two files agree. The application didn't change.
The tag moved once, but the project changed its decision only when you asked.
