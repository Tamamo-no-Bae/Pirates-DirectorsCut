/* Sid Meier's Pirates: Director's Cut - Steam loader (version.dll proxy, 32-bit).
   The Steam Pirates!.exe stays untouched (PECompact + Steam DRM wrapper). Windows loads this DLL from the game folder
   at process start; it forwards every version.dll export to the system DLL. When the host is the Steam exe, it hooks
   the wrapper's GetProcAddress import: after the wrapper has unpacked the game and passed its Steam check it resolves
   the game's imports, and we hand back our own __set_app_type. Its first call (the first import call of the game's
   C runtime start-up, before any game code) applies DirectorsCut_steam.dcpatch in memory, then continues.
   Every original byte is verified first; on any mismatch the game runs unmodified (message box). */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <string.h>

#define STEAM_TS 0x44E1234Bu

static HMODULE real;
static FARPROC p[17];
static const char *names[17] = {
    "GetFileVersionInfoA", "GetFileVersionInfoByHandle", "GetFileVersionInfoExA", "GetFileVersionInfoExW",
    "GetFileVersionInfoSizeA", "GetFileVersionInfoSizeExA", "GetFileVersionInfoSizeExW", "GetFileVersionInfoSizeW",
    "GetFileVersionInfoW", "VerFindFileA", "VerFindFileW", "VerInstallFileA", "VerInstallFileW",
    "VerLanguageNameA", "VerLanguageNameW", "VerQueryValueA", "VerQueryValueW" };
#define FWD(i, n) __declspec(naked) void __stdcall n(void) { __asm { jmp dword ptr [p + i * 4] } }
FWD(0, f_GetFileVersionInfoA) FWD(1, f_GetFileVersionInfoByHandle) FWD(2, f_GetFileVersionInfoExA)
FWD(3, f_GetFileVersionInfoExW) FWD(4, f_GetFileVersionInfoSizeA) FWD(5, f_GetFileVersionInfoSizeExA)
FWD(6, f_GetFileVersionInfoSizeExW) FWD(7, f_GetFileVersionInfoSizeW) FWD(8, f_GetFileVersionInfoW)
FWD(9, f_VerFindFileA) FWD(10, f_VerFindFileW) FWD(11, f_VerInstallFileA) FWD(12, f_VerInstallFileW)
FWD(13, f_VerLanguageNameA) FWD(14, f_VerLanguageNameW) FWD(15, f_VerQueryValueA) FWD(16, f_VerQueryValueW)

typedef FARPROC (WINAPI *GPA)(HMODULE, LPCSTR);
typedef void (__cdecl *SAT)(int);
static GPA real_gpa;
static SAT real_sat;
static LONG applied;
static BYTE *early;                     /* .pmod range reserved at DLL load, before the wrapper allocates anything */
#define PMOD_VA 0x38000000u  /* far from the image: the process heap sits right after it (0x900000 was taken) */
#define PMOD_LEN 0x20000u

static void logf(const char *fmt, DWORD a, DWORD b, DWORD c) {   /* %TEMP%\DirectorsCut_loader.log */
    char path[MAX_PATH], line[512]; DWORD w; HANDLE f;
    if (!GetTempPathA(MAX_PATH, path)) return;
    strcat(path, "DirectorsCut_loader.log");
    wsprintfA(line, fmt, a, b, c); strcat(line, "\r\n");
    f = CreateFileA(path, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_ALWAYS, 0, NULL);
    if (f == INVALID_HANDLE_VALUE) return;
    WriteFile(f, line, lstrlenA(line), &w, NULL); CloseHandle(f);
}

static void fail(const char *why) {
    logf("FAILED: %s", (DWORD)(ULONG_PTR)why, 0, 0);
    MessageBoxA(NULL, why, "Sid Meier's Pirates: Director's Cut", MB_OK | MB_ICONWARNING);
}

