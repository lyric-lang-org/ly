import common

// Borrow the NUL-terminated expression and writable reply for this call only.
// Archive mode asks for static dependencies. Trust only a nonnegative byte count.
// Discard all output on -1 (query failed) or -2 (tool not found).
extern "C" func project_query(expression: [u8], archive: i32, out: ref [u8]) -> i32
// Borrow a NUL-terminated path. Return 2 for a directory, 1 for a regular
// file, 0 for anything else including lookup failure. Follow installed symlinks.
extern "C" func project_file_kind(path: [u8]) -> i32

// Keep just the simple single-library contract. Reject other flags instead
// of forwarding them or quietly discarding a required compiler option.
func decode_flags(const text: [u8], var fields: [[u8]]) -> bool {
    var word: [u8] = []
    var escaped = false
    for ch in text {
        if escaped {
            if ch != 32u8 && ch != 92u8 {
                return false
            }
            word.push(ch)
            escaped = false
        } else if ch == 92u8 {
            escaped = true
        } else if ch == 32u8 || ch == 10u8 || ch == 9u8 {
            if len(word) > 0u64 {
                fields.push(replace(word, []))
            }
        } else if ch < 32u8 {
            return false
        } else {
            word.push(ch)
        }
    }
    if len(word) > 0u64 {
        fields.push(replace(word, []))
    }
    return !escaped && len(fields) == 3u64
}

// Interpret one simple -I, -L, -l triplet. A package's link name can
// differ from its lookup name. Do not repeat the linker's search.
ffi func select_library(var args: [[u8]], const reply: [u8], const suffix: [u8]) -> bool {
    var fields: [[u8]] = []
    if !decode_flags(reply, fields) {
        return false
    }
    var headers: [u8] = []
    var directory: [u8] = []
    var link: [u8] = []
    for ref field in fields {
        if len(field) < 3u64 || field[0] != '-' {
            return false
        }
        var value: [u8] = []
        var i = 2u64
        while i < len(field) {
            value.push(field[i])
            i += 1u64
        }
        if field[1] == 'I' && value[0] == '/' {
            headers = replace(value, [])
        } else if field[1] == 'L' && value[0] == '/' {
            directory = replace(value, [])
        } else if field[1] == 'l' {
            for ch in value {
                if ch == '/' || ch == 92u8 {
                    return false
                }
            }
            link = replace(value, [])
        } else {
            return false
        }
    }
    if len(headers) == 0u64 || len(directory) == 0u64 || len(link) == 0u64 {
        return false
    }
    let file = f"{directory}/lib{link}{suffix}"
    if project_file_kind(f"{headers}\x00") != 2 || project_file_kind(f"{file}\x00") != 1 {
        return false
    }
    add_input_once(args, "-I", headers)
    add_input_once(args, "--c-library", file)
    return true
}

// Each request has passed its own minimum check. Share only emission, independently
// for a header search directory and for an exact link input.
func add_input_once(var args: [[u8]], const option: [u8], const path: [u8]) {
    var i = 1u64
    while i < len(args) {
        if args[i - 1u64] == option && args[i] == path {
            return
        }
        i += 2u64
    }
    args.push(copy option)
    args.push(copy path)
}

ffi func add_library(var args: [[u8]], const route: [u8], const request: CLibrary) -> Status {
    let expression = f"{request.name} {request.minimum}"
    var mode = 1
    while mode >= 0 {
        var reply: [u8] = []
        reply.resize(16384u64)
        let count = project_query(f"{expression}\x00", mode, ref reply)
        if count == -2 {
            return Status.error(StatusCode.NotFound, f"{route}: put pkg-config on PATH for {expression}")
        }
        if count >= 0 {
            reply.truncate(count as u64)
            let suffix = if mode == 1 { ".a" } else { ".dylib" }
            if select_library(args, reply, suffix) {
                return Status.ok()
            }
        }
        mode -= 1
    }
    let message = f"{route}: pkg-config could not supply {expression}; check installation, PKG_CONFIG_PATH and simple -I/-L/-l flags"
    return Status.error(StatusCode.Unavailable, message)
}
