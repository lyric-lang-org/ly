# Guidance for building `ly`

**Automate the work. Keep the project's decisions explicit.**

## What did I ask for, and what did I get?

Suppose a library returns 42 at tag `v1`, 43 at the latest commit and 44
in the maintainer's working copy. An editable path gets 44. A first build
requesting `v1` gets 42. Move the tag to 43 and build again: still 42.
Only after `ly update` selects the new commit should the next build get 43.

### What works today

[Chapter 1](book/01-local-build.md) builds editable projects.
[Chapter 2](book/02-git.md) adds trusted local Git repositories.
See the [README](README.md) for bootstrap and grader commands.

- `lyric.json` records each project's requests. A path names an editable
  project; a Git repository and tag request a committed snapshot.
- `ly build -o OUTPUT` follows the whole declared graph. On the first build
  with Git dependencies it records the selections in `lyric.lock` after
  resolving the graph but before compiling. Fixing a syntax error tomorrow
  shouldn't change today's selection. Editable files remain editable.
- The lock records each Git request in the context of the project that made
  it, along with the selected origin, commit and root tree. The cache supplies
  the bytes. If the cache lacks a locked commit, fetch that exact commit from
  the recorded local repository or stop. Never substitute the current tag.
- `ly update` deliberately reselects without compiling. If a dependency
  fails, the previous lock stays intact. A failed update can add objects to
  the cache without changing the project's decision.

**One revision per library in an executable built from source.** For local
Git, identify a library by its canonical repository. Two tags
selecting the same commit share one snapshot; keep each importer's binding.
If they select different commits, stop before invoking the compiler and
show both dependency paths, tags and commits. Don't wait for a collision
in the source: some declarations could combine silently.

Reject an editable project and a pinned copy of it in the same source graph,
even if their files match today. A helper inside a snapshot belongs to its
repository at its path within that snapshot. Moving the temporary extraction
must not change who requested a dependency.

## Next: public Git over HTTPS (Chapter 3)

