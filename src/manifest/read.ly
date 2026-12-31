import common
import json
import json.common

func usable(const text: [u8]) -> bool {
    for byte in text {
        if byte == 0u8 {
            return false
        }
    }
    return len(text) != 0u64
}

// A request names a source, not the commit a build will select.
func read_origin(const input: [u8], var at: u64, start: u64) -> Result<DependencySource> {
    json.spaces(input, at)
    if at == len(input) || input[at] != '{' {
        let path = json.string_value(input, at)?
        if !usable(path) {
            at = start
            return Result<DependencySource>.Err(Status.error(StatusCode.InvalidArgument, "invalid dependency"))
        }
        return Result<DependencySource>.Ok(DependencySource.Local(copy path))
    }
    var repository: [u8] = []
    var tag: [u8] = []
    var more = json.begin_object(input, at)?
    while more {
        json.spaces(input, at)
        let key_start = at
        let key = json.member_name(input, at)?
        if key == "library" && len(repository) == 0u64 && len(tag) == 0u64 {
            let id = json.string_value(input, at)?
            let extra = json.next_member(input, at)?
            if !usable(id) || extra {
                at = key_start
                return Result<DependencySource>.Err(Status.error(StatusCode.InvalidArgument, "expected only a library ID"))
            }
            return Result<DependencySource>.Ok(DependencySource.Library(copy id))
        }
        if key == "git" && len(repository) == 0u64 {
            repository = json.string_value(input, at)?
            if !usable(repository) {
                at = key_start
                return Result<DependencySource>.Err(Status.error(StatusCode.InvalidArgument, "invalid git repository"))
            }
            if !valid_git_locator(repository) {
                at = key_start
                return Result<DependencySource>.Err(Status.error(StatusCode.InvalidArgument, "invalid Git locator"))
            }
        } else if key == "tag" && len(tag) == 0u64 {
            tag = json.string_value(input, at)?
            if !usable(tag) {
                at = key_start
                return Result<DependencySource>.Err(Status.error(StatusCode.InvalidArgument, "invalid git tag"))
            }
        } else {
            at = key_start
            return Result<DependencySource>.Err(Status.error(StatusCode.InvalidArgument, "duplicate or unknown git key"))
        }
        more = json.next_member(input, at)?
    }
    if len(repository) == 0u64 || len(tag) == 0u64 {
        at = start
        return Result<DependencySource>.Err(Status.error(StatusCode.InvalidArgument, "expected git and tag"))
    }
    let origin = DependencySource.Git(replace(repository, []), replace(tag, []))
    return Result<DependencySource>.Ok(copy origin)
}

// Reject escapes before filesystem lookup. Require one spelling per path:
// nonempty components, no dot components, and a literal .c suffix.
func valid_c_source(const path: [u8]) -> bool {
    let size = len(path)
    if !usable(path) || size < 3u64 || path[size - 2u64] != '.' || path[size - 1u64] != 'c' {
        return false
    }
    var start = 0u64
    var i = 0u64
    while i < size {
        if path[i] == '/' {
            let width = i - start
            if width == 0u64 || (width == 1u64 && path[start] == '.') {
                return false
            }
            if width == 2u64 && path[start] == '.' && path[start + 1u64] == '.' {
                return false
            }
            start = i + 1u64
        }
        i += 1u64
    }
    return size - start > 2u64
}

