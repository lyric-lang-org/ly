import common
import manifest
import paths

func observe(result: Result<Manifest>, offset: u64) {
    match result {
        Ok(document) => {
            println(f"OK {document.source} {len(document.dependencies)}")
            if len(document.track) != 0u64 { println(f"track {document.track}") }
            for ref request in document.dependencies {
                match request.origin {
                    Library(id) => { println(f"library {len(request.name)}:{request.name} {len(id)}:{id}") }
                    Local(path) => { println(f"local {len(request.name)}:{request.name} {len(path)}:{path}") }
                    Git(repository, tag) => { println(f"git {len(request.name)}:{request.name} {len(repository)}:{repository} {len(tag)}:{tag}") }
                }
            }
        }
        Err(problem) => { println(f"ERR {offset} {problem.message()}") }
    }
}

// Independent input for parse_manifest. The public fixtures fit in 8192 bytes.
func read_fixture() -> Result<[u8]> {
    let file = std.io.open_file("input.json")?
    var bytes: [u8] = []
    var chunk: [u8] = []
    chunk.resize(8192u64)
    do {
        let count = file.read(chunk)?
        var index = 0u64
        while index < count {
            bytes.push(chunk[index])
            index += 1u64
        }
    } while count != 0u64
    file.close()?
    return Result<[u8]>.Ok(replace(bytes, []))
}

func main() {
    var at = 99u64
    let disk = load_manifest("input.json", at)
    observe(disk, at)
    match read_fixture() {
        Ok(bytes) => {
            at = 0u64
            let memory = parse_manifest(bytes, at)
            observe(memory, at)
        }
        Err(problem) => { println(problem.message()) }
    }
}
