import common
import json.common
import json

extern "C" func read_lock(out: ref [u8]) -> i64
extern "C" func replay_directory(out: ref [u8]) -> u64
extern "C" func publish_lock(data: [u8]) -> i32

const LOCK_LIMIT: u64 = 1048576u64
struct Pin {
    owner: [u8]
    name: [u8]
    git: [u8]
    tag: [u8]
    origin: [u8]
    commit: [u8]
    tree: [u8]
    used: bool = false
    // Only collection edges carry this suffix. Git requests remain seven fields.
    library: [u8] = []
    track: [u8] = []
    revision: [u8] = []
}

func valid_commit(const oid: [u8]) -> bool {
    if len(oid) != 40u64 && len(oid) != 64u64 { return false }
    for c in oid {
        if !(c >= '0' && c <= '9') && !(c >= 'a' && c <= 'f') { return false }
    }
    return true
}

// Check the form written by lock_path without opening an offline origin.
func normalized_location(const path: [u8]) -> bool {
    if path == "." {
        return true
    }
    return normalized_components(path, 0u64)
}

// Only a hosted owner can include a snapshot-relative project directory.
// The first # ends the URL. Any later # belongs to the directory name.
func valid_hosted_owner(const text: [u8]) -> bool {
    var boundary = 0u64
    while boundary < len(text) && text[boundary] != '#' {
        boundary += 1u64
    }
    if boundary == len(text) {
        return valid_git_locator(text)
    }
    var locator = copy text
    locator.truncate(boundary)
    return valid_git_locator(locator) && normalized_components(text, boundary + 1u64)
}

func normalized_components(const path: [u8], offset: u64) -> bool {
    if offset >= len(path) {
        return false
    }
    var start = offset
    // Only local paths relative to the app may begin with parents.
    var descending = offset != 0u64
    while start < len(path) {
        var end = start
        while end < len(path) && path[end] != '/' {
            end += 1u64
        }
        let width = end - start
        if width == 0u64 || (width == 1u64 && path[start] == '.') {
            return false
        }
        if width == 2u64 && path[start] == '.' && path[start + 1u64] == '.' {
            if descending {
                return false
            }
        } else {
            descending = true
        }
        if end == len(path) {
            return true
        }
        start = end + 1u64
    }
    return false
}

