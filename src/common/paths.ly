// Resolve an existing directory relative to base, following links before ..
// Absolute paths ignore base. The returned path owns its bytes.
ffi func resolve_directory(const base: [u8], const path: [u8]) -> Result<[u8]>
