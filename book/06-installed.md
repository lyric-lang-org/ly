# 6. Who finds the installed library?

```text
Manifest ── c_libraries: [CLibrary] ──▶ CLibrary { name, minimum }
Project  ── c_libraries: [CLibrary] ──▶ CLibrary
```

Both arrows denote stored values. A **CLibrary** is a request, not an open
library. **Manifest** owns the decoded list until **Project** takes it. The
project already knows the route by which the application reached it. We can
say who needed a missing library without putting a back pointer in a request.

## Introduction

The letter example encrypts “Meet at noon” and then reads it back. Its author
knows which Lyric library to use. Why should that author also have to find
OpenSSL's headers and decide which file to give the linker?

Chapter 5 got the four C files to the compiler. Then compilation stopped at
an OpenSSL include. Supplying the headers solved only one problem. We also
needed the library, and in a confined build we learned that a perfectly good
link can still produce a program that won't start. The loader tried the
Homebrew name recorded in the dynamic library. The sandbox permitted the
physical installation directory but blocked that name.

## TL;DR

The project that uses OpenSSL declares one more member in `lyric.json`:

```json
"c_libraries": {"libcrypto": ">=3.0"}
```

The application still declares just its Lyric dependency. Ask the local
`pkg-config` for a compatible installation. Prefer the archive. Give the
compiler the include directory and the **exact file**. The source lock does
not pin either one. Rebuild after security updates to a static library.

## Read a request, not a command

Add `CLibrary` beside `Manifest` in Common. Keep both the name and the
minimum (including `>=`) as owned bytes. In the manifest reader, recognize
`c_libraries` once. An omitted or empty object adds nothing; projects that
need no installed packages must not even try to launch `pkg-config`.

Read each key with the JSON reader before checking for duplicates. `foo`
and `f\u006fo` name the same package. Save the opening quote position before
each name and value so you can point back to the offending one. Require an
ASCII letter or digit first, then letters, digits, `_`, `-`, `.` or `+`.
Refuse a `.pc` suffix: even `local.pc`, without a slash, made the lookup tool
open a file in our working directory. Refuse options and paths, not just
shell punctuation. A minimum is `>=` immediately followed by one or more
nonempty decimal components separated by dots. Let `pkg-config` compare
versions: 3.10 satisfies 3.9 but not 3.11. Neither floating point nor a
lexicographic comparison gets that right.

Transfer the list from the document to the project with `replace`, as for
`c_sources`. During the existing breadth-first walk, process each project's
requests in declaration order alongside its native sources. Include the root
and projects not imported by the program. Do this before `finish_pins`,
including on `update`. A bad installation may leave a fetched Git object,
but must not publish a pending lock or reach the compiler.

## Ask the machine that will build the program

For example, a shell user could ask:

```sh
pkg-config --keep-system-cflags --keep-system-libs --cflags --libs --static 'libcrypto >=3.0'
```

Use the trusted tool on `PATH` and the user's installed package metadata.
Don't install anything. Pass the expression as one argument, without the
shell quotes, to `posix_spawnp` in `entry.c`. Keep the system paths because
we need explicit directories. A missing executable calls for a PATH hint;
a missing or incompatible installation calls for the declaring route,
package, minimum and a hint to check `PKG_CONFIG_PATH` and the supported
flags. Keep the tool's stderr separate from its answer.

Lyric lends a NUL-terminated expression and a writable `ref` byte array.
The native adapter redirects stdout down a pipe. Close the parent's write
end, read before waiting, close the reader and reap the child even on error.
Waiting first can deadlock on a full pipe. Accept only EOF before the
16 KiB buffer fills and a normal zero exit. Return a count, not a pointer
into native scratch space. Truncate to that count before interpreting bytes.

The query returns `-2` when the tool is missing and `-1` on other failures.
Discard **all** output on either failure, even a plausible prefix. A missing
tool stops discovery. A failed static query permits a new dynamic query.
A second native call follows installation symlinks and reports the file kind:
2 for a directory, 1 for a regular file and 0 otherwise, including lookup errors.

## Select a file

`--static` changes which dependencies the tool reports. It does **not**
choose an archive. Both of our OpenSSL installations still said `-lcrypto`.
Passing that to the linker would let it choose the dynamic library again.

