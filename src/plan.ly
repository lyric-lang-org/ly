import common
alias std.relations as relations

// One build owns the canonical projects. Only newly admitted projects queue.
class Build {
    func Build(self) {}
}
relation relations.HashIndex<Build:projects, Project:build, [u8]> owns
relation relations.TailLinked<Build:pending, Project:queue> refs

class Project {
    directory: [u8]
    source: [u8]
    requirements: [Requirement]

    // Caller checked uniqueness. Publish before following any outgoing path.
    func Project(self, owner: Build, path: [u8], root: [u8], document: Manifest) {
        self.directory = copy path
        self.source = replace(root, [])
        self.requirements = replace(document.dependencies, [])
        let inserted = owner.projects.try_insert(self, path)
        assert(inserted)
        owner.pending.append(self)
    }
    pub func get_hash(self) -> u64 { return self.directory.get_hash() }
    pub func key_equals(self, key: [u8]) -> bool { return self.directory == key }
}

class Build {
    ffi func admit(self, path: [u8]) -> Result<[u8]> {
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
        var root = resolve_directory(path, document.source)?
        // Different manifests cannot supply competing bindings to one compiler root.
        var cursor = self.projects.get_first()
        while cursor != null {
            let previous = cursor!
            if previous.source == root {
                let message = f"{root}: source claimed by {previous.directory} and {path}"
                return Result<[u8]>.Err(Status.error(StatusCode.AlreadyExists, message))
            }
            cursor = previous.build.get_next()
        }
        let project = Project(self, path, root, document)
        return Result<[u8]>.Ok(copy project.source)
    }

    // Call once on a fresh Build. Even a failed traversal can dequeue work.
    // The returned argv entries survive destruction of the Build and its projects.
    ffi func arguments(self) -> Result<[[u8]]> {
        let directory = resolve_directory(".", ".")?
        var source = self.admit(directory)?
        var args = [replace(source, [])]
        while self.pending.first != null {
            let owner = self.pending.first!
            self.pending.remove(owner)
            for ref request in owner.requirements {
                let path = resolve_directory(owner.directory, request.path)?
                var target = self.admit(path)?
                // Bind from the importing source tree, not its manifest directory.
                args.push("--bind")
                args.push(copy owner.source)
                args.push(copy request.name)
                args.push(replace(target, []))
            }
        }
        return Result<[[u8]]>.Ok(replace(args, []))
    }
}
