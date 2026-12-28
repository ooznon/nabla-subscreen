/* sv_phonesub: change SOUND VOLTEX NABLA settings from a phone. See DESIGN.md.
 *
 * zig cc -std=c23 -target x86_64-windows-gnu -shared -O2 -s -Wno-date-time -o ../sv_phonesub.dll sv_phonesub.c -lws2_32
 */
#define _CRT_RAND_S
#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { CODE, DATA, TABLE, CHECK };
#include "places.h"
static DWORD g_at[PLACES];        /* where each place is in the running game */

/* soundvoltex.dll KFC 2026122101; places.h has the addresses */
#define GAME_STAMP    0x6B2265BA
#define GAME_SIZE     0x13B7000
#define RVA_PAGE_VT   g_at[P_PAGE_VT]  /* CSubmoniSettingPage vtable */
#define OFF_PAGE      0x100     /* in CSubmoniProcess */
#define OFF_SOUND     0xA3C0    /* sliders in the page */
#define OFF_DRAW      0xA4C8
#define OFF_LANE      0xA5D0
#define SL_MIN        0x90      /* in a slider */
#define SL_MAX        0x94
#define SL_VALUE      0x98
#define SL_CALLBACK   0xE0
#define RVA_SL_DRAW   g_at[P_SL_DRAW]  /* move the slider's knob */
#define RVA_PARAMS    g_at[P_PARAMS]  /* CPlayerParamGameData *, saved options */
#define RVA_SESSION   g_at[P_SESSION]  /* CPlayerSettingGameData * */
#define RVA_BASE_TI   g_at[P_BASE_TI]  /* type info for the game's dynamic_cast */
#define RVA_SESS_TI   g_at[P_SESS_TI]  
#define RVA_CAST      g_at[P_CAST]  
#define RVA_GET       g_at[P_GET]  /* int get(category, id) */
#define RVA_GET_GAUGE g_at[P_GET_GAUGE]  
#define RVA_PHONES    g_at[P_PHONES]  /* headphone volume, 1 to 10 */
#define RVA_SET_PHONES g_at[P_SET_PHONES]  
#define RVA_PLAYER    g_at[P_PLAYER]  /* CPlayerInfoGameData * */
#define RVA_MODE      g_at[P_MODE]  /* current game mode */
#define RVA_ARS_OK    g_at[P_ARS_OK]  /* bool(mode): ARS is offered */
#define RVA_SCRIT     g_at[P_SCRIT]  /* bool(): S-Critical is on */
#define RVA_SET_SCRIT g_at[P_SET_SCRIT]  
#define RVA_SCORE     g_at[P_SCORE]  /* 1 = EX score */
#define RVA_BEST      g_at[P_BEST]  /* 0 new, 2 all, 3 all with Konasute */
#define RVA_AVG       g_at[P_AVG]  /* bool(): average score is on */
#define RVA_SAVE_LANE g_at[P_SAVE_LANE]  /* save(speed), 0 = forget */
#define RVA_PLAYER_ID g_at[P_PLAYER_ID]  /* with RVA_CARD_IN: which record holds the lane speed */
#define RVA_CARD_IN   g_at[P_CARD_IN]  
#define RVA_PRESS     g_at[P_PRESS]  /* what the game runs when one of its switches is tapped */
#define OFF_SOUND_SW  0xAA10    /* switches in the page */
#define OFF_DRAW_SW   0xA708
#define OFF_PREVIEW   0xBC20
#define OFF_PREVIEW_OK 0xBEF8   /* the game clears this when its settings tab closes, and then ignores the switch */
#define OFF_TAB_OPEN  0xB998    /* whether a button that is always on that tab can be touched */
#define SW_TOUCH      0x50      /* in a switch */
#define SW_ON         0x210     /* in a switch */

#define OFF_FRAME     0xE8      /* CSubmoniCommonFrame in CSubmoniProcess */
#define RVA_FRAME_VT  g_at[P_FRAME_VT]  
#define OFF_TENKEY    0x30      /* the sub screen's own keypad in that */
#define RVA_TENKEY_VT g_at[P_TENKEY_VT]  
#define OFF_KEY       0xA8      /* int per key: 1 = pressed just now */
#define KEY_SIZE      0x210
#define KEYS          13        /* 0-9, 10 = "00", 11 = blank (unused), 12 = correct */

#define RVA_SONG      g_at[P_SONG]  /* song *(id), NULL = unknown */
#define RVA_SONG_OK   g_at[P_SONG_OK]  /* bool(song): the player may play it */
#define RVA_WHEEL_AT  g_at[P_WHEEL_AT]  /* (int out[], wheel + one of the two below): song the wheel is on */
#define OFF_WHEEL     0x1D0     /* in CMusicSelectScene */
#define OFF_WHEEL_MODE 0x314    /* in the wheel; 0x9D to 0xA0 use the first of these */
#define OFF_AT_A      0x268
#define OFF_AT_B      0x258

typedef void *(*any_fn)(void *, void *, void *, void *);

/* `choose` is the function the game's own menu calls with a pointer to the choice. */
enum { LANE, PHONES, SOUND, DRAW, GAUGE, ARRANGE, ELPOS, ELSTYLE, ELMS, BG, LINEL, LINER, CHAL, TARGET, BEST,
       SCORE, VOICE, VALK, AVG, ELCOLOR, RANK, SCRIT, ARS, FIX, SOUNDMS, DRAWMS, PREVIEW, COUNT };
