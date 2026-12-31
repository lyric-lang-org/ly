#include "lyric_native.h"
#include <errno.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include <sys/wait.h>
#include <spawn.h>
extern char **environ;

#include <removefile.h>
extern int lyric_entry(void);

// Build dies before compilation. Its source files belong to the process instead.
static char scratch[PATH_MAX];
static int owns_scratch;
const char *build_directory(void) {
    if (!owns_scratch) {
        const char *base = getenv("TMPDIR");
        if (!base || base[0] != '/') {
            base = "/private/tmp";
        }
        // Compare snapshot roots and their resolved children in the same
        // namespace, even when TMPDIR uses an alias such as /var on macOS.
        char resolved[PATH_MAX];
        if (!realpath(base, resolved)) {
            return NULL;
        }
        base = resolved;
        const char *separator = base[strlen(base) - 1] == '/' ? "" : "/";
        int length = snprintf(scratch, sizeof(scratch), "%s%sly-build.XXXXXXXX", base, separator);
        if (length < 0 || (size_t)length >= sizeof(scratch)) {
            errno = ENAMETOOLONG;
            return NULL;
        }
        // Only a successful mkdtemp gives us a directory we may remove.
        if (!mkdtemp(scratch)) {
            return NULL;
        }
        owns_scratch = 1;
    }
    return scratch;
}
static const char *compiler;
static char *output;

// Planning failures never start a compiler. Preserve that failure by default.
static int build_status = 1;

static int wait_for_child(pid_t child) {
    int status;
    while (waitpid(child, &status, 0) < 0) {
        if (errno != EINTR) {
            perror("ly: wait for child");
            return -1;
        }
    }
    if (WIFEXITED(status)) {
        return WEXITSTATUS(status);
    }
    if (WIFSIGNALED(status)) {
        return 128 + WTERMSIG(status);
    }
    return -1;
}

// The caller owns the arguments and keeps scratch alive until the child exits.
static int launch_and_wait(char **args) {
    pid_t child;
    int error = posix_spawn(&child, args[0], NULL, NULL, args, environ);
    if (error) {
        errno = error;
        perror(args[0]);
        return -1;
    }
    return wait_for_child(child);
}

// Wait for the compiler so its input files can be reclaimed after this call.
int32_t project_compile(const uint8_t *bytes, uint64_t size) {
    if (!size || bytes[size - 1]) return -1;
    size_t count = 0;
    for (size_t i = 0; i < size; ++i) {
        if (!bytes[i]) ++count;
    }
    char **args = calloc(count + 4, sizeof(*args));
    if (!args) {
        perror("ly: arguments");
        return -1;
    }
    args[0] = (char *)compiler;
    size_t n = 1;
    for (size_t i = 0; i < size; ++i) {
        if (!i || !bytes[i - 1]) args[n++] = (char *)&bytes[i];
    }
    args[n++] = "-o";
    args[n] = output;
    int result = launch_and_wait(args);
    free(args);
    if (result >= 0) {
        build_status = result;
    }
    return result;
}

#include <fcntl.h>
// Missing is distinct from every error. The caller owns a returned descriptor.
int open_lock(void) {
    int fd = open("lyric.lock", O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) {
        return errno == ENOENT ? -2 : -1;
    }
    struct stat info;
    if (fstat(fd, &info) != 0 || !S_ISREG(info.st_mode) || info.st_size == 0) {
        close(fd);
        return -1;
    }
    return fd;
}

#include <sys/file.h>
#include <fcntl.h>
static int updating;

int32_t update_requested(void) { return updating; }

int32_t update_finished(void) {
    build_status = 0;
    return 0;
}

// Follow the launcher symlink, not the project directory or a PATH lookup.
static int sibling_compiler(char *path) {
    uint32_t size = 0;
    _NSGetExecutablePath(NULL, &size);
    char *launcher = malloc(size);
    if (!launcher) {
        perror("ly: executable path");
        return 0;
    }
    if (_NSGetExecutablePath(launcher, &size) != 0) {
        free(launcher);
        fputs("ly: cannot locate the running executable\n", stderr);
        return 0;
    }
    char *resolved = realpath(launcher, path);
    free(launcher);
    if (!resolved) {
        perror("ly: cannot resolve the running executable");
        return 0;
    }
    // realpath returns an absolute path. The caller reserves extra suffix space.
    strcpy(strrchr(path, '/') + 1, "lyric");
    return 1;
}

static const char *catalog_file;
static const char *term;
static int searching;

int32_t catalog_mode(void) {
    if (!term) return 0;
    return searching ? 1 : 2;
}

uint64_t catalog_term(uint8_t *out, uint64_t capacity) {
    size_t n = strlen(term);
    if (n > capacity) return 0;
    memcpy(out, term, n);
    return n;
}

int32_t catalog_finished(void) {
    build_status = 0;
    return 0;
}

