#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>
#include <sys/stat.h>
#include <stdio.h>
extern const char *build_directory(void);
#include <unistd.h>
#include <sys/wait.h>
#include <errno.h>
// Restrict each fetch to its own transport, never expanding the caller's list.
static int transport_allowed(const char *protocol) {
    const char *item = getenv("GIT_ALLOW_PROTOCOL");
    if (!item) return 1;
    while (*item) {
        size_t size = strcspn(item, ":");
        if (size == strlen(protocol) && !memcmp(item, protocol, size)) return 1;
        item += size;
        if (*item) ++item;
    }
    return 0;
}

static int launch_git(char *const argv[], int output, char *permission) {
    pid_t child = fork();
    if (child == 0) {
        char *env[] = {"PATH=/usr/bin:/bin", "GIT_CONFIG_GLOBAL=/dev/null",
                       "GIT_CONFIG_NOSYSTEM=1", "GIT_TERMINAL_PROMPT=0",
                       permission, NULL};
        if (output >= 0 && dup2(output, STDOUT_FILENO) < 0) _exit(126);
        execve("/usr/bin/git", argv, env);
        _exit(127);
    }
    if (child < 0) return 0;
    int status;
    while (waitpid(child, &status, 0) < 0) {
        if (errno != EINTR) return 0;
    }
    return WIFEXITED(status) && WEXITSTATUS(status) == 0;
}
// Cache operations never need transport, even if Git could lazily fetch.
static int run_git(char *const argv[], int output) {
    return launch_git(argv, output, "GIT_ALLOW_PROTOCOL=");
}

static int fetch_ref(char *store, char *repo, char *spec) {
    char *permission = "GIT_ALLOW_PROTOCOL=";
    if (repo[0] == '/' && transport_allowed("file")) {
        permission = "GIT_ALLOW_PROTOCOL=file";
    }
    if (!strncmp(repo, "https://", 8)) {
        if (!transport_allowed("https")) {
            fputs("ly: HTTPS transport disabled\n", stderr);
            return 0;
        }
        permission = "GIT_ALLOW_PROTOCOL=https";
    }
    char *args[] = {"git", "-C", store, "-c", "http.followRedirects=false",
                    "-c", "credential.helper=", "fetch", "-q", "--no-tags",
                    "--no-write-fetch-head", "--no-recurse-submodules",
                    "--", repo, spec, NULL};
    return launch_git(args, -1, permission);
}

static int git_probe(char *const argv[]) {
    return run_git(argv, -1);
}
// Keep the bare object store separate from editable projects and extracted files.
static int cache_path(char *store, size_t capacity) {
    const char *home = getenv("HOME");
    if (!home || home[0] != '/') {
        return 0;
    }
    int size = snprintf(store, capacity, "%s/.ly", home);
    if (size < 0 || (size_t)size >= capacity) {
        return 0;
    }
    if (mkdir(store, 0700) != 0 && errno != EEXIST) {
        return 0;
    }
    struct stat info;
    if (lstat(store, &info) != 0 || !S_ISDIR(info.st_mode) || info.st_uid != geteuid()) {
        return 0;
    }
    size = snprintf(store, capacity, "%s/.ly/objects.git", home);
    return size > 0 && (size_t)size < capacity;
}

uint64_t fetch_tag(char *repo, uint64_t n, char *ref, uint64_t m,
                     uint8_t *out, uint64_t cap, uint8_t *oid, uint64_t room) {
    const char *root = build_directory();
    char store[1024], dir[PATH_MAX], temporary[128], query[160], refspec[2048];
    if (!root || !cache_path(store, sizeof(store)) || room < 66 || !n || !m ||
        repo[n-1] || ref[m-1] || strlen(repo) != n-1 || strlen(ref) != m-1 ||
        (repo[0] != '/' && strncmp(repo, "https://", 8))) {
        return 0;
    }
    int length = snprintf(dir, sizeof(dir), "%s/source.XXXXXXXX", root);
    if (length < 0 || (size_t)length >= sizeof(dir) || cap < (size_t)length || !mkdtemp(dir)) {
        return 0;
    }
    if (!git_probe((char *[]){"git", "check-ref-format", ref, NULL}) ||
        !git_probe((char *[]){"git", "init", "-q", "--bare", "--template=", store, NULL})) {
        return 0;
    }
    // Use only the two generated components. TMPDIR may contain spaces
    // or other characters that cannot occur in a Git ref.
    const char *build_name = strrchr(root, '/') + 1;
    const char *source_name = strrchr(dir, '/') + 1;
    int ref_length = snprintf(temporary, sizeof(temporary), "refs/ly/fetch/%s/%s",
                              build_name, source_name);
    if (ref_length < 0 || (size_t)ref_length >= sizeof(temporary)) {
        return 0;
    }
    snprintf(query, sizeof(query), "%s^{commit}", temporary);
    int size = snprintf(refspec, sizeof(refspec), "%s:%s", ref, temporary);
    if (size < 0 || (size_t)size >= sizeof(refspec)) {
        return 0;
    }
    if (!fetch_ref(store, repo, refspec)) {
        return 0;
    }
    int ok = 0;
    int fds[2];
    if (!pipe(fds)) {
        ok = run_git((char *[]){"git", "-C", store, "rev-parse", "--verify", query, NULL}, fds[1]);
        close(fds[1]);
        ssize_t bytes = read(fds[0], oid, 66);
        close(fds[0]);
        ok = ok && (bytes == 41 || bytes == 65) && oid[bytes-1] == '\n';
        if (ok) {
            oid[bytes-1] = 0;
            char pin[96];
            snprintf(pin, sizeof(pin), "refs/ly/pins/%s", (char *)oid);
            ok = git_probe((char *[]){"git", "-C", store, "update-ref", pin, (char *)oid, NULL});
        }
    }
    if (!git_probe((char *[]){"git", "-C", store, "update-ref", "-d", temporary, NULL}) || !ok) {
        return 0;
    }
    memcpy(out, dir, (size_t)length);
    return (size_t)length;
}

