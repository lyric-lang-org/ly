extern "C" func catalog_term(out: ref [u8]) -> u64
extern "C" func catalog_read(out: ref [u8]) -> i64
extern "C" func catalog_finished() -> i32

func invalid_catalog() -> Status {
    return Status.error(StatusCode.InvalidArgument, "invalid catalog")
}

func folded_byte(c: u8) -> u8 {
    if c >= 'A' && c <= 'Z' { return c + 32u8 }
    return c
}

func catalog_match(const text: [u8], const term: [u8]) -> bool {
    var i = 0u64
    while i + len(term) <= len(text) {
        var j = 0u64
        while j < len(term) && folded_byte(text[i+j]) == folded_byte(term[j]) {
            j += 1
        }
        if j == len(term) { return true }
        i += 1
    }
    return false
}

ffi func discover(search: bool) {
    var term: [u8] = []
    term.resize(256)
    let size = catalog_term(ref term)
    term.truncate(size)
    var data: [u8] = []
    data.resize(1048576)
    let n = catalog_read(ref data)
    if n < 0i64 {
        let _ = project_error("ly: cannot read catalog\n")
        return
    }
    data.truncate(n as u64)
    // A bad final group invalidates even the first match.
    var rows: [[[u8]]] = []
    if !decode_catalog(data, rows).is_ok() || !valid_catalog(rows) {
        let _ = project_error("ly: invalid catalog\n")
        return
    }
    var selected = false
    var recommended = false
    var i = 1u64
    while i < len(rows) && (!selected || rows[i][0] != "library") {
        let row = rows[i]
        if row[0] == "library" {
            selected = !search && row[1] == term
            if selected || (search && (catalog_match(row[1], term) || catalog_match(row[2], term))) {
                println(f"{row[1]}: {row[2]}")
            }
        } else if selected {
            if row[0] == "release" {
                println(f"Release {row[2]} at {row[3]}")
            } else {
                recommended = true
                println(f"{row[2]}: {row[3]} ({row[4]})")
                println(f"Why: {row[5]}")
                println(f"Evidence: {row[6]}")
            }
        }
        i += 1
    }
    if !search && !selected {
        let _ = project_error("ly: library not found\n")
        return
    }
    if selected && !recommended { println("No recommendation.") }
    let _ = catalog_finished()
}
