import common

extern "C" func project_directory(path: [u8], out: ref [u8]) -> u64

ffi func resolve_directory(const base: [u8], const path: [u8]) -> Result<[u8]> {
    var full = f"{base}/{path}"
    if len(path) > 0u64 && path[0] == 47u8 {
        full = copy path
    }
    full.push(0u8)
    var output: [u8] = []
    output.resize(256u64)
    do {
        let size = project_directory(full, ref output)
        if size == 0u64 {
            return Result<[u8]>.Err(Status.error(StatusCode.NotFound, f"not a directory: {base} -> {path}"))
        }
        if size <= len(output) {
            output.truncate(size)
            return Result<[u8]>.Ok(replace(output, []))
        }
        output.resize(size)
    } while true
    return Result<[u8]>.Err(Status.error(StatusCode.Internal, "unreachable"))
}
