# 4. Move the tools together

## Introduction

We put `ly`, `lyric` and the standard library in one directory and asked
`ly run` to build a program. It printed usage and exited 2. How had the
command passed our tests? We always told it where the compiler lived.

## TL;DR

Ship one directory. Put that directory on `PATH` and leave `LYRIC` unset.
The shell finds `ly`; `ly` finds its own compiler; the compiler finds its
own standard library. Move the whole directory and the three still agree.

## Which directory?

Suppose `bin/ly` is a symbolic link to `Tools for Lyric/ly`. An old
`bin/lyric` sits beside the link. Which compiler should we run?

The link tells the shell how to start the manager. It tells us nothing about
which compiler we shipped. Neither does the application directory. Searching
there could even run a program supplied by the project.

Keep the decision in `entry.c`. Validate the command first. `update` needs
no compiler. For `build` and `run`, an explicit absolute `LYRIC` still wins:
we use that to try a development compiler. Reject a relative or empty setting
with status 2 and explain how to supply an absolute path or unset it.

Only when the variable is absent, ask macOS for the running executable with
`_NSGetExecutablePath` from `<mach-o/dyld.h>`. Ask for the required size,
allocate that many bytes, then ask for the name. It can still name the link!
Resolve it with `realpath` **before** replacing the final component with
`lyric`. Free the temporary name even on failure. Report lookup errors and
stop rather than trying another search.

Give `main` space for the resolved path (`PATH_MAX`) plus room for the new
filename. The compiler pointer must stay valid after the helper returns,
through planning and launch. Put the absolute name in `args[0]`, spaces and all. Lookup or launch
failure returns status 1. If the compiler is missing, print the attempted
path to stderr whether it came from `LYRIC` or sibling discovery. Never
fall back to a different compiler.

## Build the pair

Write `package.sh` for Apple silicon macOS. It takes four directories:
compiler project, JSON project, UTF-8 project and a **new** output directory.
The first three are trusted project roots, not source subdirectories. Locate
`ly`'s sources relative to the script. Use physical absolute paths, clear
`CDPATH` for directory lookups and quote each argument.

1. Create the output directory exclusively. Make a temporary staging directory
   inside it and arrange to remove just that staging directory on exit. Stop on
   errors. Never empty an existing output directory.
2. Run the compiler project's `tools/package.sh` with its `build/O2`, the
   compiler project root and a fresh staging destination. Use the resulting
   `lyric/` directory. The deployed `stdlib/` contains native support missing
   from the source-only tree. Let the compiler packager own that choice and
   its seven notices.
3. Run this project's `build.sh` with the **staged** `lyric/lyric`, the JSON
   project's `json/`, the UTF-8 project's `utf8/` and a fresh build directory.
   Install the resulting `ly` beside the compiler with mode 755. Copy each
   project's `LICENSE` into `lyric/third_party/NAME/LICENSE` for `ly`,
   `lyric-json` and `lyric-utf8`. These libraries went into the manager itself.
4. Archive only `lyric/` from its parent with gzip tar and `COPYFILE_DISABLE=1`
   to omit Mac metadata. Rename the finished archive on the same filesystem to
   `lyric-macos-arm64.tar.gz` in the output directory. A partial write must
   never acquire the release name.

## Exercises

Implement discovery and packaging starting from Chapter 3. From the `ly`
root in Bash, use the README prerequisites, a built sibling `../lyric`
(`make` there first), and both library projects under `../lyric-libs`.
The Python graders are independent of the C, Lyric and Bash implementation.
Both new checks are retained. No public network is needed for the exercises.

When preparing a restricted compiler checkout, include the public
`graders/distribution/attribution.py` alongside the packaging script and
notice files. The archive grader runs this checker; a missing checker is a
setup failure, not evidence of missing notices.

**Confined execution.** If `/private/tmp` is off limits, ask for the
[Chapter 2 harness](02-git.md) before starting. Use a writable absolute
workspace path for the exercise below and for both run and extraction
scratch directories in a disposable copy. Check the longer path against
both the creation buffer and the later checkout limit. Use only the random
directory basename for the fetch ref, not a fixed offset into the path.