#include <fcntl.h>

// Only use this wait-before-read pipe for a single, bounded object ID.
static int read_id(char *const args[], char *id, size_t width) {
    int channel[2];
    if (pipe(channel) != 0) return 0;
    int ok = run_git(args, channel[1]);
    close(channel[1]);
    char line[66];
    ssize_t count = read(channel[0], line, sizeof(line));
    close(channel[0]);
    if (!ok || count != (ssize_t)width + 1 || line[width] != '\n') return 0;
    memcpy(id, line, width);
    id[width] = 0;
    return strspn(id, "0123456789abcdef") == width;
}

static int extract_entry(char *store, char *dir, char *record, size_t width) {
    char *tab = strchr(record, '\t');
    if (!tab || tab - record != 12 + (long)width) return 0;
    *tab = 0;
    char *id = record + 12;
    if (strspn(id, "0123456789abcdef") != width) return 0;
    char *name = tab + 1;
    for (char *part = name; ; ) {
        size_t size = strcspn(part, "/");
        if (!size || (size == 1 && *part == '.') || (size == 2 && !memcmp(part, "..", 2))) return 0;
        if (!part[size]) break;
        part += size + 1;
    }
    char path[4096];
    int length = snprintf(path, sizeof(path), "%s/%s", dir, name);
    if (length < 0 || (size_t)length >= sizeof(path)) return 0;
    if (!strncmp(record, "040000 tree ", 12)) return mkdir(path, 0700) == 0;
    int executable = !strncmp(record, "100755 blob ", 12);
    if (!executable && strncmp(record, "100644 blob ", 12)) {
        fprintf(stderr, "ly: unsupported Git entry %s: expected a regular file or directory\n", name);
        return 0;
    }
    int fd = open(path, O_CREAT | O_EXCL | O_WRONLY, executable ? 0700 : 0600);
    if (fd < 0) return 0;
    int ok = run_git((char *[]){"git", "-C", store, "cat-file", "blob", id, NULL}, fd);
    if (close(fd) != 0 || !ok) return 0;
    char actual[65];
    return read_id((char *[]){"git", "-C", store, "hash-object", "--no-filters", "--", path, NULL}, actual, width)
        && !strcmp(actual, id);
}

int32_t checkout_local(char *dir, uint64_t n, char *oid, uint64_t m, char *tree, uint64_t cap) {
    char store[1024], query[80];
    if (!n || n > PATH_MAX || dir[n-1] || (m != 41 && m != 65) || oid[m-1] || cap < m ||
        strspn(oid, "0123456789abcdef") != m-1 || !cache_path(store, sizeof(store))) return 0;
    // A tree resolves to itself as a tree. A tag may peel to a commit.
    // Require the exact named object to be the commit, before reading its tree.
    char resolved_commit[65];
    snprintf(query, sizeof(query), "%s^{commit}", oid);
    char *verify[] = {"git", "-C", store, "rev-parse", "--verify", query, NULL};
    if (!read_id(verify, resolved_commit, m - 1) || strcmp(resolved_commit, oid) != 0) {
        fprintf(stderr, "ly: cannot verify %s as a commit object in lyric.lock\n", oid);
        return 0;
    }
    snprintf(query, sizeof(query), "%s^{tree}", oid);
    if (!read_id((char *[]){"git", "-C", store, "rev-parse", "--verify", query, NULL}, tree, m-1)) return 0;
    FILE *entries = tmpfile();
    if (!entries) return 0;
    int ok = run_git((char *[]){"git", "-C", store, "ls-tree", "-rzt", tree, NULL}, fileno(entries));
    if (fseek(entries, 0, SEEK_SET)) ok = 0;
    char *record = NULL;
    size_t room = 0;
    while (ok) {
        ssize_t length = getdelim(&record, &room, 0, entries);
        if (length < 0) {
            ok = feof(entries) && !ferror(entries);
            break;
        }
        ok = record[length-1] == 0 && extract_entry(store, dir, record, m-1);
    }
    free(record);
    return fclose(entries) == 0 && ok;
}

// Never resolve a tag to repair a missing object.
int32_t ensure_commit(char *origin, uint64_t n, char *oid, uint64_t m) {
    char store[1024], spec[160], repo[4096];
    if (n < 2 || origin[0] == '/' || origin[n-1] || strlen(origin) != n-1 ||
        (m != 41 && m != 65) || oid[m-1] || strspn(oid, "0123456789abcdef") != m-1 ||
        !cache_path(store, sizeof(store))) {
        return 0;
    }
    struct stat info;
    if (stat(store, &info) != 0) {
        if (errno != ENOENT || !git_probe((char *[]) {"git", "init", "-q", "--bare", "--template=", store, NULL})) {
            return 0;
        }
    }
    char *probe[] = {"git", "-C", store, "cat-file", "-e", oid, NULL};
    if (git_probe(probe)) {
        return 1;
    }
    snprintf(spec, sizeof(spec), "%s:refs/ly/pins/%s", oid, oid);
    // Anchor only local origins before Git changes directories.
    char *source = origin;
    if (strncmp(origin, "https://", 8)) {
        char *base = getcwd(NULL, 0);
        if (!base) {
            return 0;
        }
        int length = snprintf(repo, sizeof(repo), "%s/%s", base, origin);
        free(base);
        if (length < 0 || (size_t)length >= sizeof(repo)) {
            return 0;
        }
        source = repo;
    }
    if (!fetch_ref(store, source, spec)) {
        return 0;
    }
    return git_probe(probe);
}