/* when it may change: music select; any time the player's data is loaded, except in a song or even then; any time */
enum { SELECT, NO_SONG, ANY, ALWAYS };
static const struct { const char *key; int lo, hi, when, choose; } SETTINGS[COUNT] = {
    [LANE]    = {"lane",    1, 100000, ALWAYS, 0},   /* the game clamps to its own limits */
    [PHONES]  = {"phones",  1, 10, ALWAYS, 0},
    [SOUND]   = {"sound",   0, 0, ANY, 0},        /* limits come from the slider */
    [DRAW]    = {"draw",    0, 0, ANY, 0},
    [GAUGE]   = {"gauge",   0, 2, NO_SONG, P_C_GAUGE},
    [ARRANGE] = {"arrange", 0, 4, SELECT, P_C_ARRANGE},
    [ELPOS]   = {"elpos",   0, 4, ANY, P_C_ELPOS},
    [ELSTYLE] = {"elstyle", 0, 2, ANY, P_C_ELSTYLE},
    [ELMS]    = {"elms",    0, 3, ANY, P_C_ELMS},
    [BG]      = {"bg",      0, 2, ANY, P_C_BG},
    [LINEL]   = {"linel",   0, 3, ANY, P_C_LINE}, /* one list in the game: 0-3 left, 4-7 right */
    [LINER]   = {"liner",   0, 3, ANY, P_C_LINE},
    [CHAL]    = {"chal",    0, 3, ANY, P_C_CHAL},
    [TARGET]  = {"target",  0, 4, ANY, P_C_TARGET},
    [BEST]    = {"best",    0, 2, ANY, P_C_BEST},
    [SCORE]   = {"score",   0, 1, ANY, P_C_SCORE}, /* the rest are switches */
    [VOICE]   = {"voice",   0, 1, ANY, P_C_VOICE},
    [VALK]    = {"valk",    0, 1, ANY, P_C_VALK},
    [AVG]     = {"avg",     0, 1, ANY, P_C_AVG},
    [ELCOLOR] = {"elcolor", 0, 1, ANY, P_C_ELCOLOR},
    [RANK]    = {"rank",    0, 1, ANY, P_C_RANK},
    [SCRIT]   = {"scrit",   0, 1, SELECT, 0},
    [ARS]     = {"ars",     0, 1, NO_SONG, 0},        /* reads -1 when the game does not offer it */
    [FIX]     = {"fix",     0, 1, ANY, 0},        /* 1 saves the current lane speed; reads the saved speed */
    [SOUNDMS] = {"soundms", 0, 1, ANY, 0},
    [DRAWMS]  = {"drawms",  0, 1, ANY, 0},
    [PREVIEW] = {"preview", 0, 1, SELECT, 0},
};
#define NONE INT_MIN
#define GLIDE_S 0.06   /* lane speed smoothing in seconds; higher is smoother but later */

static BYTE *g_game;
static char g_dir[MAX_PATH], g_code[16];
static int g_port;

/* Shared between the game thread and the network thread. */
static volatile LONG g_want[COUNT];               /* requested values, NONE = no request */
static volatile LONG g_leap;                      /* go to the wanted lane speed at once, no glide */
static volatile LONG g_val[COUNT], g_lo[COUNT], g_hi[COUNT];
static volatile LONG g_have_page, g_open, g_menu, g_song, g_have_keys;
static volatile LONG g_key[16], g_key_in, g_key_out;   /* taps waiting; network thread adds, game thread takes */
static volatile LONG64 g_tick;                    /* last frame, GetTickCount64 */
static volatile LONG g_jump_want, g_jump_result;  /* result: 0 none yet, 1 done, 2 not available, 3 not taken */
static SRWLOCK g_guess = SRWLOCK_INIT, g_tap = SRWLOCK_INIT, g_list = SRWLOCK_INIT;   /* network threads only */

/* Game thread only. */
static ULONGLONG g_select_tick, g_song_tick, g_jump_end;
static BYTE *g_hold;                              /* page kept usable for the offset finder, see hold() */
static int g_practice;                            /* inside the offset finder's update */
static BYTE *g_scene;                             /* music select, valid while it is asking for a song */
static int g_jump;                                /* song it should move to, 0 = none */
static struct { BYTE *slider; int target, last; double at; LONGLONG time; } g_glide;   /* slider NULL = not moving */

static void logf_(const char *fmt, ...)
{
    char path[MAX_PATH + 32], msg[256];
    SYSTEMTIME t;
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(msg, sizeof msg, fmt, ap);
    va_end(ap);
    snprintf(path, sizeof path, "%ssv_phonesub.log", g_dir);
    FILE *f = fopen(path, "a");
    if (!f) return;
    GetLocalTime(&t);
    fprintf(f, "[%04d-%02d-%02d %02d:%02d:%02d] %s\n", t.wYear, t.wMonth, t.wDay,
            t.wHour, t.wMinute, t.wSecond, msg);
    fclose(f);
}

/* ---- game thread ---- */

static void *hook_update(void *, void *, void *, void *);
static void *hook_select(void *, void *, void *, void *);
static void *hook_song(void *, void *, void *, void *);
static void *hook_ask(void *, void *, void *, void *);
static void *hook_practice(void *, void *, void *, void *);

/* Per-frame functions, replaced in the game's function tables. */
static struct { int table, slot, expect; any_fn mine, orig; } g_hooks[] = {
    {P_PROC_VT,   2, P_PROC_UPDATE, hook_update, NULL},   /* CSubmoniProcess */
    {P_SELECT_VT, 2, P_SELECT_UPDATE, hook_select, NULL},   /* CMusicSelectScene */
    {P_SPEED_VT,  1, P_SPEED_UPDATE, hook_song,   NULL},   /* Game::HispUpdater, runs in a song and in the offset finder */
    {P_WINDOW_VT, 5, P_ASK, hook_ask,    NULL},   /* CSubmoniCommonWindow, see hook_ask */
    {P_PRACTICE_VT, 1, P_PRACTICE_UPDATE, hook_practice, NULL},   /* Game::GamePreview, the offset finder */
};

static int slider_get(BYTE *s, int off) { return *(int *)(s + off); }

/* Same steps as the page's own "set lane speed" function (0x235570). */
static void slider_set(BYTE *s, int v)
{
    int lo = slider_get(s, SL_MIN), hi = slider_get(s, SL_MAX);
    *(int *)(s + SL_VALUE) = v < lo ? lo : v > hi ? hi : v;
    ((void (*)(void *))(g_game + RVA_SL_DRAW))(s);
    void ***cb = *(void ****)(s + SL_CALLBACK);
    if (cb) ((void (*)(void *, void *))(*cb)[2])(cb, &s);
}

