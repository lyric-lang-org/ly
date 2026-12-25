# 3. Build a program you don’t have yet

## Introduction

Imagine starting with just a manifest and a main program. The manifest names
one hosted JSON library. How will the compiler find UTF-8, a library only JSON
knows it needs? Before we try to fetch either library, try an experiment that
needs no server at all.

## TL;DR

Classify a repository before looking for a directory. Check the same decision
when reading a lock. Give Git only the transport the request needs, and only
if the caller permits it. Select a tag once; replay the locked commit, even
when the tag moves. A cache hit needs no transport. Run only the local
project, and only from the executable that this invocation built.

## What you must build

Extend Chapter 2 without changing the seven lock fields. Starting from an
app that names one public Git HTTPS dependency, `ly build` must discover
its dependencies, lock the complete graph and produce `a.out`. Preserve
`build -o`. Treat a hosted URL as a locator, never a local directory.
A downloaded manifest may use projects inside its snapshot, not arbitrary
paths on the machine. Require explicit HTTPS for its external Git requests.

With a lock, verify both commit and tree. Recover missing objects by exact
commit or report the route, URL and revision before compilation. Only
`ly update` reselects locked tags; if selection fails, identify the route,
URL and tag and preserve the previous lock. `ly run` builds the current
project privately and returns the program's status. It accepts no remote
target. Keep all seven earlier checks and add the HTTPS, snapshot, loopback
and CLI checks below. Run all eleven commands in the README from the checkout root.

## Give the wrong answer somewhere to live

Ask for tag `v1` at `https://example.invalid/reader.git`. Chapter 2 treated
that string as a relative path. “Not a directory” sounds harmless. What if
there *is* a directory?

Put a real repository with that tag at `https:/example.invalid/reader.git`
under the app. The first directory is literally named `https:`. A filesystem
can treat the two slashes as one. Set `GIT_ALLOW_PROTOCOL` to the empty
string so no transport is allowed. The old tool failed again, but this time
Git told us it had tried **file** transport. Checking only the exit status
would have missed the bug twice.

In `Build.resolve_git`, recognize the decoded `https://` prefix before the
choice between matching a pin and resolving a fresh local repository.
If the declaring project's identity is hosted, reject a non-HTTPS Git
request here, even if a matching pin and all its objects already exist.
A cache hit saves a fetch. It grants no new access to local repositories.
For fresh selection, pass a validated URL unchanged to `select_tag` and
record it unchanged as the origin. Neither `repository_path` nor `lock_path`
applies to a URL. If the caller disables HTTPS, report that refusal with
the dependency route, URL and tag. A prefix test alone cannot validate a URL.

## Which spelling are we checking?

Remove one slash from the URL. `https:/example.invalid/reader.git` reached
Git's file transport even after we recognized `https://`. Yet placing `./`
in front of that same spelling deliberately names the local decoy. Check
the decoded request **before** normalizing it. A colon before the first slash
reserves a transport spelling. Only literal `https://` is supported here.

For this exercise accept a host of at most 253 ASCII bytes with dot-separated
labels of 1 to 63 letters, digits or hyphens, never starting or ending with
a hyphen. Require at least one slash-separated path component. Each must be
nonempty and contain only ASCII letters, digits or `-._~`, excluding the
whole components `.` and `..`. This subset excludes credentials, ports,
escapes, queries and fragments. Report `invalid Git locator` without echoing
the rejected text. Keep the earlier empty-string and NUL checks first.

Declare `hosted_origin` and `valid_git_locator` in Common and implement them
in the manifest module. Both readers need `import common` in their own file.
`json.common` belongs to JSON, and the planner's imports do not carry over.

The request and origin tell Git where to fetch. The owner tells `ly` which
manifest made the request. For a hosted repository root, use its URL as the
owner. For a project below it, append `#` and its directory relative to the
extraction root. Do not append to the parent project's directory: the child
might be its sibling. Keep the same seven fields.

Consider `https://example.org/nested.git#lib one#2`. The first `#` ends the
locator because our URL grammar excludes that byte. Validate the prefix as a
URL and the rest as a nonempty relative path with no empty, `.` or `..`
components. The space and second `#` belong to the directory. Only the owner
allows this suffix. Never pass it to Git. Joining with `/` instead once let
us write a lock that our own URL validator would reject on replay.

Try the loopback fixture's `lib one#2` helper. It requests `codec`. Inspect
that row's owner and unchanged codec URL, then disable transport and run the
nested client. Expect `41` and an unchanged lock.
Local identities still use Chapter 2's normalized path rule: normalization
has already removed the disambiguating `./`. Try corrupting each of the
three fields separately with a URL containing a synthetic password. Require
`update` to exit one with empty stdout, the locator diagnostic on stderr,
no password in that diagnostic and no change to the lock bytes.