// Scratch format: a JSON array of fixed-width rows. Never save checkout paths.
func decode_pins(const data: [u8], var at: u64, var pins: [Pin]) -> Status {
    var more = json.begin_array(data, at)?
    while more {
        var fields: [[u8]] = []
        var another = json.begin_array(data, at)?
        while another {
            json.spaces(data, at)
            let opening = at
            let text = json.string_value(data, at)?
            if len(text) == 0u64 || len(fields) >= 10u64 {
                at = opening
                return Status.error(StatusCode.InvalidArgument, "expected seven or ten nonempty fields")
            }
            for octet in text {
                if octet == 0u8 {
                    at = opening
                    return Status.error(StatusCode.InvalidArgument, "NUL in lock field")
                }
            }
            let identity = len(fields) == 0u64 || len(fields) == 4u64
            if len(fields) == 2u64 || (identity && hosted_origin(text)) {
                let valid = if len(fields) == 0u64 {
                    valid_hosted_owner(text)
                } else {
                    valid_git_locator(text)
                }
                if !valid {
                    at = opening
                    return Status.error(StatusCode.InvalidArgument, "invalid Git locator")
                }
            }
            // Owner and origin are canonical identities. Git is the request as written.
            if identity && !hosted_origin(text) && !normalized_location(text) {
                at = opening
                return Status.error(StatusCode.InvalidArgument, "expected normalized relative path for owner or origin")
            }
            fields.push(copy text)
            another = json.next_element(data, at)?
        }
        if (len(fields) != 7u64 && len(fields) != 10u64) || !valid_commit(fields[5]) || !valid_commit(fields[6]) || len(fields[5]) != len(fields[6]) {
            return Status.error(StatusCode.InvalidArgument, "invalid selection or commit/tree ID")
        }
        if (hosted_origin(fields[2]) || hosted_origin(fields[4])) && fields[2] != fields[4] {
            return Status.error(StatusCode.InvalidArgument, "HTTPS origin does not match request")
        }
        for ref prior in pins {
            if prior.owner == fields[0] && prior.name == fields[1] {
                return Status.error(StatusCode.InvalidArgument, "duplicate dependency selection")
            }
        }
        var pin = Pin(fields[0], fields[1], fields[2], fields[3], fields[4], fields[5], fields[6])
        if len(fields) == 10u64 {
            pin.library = copy fields[7]
            pin.track = copy fields[8]
            pin.revision = copy fields[9]
            if pin.track != "Testing" && pin.track != "Stable" && pin.track != "Legacy" {
                return Status.error(StatusCode.InvalidArgument, "unknown collection track")
            }
            for ref prior in pins {
                // Every library edge belongs to the same collection revision.
                if len(prior.library) != 0u64 && (prior.track != pin.track || prior.revision != pin.revision) {
                    return Status.error(StatusCode.InvalidArgument, "mixed collection revisions")
                }
                // Only repeated IDs must also agree on the source.
                if prior.library == pin.library && (prior.git != pin.git || prior.tag != pin.tag || prior.origin != pin.origin || prior.commit != pin.commit || prior.tree != pin.tree) {
                    return Status.error(StatusCode.InvalidArgument, "inconsistent library selection")
                }
            }
        }
        pins.push(pin)
        more = json.next_element(data, at)?
    }
    return json.finish(data, at)
}

class Build {
    pins: [Pin]
    locked: bool
    replacing: bool

    ffi func load_pins(self) -> Status {
        var data: [u8] = []
        data.resize(LOCK_LIMIT)
        let n = read_lock(ref data)
        if n == 0i64 { return Status.ok() }
        if n < 0i64 { return Status.error(StatusCode.InvalidArgument, "cannot read lyric.lock: check type, permissions and size") }
        data.truncate(n as u64)
        var at = 0u64
        let status = decode_pins(data, at, self.pins)
        if !status.is_ok() {
            return Status.error(status.code(), f"lyric.lock at byte {at}: {status.message()}")
        }
        if update_requested() != 0i32 {
            // Keep the old file in place until the entire replacement graph succeeds.
            self.replacing = true
            self.pins.truncate(0u64)
        } else {
            self.locked = true
        }
        return Status.ok()
    }

    ffi func finish_pins(self) -> Status {
        if self.locked {
            for ref pin in self.pins {
                if !pin.used { return Status.error(StatusCode.InvalidArgument, f"lyric.lock: unused selection for {pin.name}") }
            }
            return Status.ok()
        }
        if !self.replacing && len(self.pins) == 0u64 { return Status.ok() }
        var data = "["
        for ref pin in self.pins {
            if len(data) > 1u64 { data.push(',') }
            data.push('[')
            json.quote(data, pin.owner)?
            data.push(',')
            json.quote(data, pin.name)?
            data.push(',')
            json.quote(data, pin.git)?
            data.push(',')
            json.quote(data, pin.tag)?
            data.push(',')
            json.quote(data, pin.origin)?
            data.push(',')
            json.quote(data, pin.commit)?
            data.push(',')
            json.quote(data, pin.tree)?
            if len(pin.library) != 0u64 {
                data.push(',')
                json.quote(data, pin.library)?
                data.push(',')
                json.quote(data, pin.track)?
                data.push(',')
                json.quote(data, pin.revision)?
            }
            data.push(']')
        }
        data.push(']')
        if len(data) > LOCK_LIMIT || publish_lock(data) == 0 {
            return Status.error(StatusCode.Unavailable, "cannot publish lyric.lock; check size, permissions or concurrent build")
        }
        return Status.ok()
    }
}