/* Requests arrive unevenly, so the lane speed moves toward the newest one a little every frame. */
static void glide_to(BYTE *s, int v)
{
    int lo = slider_get(s, SL_MIN), hi = slider_get(s, SL_MAX), now = slider_get(s, SL_VALUE);
    LARGE_INTEGER t;
    if (g_glide.slider != s || g_glide.last != now) {
        QueryPerformanceCounter(&t);
        g_glide.at = g_glide.last = now;
        g_glide.time = t.QuadPart;
    }
    g_glide.slider = s;
    g_glide.target = v < lo ? lo : v > hi ? hi : v;
}

static void glide(BYTE *s, int finish)
{
    if (!g_glide.slider) return;
    /* a new page, or the player changed the speed in the game: theirs wins */
    if (g_glide.slider != s || slider_get(s, SL_VALUE) != g_glide.last) { g_glide.slider = NULL; return; }
    LARGE_INTEGER t, f;
    QueryPerformanceCounter(&t);
    QueryPerformanceFrequency(&f);
    double left = g_glide.target - g_glide.at, dt = (double)(t.QuadPart - g_glide.time) / f.QuadPart;
    g_glide.time = t.QuadPart;
    double step = left * (dt < GLIDE_S ? dt / GLIDE_S : 1);   /* fast first, easing in */
    if (finish || (left - step < 1 && left - step > -1)) step = left;
    g_glide.at += step;
    int v = (int)(g_glide.at + 0.5);
    if (v != g_glide.last) slider_set(s, v);
    g_glide.last = slider_get(s, SL_VALUE);
    if (g_glide.last == g_glide.target) g_glide.slider = NULL;
}

static int game_int(DWORD rva) { return ((int (*)(void))(g_game + rva))(); }
static int game_bool(DWORD rva) { return ((BYTE (*)(void))(g_game + rva))() != 0; }
static int option(int category, int id) { return ((int (*)(int, int))(g_game + RVA_GET))(category, id); }

static BYTE *session(void)
{
    return ((BYTE *(*)(void *, int, void *, void *, int))(g_game + RVA_CAST))(
        *(void **)(g_game + RVA_SESSION), 0, g_game + RVA_BASE_TI, g_game + RVA_SESS_TI, 0);
}

static int ars_offered(void)
{
    return ((BYTE (*)(int))(g_game + RVA_ARS_OK))(*(int *)(g_game + RVA_MODE)) != 0;
}

static void press(BYTE *sw, int want)
{
    sw[SW_ON] = !want;   /* the game may not have refreshed it; pressing flips it */
    ((void (*)(void *, void *))(g_game + RVA_PRESS))(NULL, &sw);
}

static void apply(BYTE *page, int k, int v)
{
    BYTE *sess;
    switch (k) {
    case LANE:    glide_to(page + OFF_LANE, v);
                  if (InterlockedExchange(&g_leap, 0)) glide(page + OFF_LANE, 1);
                  break;
    case SOUND:   slider_set(page + OFF_SOUND, v); break;
    case DRAW:    slider_set(page + OFF_DRAW, v); break;
    case PHONES:  ((void (*)(int))(g_game + RVA_SET_PHONES))(v); break;
    case SCRIT:   ((void (*)(int))(g_game + RVA_SET_SCRIT))(v); break;
    case ARS:     if (ars_offered() && (sess = session())) *(int *)(sess + 0x14) = v; break;
    case FIX:     glide(page + OFF_LANE, 1);
                  ((void (*)(int))(g_game + RVA_SAVE_LANE))(v ? slider_get(page + OFF_LANE, SL_VALUE) : 0); break;
    case SOUNDMS: press(page + OFF_SOUND_SW, v); break;
    case DRAWMS:  press(page + OFF_DRAW_SW, v); break;
    case PREVIEW: press(page + OFF_PREVIEW, v); if (v) g_hold = page; break;
    case LINER:   v += 4; /* fall through */
    default:      ((void (*)(void *, int *))(g_game + g_at[SETTINGS[k].choose]))(NULL, &v);
    }
}

static void publish_slider(int k, BYTE *s)
{
    g_val[k] = slider_get(s, SL_VALUE);
    g_lo[k] = slider_get(s, SL_MIN);
    g_hi[k] = slider_get(s, SL_MAX);
}

static void publish(BYTE *page, int have_data)
{
    publish_slider(LANE, page + OFF_LANE);
    if (g_glide.slider) g_val[LANE] = g_glide.target;
    publish_slider(SOUND, page + OFF_SOUND);
    publish_slider(DRAW, page + OFF_DRAW);
    g_val[PHONES] = *(int *)(g_game + RVA_PHONES);
    if (!have_data) return;
    BYTE *sess = session();
    if (sess) {
        g_val[ARRANGE] = *(int *)(sess + 0x18);
        g_val[ELPOS] = *(int *)(sess + 0x1C);
        g_val[LINEL] = *(int *)(sess + 0x24);
        g_val[LINER] = *(int *)(sess + 0x28);
        g_val[GAUGE] = game_int(RVA_GET_GAUGE);
        g_val[ARS] = ars_offered() ? *(int *)(sess + 0x14) == 1 : -1;
    }
    g_val[ELSTYLE] = option(1, 0x38);
    g_val[ELMS] = option(1, 0x39);
    g_val[BG] = option(1, 0x51);
    /* Conversions below are the ones the settings page does when it opens (0x232C90). */
    int v = option(1, 0x35);
    g_val[CHAL] = v >= 4 && v <= 6 ? 7 - v : 0;
    v = option(1, 0x67);
    g_val[TARGET] = v >= 0 && v <= 4 ? v : 0;
    v = game_int(RVA_BEST);
    g_val[BEST] = v == 0 ? 0 : v == 3 ? 2 : 1;
    g_val[SCRIT] = game_bool(RVA_SCRIT);
    g_val[SCORE] = game_int(RVA_SCORE) == 1;
    g_val[VOICE] = option(1, 0x43) != 1;     /* 0 = never set = on */
    g_val[VALK] = option(1, 0x41) != 1;      /* 0 = never set = on */
    v = option(1, 0x4F);
    g_val[ELCOLOR] = v != 0 && v != 2;
    v = option(1, 0x55);
    g_val[RANK] = v == 0 || v == 1;
    g_val[AVG] = game_bool(RVA_AVG);
    void *id = ((void *(*)(void))(g_game + RVA_PLAYER_ID))();
    int cat = ((BYTE (*)(void *))(g_game + RVA_CARD_IN))(id) ? 3 : 4;
    g_val[FIX] = option(cat, 2);
    g_val[DRAWMS] = option(cat, 8) != 0;
    g_val[SOUNDMS] = option(cat, 9) != 0;
    g_val[PREVIEW] = page[OFF_PREVIEW + SW_ON] != 0;
}

