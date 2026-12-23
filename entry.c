#include "lyric_native.h"
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

extern int lyric_entry(void);
static const char *compiler;
static char *output;

// The packed strings are borrowed only until exec or failure. No shell.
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
    execv(compiler, args);
    perror(compiler);
    free(args);
    return -1;
}

int main(int argc, char **argv) {
    compiler = getenv("LYRIC");
    if (argc != 4 || strcmp(argv[1], "build") || strcmp(argv[2], "-o") ||
        !argv[3][0] || !compiler || compiler[0] != '/') {
        fputs("usage: LYRIC=/absolute/path/to/lyric ly build -o OUTPUT\n", stderr);
        return 2;
    }
    struct stat info;
    if (!lstat("lyric.lock", &info) || errno != ENOENT) {
        fputs("ly: local build requires absence of lyric.lock\n", stderr);
        return 1;
    }
    output = argv[3];
    lyric_entry();
    // Success replaces this process; reaching here always means failure.
    return 1;
}

int32_t project_error(const uint8_t *message, uint64_t size) {
    return fwrite(message, 1, size, stderr) == size ? 0 : -1;
}