static int64_t read_document(int fd, uint8_t *out, uint64_t capacity) {
    uint64_t used = 0;
    for (;;) {
        uint8_t extra;
        ssize_t n = used == capacity ? read(fd, &extra, 1) : read(fd, out + used, capacity - used);
        if (n < 0 && errno == EINTR) continue;
        if (n == 0) return used;
        if (n < 0 || used == capacity) return -1;
        used += n;
    }
}

// Fetch the same public document for every query. Never send the search term.
static int64_t fetch_catalog(uint8_t *out, uint64_t capacity) {
    char *args[] = {"/usr/bin/curl", "-q", "--silent", "--fail", "--proto", "=https",
                    "--max-time", "15", "--write-out", "%{http_code}",
                    "https://lyriclang.org/catalog.json", NULL};
    int ends[2];
    if (pipe(ends)) return -1;
    pid_t child = fork();
    if (child == 0) {
        close(ends[0]);
        if (dup2(ends[1], STDOUT_FILENO) < 0) _exit(127);
        if (ends[1] != STDOUT_FILENO) close(ends[1]);
        execv(args[0], args);
        _exit(127);
    }
    close(ends[1]);
    int64_t result = -1;
    if (child > 0) {
        // The final three bytes are curl's status, not part of the document.
        uint8_t *response = malloc(capacity + 3);
        int64_t n = response ? read_document(ends[0], response, capacity + 3) : -1;
        close(ends[0]);
        // Reap even when the response is unusable.
        int status = wait_for_child(child);
        if (status == 0 && n >= 3 && !memcmp(response + n - 3, "200", 3)) {
            result = n - 3;
            memcpy(out, response, result);
        }
        free(response);
    } else {
        close(ends[0]);
    }
    return result;
}

static int64_t read_regular_document(const char *path, uint8_t *out, uint64_t capacity) {
    int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return -1;
    struct stat st;
    int64_t n = -1;
    if (!fstat(fd, &st) && S_ISREG(st.st_mode)) {
        n = read_document(fd, out, capacity);
    }
    close(fd);
    return n;
}

int64_t catalog_read(uint8_t *out, uint64_t capacity) {
    if (!catalog_file) return fetch_catalog(out, capacity);
    return read_regular_document(catalog_file, out, capacity);
}

// Building may execute native code. Never use discovery as implicit consent.
int64_t collection_read(uint8_t *out, uint64_t capacity) {
    const char *path = getenv("LY_COLLECTION");
    if (!path || path[0] != '/') return -1;
    return read_regular_document(path, out, capacity);
}

int main(int argc, char **argv) {
    if (argc >= 2 && (!strcmp(argv[1], "info") || !strcmp(argv[1], "search"))) {
        if ((argc != 3 && !(argc == 5 && !strcmp(argv[3], "--catalog") && argv[4][0])) ||
            !argv[2][0] || strlen(argv[2]) > 256) {
            fputs("usage: ly info NAME [--catalog FILE] or ly search TERM [--catalog FILE]\n", stderr);
            return 2;
        }
        term = argv[2];
        searching = !strcmp(argv[1], "search");
        catalog_file = argc == 5 ? argv[4] : NULL;
        lyric_entry();
        return build_status;
    }
    char sibling[PATH_MAX + sizeof("lyric")];
    updating = argc == 2 && !strcmp(argv[1], "update");
    int running = argc == 2 && !strcmp(argv[1], "run");
    char program[sizeof(scratch) + sizeof("/program")];
    if (!updating) {
        compiler = getenv("LYRIC");
        int building = argc >= 2 && !strcmp(argv[1], "build");
        int named = building && argc == 4 && !strcmp(argv[2], "-o") && argv[3][0];
        if (!running && !named && !(building && argc == 2)) {
            fputs("usage: ly build [-o OUTPUT]\n       ly run\n       ly update\n", stderr);
            return 2;
        }
        if (compiler && compiler[0] != '/') {
            fputs("ly: set LYRIC to an absolute compiler path or unset it to use the bundled compiler\n", stderr);
            return 2;
        }
        if (!compiler) {
            if (!sibling_compiler(sibling)) {
                return 1;
            }
            compiler = sibling;
        }
        output = named ? argv[3] : "a.out";
    }
    // Replacing the lockfile changes its inode. Coordinate on its parent instead.
    int guard = open(".", O_RDONLY | O_CLOEXEC);
    if (guard < 0 || flock(guard, (updating ? LOCK_EX : LOCK_SH) | LOCK_NB) != 0) {
        perror("ly: cannot lock project directory");
        if (guard >= 0) close(guard);
        return 1;
    }
    if (running) {
        // Never launch an old project output, even if the compiler produces nothing.
        if (!build_directory()) {
            perror("ly: cannot create private run directory");
            close(guard);
            return 1;
        }
        snprintf(program, sizeof(program), "%s/program", scratch);
        output = program;
    }
    lyric_entry();
    close(guard);
    if (running && build_status == 0) {
        char *args[] = {program, NULL};
        int result = launch_and_wait(args);
        build_status = result < 0 ? 1 : result;
    }
    if (owns_scratch && removefile(scratch, NULL, REMOVEFILE_RECURSIVE) != 0) {
        perror("ly: cannot remove temporary build directory");
        if (build_status == 0) {
            return 1;
        }
    }
    return build_status;
}