static void apply_patch(void) {
    char path[MAX_PATH]; DWORD n = GetModuleFileNameA(NULL, path, MAX_PATH), got = 0, size;
    char *slash = strrchr(path, '\\'); BYTE *d, *q, *end; DWORD k, cnt, va, len, pva, plen, old; BYTE *pm;
    HANDLE f;
    if (!n || !slash) return;
    strcpy(slash + 1, "DirectorsCut_steam.dcpatch");
    f = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    if (f == INVALID_HANDLE_VALUE) { fail("DirectorsCut_steam.dcpatch is missing - the game runs unmodified."); return; }
    size = GetFileSize(f, NULL); d = (BYTE *)VirtualAlloc(NULL, size, MEM_COMMIT, PAGE_READWRITE);
    if (!d || !ReadFile(f, d, size, &got, NULL) || got != size) { CloseHandle(f); return; }
    CloseHandle(f); end = d + size;
    if (size < 16 || memcmp(d, "DCSTEAM1", 8) || *(DWORD *)(d + 8) != STEAM_TS) {
        fail("The Director's Cut patch file does not match this game - the game runs unmodified."); return; }
    cnt = *(DWORD *)(d + 12); q = d + 16;
    for (k = 0; k < cnt; k++) {                    /* verify every original byte before changing anything */
        if (q + 8 > end) return;
        va = ((DWORD *)q)[0]; len = ((DWORD *)q)[1]; q += 8;
        if (q + 2 * len > end || IsBadReadPtr((void *)va, len) || memcmp((void *)va, q, len)) {
            fail("This Steam version of Pirates! differs from the supported one - the game runs unmodified."); return; }
        q += 2 * len;
    }
    pva = ((DWORD *)q)[0]; plen = ((DWORD *)q)[1];
    if (early && pva == PMOD_VA && plen <= PMOD_LEN)
        pm = (BYTE *)VirtualAlloc((void *)pva, plen, MEM_COMMIT, PAGE_EXECUTE_READWRITE);
    else
        pm = (BYTE *)VirtualAlloc((void *)pva, plen, MEM_RESERVE | MEM_COMMIT, PAGE_EXECUTE_READWRITE);
    if (pm != (BYTE *)pva) {
        MEMORY_BASIC_INFORMATION mbi; char msg[256];
        if (pm) VirtualFree(pm, 0, MEM_RELEASE);
        memset(&mbi, 0, sizeof mbi); VirtualQuery((void *)pva, &mbi, sizeof mbi);
        wsprintfA(msg, "Could not reserve memory for the Director's Cut at %08X (in use: base %08X, state %X, type %X, "
                  "early reserve %s, error %u) - the game runs unmodified.", pva, (DWORD)(ULONG_PTR)mbi.AllocationBase,
                  mbi.State, mbi.Type, early ? "ok" : "failed", GetLastError());
        fail(msg); return; }
    memcpy(pm, q + 8, plen);
    q = d + 16;
    for (k = 0; k < cnt; k++) {
        va = ((DWORD *)q)[0]; len = ((DWORD *)q)[1]; q += 8;
        VirtualProtect((void *)va, len, PAGE_EXECUTE_READWRITE, &old);
        memcpy((void *)va, q + len, len);
        VirtualProtect((void *)va, len, old, &old);
        q += 2 * len;
    }
    FlushInstructionCache(GetCurrentProcess(), NULL, 0);
    VirtualFree(d, 0, MEM_RELEASE);
    logf("patch applied: %u records, .pmod %08X (%u bytes)", cnt, pva, plen);
}

static void __cdecl my_set_app_type(int t) {
    if (!InterlockedExchange(&applied, 1)) apply_patch();
    real_sat(t);
}

static FARPROC WINAPI my_gpa(HMODULE h, LPCSTR name) {
    FARPROC r = real_gpa(h, name);
    if ((ULONG_PTR)name > 0xFFFF && r && !strcmp(name, "__set_app_type") && !real_sat) {
        real_sat = (SAT)r; logf("loader: __set_app_type intercepted", 0, 0, 0); return (FARPROC)my_set_app_type; }
    return r;
}

static void hook_host(void) {
    BYTE *b = (BYTE *)GetModuleHandleA(NULL);
    IMAGE_NT_HEADERS *nt = (IMAGE_NT_HEADERS *)(b + ((IMAGE_DOS_HEADER *)b)->e_lfanew);
    IMAGE_IMPORT_DESCRIPTOR *imp;
    if (nt->FileHeader.TimeDateStamp != STEAM_TS) return;          /* GOG or anything else: proxy only */
    early = (BYTE *)VirtualAlloc((void *)PMOD_VA, PMOD_LEN, MEM_RESERVE, PAGE_NOACCESS);
    logf("loader: Steam exe, early reserve at %08X: %s (error %u)", PMOD_VA, (DWORD)(ULONG_PTR)(early ? "ok" : "FAILED"), early ? 0 : GetLastError());
    imp = (IMAGE_IMPORT_DESCRIPTOR *)(b + nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT].VirtualAddress);
    /* the packed exe's name table IS its IAT (OriginalFirstThunk == FirstThunk), already bound when we run:
       find the slot by value (the real GetProcAddress), else by position (2nd of LoadLibraryA, GetProcAddress, ...) */
    for (; imp->Name; imp++) {
        IMAGE_THUNK_DATA *iat; DWORD old, want, i, slot = 0xFFFFFFFF;
        if (_stricmp((char *)(b + imp->Name), "kernel32.dll")) continue;
        iat = (IMAGE_THUNK_DATA *)(b + imp->FirstThunk);
        want = (DWORD)(ULONG_PTR)GetProcAddress(GetModuleHandleA("kernel32.dll"), "GetProcAddress");
        for (i = 0; iat[i].u1.Function; i++) if (iat[i].u1.Function == want) { slot = i; break; }
        if (slot == 0xFFFFFFFF) slot = 1;
        real_gpa = (GPA)iat[slot].u1.Function;
        VirtualProtect(&iat[slot].u1.Function, 4, PAGE_READWRITE, &old);
        iat[slot].u1.Function = (DWORD)(ULONG_PTR)my_gpa;
        VirtualProtect(&iat[slot].u1.Function, 4, old, &old);
        return;
    }
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD why, LPVOID r) {
    if (why == DLL_PROCESS_ATTACH) {
        char sys[MAX_PATH]; int i;
        DisableThreadLibraryCalls(h);
        GetSystemDirectoryA(sys, MAX_PATH); strcat(sys, "\\version.dll");
        real = LoadLibraryA(sys);
        if (!real) return FALSE;
        for (i = 0; i < 17; i++) p[i] = GetProcAddress(real, names[i]);
        hook_host();
    }
    return TRUE;
}
