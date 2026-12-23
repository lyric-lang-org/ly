import common
import manifest
import paths

ffi func run() -> Status {
    let app = resolve_directory(".", "../work/app")?
    var at = 0u64
    let document = load_manifest(f"{app}/lyric.json", at)?
    let target = resolve_directory(app, document.dependencies[0].path)?
    println(target)
    return Status.ok()
}

ffi func main() {
    let result = run()
    assert(result.is_ok())
}
