import common
import manifest
import paths

ffi func run() -> Status {
    let app = resolve_directory(".", "../work/app")?
    var at = 0u64
    let document = load_manifest(f"{app}/lyric.json", at)?
    match document.dependencies[0].origin {
        Local(path) => {
            let target = resolve_directory(app, path)?
            println(target)
        }
        Git(repository, tag) => { println("Git request") }
        Library(id) => { println("Library request") }
    }
    return Status.ok()
}

ffi func main() {
    let result = run()
    assert(result.is_ok())
}