## Keep the decision through the lock

Chapter 2 deliberately kept the request spelling separate from the origin.
A local request can start with `./` even though its normalized origin does
not. Keep that rule for local paths. If either the request or origin names
HTTPS, require the two strings to agree exactly. Check this in `decode_pins`
before using or replacing any rows. Even `update` must reject a malformed
lock and leave its bytes alone. Try swapping the URL and the local path in
both directions while keeping the real commit and tree IDs intact.

## Does a cached build need permission to fetch?

We first refused every HTTPS request at the top of `resolve_git`. That
passed the decoy check but broke an offline build with all its objects
already present. The URL tells us where to recover missing bytes. The
locked commit and tree tell us which bytes to use.

For replay, match the authorized request to its pin. In `ensure_commit`,
probe the private cache for the locked commit. On a hit, continue through the usual commit,
tree and extraction checks without contacting the origin. On a miss, pass
the recorded HTTPS URL unchanged to `fetch_ref`. Anchor only a local origin
to the app directory before Git changes directories. Request the full locked
commit ID, never the tag. If the server cannot supply it, report the missing
revision rather than silently selecting a newer one.

Try separating those decisions in the grader. Seed the cache by updating
from a disposable local repository. Hide that repository, disable all
transports and supply a matching HTTPS manifest and lock with the same
object IDs. Build to a new path. Require exit zero, empty build stdout,
and an unchanged lock. Run the resulting app: it must exit zero, print
`42` followed by a newline and leave stderr empty. The value comes from
the cached dependency. We supplied the lock ourselves, so this proves
replay, not that a server published those objects.

Restore the decoy, give the build an empty home and permit only `file`.
The decoy holds the exact locked commit. A mistaken local fetch could now
succeed. Require exit one, empty stdout and a diagnostic on stderr naming
`app -> json`, `cannot recover locked commit`, the full commit ID and the
HTTPS URL. No new executable may appear and the lock must remain byte for
byte unchanged. Matching bytes do not authorize a different transport.

## How far can a helper climb?

Suppose a pinned repository contains `helper` and `shared`. From `helper`,
`../shared` names another project in the same commit. Banning `..` would
break it. But `../../missing` takes one step outside the extraction. Our
first attempt reported “not a directory.” Even to discover that the directory
was missing, we had already asked the host the wrong question.

Check the walk **before** calling `resolve_directory`. In `Build.admit`,
check the manifest's source path before constructing the project. In
`Build.arguments`, check each editable dependency before looking up the
next project. Both calls know the declaring directory and the extraction
root. Pass those facts to one resolver. Without an extraction, keep the
ordinary working-directory rules.

Inside an extraction, reject absolute and empty requests. Compute the
starting depth from the declaring directory relative to the extraction
root: `.` starts at zero, `helper` at one. Read slash-separated components.
Skip empty components and `.`, add one for an ordinary name, and subtract
one for `..` only when depth is positive. Refuse the first step above the
root, even if the path would later come back. Resolve the original spelling
after the check. This works because Chapter 2 extracts directories and
regular files, never symlinks. Do not generalize it to arbitrary checkouts.

A Git repository request is a different operation from an editable edge.
The Chapter 2 local helper can still name a separate local Git repository.
That precedent does not authorize a hosted manifest to search the host.

## Exercise: narrow permission, never widen it

In `git.c`, distinguish an unset protocol list from an empty one. With no
caller restriction, allow just the transport needed for this operation.
Otherwise scan complete colon-separated entries. Pass Git that one protocol
if present, or an empty list if absent. For a local request `https:profile`
must deny `file` even though the last four letters match. `https:file` must
let the same request select the real commit and tree.

Give `run_git` an empty transport list for every cache operation. Even a
read can prompt Git to fetch a missing object. Only `fetch_ref` may request
a transport. Both tag selection and locked recovery use it: the caller
chooses the refspec, and the helper limits the child’s permission. Grant
`file` only for an absolute local path and `https` only for a validated URL,
subject to the caller’s list. Disable HTTP redirects and clear credential
helpers for this public fetch. The offline tests below do not establish
that a server will accept either refspec.

From the repository root, follow the [README](../README.md) build steps
and set `LY` and `LYRIC` to the absolute paths of the new manager and compiler. With Git and
Python 3 available, run the retained offline check:

