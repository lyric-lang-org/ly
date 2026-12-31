import common
alias std.relations as relations

extern "C" func fetch_tag(repo: [u8], reference: [u8], out: ref [u8], oid: ref [u8]) -> u64
extern "C" func ensure_commit(origin: [u8], oid: [u8]) -> i32
extern "C" func checkout_local(directory: [u8], oid: [u8], tree: ref [u8]) -> i32

// One build owns the canonical projects. Only newly admitted projects queue.
// A local alias belongs to an importer, not to a tag selection.
struct Selection {
    repository: [u8]
    tag: [u8]
    commit: [u8]
    tree: [u8]
    route: [u8]
    directory: [u8]
}

// Both paths have already been canonicalized. Compare only complete components.
func lock_path(const app: [u8], const target: [u8]) -> [u8] {
    if app == target { return "." }
    var start = 1u64
    var i = 1u64
    while i <= len(app) && i <= len(target) {
        let a = if i == len(app) { '/' } else { app[i] }
        let b = if i == len(target) { '/' } else { target[i] }
        if a != b { return relative_tail(app, target, start) }
        if a == '/' { start = i + 1u64 }
        i += 1u64
    }
    return relative_tail(app, target, start)
}

func relative_tail(const app: [u8], const target: [u8], start: u64) -> [u8] {
    var result: [u8] = []
    var i = start
    while i < len(app) {
        if i == start || app[i - 1u64] == '/' {
            if len(result) != 0u64 { result.push('/') }
            result.push('.')
            result.push('.')
        }
        i += 1u64
    }
    i = start
    if len(result) != 0u64 && i < len(target) { result.push('/') }
    while i < len(target) {
        result.push(target[i])
        i += 1u64
    }
    return result
}

class Build {
    selections: [Selection]
    func Build(self) {
        self.selections = []
        self.pins = []
        self.track = []
        self.revision = []
        self.members = []
        self.locked = false
        self.replacing = false
    }

    ffi func resolve_git(self, const app: [u8], owner: Project, const name: [u8], git: [u8], tag: [u8], const library: [u8], const expected: [u8], const route: [u8], var origin: [u8]) -> Result<[u8]> {
        if hosted_origin(owner.identity) && !hosted_origin(git) {
            let message = f"{route}: hosted projects require HTTPS Git dependencies"
            return Result<[u8]>.Err(Status.error(StatusCode.InvalidArgument, message))
        }
        let key = owner.identity
        var expected_tree: [u8] = []
        var location: [u8] = []
        var commit: [u8] = []
        if self.locked {
            for ref pin in self.pins {
                if pin.owner == key && pin.name == name && pin.git == git && pin.tag == tag && pin.library == library {
                    pin.used = true
                    location = copy pin.origin
                    commit = copy pin.commit
                    expected_tree = copy pin.tree
                }
            }
            if len(commit) == 0u64 {
                return Result<[u8]>.Err(Status.error(StatusCode.FailedPrecondition, f"lyric.lock does not match {route} at {tag}"))
            }
        } else if hosted_origin(git) {
            location = copy git
        } else {
            location = owner.repository_path(app, git)?
        }
        var tree: [u8] = []
        let snapshot = self.select_tag(location, tag, route, commit, tree)?
        // An explicit Git edge may have selected this tag first without
        // a collection constraint. Check the returned commit even on reuse.
        if !self.locked && len(library) != 0u64 && commit != expected {
            let message = f"{route}: collection expects {expected}, but {tag} selected {commit}"
            return Result<[u8]>.Err(Status.error(StatusCode.DataLoss, message))
        }
        if self.locked && tree != expected_tree {
            let message = f"{route}: lyric.lock expects tree {expected_tree}, but commit {commit} has tree {tree}"
            return Result<[u8]>.Err(Status.error(StatusCode.DataLoss, message))
        }
        origin = if self.locked || hosted_origin(location) { copy location } else { lock_path(app, location) }
        if !self.locked {
            var pin = Pin(copy key, copy name, git, tag, copy origin, commit, tree)
            if len(library) != 0u64 {
                pin.library = copy library
                pin.track = copy self.track
                pin.revision = copy self.revision
            }
            self.pins.push(pin)
        }
        return Result<[u8]>.Ok(copy snapshot)
    }

