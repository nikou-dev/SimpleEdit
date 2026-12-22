// The menu entry Windows 11 shows in the first right-click menu.
// Build from an "x64 Native Tools Command Prompt" in this folder:
//   cl /LD /O2 /MT /EHsc /W4 /DUNICODE SimpleEditMenu.cpp
#include <windows.h>
#include <shlobj.h>
#include <shlwapi.h>
#include <wrl/implements.h>
#include <wrl/module.h>
#include <string>

#pragma comment(lib, "ole32")
#pragma comment(lib, "runtimeobject")
#pragma comment(lib, "shell32")
#pragma comment(lib, "shlwapi")
#pragma comment(linker, "/export:DllGetClassObject,PRIVATE /export:DllCanUnloadNow,PRIVATE")

using namespace Microsoft::WRL;

HINSTANCE instance;

class __declspec(uuid("B80A7717-8DD6-464E-BE78-32BFA820A355")) EditCommand
    : public RuntimeClass<RuntimeClassFlags<ClassicCom>, IExplorerCommand> {
public:
    IFACEMETHODIMP GetTitle(IShellItemArray*, PWSTR* title) {
        return SHStrDupW(L"Edit in SimpleEdit", title);
    }

    IFACEMETHODIMP GetIcon(IShellItemArray*, PWSTR* icon) {
        wchar_t path[MAX_PATH];
        const DWORD length = GetModuleFileNameW(instance, path, MAX_PATH);
        *icon = nullptr;
        if (!length || length == MAX_PATH) return E_FAIL;
        const std::wstring folder(path, wcsrchr(path, L'\\'));
        return SHStrDupW((folder + L"\\..\\assets\\icon.ico").c_str(), icon);
    }

    IFACEMETHODIMP GetState(IShellItemArray* items, BOOL, EXPCMDSTATE* state) {
        DWORD count = 0;
        *state = items && SUCCEEDED(items->GetCount(&count)) && count == 1 ? ECS_ENABLED : ECS_HIDDEN;
        return S_OK;
    }

    IFACEMETHODIMP Invoke(IShellItemArray* items, IBindCtx*) {
        ComPtr<IShellItem> item;
        PWSTR path = nullptr;
        if (!items) return E_INVALIDARG;
        HRESULT result = items->GetItemAt(0, &item);
        if (SUCCEEDED(result)) result = item->GetDisplayName(SIGDN_FILESYSPATH, &path);
        if (FAILED(result)) return result;
        // context_menu.py registers this verb with the actual command.
        SHELLEXECUTEINFOW info = {sizeof(info)};
        info.fMask = SEE_MASK_NOASYNC;
        info.lpVerb = L"SimpleEdit";
        info.lpFile = path;
        info.nShow = SW_SHOWNORMAL;
        result = ShellExecuteExW(&info) ? S_OK : HRESULT_FROM_WIN32(GetLastError());
        CoTaskMemFree(path);
        return result;
    }

    IFACEMETHODIMP GetFlags(EXPCMDFLAGS* flags) { *flags = ECF_DEFAULT; return S_OK; }
    IFACEMETHODIMP GetToolTip(IShellItemArray*, PWSTR* tip) { *tip = nullptr; return E_NOTIMPL; }
    IFACEMETHODIMP GetCanonicalName(GUID* name) { *name = GUID_NULL; return S_OK; }
    IFACEMETHODIMP EnumSubCommands(IEnumExplorerCommand** commands) { *commands = nullptr; return E_NOTIMPL; }
};

CoCreatableClass(EditCommand)

STDAPI DllGetClassObject(REFCLSID clsid, REFIID iid, void** object) {
    return Module<InProc>::GetModule().GetClassObject(clsid, iid, object);
}

STDAPI DllCanUnloadNow() {
    return Module<InProc>::GetModule().Terminate() ? S_OK : S_FALSE;
}

BOOL WINAPI DllMain(HINSTANCE module, DWORD reason, void*) {
    if (reason == DLL_PROCESS_ATTACH) {
        instance = module;
        DisableThreadLibraryCalls(module);
    }
    return TRUE;
}
