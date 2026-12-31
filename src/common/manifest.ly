// Values record requests. A tag is not a resolved commit.
enum DependencySource {
    Library(id: [u8])
    Local(path: [u8])
    Git(repository: [u8], tag: [u8])
}

struct Requirement {
    name: [u8]
    origin: DependencySource
}

// A request for an installed package, not a file path or linker flags.
struct CLibrary {
    name: [u8]
    minimum: [u8]
}

struct Manifest {
    track: [u8] = []
    c_libraries: [CLibrary] = []
    source: [u8] = []
    dependencies: [Requirement] = []
    // Ordered, decoded names relative to this manifest, not its Lyric source.
    c_sources: [[u8]] = []
}

// Read one complete document, leaving at at the error site on failure.
func parse_manifest(const input: [u8], var at: u64) -> Result<Manifest>

// Read one manifest file. The byte offset applies to parse failures only.
func load_manifest(const path: [u8], var at: u64) -> Result<Manifest>

// Prefix recognition alone does not validate a decoded Git request.
func hosted_origin(const location: [u8]) -> bool
func valid_git_locator(const location: [u8]) -> bool
