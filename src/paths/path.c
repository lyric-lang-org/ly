#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

// Zero means failure. A larger length requests a retry without a partial copy.
uint64_t project_directory(const uint8_t *path, uint64_t size, uint8_t *out, uint64_t capacity) {
    // Require a nonempty path with exactly one zero, at the end.
    if (size < 2 || path[size - 1] != 0 || memchr(path, 0, size - 1) != NULL) {
        return 0;
    }
    char *actual = realpath((const char *)path, NULL);
    if (!actual) {
        return 0;
    }
    struct stat info;
    size_t length = 0;
    if (!stat(actual, &info) && S_ISDIR(info.st_mode)) {
        length = strlen(actual);
        if (length <= capacity) {
            memcpy(out, actual, length);
        }
    }
    free(actual);
    return length;
}

// The caller supplies a canonical base and the offset of the first relative
// component. Check each prefix without following links. This validates a
// stable workspace, not a sandbox against concurrent file replacement.
int32_t project_regular_file(const uint8_t *path, uint64_t size, uint64_t start) {
    if (start >= size || path[size - 1] != 0 || memchr(path, 0, size - 1)) {
        return 0;
    }
    char *name = malloc(size);
    if (!name) {
        return 0;
    }
    memcpy(name, path, size);
    struct stat info;
    for (uint64_t i = start; i < size; ++i) {
        if (name[i] == '/') {
            name[i] = 0;
            if (lstat(name, &info) != 0 || !S_ISDIR(info.st_mode)) {
                free(name);
                return 0;
            }
            name[i] = '/';
        }
    }
    int regular = lstat(name, &info) == 0 && S_ISREG(info.st_mode);
    free(name);
    return regular;
}