static void *hook_select(void *a, void *b, void *c, void *d)
{
    g_select_tick = GetTickCount64();
    g_scene = a;
    return g_hooks[1].orig(a, b, c, d);
}

static void *hook_song(void *a, void *b, void *c, void *d)
{
    /* The offset finder belongs to the select screen, so there it counts as that, not as a song. */
    *(g_practice ? &g_select_tick : &g_song_tick) = GetTickCount64();
    return g_hooks[2].orig(a, b, c, d);
}

static void *hook_practice(void *a, void *b, void *c, void *d)
{
    g_practice = 1;
    void *r = g_hooks[4].orig(a, b, c, d);
    g_practice = 0;
    return r;
}

/* When music select is idle it asks the sub screen, twice a frame, for a song to move the wheel to,
 * and checks the answer itself (0x5322E7). This answers for the tablet until the wheel is there. */
static void *hook_ask(void *a, void *out, void *c, void *d)
{
    void *r = g_hooks[3].orig(a, out, c, d);
    if (!g_jump || !g_scene) return r;
    void *song = ((void *(*)(int))(g_game + RVA_SONG))(g_jump);
    if (!song || !((BYTE (*)(void *))(g_game + RVA_SONG_OK))(song)) {
        g_jump = 0;
        g_jump_result = 2;
        return r;
    }
    int at[8] = {0};
    BYTE *wheel = *(BYTE **)(g_scene + OFF_WHEEL);
    unsigned mode = *(unsigned *)(wheel + OFF_WHEEL_MODE) - 0x9D;
    ((void (*)(int *, void *))(g_game + RVA_WHEEL_AT))(at, wheel + (mode <= 3 ? OFF_AT_A : OFF_AT_B));
    if (at[0] == g_jump) {
        g_jump = 0;
        g_jump_result = 1;
        return r;
    }
    ((int *)out)[0] = g_jump;
    ((BYTE *)out)[4] = 1;
    return r;
}

/* Presses the sub screen's own keys, which the game accepts wherever it accepts the real keypad.
 * Each tap reads as pressed for exactly one frame, with a free frame after it. */
static void keypad(BYTE *proc, int after_update)
{
    static int down = -1;
    BYTE *frame = *(BYTE **)(proc + OFF_FRAME), *keys = frame ? frame + OFF_TENKEY : NULL;
    if (!frame || *(BYTE **)frame != g_game + RVA_FRAME_VT || *(BYTE **)keys != g_game + RVA_TENKEY_VT) {
        g_have_keys = 0;
        g_key_out = g_key_in;                       /* nobody to press for: forget the taps */
        down = -1;
        return;
    }
    g_have_keys = 1;
    if (!after_update) {
        if (down >= 0) *(int *)(keys + OFF_KEY + down * KEY_SIZE) = 0;
        return;
    }
    if (down >= 0) { down = -1; return; }
    if (g_key_out == g_key_in) return;
    down = g_key[g_key_out % 16];
    InterlockedIncrement(&g_key_out);
    *(int *)(keys + OFF_KEY + down * KEY_SIZE) = 1;
}

/* The offset finder runs only while the game's own sub screen shows its settings tab. When the tablet
 * switched it on, stand in for that tab until it is off again or music select is gone. */
static void hold(BYTE *page, int select)
{
    if (!g_hold) return;
    int on = g_hold == page && select && page[OFF_PREVIEW + SW_ON];
    if (page && g_hold == page && !page[OFF_TAB_OPEN]) {
        page[OFF_PREVIEW_OK] = on;
        page[OFF_PREVIEW + SW_TOUCH] = 0;           /* the button is not visible there */
    }
    if (!on) g_hold = NULL;
}

static int allowed(int k, int open, int menu, int song)
{
    int when = SETTINGS[k].when;
    return menu || when == ALWAYS || (open && (when == ANY || (when == NO_SONG && !song)));
}

static void *hook_update(void *proc, void *b, void *c, void *d)
{
    ULONGLONG now = GetTickCount64();
    BYTE *page = *(BYTE **)((BYTE *)proc + OFF_PAGE);
    int have_page = page && *(BYTE **)page == g_game + RVA_PAGE_VT;
    int have_data = *(void **)(g_game + RVA_PARAMS) && *(void **)(g_game + RVA_SESSION)
                    && *(void **)(g_game + RVA_PLAYER);
    /* Which screen it is only matters for the SELECT settings. During a song the game re-reads
     * lane speed and both timings every frame, but copies ARS, gauge and others when it starts. */
    int open = have_page && have_data;
    int menu = open && g_select_tick && now - g_select_tick < 500
               && (!g_song_tick || now - g_song_tick > 1000);
    int song = open && g_song_tick && now - g_song_tick < 500;
    for (int k = 0; k < COUNT; k++) {
        LONG v = InterlockedExchange(&g_want[k], NONE);
        if (v != NONE && have_page && allowed(k, open, menu, song)) apply(page, k, v);
    }
    hold(have_page ? page : NULL, g_select_tick && now - g_select_tick < 3000);
    LONG jump = InterlockedExchange(&g_jump_want, 0);
    if (jump) { g_jump = jump; g_jump_end = now + 1500; }
    if (g_jump && now > g_jump_end) { g_jump = 0; g_jump_result = 3; }
    glide(have_page ? page + OFF_LANE : NULL, 0);
    if (have_page) publish(page, have_data);
    g_have_page = have_page;
    g_open = open;
    g_menu = menu;
    g_song = song;
    keypad(proc, 0);
    InterlockedExchange64(&g_tick, (LONG64)now);
    void *result = g_hooks[0].orig(proc, b, c, d);
    keypad(proc, 1);
    return result;
}