    ffi func select_tag(self, location: [u8], const tag: [u8], const route: [u8], var commit: [u8], var tree: [u8]) -> Result<[u8]> {
        for ref selected in self.selections {
            if selected.repository == location && selected.tag == tag && !self.locked {
                commit = copy selected.commit
                tree = copy selected.tree
                return Result<[u8]>.Ok(copy selected.directory)
            }
        }
        var snapshot: [u8] = []
        // Allow a full macOS PATH_MAX path for fresh and replayed snapshots.
        snapshot.resize(1024u64)
        var count = 0u64
        if self.locked {
            count = replay_directory(ref snapshot)
        } else {
            var native_path = copy location
            native_path.push(0u8)
            var reference = f"refs/tags/{tag}"
            reference.push(0u8)
            commit.resize(66u64)
            count = fetch_tag(native_path, reference, ref snapshot, ref commit)
            var end_index = 0u64
            while end_index < len(commit) && commit[end_index] != 0u8 { end_index += 1u64 }
            commit.truncate(end_index)
        }
        if count == 0u64 || !valid_commit(commit) {
            return Result<[u8]>.Err(Status.error(StatusCode.Unavailable, f"{route}: cannot prepare {location} at tag {tag}"))
        }
        snapshot.truncate(count)
        let size = len(commit)
        var shared = false
        for ref previous in self.selections {
            if previous.repository == location {
                if previous.commit != commit {
                    let first = f"{previous.route}: tag {previous.tag} -> {previous.commit}"
                    let second = f"{route}: tag {tag} -> {commit}"
                    let message = f"conflicting revisions for {location}\n  {first}\n  {second}\nChoose tags that select one commit."
                    return Result<[u8]>.Err(Status.error(StatusCode.FailedPrecondition, message))
                }
                snapshot = copy previous.directory
                tree = copy previous.tree
                shared = true
            }
        }
        if !shared {
            snapshot.push(0u8)
            commit.push(0u8)
            if self.locked {
                var origin = copy location
                origin.push(0u8)
                if ensure_commit(origin, commit) == 0i32 {
                    commit.truncate(size)
                    let missing = f"{route}: cannot recover locked commit {commit} from {location}. Restore access to that revision."
                    return Result<[u8]>.Err(Status.error(StatusCode.Unavailable, missing))
                }
            }
            tree.resize(size + 1u64)
            let ok = checkout_local(snapshot, commit, ref tree)
            tree.truncate(size)
            if ok == 0 {
                return Result<[u8]>.Err(Status.error(StatusCode.Unavailable, f"cannot check out {location} at {tag}"))
            }
            snapshot.truncate(count)
            commit.truncate(size)
        }
        self.selections.push(Selection(copy location, copy tag, copy commit, copy tree, copy route, copy snapshot))
        return Result<[u8]>.Ok(replace(snapshot, []))
    }
}
relation relations.HashIndex<Build:projects, Project:build, [u8]> owns
relation relations.TailLinked<Build:pending, Project:queue> refs

class Project {
    // Physical key for this run, stable owner for the lock, and the physical
    // snapshot boundary. Editable projects have no extraction.
    directory: [u8]
    identity: [u8]
    extraction: [u8]

