# 1. Build a program from local projects

```text
Build.projects  =====> Project.build    HashIndex by directory
Build.pending   -----> Project.queue    TailLinked FIFO

Manifest.dependencies  : [Requirement]
Project.requirements   : [Requirement]
```

Read each line once, left to right. The double line owns many objects;
the dashed line refers to many. Both maintain the reverse role on the
right. A colon introduces a stored value; brackets mean an array. These
four lines are our relationship inventory for this chapter.

- **Build** lasts for one command. Its index answers “have we read this
  project?” Its queue answers “whose dependencies must we visit next?”
- **Project** is one admitted directory, with its resolved source directory
  and the requirements it declared. Removing it from the queue clears
  `queue`, not `build`. It lives until the build releases it.
- **Manifest** is the temporary value read from one `lyric.json`. Its
  `source` still says what the author wrote, perhaps just `src`.
- **Requirement** is a pair of byte strings: the local `name` and the
  `path` to another project. It's a value, not a link to an already
  loaded project. We can read it before we even know if that project exists.

## Introduction

I want to use JSON. Why do I have to know where JSON gets its UTF-8 decoder?

When we compiled our summary program by hand, we supplied two bindings.
The application called one library `json`. That library called another
`utf8`. Giving the application a second binding didn't help JSON at all.
The compiler needs to know **who uses each name**. We can give it that
information without asking the application author to maintain both paths.
Let each project tell us about its immediate neighbors.

## TL;DR

Build `ly build -o OUTPUT`. Start in the application's directory. Read the
local projects it requires, then theirs, until there's no work left. Read
each project once but emit a compiler binding for **every** requirement.
Run the compiler only after the whole plan succeeds. No registry, download,
version selection, scripts or lockfile interpretation in this chapter.
Refuse an existing application `lyric.lock` rather than silently disregard it.

## Two directories per project

Suppose `app/lyric.json` says:

```json
{"source":"src","dependencies":{"json":"../reader"}}
```

And `reader/lyric.json` says:

```json
{"source":"json","dependencies":{"utf8":"../codec"}}
```

Finally `codec/lyric.json` says `{"source":"utf8"}`. From their common
parent the equivalent manual command is:

```sh
"$LYRIC" app/src --bind app/src json reader/json --bind reader/json utf8 codec/utf8 -o app/summary
```

The **project directory** contains the manifest. Resolve both `source` and
each dependency path from there. The **source directory** contains Lyric
code. Put that directory on either side of the local name in `--bind`.
Our tool will use absolute directories so it needn't change working directory.
The output path still belongs to the person who ran the command.

A binding selects a tree. It doesn't rename a package, expose private
members or import anything on its own. Leave Lyric name and import rules
to the compiler. Our job is to supply its input directory and edges.

## Read before following

Use the default package. Put the two value structs above in `src/common`,
with byte arrays for strings and empty defaults for both Manifest fields.
Declare these contracts there without bodies:

```text
func parse_manifest(const input: [u8], var at: u64) -> Result<Manifest>
func load_manifest(const path: [u8], var at: u64) -> Result<Manifest>
ffi func resolve_directory(const base: [u8], const path: [u8]) -> Result<[u8]>
```

Give each exactly one matching body. `src/manifest` and `src/paths` each
import `common`, never each other. The top module in `src` assembles all
three. Keep the planner's Build and Project private to that module.
The manifest reader also imports `json.common` for the vocabulary and
`json` to load the implementations. Importing the assembly alone doesn't
make the declarations in its imports visible to your file.

Reset `at` to zero. Read the file through EOF, appending only bytes actually
read, not the capacity of the buffer. Close it even on failure. Propagate I/O
errors. Give the complete bytes to the same parser used for in-memory input.
A returned manifest must own its strings after the file buffer goes away.

Use JSON's object iteration and string decoding. The outer object has one
required `source` string and at most one `dependencies` object, in either
order. Track presence separately: an empty object is still present. Reject
other keys, including script names. In the inner object each decoded name
must be unique; a scan of earlier requirements suffices here. Preserve
written order. Reject empty names and paths and embedded zero bytes: a
zero would split a native argument. Require the end of the document after
trailing whitespace. Don't open a dependency while the manifest can still
turn out to be invalid.

Offsets count bytes from zero. Save the opening quote of each key before
consuming it and the colon. Compare decoded bytes: `"json"` and `"j\u0073on"`
are the same name. For a duplicate dependency put the cursor back on the
second opening quote and report `duplicate dependency`. In a deliberately
broken reader we got the right error but byte 58 instead of 46. That was
where we discovered the problem, not where the author should edit.