/* ---- network thread ---- */

static int running(void)
{
    LONG64 t = InterlockedCompareExchange64(&g_tick, 0, 0);
    return t && (LONG64)GetTickCount64() - t < 1000;
}

static int ready(void) { return running() && g_have_page; }

/* "POST /key?k=<0 to 10, 12> HTTP/1.1" -> HTTP status */
static const char *tap(const char *q)
{
    char *end;
    long k = strtol(q, &end, 10);
    if (*q < '0' || *q > '9' || *end != ' ' || k >= KEYS || k == 11) return "400 Bad Request";
    AcquireSRWLockExclusive(&g_tap);
    int ok = running() && g_have_keys && g_key_in - g_key_out < 16;
    if (ok) {
        g_key[g_key_in % 16] = k;
        InterlockedIncrement(&g_key_in);
    }
    ReleaseSRWLockExclusive(&g_tap);
    return ok ? "200 OK" : "409 Conflict";
}

/* "POST /song?id=<number> HTTP/1.1" -> HTTP status */
static const char *jump(const char *q)
{
    char *end;
    long id = strtol(q, &end, 10);
    if (*q < '0' || *q > '9' || *end != ' ' || id < 1 || id > 99999) return "400 Bad Request";
    if (!ready() || !g_menu) return "409 Conflict";
    g_jump_result = 0;
    InterlockedExchange(&g_jump_want, id);
    return "200 OK";
}

/* ---- song list and jackets, read from the game's folder ---- */

static int data_path(char *out, int size, const char *name)
{
    char dll[MAX_PATH];
    GetModuleFileNameA((HMODULE)g_game, dll, sizeof dll);
    char *slash = strrchr(dll, '\\');
    if (!slash) return 0;
    *slash = 0;
    return snprintf(out, size, "%s\\..\\data\\%s", dll, name) < size;
}

static char *read_file(const char *path, long *len)
{
    FILE *f = fopen(path, "rb");
    char *b = NULL;
    if (!f) return NULL;
    if (!fseek(f, 0, SEEK_END) && (*len = ftell(f)) > 0 && *len < 64 << 20 && (b = malloc(*len + 1))) {
        rewind(f);
        if (fread(b, 1, *len, f) == (size_t)*len) b[*len] = 0;
        else { free(b); b = NULL; }
    }
    fclose(f);
    return b;
}

/* Appends the text of the first <tag ...>text< between p and end. */
static char *field(char *o, const char *p, const char *end, const char *tag)
{
    size_t n = strlen(tag);
    while ((p = strstr(p, tag)) && p < end) {
        const char *t = p + n;
        if (p[-1] == '<' && (*t == '>' || *t == ' ')) {
            if ((t = strchr(t, '>')) && t < end) while (*++t != '<' && *t) *o++ = *t == '\t' || *t == '\n' ? ' ' : *t;
            break;
        }
        p = t;
    }
    *o++ = '\t';
    return o;
}

/* One line per song: id, INFO, then the level of each chart. In the file's own Shift-JIS, in which
 * neither '<' nor a tab can be part of another character. Never longer than the file.
 * Songs whose release date has not come are left out: the file has them early, and they are spoilers.
 * The date is UTC, so a song appears at 9:00 in Japan on its day. */
static const char *song_list(long *len)
{
    static char *list;
    static long size, made;
    static const char *INFO[] = {"title_name", "title_yomigana", "artist_name", "artist_yomigana",
                                 "ascii", "bpm_max", "distribution_date", "version", "inf_ver"},
                      *CHART[] = {"novice", "advanced", "exhaust", "infinite", "maximum", "ultimate"};
    char path[MAX_PATH * 2];
    SYSTEMTIME t;
    GetSystemTime(&t);
    long today = t.wYear * 10000 + t.wMonth * 100 + t.wDay;
    AcquireSRWLockExclusive(&g_list);
    /* ponytail: yesterday's list is not freed, another thread may be sending it; 0.4 MB for each day the game stays on */
    char *xml = (!list || made != today) && data_path(path, sizeof path, "others\\music_db.xml") ? read_file(path, &size) : NULL;
    char *o = xml ? malloc(size + 1) : NULL;
    if (o) {
        list = o;
        made = today;
        for (const char *p = xml, *end; (p = strstr(p, "<music id=\"")) && (end = strstr(p, "</music>")); p = end) {
            char *line = o, *date = NULL;
            for (p += 11; *p >= '0' && *p <= '9'; p++) *o++ = *p;
            *o++ = '\t';
            for (size_t i = 0; i < sizeof INFO / sizeof *INFO; i++) {
                if (!strcmp(INFO[i], "distribution_date")) date = o;
                o = field(o, p, end, INFO[i]);
            }
            for (size_t i = 0; i < sizeof CHART / sizeof *CHART; i++) {
                char tag[16];
                snprintf(tag, sizeof tag, "<%s>", CHART[i]);
                const char *a = strstr(p, tag), *b = a && a < end ? strstr(a, "</") : NULL;
                o = b ? field(o, a, b + 2 + strlen("difnum"), "difnum") : (*o = '\t', o + 1);
            }
            o[-1] = '\n';
            if (atol(date) > today) o = line;
        }
        size = (long)(o - list);
    }
    free(xml);
    char *now = list;
    *len = size;
    ReleaseSRWLockExclusive(&g_list);
    return now;
}

