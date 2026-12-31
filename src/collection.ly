import common

extern "C" func collection_read(out: ref [u8]) -> i64

class Build {
    track: [u8]
    revision: [u8]
    members: [[[u8]]]

    ffi func read_collection(self) -> Status {
        var data: [u8] = []
        data.resize(1048576)
        let n = collection_read(ref data)
        if n < 0i64 {
            return Status.error(StatusCode.InvalidArgument, "set LY_COLLECTION to an absolute trusted collection file")
        }
        data.truncate(n as u64)
        var rows: [[[u8]]] = []
        let decoded = decode_catalog(data, rows)
        if !decoded.is_ok() || len(rows) < 2u64 || len(rows[0]) != 3u64 || rows[0][0] != "lyric-collection-v1" || rows[0][1] != self.track {
            return Status.error(StatusCode.InvalidArgument, f"expected a {self.track} collection")
        }
        var i = 1u64
        while i < len(rows) {
            let row = rows[i]
            if len(row) != 4u64 || !valid_commit(row[3]) || !valid_git_locator(row[1]) {
                return Status.error(StatusCode.InvalidArgument, f"invalid collection member at row {i}")
            }
            if row[1][0] != '/' && !hosted_origin(row[1]) {
                return Status.error(StatusCode.InvalidArgument, "collection needs absolute or HTTPS origins")
            }
            var j = 1u64
            while j < i {
                if rows[j][0] == row[0] {
                    return Status.error(StatusCode.InvalidArgument, f"duplicate library {row[0]}")
                }
                j += 1
            }
            i += 1
        }
        self.revision = copy rows[0][2]
        self.members = copy rows
        return Status.ok()
    }

    ffi func resolve_library(self, const app: [u8], owner: Project, const name: [u8], const id: [u8], const route: [u8], var origin: [u8]) -> Result<[u8]> {
        if len(self.track) == 0u64 {
            return Result<[u8]>.Err(Status.error(StatusCode.InvalidArgument, f"{route}: specify track in the root lyric.json"))
        }
        var repository: [u8] = []
        var tag: [u8] = []
        var expected: [u8] = []
        // Replay uses the matching edge, never the current collection.
        if self.locked {
            for ref pin in self.pins {
                if pin.owner == owner.identity && pin.name == name && pin.library == id && pin.track == self.track {
                    repository = copy pin.git
                    tag = copy pin.tag
                }
            }
            if len(repository) == 0u64 {
                return Result<[u8]>.Err(Status.error(StatusCode.FailedPrecondition, f"lyric.lock does not match {route} ({id}, {self.track})"))
            }
        } else {
            if len(self.members) == 0u64 {
                self.read_collection()?
            }
            var i = 1u64
            while i < len(self.members) {
                let row = self.members[i]
                if row[0] == id {
                    repository = copy row[1]
                    tag = copy row[2]
                    expected = copy row[3]
                }
                i += 1
            }
            if len(repository) == 0u64 {
                return Result<[u8]>.Err(Status.error(StatusCode.InvalidArgument, f"{route}: no {id} in {self.track} collection {self.revision}"))
            }
        }
        return self.resolve_git(app, owner, name, repository, tag, id, expected, route, origin)
    }
}