In Lyric, split on space, tab or newline. A backslash quotes a space or
another backslash; reject other escapes, dangling escapes and other control
bytes below 32. Accept exactly three attached fields in any order:
`-I/absolute/include`, `-L/absolute/lib` and `-lname` with a nonempty name
containing no slash or backslash. Reject extra flags rather than ignoring a
required dependency or passing through arbitrary options. This is a small
subset, not a general interpreter for package metadata.

Check the include directory and look for the regular file `libname.a` in
the reported library directory. Use the **link** name, not the package name.
Follow local installation symlinks. If the static query or selection cannot
supply that pair, query again without `--static` and look for `libname.dylib`.
Do not mix answers. If neither works, stop. There is no second compilation
attempt after a link failure, and finding a dynamic file does not guarantee
that the loader can open its recorded name.

For example, suppose `numbers` reports these bytes:

```text
-I/tmp/installed\ here/include -L/tmp/installed\ here/lib -lanswer
```

The package is `numbers`, but the link name is `answer`. Decode the spaces
before constructing the paths. These are four compiler arguments, one per line:

```text
-I
/tmp/installed here/include
--c-library
/tmp/installed here/lib/libanswer.a
```

Remove the archive. If the dynamic query reports the same flags and the
shared library exists, only the last argument changes, to
`/tmp/installed here/lib/libanswer.dylib`.

As each request succeeds, collect `-I` and the directory, then `--c-library`
and the absolute file in a separate list of option and path pairs. Check
**every** minimum, even for a package seen before. Emit each identical pair
only once in first-use order. Check the pairs independently: two libraries
may share a header directory. Our linker ignored a repeated archive with a
warning; inspecting the compiler arguments caught the mistake directly.

Why keep a separate list? In `--bind FROM -I TO`, the planner has recorded
a dependency named `-I`. If `TO` happens to be the include directory, a
search for adjacent strings in the whole command mistakes that binding for
an include option. The compiler never gets the real option. In the separate
list each option is followed by exactly one path. Advance two slots at a
time. When the queue drains, transfer the collected arguments to the end
of the compiler command before publishing pins.

## Exercises

1. Starting with Chapter 5, implement these changes. Use the same Apple
   silicon macOS prerequisites plus `pkg-config` on PATH. No OpenSSL is
   required by the grader. From the manager project root rebuild the pair
   and run all fourteen retained checks through [Chapter 5](05-native.md),
   including the archive and bundle checks. With `LY` and `LYRIC` the
   absolute paths to the newly built manager and compiler, also run:

   ```sh
   python3 -B graders/installed.py "$LY" "$LYRIC"
   ```

2. Read **LY6-INSTALLED** (retained). Python creates a real package named
   `numbers` linking `answer` under a path containing a space. First a
   recording compiler stops before language checks. Require exit 19, empty
   stderr and the exact NUL-terminated arguments on stdout, including both
   `--bind FROM -I TO` and a separate `-I TO`. This tests the planner, not
   whether the compiler accepts that name in a program. An unsatisfied
   later minimum must exit 1 with empty stdout and stderr containing
   `app -> later`, `numbers`, `>=3.11` and `pkg-config`. No compiler call,
   executable or first lock is allowed. With compatible requests, check
   exactly one include and one selected file. The archive returns 42 and
   the dynamic implementation returns 99. Both runs must exit zero with
   empty stderr and print exactly `42` then `99`, each with a newline. Only
   the archive disappears between runs; Git transport is disabled for the
   second. The source lock must remain byte-identical. Why would a test
   that only required a successful run miss a dynamic-only implementation?

## Take it for a Spin

Use a Chapter 6 `ly` on PATH, the local `lyric-crypto` checkout with the
manifest member above, and an installed OpenSSL whose `libcrypto` package
is visible to `pkg-config`. With the projects in their usual locations:

```sh
cd ~/projects/lyric-libs/lyric-crypto/examples/letter
ly run
```

You should read `Meet at noon`. Open the application's `lyric.json`. It
names `crypto`, not OpenSSL. Now look two directories up. That's where the
library author made the decision you didn't have to make. The program runs
locally, needs no credentials or network, and `ly run` removes its temporary
executable. There is no helper to configure or output file to clean up.

If discovery fails, try the `pkg-config` command under “Ask the machine
that will build the program.” Check the reported directories and the three
supported fields. A package can be visible but require flags we don't handle.
