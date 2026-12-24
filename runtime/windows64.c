// Windows x64 compiler host. One source per process. The graph contains
// the same TurboWAT frontend and native code as the Linux compiler.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

enum { BASE = 2896, BLOCK = 4096, PREFIX = 32, TAIL = 1280 };
static uint32_t workspace[131072 / 4];
static unsigned char *source;
static size_t length, cursor, selected;
typedef struct {
    unsigned char *data;
    size_t capacity, used;
} Buffer;
static Buffer columns[32], prefix, body;

extern uint64_t invoke(void *memory, size_t length);

static int send_bytes(HANDLE out, const unsigned char *data, size_t n) {
    while (n) {
        DWORD done;
        if (!WriteFile(out, data, (DWORD)n, &done, NULL) || !done) return 0;
        data += done;
        n -= done;
    }
    return 1;
}

__declspec(noreturn) static void fail(int status, const char *message) {
    send_bytes(GetStdHandle(STD_ERROR_HANDLE), (const unsigned char *)message, strlen(message));
    ExitProcess((UINT)status);
}
static void check(int ok) {
    if (!ok) fail(70, "Invalid compiler workspace or trap\n");
}
static void *allocate(size_t n) {
    void *p = calloc(1, n);
    if (!p) fail(71, "Cannot grow compiler storage\n");
    return p;
}
static void reserve(Buffer *b, size_t end) {
    if (end <= b->capacity) return;
    size_t n = b->capacity ? b->capacity : BLOCK;
    while (n < end) n *= 2;
    unsigned char *p = allocate(n);
    if (b->capacity) memcpy(p, b->data, b->capacity);
    free(b->data);
    b->data = p;
    b->capacity = n;
}

uint32_t tw_refill(uint32_t n) {
    check(n <= BLOCK && n <= length - cursor);
    memcpy((unsigned char *)workspace + BASE, source + cursor, n);
    cursor += n;
    return n;
}

// STREAM's signed selectors access source, prefix, body and sparse rows.
uint32_t tw_write(int32_t p, uint32_t value) {
    if (p > 0) {
        size_t at = (uint32_t)p - PREFIX;
        check(at <= body.used);
        if (at == body.used) {
            reserve(&body, at + 1);
            body.used++;
        }
        body.data[at] = (unsigned char)value;
    } else if (p == 0) {
        check(value < length);
        return source[value];
    } else if (p == -1) {
        check(value <= TAIL && prefix.used + value <= INT32_MAX);
        reserve(&prefix, prefix.used + value);
        if (value) memcpy(prefix.data + prefix.used, (unsigned char *)workspace + PREFIX, value);
        prefix.used += value;
    } else if (p == -2) {
        check(value <= INT32_MAX);
        selected = (size_t)value * 4;
    } else {
        uint32_t op = 0u - (uint32_t)p - 4;
        check(op < 128 && !(op & 2));
        Buffer *b = &columns[op / 4];
        if (op & 1) {
            reserve(b, selected + 4);
            memcpy(b->data + selected, &value, 4);
        } else {
            check(value <= INT32_MAX);
            size_t at = (size_t)value * 4;
            if (at >= b->capacity) return 0;
            memcpy(&value, b->data + at, 4);
            return value;
        }
    }
    return 0;
}

static HANDLE read_source(const wchar_t *path) {
    HANDLE in = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING,
                            FILE_FLAG_SEQUENTIAL_SCAN, NULL);
    LARGE_INTEGER size;
    if (in == INVALID_HANDLE_VALUE || GetFileType(in) != FILE_TYPE_DISK ||
        !GetFileSizeEx(in, &size)) fail(66, "Cannot read source\n");
    if (size.QuadPart > INT32_MAX - BASE - 1)
        fail(65, "Source exceeds signed compiler offsets\n");
    length = (size_t)size.QuadPart;
    source = allocate(length + 1);
    size_t pos = 0;
    while (pos < length) {
        DWORD got;
        if (!ReadFile(in, source + pos, (DWORD)(length - pos), &got, NULL) || !got)
            fail(66, "Cannot read source\n");
        pos += got;
    }
    return in;
}

// A second hard link may be replaceable even when the input handle
// denies deletion. Match the Linux host's same-file rule explicitly.
static int distinct_output(HANDLE in, const wchar_t *path) {
    HANDLE old = CreateFileW(path, FILE_READ_ATTRIBUTES,
        FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL, OPEN_EXISTING,
        FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS, NULL);
    if (old == INVALID_HANDLE_VALUE) return GetLastError() == ERROR_FILE_NOT_FOUND;
    BY_HANDLE_FILE_INFORMATION a, b;
    int ok = GetFileType(old) == FILE_TYPE_DISK &&
             GetFileInformationByHandle(in, &a) && GetFileInformationByHandle(old, &b) &&
             !(b.dwFileAttributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT)) &&
             (a.dwVolumeSerialNumber != b.dwVolumeSerialNumber ||
              a.nFileIndexHigh != b.nFileIndexHigh || a.nFileIndexLow != b.nFileIndexLow);
    CloseHandle(old);
    return ok;
}

static int publish(HANDLE in, const wchar_t *path, size_t tail) {
    HANDLE out = GetStdHandle(STD_OUTPUT_HANDLE);
    wchar_t *tmp = NULL;
    if (path) {
        if (!distinct_output(in, path)) return 0;
        size_t n = wcslen(path);
        tmp = allocate(n * sizeof(wchar_t) + sizeof(L".twtmp"));
        memcpy(tmp, path, n * sizeof(wchar_t));
        memcpy(tmp + n, L".twtmp", sizeof(L".twtmp"));
        out = CreateFileW(tmp, GENERIC_WRITE, 0, NULL, CREATE_NEW, FILE_ATTRIBUTE_NORMAL, NULL);
        if (out == INVALID_HANDLE_VALUE) return 0;
    }
    int ok = send_bytes(out, prefix.data, prefix.used) &&
             send_bytes(out, (unsigned char *)workspace + PREFIX, tail) &&
             send_bytes(out, body.data, body.used);
    if (path) {
        if (!CloseHandle(out)) ok = 0;
        if (!ok || !MoveFileExW(tmp, path, MOVEFILE_REPLACE_EXISTING)) {
            DeleteFileW(tmp);
            return 0;
        }
    }
    return ok;
}

int wmain(int argc, wchar_t **argv) {
    if (argc != 2 && !(argc == 4 && !wcscmp(argv[2], L"-o")))
        fail(64, "Usage: twc source.tw [-o output.wasm]\n");
    // Keep the source open without delete sharing until publication finishes.
    HANDLE in = read_source(argv[1]);
    workspace[0] = BASE;
    workspace[1] = PREFIX;
    workspace[2] = INT32_MAX - PREFIX;
    workspace[1296 / 4] = BLOCK;
    uint64_t result = invoke(workspace, length);
    check(!(result >> 32));
    if ((int32_t)result < 0) {
        char message[96];
        unsigned status = 0u - (uint32_t)result;
        snprintf(message, sizeof message, "Compiler error %u at byte %u\n", status, workspace[6]);
        fail((int)status, message);
    }
    size_t tail = result - body.used - prefix.used;
    check(cursor == length && tail <= TAIL);
    if (!publish(in, argc == 4 ? argv[3] : NULL, tail)) fail(74, "Cannot write output\n");
    CloseHandle(in);
    return 0;
}