Start with an application that declares only [JSON](https://github.com/lyric-lang-org/lyric-json).
Can it build on a machine with neither JSON nor [UTF-8](https://github.com/lyric-lang-org/lyric-utf8)
installed? Publishing both repositories didn't solve this: JSON's current
`../lyric-utf8` request asks for an editable sibling. Don't silently turn
that path into a download. Give the hosted example an explicit Git request
for UTF-8 in JSON's own manifest. The app shouldn't have to repeat it.

Try public HTTPS without hardcoding GitHub. A URL says where to look; it
isn't a permanent identity for a library. Decide how to handle redirects,
relative requests and inaccessible revisions. A downloaded manifest must
not gain permission to read arbitrary local projects or run install scripts.
Keep credentials and private repositories outside this first experiment.

Start with an empty cache. Check the actual bytes the compiler receives,
not just the program's output: a change to a comment can leave the answer
unchanged. Move tags in controlled fixtures, disconnect the origins, delete
the executable and rebuild. Require the original bytes and unchanged lock.
Test a cold replay, an unavailable pinned commit and an interrupted update.
A digest checks content against a trusted record; it doesn't identify a
trustworthy publisher.

Try bare `ly build` with a sensible output default and `ly run` for a local
project. Fetching is not permission to execute. Defer remote execution and
parallel downloads. Develop independent graders alongside the implementation;
test the walkthrough in a fresh shell without running the exercises first.

## When to move on from `ly`

Finish Chapter 3 with the hosted JSON → UTF-8 build, including cold and
offline replay, retained graders, independent reconstruction and a human
walkthrough. Then distribute a matched compiler, standard library and `ly`
through lyriclang.org. On a clean Mac with the documented prerequisites,
start without either Lyric tool installed and build the application from
its sources and manifest. That's the stopping point for this round of `ly`.

Next, execute the existing Ensemble construction book in Lyric. Use its
behavioral requirements and graders, not a line-by-line translation of the
C# implementation. Let real application needs drive the first native
library boundary. Build missing libraries with their own construction
knowledge and checks. Carry what we learn into the Puffin codebook.

Don't make a catalog, private authentication, automated publishing,
parallel downloads or a general native dependency manager prerequisites
for that experiment.

## How `ly` and the compiler divide the work

Give `lyric` explicit module locations. No network access, catalog policy or
mandatory manifest belongs in the compiler. A plain local build must still work.
`ly` passes `--bind FROM NAME TO` for each dependency. Both directories
are source roots; NAME belongs to FROM. A search path is tempting, but
which `common` would JSON import if the application has one too?

A library is distributed as releases. A module is a directory loaded by import.
A language package determines naming, privacy and type contributions. A module
may contain several packages, and several modules can contribute to one package.
Importing sources must not silently alter file-local visibility or type identity.

Internal imports resolve under the supplying source root. Keep legitimate
contributions within a library together. How to distinguish intentional
cross-library contributions from incompatible providers remains open.
Report both paths rather than relying on search order, for example
`app -> report -> json@1` and `app -> sync -> json@2`.

## Proposed: serve the build; don't take it over

Keep dependency sources outside the application's source tree. Share verified
immutable inputs, not writable build products. A Makefile, CMake project or
custom program should be able to resolve, fetch and obtain machine-readable
inputs without asking us to drive its compiler or linker. Try `ly resolve`,
`ly fetch` and `ly deps --json`. Include source roots, native requirements,
include paths and link inputs as needed. Pinning a wrapper does not pin the
system OpenSSL loaded at runtime. Report the distinction.

Keep three tasks separate, in this order:

1. Build the executable from source. This is the current task.
2. Produce native shared libraries (for example, `.so` on Linux) for
   C-like clients and for Lyric clients.
3. Wrap whole shared libraries for use from Lyric, both C-like and Lyric.
   For Lyric, support exposed methods on class objects and dynamic extension,
   not just C function signatures. The interface design is still open.

A separately built shared library can bring its own private dependencies.
Duplicates across that boundary are acceptable; the source resolver does
not enforce a process-wide version rule.

## Proposed: catalog selection

The following commands and policies are ideas to test, not a stable interface.
The website knows what is available. The project knows what it requires.
The lockfile knows what it selected. The compiler knows what it means.

A future catalog at lyriclang.org could change its recommendation without changing
an existing project. On an unqualified add, resolve the recommendation once
and record the implementation and major edition. The project says what it
accepts; the lock says exactly what it selected, including transitive inputs.

- `ly add json` starts with the recommendation. `ly add json@2` requests an
  edition; `ly add json@2.3.1` requests an exact release. Resolve names within
  an unambiguous series. Two forks numbered 2.3.1 need not share a single byte.
- `ly update` deliberately revisits choices within requirements. Switching
  implementation or major needs an explicit change. Explain conflicts before
  changing either file; leave the last working selection intact on failure.
- `ly build`, `ly test` and `ly run` serve simple projects. Use the lock rather
  than asking for today's recommendation. Report inconsistent requirements or
  missing or corrupt locked inputs; don't substitute whatever is available.
- `ly exec` would run an application without installing it globally or adding
  it to this project. Fetching is not permission to execute. Avoid implicit
  install scripts; make the selected identity and execution decision explicit.

## Proposed: release tracks and patch selection

Maintainers may label releases legacy, stable or testing. Show each track's
latest approved patch separately from the exact combinations tested together.
A label guides selection; a test records evidence, not an exact requirement.
Prefer stable throughout a stable build. For a new edition, deliberately try
testing, showing any stable fallbacks. Freeze the graph before starting a book
execution. Reproduce an existing edition with its recorded lock.

On fresh resolution or explicit update, prefer the newest eligible patch in
the chosen line that satisfies the whole graph. A security fix need not wait
for every downstream test; disclose advisories and missing coverage. If a
pin blocks a fix, explain which paths need a change or a port. Never override
an exact requirement, infer ranges from Git tags, or silently change a lock.

## Proposed: share compatibility ports, not just conflict reports

Bill Cox's goal is for teams to choose different upgrade schedules without
forcing upstream maintainers to change or paying twice for the same port.
When JSON requires UTF-8 v1 and XML requires v2, normally try moving JSON
forward. A team staying on v1 can instead sponsor an XML backport. Either
way the executable still builds with one UTF-8 revision.

Look for existing work on lyriclang.org by the dependent's base revision
and the desired dependency revision. Try a manifest-only change first in
isolation. If necessary, adapt the client and its construction knowledge.
Run the original independent graders and the consuming application's checks;
report coverage and failures, not an unconditional compatibility claim.

A sponsor can authorize agent work with a budget. Ordinary builds neither
spend tokens nor silently override pins. Offer the result for inspection as
a separate, attributed proposal with its upstream links, exact revisions,
changes, licenses and evidence. Require permission to publish and explicit
trust to adopt. Pin the accepted port and dependency in the consuming graph;
never misrepresent the port as an upstream release.

## Later: automate use, keep releases and credit durable

> Never lose knowledge. Give credit where credit is due. — Bill Cox

- Later, consider running a file, URL or catalog name without a permanent
  installation. Read manifests early, overlap independent downloads and reuse
  verified inputs. A consumer needn't fetch the entire book to run a program.
  Keep the execution trust decision separate from fetching. Whether a separate
  `ly exec` is useful remains open.
- Chapter 4: `ly publish --dry-run` previews checks. `ly publish` prepares new
  libraries and updates for authenticated maintainer approval. Pin source,
  dependency selections, license, construction book, graders, knowledge patches,
  credits and verification evidence, including reconstruction limits. Preserve
  access even if the Git host disappears. Publishing is not recommending.
- `ly deprecate` should record scope (release, edition or library), reason and
  possible replacement. Warn and avoid new default selections without erasing
  history or breaking locked builds. Record reversals. Maintenance status and
  security advisories are distinct facts.
- `ly history` and each library's accessible lyriclang.org history page should
  read the same portable record. Offer credits, lineage, releases and JSON.
  Link multiple parent releases, original repositories and known revisions;
  distinguish forks, ports and ideas from dependencies. Preserve who contributed
  what, including people and named AI collaborators, separately from current
  stewardship, ownership and licensing. Record reasons, failed approaches and
  evidence, not private transcripts. Review inferred credit and retain corrections.
  A repository move or a rewrite should not erase the history of an invention.
- Chapter 5: each declared project can supply explicit project-relative C
  sources once. Review the entire graph, including unimported projects:
  C is outside Lyric's memory safety guarantees. Keep build hooks out.
- Later: discover libraries and recommendations. Try publishing UTF-8 and
  JSON first, then adding JSON alone to a new application. Chapter boundaries
  and command spellings are provisional.

## Later catalog demonstration, without a server

1. Supply pinned JSON sources with the bootstrap inputs so building `ly` does
   not require a previously installed `ly`. Use a local catalog and cache.
2. Add JSON to a tiny consumer. Resolve, fetch, verify and lock. Run the client
   through both the default build and an independent build using exported inputs.
   Move the cache and try an application with a same-named internal module.
3. Change the catalog recommendation. A fresh unqualified selection should see
   the change. Disconnect the catalog and rebuild the old project from its cache.
   Compare actual source hashes, not just output or displayed version strings.
4. Try exact and edition requests, a permitted update, a conflicting dependency
   and tampered cached bytes. Verify the intended refusal and unchanged prior
   lock on failure. Offline with missing bytes must fail clearly.

Build the independent checks and record the reasoning as we go. Teach the
observed behavior in the executable specification. Leave publishing, remote
trust policy, a general solver and a new build language out of this experiment.