int32_t project_error(const uint8_t *message, uint64_t size) {
    return fwrite(message, 1, size, stderr) == size ? 0 : -1;
}

// Scratch bounded reader: zero means absent, negative means unusable.
int64_t read_lock(uint8_t *out, uint64_t capacity) {
    int fd = open_lock();
    if (fd < 0) {
        return fd == -2 ? 0 : -1;
    }
    int64_t result = -1;
    size_t used = 0;
    while (used < capacity) {
        ssize_t n = read(fd, out + used, capacity - used);
        if (n < 0) {
            if (errno == EINTR) continue;
            break;
        }
        if (n == 0) {
            if (used) result = (int64_t)used;
            break;
        }
        used += (size_t)n;
    }
    if (used == capacity && used > 0) {
        uint8_t extra;
        ssize_t n;
        do {
            n = read(fd, &extra, 1);
        } while (n < 0 && errno == EINTR);
        if (n == 0) {
            result = (int64_t)used;
        }
    }
    if (close(fd) != 0) return -1;
    return result;
}

uint64_t replay_directory(uint8_t *out, uint64_t capacity) {
    const char *root = build_directory();
    if (!root) return 0;
    char dir[PATH_MAX];
    int n = snprintf(dir, sizeof(dir), "%s/source.XXXXXXXX", root);
    if (n <= 0 || (size_t)n >= sizeof(dir) || (uint64_t)n > capacity) return 0;
    if (!mkdtemp(dir)) return 0;
    memcpy(out, dir, n);
    return n;
}

// Stage on the application's filesystem. link refuses an existing lock.
int32_t publish_lock(const uint8_t *data, uint64_t size) {
    char tmp[] = ".lyric.lock.XXXXXX";
    int fd = mkstemp(tmp);
    if (fd < 0) return 0;
    size_t offset = 0;
    while (offset < size) {
        ssize_t n = write(fd, data + offset, size - offset);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        offset += n;
    }
    int ready = offset == size && fsync(fd) == 0;
    if (close(fd) != 0) ready = 0;
    if (ready && updating && rename(tmp, "lyric.lock") == 0) {
        return 1;
    }
    int published = ready && !updating && link(tmp, "lyric.lock") == 0;
    unlink(tmp);
    return published;
}

// Only the trusted local tool interprets package metadata. Never run a shell.
// Return the byte count, -2 for a missing tool, -1 for any other failure.
int32_t project_query(const uint8_t *expression, uint64_t length, int32_t archive,
                      uint8_t *out, uint64_t capacity) {
    if (!length || expression[length - 1] || capacity > INT32_MAX) {
        return -1;
    }
    char *args[] = {"pkg-config", "--keep-system-cflags", "--keep-system-libs",
                    "--cflags", "--libs", (char *)expression, NULL, NULL};
    if (archive) {
        args[5] = "--static";
        args[6] = (char *)expression;
    }
    int ends[2];
    if (pipe(ends)) {
        return -1;
    }
    posix_spawn_file_actions_t actions;
    int error = posix_spawn_file_actions_init(&actions);
    pid_t child;
    if (!error) {
        error = posix_spawn_file_actions_addclose(&actions, ends[0]);
        if (!error) {
            error = posix_spawn_file_actions_adddup2(&actions, ends[1], STDOUT_FILENO);
        }
        if (!error && ends[1] != STDOUT_FILENO) {
            error = posix_spawn_file_actions_addclose(&actions, ends[1]);
        }
        if (!error) {
            error = posix_spawnp(&child, args[0], &actions, NULL, args, environ);
        }
        posix_spawn_file_actions_destroy(&actions);
    }
    close(ends[1]);
    if (error) {
        close(ends[0]);
        return error == ENOENT ? -2 : -1;
    }
    // Drain before waiting; even a rejected response must not block its writer.
    uint64_t used = 0;
    int complete = 0;
    while (used < capacity) {
        ssize_t n = read(ends[0], out + used, capacity - used);
        if (n > 0) {
            used += (uint64_t)n;
        } else if (!n || errno != EINTR) {
            complete = n == 0;
            break;
        }
    }
    close(ends[0]);
    int status = wait_for_child(child);
    return complete && status == 0 ? (int32_t)used : -1;
}

// Follow installation symlinks (not paths supplied by a downloaded manifest).
int32_t project_file_kind(const uint8_t *path, uint64_t length) {
    struct stat info;
    if (!length || path[length - 1] || stat((const char *)path, &info)) {
        return 0;
    }
    if (S_ISDIR(info.st_mode)) {
        return 2;
    }
    return S_ISREG(info.st_mode) ? 1 : 0;
}