    ffi func repository_path(self, const app: [u8], const request: [u8]) -> Result<[u8]> {
        if len(self.extraction) == 0u64 || request[0] == '/' {
            return resolve_directory(self.directory, request)
        }
        // A committed helper need not exist in the working copy. Remove only
        // ascents through known snapshot directories, never a host symlink.
        var base = f"{app}/{self.identity}"
        var depth = len(self.directory)
        var start = 0u64
        while depth > len(self.extraction) && start < len(request) {
            var end = start
            while end < len(request) && request[end] != '/' {
                end += 1u64
            }
            let width = end - start
            if width == 2u64 && request[start] == '.' && request[start + 1u64] == '.' {
                while self.directory[depth - 1u64] != '/' {
                    depth -= 1u64
                }
                depth -= 1u64
                var cut = len(base)
                while base[cut - 1u64] != '/' {
                    cut -= 1u64
                }
                base.truncate(cut - 1u64)
            } else if width != 0u64 && !(width == 1u64 && request[start] == '.') {
                return resolve_directory(base, relative_tail("", request, start))
            }
            start = end + 1u64
        }
        return resolve_directory(base, relative_tail("", request, start))
    }
    source: [u8]
    requirements: [Requirement]
    c_libraries: [CLibrary]
    c_sources: [[u8]]
    // FIFO admission keeps the first shortest route, even in a cycle.
    route: [u8]

    // Caller checked uniqueness. Publish before following any outgoing path.
    func Project(self, owner: Build, path: [u8], root: [u8], document: Manifest, const route: [u8], const identity: [u8], const extraction: [u8]) {
        self.identity = copy identity
        self.extraction = copy extraction
        self.route = copy route
        self.directory = copy path
        self.source = replace(root, [])
        self.requirements = replace(document.dependencies, [])
        self.c_libraries = replace(document.c_libraries, [])
        self.c_sources = replace(document.c_sources, [])
        let inserted = owner.projects.try_insert(self, path)
        assert(inserted)
        owner.pending.append(self)
    }
    pub func get_hash(self) -> u64 { return self.directory.get_hash() }
    pub func key_equals(self, key: [u8]) -> bool { return self.directory == key }
}

// Private extractions contain no symlinks. Check every step before realpath,
// not just the destination: even a failed lookup can leave the snapshot.
func stays_inside(const parent: [u8], const request: [u8]) -> bool {
    if len(request) == 0u64 || request[0] == '/' {
        return false
    }
    var depth = 0u64
    if parent != "." {
        depth = 1u64
        for byte in parent {
            if byte == '/' {
                depth += 1u64
            }
        }
    }
    var i = 0u64
    while i < len(request) {
        let start = i
        while i < len(request) && request[i] != '/' {
            i += 1u64
        }
        let size = i - start
        if size == 2u64 && request[start] == '.' && request[start + 1u64] == '.' {
            if depth == 0u64 {
                return false
            }
            depth -= 1u64
        } else if size != 0u64 && (size != 1u64 || request[start] != '.') {
            depth += 1u64
        }
        if i < len(request) {
            i += 1u64
        }
    }
    return true
}

ffi func resolve_manifest_directory(const base: [u8], const request: [u8],
                           const extraction: [u8], const route: [u8]) -> Result<[u8]> {
    if len(extraction) != 0u64 && !stays_inside(lock_path(extraction, base), request) {
        let message = f"{route}: local path leaves snapshot: {request}"
        return Result<[u8]>.Err(Status.error(StatusCode.InvalidArgument, message))
    }
    return resolve_directory(base, request)
}

