# 5. Who brings the C files?

```text
Manifest.c_sources: [[u8]]   ordered relative names
        │ transfer the list on admission
        ▼
Project.c_sources:  [[u8]]   same names, now beside the project directory
```

These are value fields, not links to new objects. On admission the project
takes the array from the decoded manifest. Compiler arguments own their
finished strings independently of the project.

## Introduction

Our first networking client found `net.Socket`, type-checked and then
failed to link. The linker couldn't find `lyric_net_connect_local` or
`lyric_net_monotonic_ns`. We supplied two `--c-source` arguments by hand
and the same client passed its loopback test. Which project should know
that networking needs two C files, and what they're called?

## TL;DR

The project that supplies the native implementation names its files in
`lyric.json`. Its customers just name the project. Add this optional field
without changing the compiler, the seven lock fields or the launch protocol:

```json
{"source":"net","c_sources":["native/socket.c","native/wait.c"]}
```

**Review every declared project's native code before trusting the build.**
That includes transitive dependencies and projects no Lyric file imports.
Lyric's memory checks don't apply inside C. Native initialization can run
when the executable starts without a call from your program. A lock identifies
the selected Git tree; it doesn't certify the code, headers or toolchain.
No build hooks, compiler switches or shell commands come from this field.

## Read names before looking up files

Start with Chapter 4. Add the ordered list, initially empty, to `Manifest`
in Common. In the manifest reader, give `c_sources` its own seen flag. An
empty array is valid and still counts as present. Keep rejecting unknown
and repeated keys. Use the JSON reader's `begin_array` and `next_element`;
require strings. Skip whitespace and save each opening quote's byte offset
before decoding. Check the decoded bytes, not JSON spellings.

Require nonempty slash-separated components, none equal to `.` or `..`.
Reject NUL, leading, doubled and trailing slashes. The last component needs
at least one byte before a literal lowercase `.c`. Allow spaces. Scan by
component boundaries; never normalize a bad name into a good one. Compare
against earlier decoded names in this list: `valid.c` and `v\u0061lid.c`
are duplicates. This is spelling equality, not inode identity. On a bad
name or duplicate restore the opening offset and report `expected
project-relative .c file in c_sources` or `duplicate C source` respectively.
Keep the enclosing manifest path and zero-based byte diagnostic.

## A project is not an edge

Give `Project` its own field and use `replace(document.c_sources, [])` in
its constructor just as for requirements. In `Build.arguments`, process the
list when removing the owner from the pending queue, before traversing its
requirements. The executable project goes first. Keep the existing FIFO
order and the manifest's array order. Two parents can both need bindings to
the same child. Emitting the child's C on each edge would define its symbols
twice. Emitting only on Lyric imports would require a second discovery pass
and silently change what the project declares. Admission already gives us
one visit per project, including in cycles.

Use the owner's canonical **project directory**, not its Lyric source, the
application directory or a repository locator. For Git projects this points
inside the selected extraction. Never consult a working copy for fallback.
Keep the snapshot alive through the compiler child as in Chapter 2.

Declare the regular-file check in Common and implement it in `paths`.
The Lyric side builds the absolute path, appends a NUL and passes the byte
array and first relative byte offset to the C adapter. Remember the array
already passes a pointer and length. Validate bounds and termination before
using C strings. In a private mutable copy, temporarily terminate at each
relative slash. Require `lstat` to find a directory at every such prefix;
restore each slash. Require a regular final file using `lstat` too. Free the
copy on all exits. Don't open an input to find out whether it's a FIFO: the
open itself can wait for a writer. Don't use `stat` to approve a symlink.
This checks a stable workspace. It cannot prevent replacement between check
and compilation or restrict what C can include.

On refusal name the dependency route, the attempted path and `expected
regular C source without symlinks`. Return before publishing a new lock or
starting the compiler. The tagged sibling in the refusal test gives us a
pending pin before the next project fails. A local-only graph might have
nothing to publish even if we finished the lock too early. Only call
`finish_pins` after the complete traversal succeeds.

Otherwise append **two** owned arguments: `--c-source`
and the absolute name without an embedded terminator. No shell quoting.
Keep compilation and execution separate. `update` still plans without
compiling. No second lock for individual C files is needed.

## Exercises

1. Implement the reader, ownership transfer, path check and planner above.
   Trace two edges into one project and explain why both bindings survive.
2. Keep all thirteen earlier checks, using the commands and prerequisites
   in Chapters 1–4 and the README, including loopback and the two archive
   and relocation checks. Use a newly built manager, not one on PATH.