/* The small jacket of song `id`, of its highest difficulty; the caller frees it. */
static char *jacket(const char *q, long *len)
{
    char path[MAX_PATH * 2], name[MAX_PATH * 2], *end;
    WIN32_FIND_DATAA f;
    long id = strtol(q, &end, 10);
    if (*q < '0' || *q > '9' || *end != ' ' || id < 1 || id > 99999) return NULL;
    snprintf(name, sizeof name, "music\\%04ld_*", id);
    if (!data_path(path, sizeof path, name)) return NULL;
    HANDLE h = FindFirstFileA(path, &f);
    if (h == INVALID_HANDLE_VALUE) return NULL;
    FindClose(h);
    for (int chart = 6; chart; chart--) {      /* 1 = novice ... 6 = ultimate; many songs have one picture for all */
        char *png;
        if (snprintf(name, sizeof name, "music\\%s\\jk_%04ld_%d_s.png", f.cFileName, id, chart) < (int)sizeof name
            && data_path(path, sizeof path, name) && (png = read_file(path, len))) return png;
    }
    return NULL;
}

static int is_lan(const struct sockaddr_in *a)
{
    DWORD ip = ntohl(a->sin_addr.s_addr);
    return ip >> 24 == 127 || ip >> 24 == 10 || ip >> 20 == 0xAC1 || ip >> 16 == 0xC0A8;
}

static void reply(SOCKET s, const char *status, const char *type, const char *body, int len)
{
    char head[256];
    int n = snprintf(head, sizeof head,
        "HTTP/1.1 %s\r\nContent-Type: %s\r\nContent-Length: %d\r\n"
        "Cache-Control: no-store\r\nX-Frame-Options: DENY\r\nConnection: close\r\n\r\n",
        status, type, len);
    send(s, head, n, 0);
    send(s, body, len, 0);
}

static const char *header(const char *req, const char *name)
{
    size_t n = strlen(name);
    for (const char *p = strstr(req, "\r\n"); p; p = strstr(p + 2, "\r\n")) {
        if (_strnicmp(p + 2, name, n)) continue;
        p += 2 + n;
        while (*p == ' ') p++;
        return p;
    }
    return NULL;
}

static int is(const char *value, const char *want)
{
    size_t n = strlen(want);
    return value && !strncmp(value, want, n) && value[n] == '\r';
}

/* The USB cable (and this PC) arrives from 127.0.0.1 and needs no code. A web page open in a
 * browser here arrives from there too, but it cannot send X-Code to us or fake Host. */
static int code_ok(const char *req, int local)
{
    char a[32], b[32];
    const char *code = header(req, "X-Code:"), *host = header(req, "Host:");
    snprintf(a, sizeof a, "127.0.0.1:%d", g_port);
    snprintf(b, sizeof b, "localhost:%d", g_port);
    return is(code, g_code) || (local && code && (is(host, a) || is(host, b)));
}

static const char PAGE[] = {
#embed "page.html"
};
/* The game's own artwork, made by make_art.py. */
static const char BG_IMG[] = {
#embed "bg.webp"
};
static const char UI_IMG[] = {
#embed "ui.webp"
};
static const char FIND_IMG[] = {
#embed "find.webp"
};
static const char FINDUI_IMG[] = {
#embed "findui.webp"
};
static const char ART_IMG[] = {
#embed "art.webp"
};

static void text(SOCKET s, const char *status, const char *type, const char *body)
{
    reply(s, status, type, body, (int)strlen(body));
}

static int state_json(char *out, int size)
{
    int on = ready();
    int n = snprintf(out, size, "{\"run\":%lu,\"ready\":%s,\"open\":%s,\"menu\":%s,\"song\":%s,\"keys\":%s,\"jump\":%ld,\"v\":{",
                     GetCurrentProcessId(),
                     on ? "true" : "false", on && g_open ? "true" : "false", on && g_menu ? "true" : "false", on && g_song ? "true" : "false",
                     running() && g_have_keys ? "true" : "false", g_jump_result);
    for (int k = 0; k < COUNT; k++)
        n += snprintf(out + n, size - n, "%s\"%s\":[%ld,%ld,%ld]", k ? "," : "",
                      SETTINGS[k].key, g_val[k], g_lo[k], g_hi[k]);
    return n + snprintf(out + n, size - n, "}}");
}

/* "POST /set?k=<key>&v=<number> HTTP/1.1" -> HTTP status. "&now" after a lane speed: no glide. */
static const char *set(const char *q)
{
    for (int k = 0; k < COUNT; k++) {
        size_t n = strlen(SETTINGS[k].key);
        if (strncmp(q, SETTINGS[k].key, n) || strncmp(q + n, "&v=", 3)) continue;
        const char *num = q + n + 3;
        char *end;
        long v = strtol(num, &end, 10);
        int leap = k == LANE && !strncmp(end, "&now ", 5);
        if (leap) end += 4;
        int slider = k == SOUND || k == DRAW;
        long lo = slider ? g_lo[k] : SETTINGS[k].lo, hi = slider ? g_hi[k] : SETTINGS[k].hi;
        if (!strchr("-0123456789", *num) || end == num || *end != ' ') return "400 Bad Request";
        if (!ready() || !allowed(k, g_open, g_menu, g_song)) {
            static volatile LONG last;             /* for finding out why; once per reason */
            LONG why = 1 + running() + 2 * g_have_page + 4 * g_open + 8 * g_menu + 16 * g_song;
            if (InterlockedExchange(&last, why) != why)
                logf_("refused %s: running %d, page %ld, player %ld, select %ld, song %ld", SETTINGS[k].key,
                      running(), g_have_page, g_open, g_menu, g_song);
            return "409 Conflict";
        }
        if (v < lo || v > hi) return "400 Bad Request";
        if (leap) g_leap = 1;
        InterlockedExchange(&g_want[k], v);
        return "200 OK";
    }
    return "400 Bad Request";
}

