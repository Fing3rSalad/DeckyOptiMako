// OptiMako 1.0.4 modification to UnityUpscalerBridge 0.5.2 (GPL-3.0).
// Only the summary worker polls the sibling INI. No Unity calls or file IO on render threads.
static void PollOptiMakoScale()
{
    static unsigned long long last = 0;
    wchar_t path[MAX_PATH];
    wcscpy_s(path, g_logPath);
    auto dot = wcsrchr(path, L'.');
    if (!dot) return;
    wcscpy_s(dot, MAX_PATH - (dot-path), L".ini");
    HANDLE f = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (f == INVALID_HANDLE_VALUE) return;
    char line[64] = {};
    DWORD n = 0;
    BOOL ok = ReadFile(f, line, sizeof(line)-1, &n, nullptr);
    CloseHandle(f);
    unsigned long long seq = 0;
    int percent = 0;
    if (!ok || sscanf_s(line, "; OptiMako %16llx %3d", &seq, &percent) != 2 ||
        !seq || seq == last || percent < 50 || percent > 100 || percent % 5) return;
    last = seq;
    g_opt.urpRenderScale.store(percent / 100.0f);
    Log("OptiMako scale %016llx %d", seq, percent);
}