Likewise report `duplicate or unknown key` at the offending outer key and
`invalid dependency` at the offending inner key. Report `invalid source path`
just after the string and `missing source` after the object. Preserve JSON's
own syntax diagnostics and cursor. When loading a project, include the
manifest path, byte offset and reason in the failure. An I/O failure has no
meaningful parse location.

## Ask the filesystem

Use the supplied `src/paths/path.c` via `extern "C" func project_directory(path: [u8], out: ref [u8]) -> u64`.
Join a relative path to its declaring base; an absolute path replaces the
base. Append a zero terminator. Don't simplify `link/..` yourself. The
parent of the directory reached through the link can be somewhere else.
The adapter uses `realpath` and checks that the result is a directory.

Resize an output array to a useful initial length, say 256. Zero returned
means failure: report the base and path. A count larger than the supplied
length means **nothing was copied**. Resize and retry. Otherwise truncate
to the count and return the owned bytes, without a terminator. A wrong base
can select a perfectly good but unintended library; the path exercise puts
a decoy where a working-directory lookup would succeed.

## Expand once, bind every time

Start a fresh Build. Use an owning `std.relations.HashIndex` keyed by
`[u8]` because a new path really is a lookup, not a project handle we
already have. Implement public `get_hash` and `key_equals` on Project using
its immutable canonical `directory`. Use a nonowning `TailLinked` for work.
No extra visited bit: presence in the index already answers that question.

Pass a writable path argument to `get` and `try_insert`. That's the key
for this operation. Give the Project its own copy of the directory bytes
and keep them unchanged while indexed. If the bytes change, the new hash
can send a lookup to a different bucket from the one holding the project.

1. **Admit** the canonical current directory. On an index hit return a copy
   of the known source path. On a miss load `lyric.json`, resolve its source,
   and check the existing projects for that source. Two different manifests
   claiming one source tree could each give it different bindings. Reject
   that ambiguity, naming both projects and the source. This simple scan
   can take quadratic total time; it's separate from project identity.
2. Construct a Project with its owning Build. Keep independent directory
   bytes and transfer the source and requirement storage into the fields.
   Insert with `try_insert` and check the result **after** the call, never
   putting the mutation inside an assertion. Append to `pending` now,
   before following a single requirement. Return owned source bytes in
   `Result<[u8]>`; an ordinary Project handle isn't a valid Result payload.
3. Start the argument array with the application's source. While work
   remains, remove the first project from `pending`. The index keeps it
   alive. For each requirement resolve its project path from this owner's
   directory and admit it. Append four separate arguments: `--bind`, the
   owner's source, the local name, the returned target source. Do this on
   hits too. Copy borrowed bytes or transfer owned arrays with `replace`.
4. On any error abandon the plan. On either exit release the Build once
   its result is independent. Generated cleanup detaches queue membership
   and destroys the owned projects. Don't manually repeat that teardown.

Try adding `"digits":"../codec"` to the application's dependencies.
The application finishes all its requirements before we dequeue the
reader. So even if we queue the reader first, the application admits the
codec as `digits`. Later the reader finds the codec in the index. If we
emitted bindings only on insertion, the reader would lose `utf8`.
A path back to an admitted project adds no new work to the queue. That
makes traversal terminate; it doesn't make every graph legal to the compiler.

## Hand the process to the compiler

Write `ffi func main()` in the top module. Declare the two calls supplied
by `entry.c`:

```text
extern "C" func project_compile(arguments: [u8]) -> i32
extern "C" func project_error(message: [u8]) -> i32
```

Destroy the Build **before** unpacking the plan result. On error send
`ly: `, the message and a newline to `project_error`. On success concatenate
the bytes of each argument followed by one zero byte, including the last.
Call `project_compile` with that buffer. Don't add the compiler name or
`-o OUTPUT`; the adapter supplies both. No shell parses this buffer. A
space in a directory name is just another byte, not a reason to add quotes.

A successful `execv` never returns. The compiler takes over the process,
including its output streams and exit status. Returning to the adapter
means the build failed, even though the Lyric entry point has no result.

## Exercises