static void serve(SOCKET s, int local)
{
    char req[4096], body[2048];
    int n = 0;
    ULONGLONG start = GetTickCount64();
    for (;;) {
        int r = recv(s, req + n, (int)sizeof req - 1 - n, 0);
        if (r <= 0) return;
        n += r;
        req[n] = 0;
        if (strstr(req, "\r\n\r\n")) break;
        if (n >= (int)sizeof req - 1 || GetTickCount64() - start > 2000) return;
    }
    if (!strncmp(req, "GET / ", 6)) { reply(s, "200 OK", "text/html; charset=utf-8", PAGE, sizeof PAGE); return; }
    if (!strncmp(req, "GET /bg.webp ", 13)) { reply(s, "200 OK", "image/webp", BG_IMG, sizeof BG_IMG); return; }
    if (!strncmp(req, "GET /ui.webp ", 13)) { reply(s, "200 OK", "image/webp", UI_IMG, sizeof UI_IMG); return; }
    if (!strncmp(req, "GET /find.webp ", 15)) { reply(s, "200 OK", "image/webp", FIND_IMG, sizeof FIND_IMG); return; }
    if (!strncmp(req, "GET /findui.webp ", 17)) { reply(s, "200 OK", "image/webp", FINDUI_IMG, sizeof FINDUI_IMG); return; }
    if (!strncmp(req, "GET /art.webp ", 14)) { reply(s, "200 OK", "image/webp", ART_IMG, sizeof ART_IMG); return; }
    if (!code_ok(req, local)) {
        AcquireSRWLockExclusive(&g_guess);         /* caps guessing at 10 per second in all */
        Sleep(100);
        ReleaseSRWLockExclusive(&g_guess);
        text(s, "403 Forbidden", "text/plain", "wrong code");
        return;
    }
    long len = 0;
    if (!strncmp(req, "GET /songs ", 11)) {
        const char *list = song_list(&len);
        if (list) reply(s, "200 OK", "text/plain; charset=shift_jis", list, (int)len);
        else text(s, "404 Not Found", "text/plain", "no song list");
        return;
    }
    if (!strncmp(req, "GET /jacket?id=", 15)) {
        char *png = jacket(req + 15, &len);
        if (png) reply(s, "200 OK", "image/png", png, (int)len);
        else text(s, "404 Not Found", "text/plain", "no jacket");
        free(png);
        return;
    }
    const char *status = !strncmp(req, "POST /set?k=", 12) ? set(req + 12) : !strncmp(req, "POST /key?k=", 12) ? tap(req + 12)
                       : !strncmp(req, "POST /song?id=", 14) ? jump(req + 14) : NULL;
    if (status) {
        if (strcmp(status, "200 OK")) { text(s, status, "text/plain", "not changed"); return; }
    } else if (strncmp(req, "GET /state ", 11)) {
        text(s, "404 Not Found", "text/plain", "not found");
        return;
    }
    state_json(body, sizeof body);
    text(s, "200 OK", "application/json", body);
}

static volatile LONG g_clients;

/* One thread each: browsers open spare connections and leave them idle. */
static DWORD WINAPI client(void *arg)
{
    SOCKET s = (SOCKET)arg;
    struct sockaddr_in peer = {0}, self = {0};
    int pl = sizeof peer, sl = sizeof self;
    DWORD ms = 1000;
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, (char *)&ms, sizeof ms);
    setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, (char *)&ms, sizeof ms);
    if (!getpeername(s, (struct sockaddr *)&peer, &pl) && is_lan(&peer)
        && !getsockname(s, (struct sockaddr *)&self, &sl) && is_lan(&self))
        serve(s, ntohl(peer.sin_addr.s_addr) >> 24 == 127);
    shutdown(s, SD_SEND);
    closesocket(s);
    InterlockedDecrement(&g_clients);
    return 0;
}

static void run_server(void)
{
    WSADATA w;
    struct sockaddr_in a = {0};
    BOOL yes = TRUE;
    if (WSAStartup(MAKEWORD(2, 2), &w)) { logf_("network start failed"); return; }
    SOCKET l = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    setsockopt(l, SOL_SOCKET, SO_EXCLUSIVEADDRUSE, (char *)&yes, sizeof yes);
    a.sin_family = AF_INET;
    a.sin_port = htons((u_short)g_port);
    if (bind(l, (struct sockaddr *)&a, sizeof a) || listen(l, 8)) {
        logf_("cannot open port %d, error %d", g_port, WSAGetLastError());
        return;
    }
    logf_("listening on port %d", g_port);
    for (;;) {
        SOCKET s = accept(l, NULL, NULL);
        if (s == INVALID_SOCKET) { Sleep(100); continue; }
        HANDLE t = NULL;
        if (InterlockedIncrement(&g_clients) <= 32) t = CreateThread(NULL, 0, client, (void *)s, 0, NULL);
        if (t) CloseHandle(t);
        else { closesocket(s); InterlockedDecrement(&g_clients); }
    }
}

/* ---- startup ---- */

static int load_config(void)
{
    char ini[MAX_PATH + 32], num[16];
    snprintf(ini, sizeof ini, "%ssv_phonesub.ini", g_dir);
    g_port = GetPrivateProfileIntA("phonesub", "port", 0, ini);
    if (g_port < 1 || g_port > 65535) {
        g_port = 5730;
        WritePrivateProfileStringA("phonesub", "port", "5730", ini);
    }
    GetPrivateProfileStringA("phonesub", "code", "", g_code, sizeof g_code, ini);
    if (strlen(g_code) == 8 && strspn(g_code, "0123456789") == 8) return 1;
    unsigned r;
    if (rand_s(&r)) return 0;
    snprintf(num, sizeof num, "%08u", r % 100000000u);
    strcpy(g_code, num);
    return WritePrivateProfileStringA("phonesub", "code", g_code, ini);
}