Clang needs writable scratch space too. Exporting `TMPDIR` in the outer
shell isn't enough: the bundle and CLI checks build fresh environments.
In the disposable harness, supply a writable workspace `TMPDIR` at manager
startup if it is missing. A clean `update` can need scratch space for Git
checkout before any compiler starts, so setting it only for Clang misses
that path. Keep compiler
selection, transport restrictions and assertions intact. The loopback
check also needs a local listener; report a denied bind as blocked, not
as a pass.

```bash
set -euo pipefail
compiler=$(CDPATH= cd ../lyric && pwd -P)
libs=$(CDPATH= cd ../lyric-libs && pwd -P)
j=$libs/lyric-json
u=$libs/lyric-utf8
t=$(mktemp -d /private/tmp/ly4.XXXXXXXX)
bash package.sh "$compiler" "$j" "$u" "$t/new output"
archive="$t/new output/lyric-macos-arm64.tar.gz"
python3 -B graders/archive.py "$archive" "$compiler" "$j" "$u"
tar -xzf "$archive" -C "$t"
LY=$t/lyric/ly
export LYRIC=$t/lyric/lyric
JSON=$j/json
UTF8=$u/utf8
python3 -B graders/bundle.py "$LY" "$LYRIC"
```

Require exit zero and `LY4-ARCHIVE passed` and `LY4-BUNDLE passed` respectively.
Read the public graders for exact stream comparisons. The archive check runs
compiler attribution, checks unique regular file entries and owner execute
bits on both tools, and compares compiler, deployed library and three added
licenses byte for byte. Removing JSON's license left all seven compiler
notices intact. The archive check caught the omission.

The bundle check moves the tools, uses a symlink and decoys, and tests both
selection and refusal. Leave the working sibling in place when `LYRIC` names
an absent compiler. Require status 1, the missing override path on stderr and
no `a.out`. Removing both compilers would let a silent retry go unnoticed.
A directory that works can still be packaged wrongly;
an archive with the right files can still launch the wrong compiler.

In the same shell run all eleven earlier `python3 -B graders/…` commands
from the [README](../README.md), starting with `run.py`, **without** its
build or variable assignments. That checks the planner source and uses the
extracted pair for the remaining commands. Require all earlier passes too.
Remove the temporary output with `rm -rf "$t"` when done.

## Take it for a Spin

Try this independently from the `ly` root in Bash with the same sibling
projects, a built compiler, Apple command line tools and the JSON `v0.1.0`
tag available locally for its example. After packaging, we use the checkout
only to copy the application's main file. An archive user with a local app
needs neither library checkout: the manifest tells `ly` what to fetch.
This walkthrough builds a private archive, contacts
GitHub over HTTPS for public source without credentials, and executes the
local example. Use trusted sources. Nothing is installed. The subshell removes
its temporary home, cache and output on exit.

```bash
(
set -euo pipefail
t=$(mktemp -d /private/tmp/ly-spin.XXXXXXXX)
trap 'rm -rf "$t"' EXIT
j=../lyric-libs/lyric-json
bash package.sh ../lyric "$j" ../lyric-libs/lyric-utf8 "$t/out"
mkdir "$t/My Tools" "$t/home" "$t/app" "$t/app/src"
tar -xzf "$t/out/lyric-macos-arm64.tar.gz" -C "$t/My Tools"
git -C "$j" show v0.1.0:examples/summary/main.ly > "$t/app/src/main.ly"
cat > "$t/app/lyric.json" <<'JSON'
{"source":"src","dependencies":{"json":{"git":"https://github.com/lyric-lang-org/lyric-json.git","tag":"v0.1.0"}}}
JSON
cd "$t/app"
env -i HOME="$t/home" PATH="$t/My Tools/lyric:/usr/bin:/bin" /bin/bash <<'APP'
set -euo pipefail
GIT_ALLOW_PROTOCOL=https ly build
cat lyric.lock
printf '\n'
cp lyric.lock ../first.lock
printf '%s\n' '{"library":"json","edition":2,"modules":["reader","writer"]}' > input.json
./a.out
rm a.out
GIT_ALLOW_PROTOCOL='' ly run
cmp ../first.lock lyric.lock
APP
)
```

Look for two decisions in the lock. We named JSON. Who named UTF-8?
JSON's own manifest did. Both runs should print
`{"library":"json","edition":2,"moduleCount":2}` and `cmp` should be silent.
We removed the first executable and denied Git all transports for the second
run. The new build needed the cache, but no compiler setting from our shell.
This tests relocation on the build machine, not a download on a clean Mac.