3. Add retained `LY5-NATIVE`. From the `ly` root in Bash, use Python 3,
   Git, a POSIX filesystem with symlinks and FIFOs, Apple command line tools,
   an absolute `LYRIC` with its deployed library, and `LY` pointing at your
   newly built manager. The compiler must accept repeated `--c-source PATH`
   pairs. Bootstrapping the manager alone does not test that option.
   The Python grader uses disposable local projects.

```bash
python3 -B graders/native.py "$LY" "$LYRIC"
```

Require exit zero and `LY5-NATIVE passed` followed by a newline on stdout.
The diamond has no imports. The wrapper records actual argument boundaries
and forwards to the compiler. Expect `main.c`, `right.c`, `native code/first.c`, then
`second.c` as absolute project-relative resolutions, each exactly once.
`right.c` precedes the shared leaf because the queue visits both siblings first.
A tagged dependency followed by a broken sibling must fail on `app -> later`
with `regular C source` and `absent.c`, exit 1 and empty stdout, without
invoking the compiler, publishing a lock or producing an executable.
The tagged case must supply exactly the released C bytes on both fresh and
transport-disabled builds, despite a working file returning 99 and then a
hidden origin. Remove the first executable; keep the lock byte-identical.
Every executable must exit zero with exactly `42` and a newline on stdout
and empty stderr.

For each malformed name and decoded duplicate require exit 1, empty stdout,
manifest path, offending `at byte N:` and the corresponding diagnostic on
stderr. For missing, directory, FIFO, leaf link and directory link cases
require exit 1, empty stdout and `app -> helper`, the full path and
`regular C source` on stderr. No compiler marker, executable or new lock.
A watchdog timeout is a failure, never a successful FIFO rejection.

## Take it for a Spin

From the `ly` root on Apple silicon macOS use Bash, Python 3, Apple command
line tools and trusted sibling checkouts: `../lyric` with its built O2
compiler (supporting repeated `--c-source PATH` pairs) and deployed library, and `../lyric-libs/{lyric-json,lyric-utf8,lyric-net}`.
Use the networking sources from its completed Chapter 3. Review the two
native adapters before proceeding. This compiles and runs local code, opens
one loopback listener and removes its temporary build. No credentials,
remote repository, installed manager or previous grader setup are needed.

```bash
(
  set -euo pipefail
  libs=$(CDPATH= cd ../lyric-libs && pwd -P)
  export LYRIC="$(CDPATH= cd ../lyric && pwd -P)/build/O2/lyric"
  d=$(mktemp -d)
  trap 'rm -rf "$d"' EXIT
  mkdir -p "$d/home" "$d/app/src" "$d/network"
  export HOME="$d/home" GIT_ALLOW_PROTOCOL=''
  bash build.sh "$LYRIC" "$libs/lyric-json/json" "$libs/lyric-utf8/utf8" "$d/tools"
  cp -R "$libs/lyric-net/net" "$libs/lyric-net/native" "$d/network/"
  cp "$libs/lyric-net/examples/framed-client.ly" "$d/app/src/main.ly"
  echo '{"source":"net","c_sources":["native/socket.c","native/wait.c"]}' > "$d/network/lyric.json"
  echo '{"source":"src","dependencies":{"net":"../network"}}' > "$d/app/lyric.json"
  (CDPATH= cd "$d/app" && "$d/tools/ly" build)
  python3 - "$d/app/a.out" <<'PY'
import socket, subprocess, sys
with socket.socket() as server:
    server.bind(('127.0.0.1', 0))
    server.listen(1)
    server.settimeout(4)
    with subprocess.Popen([sys.argv[1]], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
        try:
            child.stdin.write(f'{server.getsockname()[1]}\n'.encode())
            child.stdin.flush()
            peer, _ = server.accept()
            with peer:
                peer.settimeout(3)
                with peer.makefile('rb') as stream:
                    request = stream.read(5)
                    if request != bytes.fromhex('00 03 41 00 ff'):
                        raise RuntimeError(request)
                    peer.sendall(request)
                    out, err = child.communicate(timeout=4)
                    if (child.returncode, out, err) != (0, b'Echo matched\n', b''):
                        raise RuntimeError(child.returncode, out, err)
                    print(out.decode(), end='')
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
PY
)
```

Expect `Echo matched` and nothing else. The application never mentioned a
C file. Try locating the two paths it trusted: both belong to `network`.
