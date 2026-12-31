import common
import paths
import manifest

extern "C" func project_compile(arguments: [u8]) -> i32
extern "C" func project_error(message: [u8]) -> i32

extern "C" func update_requested() -> i32
extern "C" func update_finished() -> i32

extern "C" func catalog_mode() -> i32

ffi func main() {
    let mode = catalog_mode()
    if mode != 0i32 {
        discover(mode == 1i32)
        return
    }
    let build = Build()
    let plan = build.arguments()
    build.destroy()
    match plan {
        Ok(args) => {
            if update_requested() != 0i32 {
                let _ = update_finished()
                return
            }
            // All input strings exclude zero. Preserve arbitrary other bytes,
            // including whitespace and shell punctuation, within each argument.
            var packed: [u8] = []
            for ref argument in args {
                for byte in argument {
                    packed.push(byte)
                }
                packed.push(0u8)
            }
            let failed = project_compile(packed)
        }
        Err(problem) => {
            let message = f"ly: {problem.message()}\n"
            let _ = project_error(message)
        }
    }
}