class Build {
    ffi func admit(self, path: [u8], const route: [u8], const identity: [u8], const extraction: [u8]) -> Result<[u8]> {
        let known = self.projects.get(path)
        if known != null {
            return Result<[u8]>.Ok(copy known!.source)
        }
        let file = f"{path}/lyric.json"
        var at = 0u64
        var document = match load_manifest(file, at) {
            Ok(value) => { value }
            Err(problem) => {
                let message = f"{file} at byte {at}: {problem.message()}"
                return Result<[u8]>.Err(Status.error(problem.code(), message))
            }
        }
        // The application selects the collection, never an imported project.
        if identity == "." {
            self.track = copy document.track
        }
        var root = resolve_manifest_directory(path, document.source, extraction, route)?
        // Different manifests cannot supply competing bindings to one compiler root.
        var cursor = self.projects.get_first()
        while cursor != null {
            let previous = cursor!
            if previous.identity == identity {
                let message = f"{identity}: competing project copies (editable or pinned) via {previous.route} and {route}"
                return Result<[u8]>.Err(Status.error(StatusCode.AlreadyExists, message))
            }
            if previous.source == root {
                let message = f"{root}: source claimed by {previous.directory} and {path}"
                return Result<[u8]>.Err(Status.error(StatusCode.AlreadyExists, message))
            }
            cursor = previous.build.get_next()
        }
        let project = Project(self, path, root, document, route, identity, extraction)
        return Result<[u8]>.Ok(copy project.source)
    }

    // Call once on a fresh Build. Even a failed traversal can dequeue work.
    // The returned argv entries survive destruction of the Build and its projects.
    ffi func arguments(self) -> Result<[[u8]]> {
        self.load_pins()?
        let directory = resolve_directory(".", ".")?
        var source = self.admit(directory, "app", ".", "")?
        var args = [replace(source, [])]
        // Keep option pairs separate: a binding name can itself be "-I".
        var installed: [[u8]] = []
        while self.pending.first != null {
            let owner = self.pending.first!
            self.pending.remove(owner)
            // Compile once per declared project, not once per incoming edge.
            // Each argument owns its bytes after the planner is destroyed.
            for ref name in owner.c_sources {
                if !regular_c_source(owner.directory, name) {
                    let message = f"{owner.route}: expected regular C source without symlinks: {owner.directory}/{name}"
                    return Result<[[u8]]>.Err(Status.error(StatusCode.InvalidArgument, message))
                }
                args.push("--c-source")
                args.push(f"{owner.directory}/{name}")
            }
            // Check every declaring project's minimum, even on a repeated package.
            for ref library in owner.c_libraries {
                add_library(installed, owner.route, library)?
            }
            for ref request in owner.requirements {
                let route = f"{owner.route} -> {request.name}"
                var identity: [u8] = []
                var extraction: [u8] = []
                var path: [u8] = []
                match request.origin {
                    Local(relative) => {
                        path = resolve_manifest_directory(owner.directory, relative, owner.extraction, route)?
                        if len(owner.extraction) == 0u64 {
                            identity = lock_path(directory, path)
                        } else {
                            extraction = copy owner.extraction
                            let suffix = lock_path(extraction, path)
                            if suffix == ".." || (len(suffix) >= 3u64 && suffix[0] == '.' && suffix[1] == '.' && suffix[2] == '/') {
                                return Result<[[u8]]>.Err(Status.error(StatusCode.InvalidArgument, f"{route}: local path leaves snapshot"))
                            }
                            let parent = lock_path(extraction, owner.directory)
                            identity = copy owner.identity
                            if parent != "." {
                                identity.truncate(len(identity) - len(parent) - 1u64)
                            }
                            if suffix != "." {
                                // The suffix names a project inside the snapshot, not a URL path.
                                let separator = if hosted_origin(identity) { "#" } else { "/" }
                                identity = f"{identity}{separator}{suffix}"
                            }
                        }
                    }
                    Library(id) => {
                        path = self.resolve_library(directory, owner, request.name, id, route, identity)?
                        extraction = copy path
                    }
                    Git(repository, tag) => {
                        path = self.resolve_git(directory, owner, request.name, repository, tag, [], [], route, identity)?
                        extraction = copy path
                    }
                }
                var target = self.admit(path, route, identity, extraction)?
                // Bind from the importing source tree, not its manifest directory.
                args.push("--bind")
                args.push(copy owner.source)
                args.push(copy request.name)
                args.push(replace(target, []))
            }
        }
        for ref argument in installed {
            args.push(replace(argument, []))
        }
        self.finish_pins()?
        return Result<[[u8]]>.Ok(replace(args, []))
    }
}
