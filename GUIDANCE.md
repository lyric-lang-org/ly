# Guidance for building ly

## What did I ask for, and what did I get?

The catalog can change its mind. A project should not change underneath its
owner. Keep three answers separate:

1. The catalog at lyriclang.org recommends a particular release today.
2. The project declares what it accepts. On an unqualified add, resolve the
   recommendation once and record the chosen implementation and major edition.
3. The lock records exactly what was selected, including transitive dependencies,
   immutable revisions and content hashes. A cache location is not an identity.

Working file names are `lyric.json` and `lyric.lock`. The encoding and command
spellings below are proposals, not a stable format or installed commands.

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

## Serve the build; don't take it over

Keep dependency sources outside the application's source tree. Share verified
immutable inputs, not writable build products. A Makefile, CMake project or
custom program should be able to resolve, fetch and obtain machine-readable
inputs without asking us to drive its compiler or linker. Try `ly resolve`,
`ly fetch` and `ly deps --json`. Include source roots, native requirements,
include paths and link inputs as needed. Pinning a wrapper does not pin the
system OpenSSL loaded at runtime. Report the distinction.

Give `lyric` explicit module locations. No network access, catalog policy or
mandatory manifest belongs in the compiler. A plain local build must still work.
The local prototype passes `--bind FROM NAME TO` for each dependency.
Both directories are source roots; NAME belongs to FROM. A list of directories searched in order
is tempting, but which `common` would JSON import if the application has one too?

A library is distributed as releases. A module is a directory loaded by import.
A language package determines naming, privacy and type contributions. A module
may contain several packages, and several modules can contribute to one package.
Importing sources must not silently alter file-local visibility or type identity.

First proposal: resolve internal imports relative to the supplying source root,
with explicit bindings for external dependencies. Keep legitimate contributions
within a library together. If two paths require incompatible providers of the
same logical package, report both paths instead of relying on search order.
For example, show `app -> report -> json@1` and `app -> sync -> json@2`.
Decide how intentional cross-library contributions work before allowing them.

## First demonstration, without a server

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
