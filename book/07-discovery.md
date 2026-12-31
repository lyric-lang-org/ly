# 7. What does the catalog recommend?

```text
file or HTTPS -> document bytes -> temporary rows -> search or info
```

One invocation owns the bytes and decoded rows. There is no edge to Build,
its dependency graph or its locks.

## Introduction

Can you ask which library handles TCP before creating a project? A discovery
command that insists on finding a compiler or acquiring a project lock has
already done too much. An answer is information, not permission to install.

## TL;DR

Use ly search TERM to find names and ly info NAME to see one group's
releases and optional recommendations. Add --catalog FILE after the term for
an offline query. No source acquisition or project update follows.

## Read a group at a time

A v1 document is one JSON array of 2 to 1,024 rows, at most 1,048,576
bytes including whitespace. Each row is an array of nonempty strings. In
this first version require printable ASCII (32 through 126) after decoding.
In particular a JSON escape must not smuggle a newline into a result.

```json
[
  ["lyric-catalog-v1"],
  ["library", "fish", "Small TCP client"],
  ["release", "fish", "v1", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"],
  ["recommend", "fish", "Stable", "v1", "2026-01-01", "Works", "Report"],
  ["library", "pond", "Local server"]
]
```

These are fictional records. Require the exact header and row widths above.
A unique library name opens a group with a description. A release in that
group repeats its name and gives a unique tag within the group and a full
40- or 64-digit lowercase hexadecimal commit ID. A recommendation repeats
the library name and gives a track (Legacy, Stable or Testing), a previously
listed tag in this group, date, reason and evidence. Allow at most one row
per track per group. The last three fields are display text, not verified
claims. A missing track has no default. Neither file order nor a high
version number makes a release Stable.

Keep a byte cursor and a temporary array of rows. Use json.begin_array and
json.next_element at both levels, json.string_value for each field and
json.finish to reject trailing input. Check widths before indexing. Remember
the current library row's index. Look back over earlier groups for a duplicate
library, but only within this group for a duplicate tag or track or a matching
release. The row limit bounds these scans. Reject unknown kinds. Validate
the entire document before showing anything: a good first match cannot
excuse a bad last row. The rows are values discarded after this operation.

## Leave the build path early

In entry.c recognize both commands before compiler lookup and locking. Require
one nonempty argument of at most 256 bytes and optionally --catalog plus a
nonempty path. Reject wrong arity, an empty or oversized name or term, an unknown option,
or an empty file path before acquisition. Exit 2 with empty stdout and this
single LF-terminated line on stderr:

```text
usage: ly info NAME [--catalog FILE] or ly search TERM [--catalog FILE]
```

 Keep the
argument alive in argv while lyric_entry runs. Expose the mode, argument and
document through C functions, using caller-sized ref byte arrays as for lock
input. Dispatch in Lyric main before constructing Build. Leave the process
status at failure until the command reports success.

Open an explicit file nonblocking, require a regular file and read to EOF.
Retry interrupted reads. Probe one extra byte at capacity. Exactly 1,048,576 bytes followed by EOF
is allowed. An extra byte fails the read (`ly: cannot read catalog`). An
empty file reads successfully but fails validation (`ly: invalid catalog`). Never fall back to
the network on file errors. Otherwise execute /usr/bin/curl directly, with
-q first to ignore configuration, --silent --fail --proto =https --max-time 15
and --write-out %{http_code} for https://lyriclang.org/catalog.json. Do not
follow redirects or send the term. This contacts the site; the operator can
observe the request. HTTPS does not prove an author's endorsement.

Pipe stdout to the parent. Close unused ends, drain before waiting so a full
pipe cannot deadlock the child, close the reader even on overflow and reap
the child. Allow three extra bytes for the appended HTTP code. Require both
exit zero and suffix 200, then remove the suffix. A redirect can exit zero;
a failed transfer can report 200. Neither proves a complete response alone.

Search for an ASCII case-insensitive substring of name or description. Print
one name: description line per matching group in order, even if both fields
match. No matches is a successful empty search. Info matches a name exactly.
Print the heading and its rows in order, stopping before the next library.
Lyric reserves break; use the loop condition. If no track appeared, append
No recommendation. on its own line. Do not infer it from a release.

## Exercises

Start with Chapter 6, rebuild using its tools and run all sixteen retained
checks through that chapter. From the manager root with LY the absolute path
to the new binary, run the additional retained Python check:

```bash
python3 -B graders/catalog.py "$LY"
```

LY-CATALOG compares exit, stdout and stderr exactly without normalization.
Success is exit zero, empty stderr, and LF after every line. The grader
checks the fictional output below, an unendorsed library and a missing ID,
then recommends v1 for pond without a preceding pond release. Both libraries
could have a v1, but fish's release cannot satisfy pond's recommendation.
The valid searches `IsH` and `tcp` exercise name-only and description-only
matches respectively. Even search fish must fail. Require exit 1,
empty stdout and one stderr line: ly: invalid catalog for bad data, ly: library
not found for an unknown ID or ly: cannot read catalog for acquisition failure.
Leave the file and directory unchanged. The file grader does not test acquisition failures or HTTPS.

## Take it for a Spin

With LY set as above, run in Bash from any directory. This fictional example
uses no network, credentials, compiler or installed project. It deletes only
its own fixture.

```bash
set -euo pipefail
d=$(mktemp -d "${TMPDIR:-/private/tmp}/ly-spin.XXXXXXXX")
cat > "$d/example.json" <<'JSON'
[
  ["lyric-catalog-v1"],
  ["library", "fish", "Small TCP client"],
  ["release", "fish", "v1", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"],
  ["recommend", "fish", "Stable", "v1", "2026-01-01", "Works", "Report"],
  ["library", "pond", "Local server"]
]
JSON
"$LY" search tcp --catalog "$d/example.json"
"$LY" info fish --catalog "$d/example.json"
rm "$d/example.json"
rmdir "$d"
```

Expect the search hit, then the full answer:

```text
fish: Small TCP client
fish: Small TCP client
Release v1 at aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
Stable: v1 (2026-01-01)
Why: Works
Evidence: Report
```