Start in a fresh project with the supplied `build.sh`, `entry.c` and
`src/paths/path.c`. Write all the Lyric yourself. Read the Lyric cheat
sheet and the public graders; don't read another solution or change the
checks. Use Bash, `cc`, Python 3 with assertions enabled, and absolute paths:
Set `GRADERS` to the supplied graders directory and `LYRIC` to the compiler
with its adjacent stdlib. It must accept repeated `--bind FROM NAME TO`
options and paired C and header emission. Set `JSON` and `UTF8` to the
`json` and `utf8` source directories, not the project directories. The
build grader resolves `JSON` and reads `examples/summary/main.ly` under
its parent. Keep the whole JSON checkout together; its location is up to
you. No installed `ly` is needed.

1. Implement Common, the manifest reader and directory resolution. Check
   both parser entry points and resolution against a misleading current
   directory. The public Lyric clients expose observations; Python, not
   Lyric or C, judges them.
2. Implement the planner and process handoff. Explain why we dequeue a
   project without destroying it, and why we must still emit a binding
   when the target is already in the index. Build with the supplied script. It emits C and its
   matching header together, renames only the generated main, and links
   the process adapter under the real `main`.
3. Run both retained suites from the project root. These are all the
   required checks; there are no chapter-only checks. Run the commands
   below in order, doing exercise 2 before the bootstrap. Use a new output
   directory on each attempt.

```sh
python3 "$GRADERS/run.py" "$LYRIC" "$JSON" "$UTF8" "$PWD/src"
work=$(mktemp -d)
bash build.sh "$LYRIC" "$JSON" "$UTF8" "$work/out"
LY="$work/out/ly"
python3 "$GRADERS/build.py" "$LY" "$LYRIC" "$JSON" "$UTF8"
```

Require zero exit from each command. **LY1-READ** (`run.py`) requires
successful clients with empty stderr and exact stdout bytes: two identical
expected observation lines per manifest, and the path fixture's expected
output. See the public cases for exact strings, byte offsets and delimiters.
**LY1-BUILD** (`build.py`) requires successful builds with empty stderr
(build stdout unrestricted), then executable exit zero, empty stderr and
stdout parsed as JSON equal to the expected summary, including `B♭` and
three modules. Test both a transitive dependency and a shared target via a
symlink. Each refusal must exit 1 with empty stdout, no output executable,
and the expected stderr substring: `source claimed by`, the broken library's
absolute `lyric.json` path followed by ` at byte 1:`, or `lyric.lock`.
Check the lock first, even if the library is still broken.

## Take it for a Spin

Paste this whole block into a fresh terminal. It builds `ly` from source
before using it to build the summary. You don't need to run the exercises
or set any variables first. Adjust `projects` and the checkout paths if
your layout differs. You'll need the built compiler with its adjacent
stdlib, Bash, Python 3 and `cc`. Everything we build goes into one scratch
directory. No network, credentials or changes to the library checkouts.
Then we'll deliberately hide the codec project. Expect a directory error
and no new executable. Restore it and build again. Notice which manifest
knows where the codec lives.

```sh
(
set -eu
projects="$HOME/projects"
export LYRIC="$projects/lyric-candidate/build/O2/lyric"
JSON="$projects/lyric-libs/lyric-json/json"
UTF8="$projects/lyric-libs/lyric-utf8/utf8"
spin=$(mktemp -d)
echo "Scratch directory: $spin"
bash "$projects/ly/build.sh" "$LYRIC" "$JSON" "$UTF8" "$spin/tools"
LY="$spin/tools/ly"
test -x "$LY"
cd "$spin"
mkdir -p app/src reader codec
cp "$JSON/../examples/summary/main.ly" app/src/
printf '%s\n' '{"source":"src","dependencies":{"json":"../reader"}}' > app/lyric.json
python3 - "$JSON" "$UTF8" <<'PY'
import json, pathlib, sys
for name, source, deps in [('reader', sys.argv[1], {'utf8':'../codec'}),
                           ('codec', sys.argv[2], {})]:
    pathlib.Path(name, 'lyric.json').write_text(json.dumps(
        dict(source=source, dependencies=deps)))
PY
cd app
printf '%s' '{"library":"json","edition":2,"modules":["reader","writer"]}' > input.json
"$LY" build -o summary
./summary
echo 'Expected failure next: missing codec directory'
mv ../codec ../hidden
if "$LY" build -o broken; then exit 1; fi
test ! -e broken
mv ../hidden ../codec
"$LY" build -o recovered
./recovered
)
```

Both programs should print `{"library":"json","edition":2,"moduleCount":2}`.
Between them look for the missing codec path, not just any failure. We
never taught the application the name `utf8`. Remove only the printed
scratch directory when finished. Running the block again builds a fresh `ly`.