/* Where the only copy of a pattern is, 0 = none or several. */
static DWORD find_code(const char *hex, const IMAGE_SECTION_HEADER *sec)
{
    static BYTE want[4096], mask[4096];
    int n = 0, first = 0;
    for (; hex[2 * n]; n++) {
        char b[3] = {hex[2 * n], hex[2 * n + 1], 0};
        mask[n] = *b == '?' ? 0 : 0xFF;
        want[n] = mask[n] ? (BYTE)strtol(b, NULL, 16) : 0;
        if (n + 1 == (int)sizeof want) return 0;
    }
    /* a run of known bytes that is rare enough to search for */
    for (int i = 0, run = 0, best = 0; i < n; i++) {
        run = mask[i] ? run + 1 : 0;
        if (run > best && run <= 8) { best = run; first = i - run + 1; }
    }
    DWORD hit = 0;
    BYTE *base = g_game + sec->VirtualAddress, *p = base + first, *end = base + sec->Misc.VirtualSize - n + first;
    for (; p < end && (p = memchr(p, want[first], end - p)); p++) {
        int i = 0;
        if (p[1] != want[first + 1]) continue;
        while (i < n && (p[i - first] & mask[i]) == want[i]) i++;
        if (i < n) continue;
        if (hit) return 0;
        hit = (DWORD)(p - first - g_game);
    }
    return hit;
}

/* The function table of a class, by the name the compiler left in the file. */
static DWORD find_table(const char *name, int off, DWORD size)
{
    size_t n = strlen(name) + 1;
    DWORD type = 0, info = 0, table = 0;
    for (BYTE *p = g_game + 0x1000, *end = g_game + size - n; p < end && (p = memchr(p, '.', end - p)); p++)
        if (!memcmp(p, name, n)) { if (type) return 0; type = (DWORD)(p - g_game) - 16; }
    if (!type) return 0;
    for (DWORD a = 0x1000; a + 24 < size; a += 4) {
        DWORD *d = (DWORD *)(g_game + a);
        if (d[0] == 1 && d[1] == (DWORD)off && d[3] == type && d[5] == a) { if (info) return 0; info = a; }
    }
    if (!info) return 0;
    for (DWORD a = 0x1000; a + 16 < size; a += 8)
        if (*(BYTE **)(g_game + a) == g_game + info) { if (table) return 0; table = a + 8; }
    return table;
}

/* An unknown game build: everything must be found exactly once, or the mod stays off. */
static int find_places(const IMAGE_NT_HEADERS64 *nt)
{
    DWORD size = nt->OptionalHeader.SizeOfImage;
    const IMAGE_SECTION_HEADER *sec = IMAGE_FIRST_SECTION(nt);
    for (int i = 1; i < PLACES; i++) {
        DWORD a = PLACE[i].kind == TABLE ? find_table(PLACE[i].find, PLACE[i].off, size) : find_code(PLACE[i].find, sec);
        if (a && PLACE[i].kind == DATA) {
            a += PLACE[i].off;
            a += 4 + *(int *)(g_game + a);
            if (a >= size - 8) a = 0;
        }
        if (!a) {
            logf_("this game version is not supported: cannot find \"%s\"; doing nothing", PLACE[i].name);
            return 0;
        }
        g_at[i] = a;
    }
    return 1;
}

static int install_hook(void)
{
    IMAGE_NT_HEADERS64 *nt = (void *)(g_game + ((IMAGE_DOS_HEADER *)g_game)->e_lfanew);
    int known = nt->FileHeader.TimeDateStamp == GAME_STAMP && nt->OptionalHeader.SizeOfImage == GAME_SIZE;
    if (known) for (int i = 0; i < PLACES; i++) g_at[i] = PLACE[i].rva;
    else {
        logf_("new game version (stamp %08lX, size %lX), looking for the places in it",
              nt->FileHeader.TimeDateStamp, nt->OptionalHeader.SizeOfImage);
        if (!find_places(nt)) return 0;
    }
    int n = sizeof g_hooks / sizeof *g_hooks;
    for (int i = 0; i < n; i++)                    /* check all before changing any */
        if (((void **)(g_game + g_at[g_hooks[i].table]))[g_hooks[i].slot] != g_game + g_at[g_hooks[i].expect]) {
            logf_("function table %s is not as expected, maybe changed by another mod; doing nothing",
                  PLACE[g_hooks[i].table].name);
            return 0;
        }
    for (int i = 0; i < n; i++) {
        void **slot = (void **)(g_game + g_at[g_hooks[i].table]) + g_hooks[i].slot;
        DWORD old;
        g_hooks[i].orig = (any_fn)*slot;
        if (!VirtualProtect(slot, sizeof *slot, PAGE_READWRITE, &old)) {
            logf_("cannot change function table %s, error %lu", PLACE[g_hooks[i].table].name, GetLastError());
            return 0;                              /* hooks already placed only pass through */
        }
        InterlockedExchangePointer(slot, (void *)g_hooks[i].mine);
        VirtualProtect(slot, sizeof *slot, old, &old);
    }
    logf_("%s, hooks installed (mod built " __DATE__ " " __TIME__ ")", known ? "game version ok" : "found everything in the new game version");
    return 1;
}

static DWORD WINAPI worker(void *arg)
{
    (void)arg;
    for (int k = 0; k < COUNT; k++) {
        g_want[k] = NONE;
        g_lo[k] = SETTINGS[k].lo;
        g_hi[k] = SETTINGS[k].hi;
    }
    if (!load_config()) { logf_("cannot create sv_phonesub.ini; doing nothing"); return 0; }
    while (!(g_game = (BYTE *)GetModuleHandleA("soundvoltex.dll"))) Sleep(50);
    if (install_hook()) run_server();
    return 0;
}

BOOL WINAPI DllMain(HINSTANCE self, DWORD reason, void *reserved)
{
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) {
        HMODULE pin;
        DisableThreadLibraryCalls(self);
        GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_PIN | GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS,
                           (char *)DllMain, &pin);
        GetModuleFileNameA(self, g_dir, sizeof g_dir);
        char *slash = strrchr(g_dir, '\\');
        if (slash) slash[1] = 0;
        HANDLE t = CreateThread(NULL, 0, worker, NULL, 0, NULL);
        if (t) CloseHandle(t);   /* normal priority: it is idle almost always, and a busy game must not starve it */
    }
    return TRUE;
}
