// A requirement names a local project, not a pinned release.
struct Requirement {
    name: [u8]
    path: [u8]
}

struct Manifest {
    source: [u8] = []
    dependencies: [Requirement] = []
}

// Read one complete document, leaving at at the error site on failure.
func parse_manifest(const input: [u8], var at: u64) -> Result<Manifest>

// Read one manifest file. The byte offset applies to parse failures only.
func load_manifest(const path: [u8], var at: u64) -> Result<Manifest>
