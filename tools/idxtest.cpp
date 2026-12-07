// Prints the vtable indices of the COM methods sv_novsync needs to hook.
// Itanium ABI: a pointer-to-member for a virtual function is {offset, adj};
// calibrate the scale with EndScene (=42) and Present (=17).
#include <d3d9.h>
#include <stdio.h>
#include <string.h>
#include <stddef.h>

#define SHOW(name, pmf) do { \
    size_t w[2]; \
    memcpy(w, &(pmf), sizeof(w)); \
    printf("%-28s word0=%lld word1=%lld\n", name, (long long)w[0], (long long)w[1]); \
} while (0)

int main(void)
{
    auto pCreateDev = &IDirect3D9::CreateDevice;
    auto pCreateDevEx = &IDirect3D9Ex::CreateDeviceEx;
    auto pPresent = &IDirect3DDevice9Ex::Present;
    auto pEndScene = &IDirect3DDevice9Ex::EndScene;
    auto pPresentEx = &IDirect3DDevice9Ex::PresentEx;
    auto pCreateQuery = &IDirect3DDevice9Ex::CreateQuery;
    auto pResetEx = &IDirect3DDevice9Ex::ResetEx;
    auto pGetDisplayModeEx = &IDirect3DDevice9Ex::GetDisplayModeEx;
    auto pWaitForVBlank = &IDirect3DDevice9Ex::WaitForVBlank;

    SHOW("IDirect3D9::CreateDevice", pCreateDev);
    SHOW("IDirect3D9Ex::CreateDeviceEx", pCreateDevEx);
    SHOW("Dev::Present", pPresent);
    SHOW("Dev::EndScene", pEndScene);
    SHOW("Dev::PresentEx", pPresentEx);
    SHOW("Dev::CreateQuery", pCreateQuery);
    SHOW("Dev::ResetEx", pResetEx);
    SHOW("Dev::GetDisplayModeEx", pGetDisplayModeEx);
    SHOW("Dev::WaitForVBlank", pWaitForVBlank);
    return 0;
}
