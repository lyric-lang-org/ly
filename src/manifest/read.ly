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

func parse_manifest(const input: [u8], var at: u64) -> Result<Manifest> {
    var draft = Manifest()
    var seen_dependencies = false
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
                let path = json.string_value(input, at)?
                if !usable(name) || !usable(path) {
                    at = start
                    return Result<Manifest>.Err(Status.error(StatusCode.InvalidArgument, "invalid dependency"))
                }
                draft.dependencies.push(Requirement(copy name, copy path))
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