// pkg-config also accepts options, package expressions and .pc paths.
// Let a manifest supply just one package identifier per member.
func package_name(const name: [u8]) -> bool {
    var first = true
    for ch in name {
        let letter = (ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z')
        let digit = ch >= '0' && ch <= '9'
        if !letter && !digit {
            if first || (ch != '_' && ch != '-' && ch != '.' && ch != '+') {
                return false
            }
        }
        first = false
    }
    // Even a slash-free local.pc instructs pkg-config to open a file.
    let n = len(name)
    if n >= 3u64 && name[n - 3u64] == '.' && name[n - 2u64] == 'p' && name[n - 1u64] == 'c' {
        return false
    }
    return !first
}

func minimum_version(const text: [u8]) -> bool {
    if len(text) < 3u64 || text[0] != '>' || text[1] != '=' {
        return false
    }
    var need_digit = true
    var i = 2u64
    while i < len(text) {
        let ch = text[i]
        if ch >= '0' && ch <= '9' {
            need_digit = false
        } else if ch == '.' && !need_digit {
            need_digit = true
        } else {
            return false
        }
        i += 1u64
    }
    return !need_digit
}

func read_libraries(const input: [u8], var at: u64, var requests: [CLibrary]) -> Status {
    var more = json.begin_object(input, at)?
    while more {
        json.spaces(input, at)
        let start = at
        let name = json.member_name(input, at)?
        if !package_name(name) {
            at = start
            return Status.error(StatusCode.InvalidArgument, "invalid c_libraries package name")
        }
        for ref prior in requests {
            if prior.name == name {
                at = start
                return Status.error(StatusCode.InvalidArgument, "duplicate c_libraries package")
            }
        }
        json.spaces(input, at)
        let value_start = at
        let minimum = json.string_value(input, at)?
        if !minimum_version(minimum) {
            at = value_start
            return Status.error(StatusCode.InvalidArgument, "expected >=version in c_libraries")
        }
        requests.push(CLibrary(copy name, copy minimum))
        more = json.next_member(input, at)?
    }
    return Status.ok()
}

func parse_manifest(const input: [u8], var at: u64) -> Result<Manifest> {
    var draft = Manifest()
    var seen_dependencies = false
    var seen_c_libraries = false
    var seen_c_sources = false
    var more = json.begin_object(input, at)?
    while more {
        json.spaces(input, at)
        let key_start = at
        let key = json.member_name(input, at)?
        if key == "source" && len(draft.source) == 0u64 {
            draft.source = json.string_value(input, at)?
            if !usable(draft.source) {
                return Result<Manifest>.Err(Status.error(StatusCode.InvalidArgument, "invalid source path"))
            }
        } else if key == "c_libraries" && !seen_c_libraries {
            seen_c_libraries = true
            read_libraries(input, at, draft.c_libraries)?
        } else if key == "c_sources" && !seen_c_sources {
            seen_c_sources = true
            var another = json.begin_array(input, at)?
            while another {
                json.spaces(input, at)
                let start = at
                let path = json.string_value(input, at)?
                if !valid_c_source(path) {
                    at = start
                    return Result<Manifest>.Err(Status.error(StatusCode.InvalidArgument, "expected project-relative .c file in c_sources"))
                }
                for ref previous in draft.c_sources {
                    if previous == path {
                        at = start
                        return Result<Manifest>.Err(Status.error(StatusCode.InvalidArgument, "duplicate C source"))
                    }
                }
                draft.c_sources.push(copy path)
                another = json.next_element(input, at)?
            }
        } else if key == "track" && len(draft.track) == 0u64 {
            let track = json.string_value(input, at)?
            if track != "Testing" && track != "Stable" && track != "Legacy" {
                return Result<Manifest>.Err(Status.error(StatusCode.InvalidArgument, "expected Testing, Stable or Legacy"))
            }
            draft.track = copy track
        } else if key == "dependencies" && !seen_dependencies {
            seen_dependencies = true
            var another = json.begin_object(input, at)?
            while another {
                json.spaces(input, at)
                let start = at
                let name = json.member_name(input, at)?
                for ref previous in draft.dependencies {
                    if previous.name == name {
                        at = start
                        return Result<Manifest>.Err(Status.error(StatusCode.InvalidArgument, "duplicate dependency"))
                    }
                }
                let origin = read_origin(input, at, start)?
                if !usable(name) {
                    at = start
                    return Result<Manifest>.Err(Status.error(StatusCode.InvalidArgument, "invalid dependency"))
                }
                draft.dependencies.push(Requirement(copy name, copy origin))
                another = json.next_member(input, at)?
            }
        } else {
            at = key_start
            return Result<Manifest>.Err(Status.error(StatusCode.InvalidArgument, "duplicate or unknown key"))
        }
        more = json.next_member(input, at)?
    }
    json.finish(input, at)?
    if len(draft.source) == 0u64 {
        return Result<Manifest>.Err(Status.error(StatusCode.InvalidArgument, "missing source"))
    }
    return Result<Manifest>.Ok(copy draft)
}

func load_manifest(const path: [u8], var at: u64) -> Result<Manifest> {
    at = 0u64
    let file = std.io.open_file(path)?
    var chunk: [u8] = []
    chunk.resize(4096u64)
    var bytes: [u8] = []
    // A short read is not EOF. Ignore the tail left by the previous read.
    do {
        let count = file.read(chunk)?
        var i = 0u64
        while i < count {
            bytes.push(chunk[i])
            i += 1u64
        }
    } while count != 0u64
    file.close()?
    return parse_manifest(bytes, at)
}

// Recognize the transport before attempting any filesystem lookup.
func hosted_origin(const location: [u8]) -> bool {
    let prefix = "https://"
    if len(location) < len(prefix) { return false }
    var i = 0u64
    while i < len(prefix) {
        if location[i] != prefix[i] { return false }
        i += 1u64
    }
    return true
}

func locator_alphanumeric(octet: u8) -> bool {
    return (octet >= 'a' && octet <= 'z') || (octet >= 'A' && octet <= 'Z') || (octet >= '0' && octet <= '9')
}

// Check the spelling before normalization. An explicit ./ can disambiguate
// a local directory whose name contains a colon.
func valid_git_locator(const location: [u8]) -> bool {
    if !hosted_origin(location) {
        for octet in location {
            if octet == '/' {
                return true
            }
            if octet == ':' {
                return false
            }
        }
        return len(location) != 0u64
    }

    // Only ordinary host labels, never user information or a port.
    var i = 8u64
    var label = i
    while i < len(location) && location[i] != '/' {
        let octet = location[i]
        if octet == '.' {
            if i == label || location[i - 1u64] == '-' {
                return false
            }
            label = i + 1u64
        } else if !locator_alphanumeric(octet) && (octet != '-' || i == label) {
            return false
        }
        i += 1u64
        if i - label > 63u64 {
            return false
        }
    }
    if i == label || i > 261u64 || location[i - 1u64] == '-' || i == len(location) {
        return false
    }

    // No escaping, query, fragment or directory traversal in repository paths.
    while i < len(location) {
        i += 1u64
        let start = i
        while i < len(location) && location[i] != '/' {
            let octet = location[i]
            if !locator_alphanumeric(octet) && octet != '-' && octet != '_' && octet != '.' && octet != '~' {
                return false
            }
            i += 1u64
        }
        let width = i - start
        if width == 0u64 || (width == 1u64 && location[start] == '.') {
            return false
        }
        if width == 2u64 && location[start] == '.' && location[start + 1u64] == '.' {
            return false
        }
    }
    return true
}