```sh
python3 -B graders/https.py "$LY" "$LYRIC"
```

Expect exit zero and `LY3-HTTPS passed`. Read the [grader](../graders/https.py)
to see how `update` tests selection without compiling a program. Why does
the successful local control matter? Without it, disabling every transport
could look like a fix. This check does not demonstrate a hosted download.

Run the retained snapshot check from the same shell:

```sh
python3 -B graders/snapshot.py "$LY"
```

Expect exit zero and `LY3-SNAPSHOT passed`. The good update must exit zero
with empty stdout and lock the `good` tag. Each bad update must exit one
with empty stdout, name the route and request in stderr with `leaves snapshot`,
and preserve the previous lock byte for byte. Inspect both call sites too:
the diagnostic alone cannot prove that no earlier lookup took place.

## Exercise: move the tag, then lose the cache

Can you tell whether a build used the lock or just found yesterday’s objects?
Run the retained [loopback grader](../graders/loopback.py) from the same shell:

```sh
python3 -B graders/loopback.py "$LY" "$LYRIC"
```

This Mac exercise needs Python 3 with TLS, `/usr/bin/openssl`, Git with
`http-backend` and permission to listen on loopback. It creates disposable
repositories and a temporary certificate. Only the test cache’s Git config
trusts that certificate and maps the test URL to the listener’s port. No
system trust change or public account is needed. Even with global and system
configuration disabled, Git still reads the cache’s own configuration.
Treat that directory as trusted input, not just a bag of objects.

1. Start empty. The app names only `reader`; `reader` names `codec`. Require
   an upload-pack request for each repository and compare both lock rows
   with the repositories’ actual commits and trees. The app prints `42`.
2. Put the change that would print `43` on an orphan branch in `codec`
   and move `v1` there. A descendant would let a mistaken fetch of the new
   tag bring along the locked commit as history. Keep the old commit
   advertised under a different tag. Set aside the whole
   cache and initialize an empty one. Require both transfers again. A new
   executable must print `42` and the lock must be byte-for-byte unchanged.
3. Disable every transport. Build to a new path. Require `42`, no server
   requests and the same lock bytes.
4. Run `ly update` with HTTPS permitted. Check the new codec commit and
   tree in the lock. Build offline again. Only now should you see `43`.

Check what the compiler receives on all four builds. A changed comment can
leave the answer unchanged. Give each build a fresh observation directory.
Before the temporary extraction disappears, have a compiler wrapper record
both `--bind FROM NAME TO` edges and copy each target directory. Then exec
the real compiler with the original arguments. The app’s source root must
bind `reader`, and that target must in turn bind `codec`.

Compare each copy’s file names and bytes with the expected source: here,
just `main.ly` from `git cat-file blob COMMIT:src/main.ly`. Choose `COMMIT`
from the fixture’s independent record, not the lock under test or the moving
working tree. The lock tells us what the manager selected; the bindings and
copies tell us what it delivered.

Expect exit zero and `LY3-LOOPBACK passed`. The four builds above and
their update must exit zero with empty stdout. Each app must exit zero with just the stated number and a
newline on stdout and empty stderr. The grader captures these outputs.

The second tag keeps the old commit available. The grader observes recovery
of the locked bytes after the tag moves. It does not observe the exact ref
requested: fetching all advertised tags could also recover those bytes.
Inspect the argument passed to `fetch_ref` in `ensure_commit` for that
separate question. We did not test whether a public server will supply an
unadvertised object. A lock cannot make a host retain the bytes.

Now keep the updated lock, set aside the cache again and replace only the
fixture’s `codec` repository. Give it a working `v1` tag but no copy of the
locked commit. Check the object inventory, not just the tip of the tag.
Require a response from `/codec.git/info/refs` so an outage cannot stand in
for a missing revision.

The build must exit one with empty stdout. Require `app -> reader -> codec`,
`cannot recover locked commit`, the full locked commit ID and the codec URL
on stderr. Use a compiler that leaves a marker if invoked. Neither the marker
nor the requested executable may appear. Compare the lock byte for byte with
its saved contents. A working tag is not a substitute for a missing commit.

Finally, move `reader`’s `v1` to a new commit and run `ly update`. Let the
server transfer `reader` but return HTTP 503 for `codec`’s refs. Check that
the transfer preceded the outage. Otherwise an immediate failure would tell
us nothing about publishing a partially updated graph.

Require exit one, empty stdout and `app -> reader -> codec`, `cannot prepare`,
the codec URL and `at tag v1` on stderr. The compiler marker must stay absent.
The cache can gain objects, but the lock must remain byte for byte unchanged.
Publish decisions only after the entire graph succeeds.

