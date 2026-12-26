// Resolve an existing directory relative to base, following links before ..
// Absolute paths ignore base. The returned path owns its bytes.
ffi func resolve_directory(const base: [u8], const path: [u8]) -> Result<[u8]>

// The base is canonical and the manifest has validated the relative name.
// In a stable workspace require directories along the relative path and a
// regular file at its end. Any symlink or lookup failure returns false.
ffi func regular_c_source(const base: [u8], const path: [u8]) -> bool
