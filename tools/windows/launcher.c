/* Kinet launchers use only Win32. Both executables keep the user's cwd.
   The interpreter and archive are adjacent to the launcher. No PATH lookup,
   shell interpolation, environment-based Python paths or global installation. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

enum { CAPACITY = 32768 };
static WCHAR root[CAPACITY], python[CAPACITY], command[CAPACITY];
static STARTUPINFOW startup;
static PROCESS_INFORMATION process;

static void fail(const WCHAR *message) {
    DWORD written;
    WriteConsoleW(GetStdHandle(STD_ERROR_HANDLE), message, lstrlenW(message), &written, NULL);
    ExitProcess(2);
}

static void append(WCHAR *buffer, const WCHAR *s) {
    DWORD length = (DWORD)lstrlenW(buffer);
    while (*s) {
        if (length >= CAPACITY - 1) fail(L"Kinet: command is too long.\r\n");
        buffer[length++] = *s++;
    }
    buffer[length] = L'\0';
}

static BOOL WINAPI stay_until_child_exits(DWORD event) {
    return event == CTRL_C_EVENT || event == CTRL_BREAK_EVENT;
}

void WINAPI kinet_entry(void) {
    DWORD length = GetModuleFileNameW(NULL, root, CAPACITY), status = 1;
    WCHAR *args = GetCommandLineW();
    BOOL quoted = FALSE;
    if (!length || length >= CAPACITY) fail(L"Kinet: cannot resolve application directory.\r\n");
    while (length && root[length - 1] != L'\\') --length;
    if (!length) fail(L"Kinet: installation directory is missing.\r\n");
    root[length] = L'\0';
    append(python, root);
    append(python, L"runtime\\python.exe");
    /* Skip argv[0] using Windows' special rule for the executable name.
       Preserve the user's original quoting for every subsequent argument. */
    while (*args) {
        if (*args == L'"') quoted = !quoted;
        if (!quoted && (*args == L' ' || *args == L'\t')) break;
        ++args;
    }
    append(command, L"\"");
    append(command, python);
    append(command, L"\" -I -S -B -X utf8 \"");
    append(command, root);
    append(command, L"kinet.pyz\"");
#ifdef KINET_DESKTOP
    append(command, L" desktop");
#endif
    append(command, args);
    startup.cb = sizeof(startup);
    SetConsoleCtrlHandler(stay_until_child_exits, TRUE);
    if (!CreateProcessW(python, command, NULL, NULL, TRUE, 0,
                        NULL, NULL, &startup, &process))
        fail(L"Kinet: bundled runtime unavailable. Extract the entire ZIP.\r\n");
    CloseHandle(process.hThread);
    WaitForSingleObject(process.hProcess, INFINITE);
    GetExitCodeProcess(process.hProcess, &status);
    CloseHandle(process.hProcess);
    ExitProcess(status);
}