## Exercise: which program did you run?

Build a local program that prints `41`. Leave `a.out` there and change the
source to print `42`. If `ly run` prints `41`, it launched yesterday’s program.
Even printing `42` is not enough: did it overwrite the executable you kept?

In `entry.c`, accept bare `build` with output `a.out` alongside `build -o OUTPUT`.
Accept `run` alone, never a URL. Require the same absolute `LYRIC` compiler path
as for build. Allocate the private build directory before planning a run and
choose a fresh program path inside it. Start with failure status. Only a
successful compiler exit permits an attempt to launch that exact path.
Never search the shell path or fall back to `a.out`.

Use one spawn-and-wait routine for compiler and program. Wait for the specific
child, retry interrupted waits and propagate its status. Close the project
lock after the build, before starting the program. Otherwise the program could
block its own update. Keep scratch alive until the child exits, then remove it.
The lock protects the build; the private directory holds the running output.

From the repository root with the same build variables, run the retained check:

```sh
python3 -B graders/cli.py "$LY" "$LYRIC"
```

Expect exit zero and `LY3-CLI passed`. The real build exits zero silently;
`./a.out` prints `41` and `ly run` prints `42`, each with a newline, empty
stderr and status zero. The original executable must remain byte-identical.
The test compiler then separates cases the real compiler rarely produces:

- Write an executable but exit 23. Preserve that status and the compiler’s
  `compiler rejected input` diagnostic. Do not start the program.
- Exit zero without an executable. Report its missing path on stderr and exit
  one. Neither failed run may write stdout or create the program marker.
- Produce a program that takes the directory lock exclusively without waiting.
  It must create the marker, print `unlocked` and a newline, leave stderr empty
  and return 37 through `ly`. Check scratch removal after all three cases.
- Reject `run` with a URL before compilation: exit two, empty stdout and
  `usage:` on stderr.

## Take it for a Spin

Can you run the summary example after both repositories disappear? Start
in the `ly` checkout on a Mac with Bash, Git, the developer tools and the
matched compiler and libraries. Adjust the first two paths for your checkouts.
This local rehearsal uses no network, credentials or public tags. Only copies
get commits. It runs the example, so use trusted sources. The subshell removes
its temporary home, repositories and build products when it exits.

```bash
(
  set -euo pipefail
  export LYRIC="$PWD/../lyric-candidate/build/O2/lyric"
  libs="$PWD/../lyric-libs"
  work=$(mktemp -d /private/tmp/ly-spin.XXXXXXXX)
  trap 'rm -rf "$work"' EXIT
  export HOME="$work" GIT_CONFIG_NOSYSTEM=1 GIT_ALLOW_PROTOCOL=file
  bash build.sh "$LYRIC" "$libs/lyric-json/json" "$libs/lyric-utf8/utf8" "$work/out"
  export PATH="$work/out:$PATH"
  cd "$work"
  mkdir json utf8 app app/src
  cp -R "$libs/lyric-json/json" json/
  cp -R "$libs/lyric-utf8/utf8" utf8/
  echo '{"source":"utf8"}' > utf8/lyric.json
  echo '{"source":"json","dependencies":{"utf8":{"git":"../utf8","tag":"demo"}}}' > json/lyric.json
  for repo in utf8 json; do
    git -C "$repo" init -q
    git -C "$repo" add .
    git -C "$repo" -c user.name=Demo -c user.email=demo@example.invalid commit -qm demo
    git -C "$repo" tag demo
  done
  cd app
  cp "$libs/lyric-json/examples/summary/main.ly" src/main.ly
  echo '{"source":"src","dependencies":{"json":{"git":"../json","tag":"demo"}}}' > lyric.json
  ly build
  cat lyric.lock
  printf '\n'
  cp lyric.lock ../saved
  echo '{"library":"json","edition":2,"modules":["reader","writer"]}' > input.json
  ./a.out
  mv ../json ../hidden-json
  mv ../utf8 ../hidden-utf8
  rm a.out
  GIT_ALLOW_PROTOCOL='' ly run
  cmp lyric.lock ../saved
)
```

Look for two decisions in the lock even though the app requested only JSON.
JSON requested UTF-8. Expect `{"library":"json","edition":2,"moduleCount":2}`
twice and no output from `cmp`. Removing `a.out` rules out accidentally launching the first build.
This proves local replay, not hosted selection. For public use, JSON's own
release must name a hosted UTF-8 release. Tagging a manifest that still
requests an editable sibling cannot supply that dependency to a new user.
