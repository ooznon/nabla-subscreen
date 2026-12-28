# Song finder (built; the user confirmed the jump works in the game)

## What you see
- A second tab next to オプション: search box, filters, and a list with jackets.
- The jacket is the one of the highest difficulty.
- Search by title, reading or artist, in Japanese or Latin letters.
- Filters: level, difficulty, game version. Sort by title, level, BPM or newest.
- Tap a song on music select and the game's song wheel jumps to it. You still press
  START yourself. On other screens you can browse; a tap shows the song and asks you to go to
  music select.
- A song your account cannot play is refused with a message.
- Songs are left out until their release date in the game's file, to avoid spoilers. An event song
  whose date has passed is listed even if the event is not finished.

## How data reaches the tablet
| What | Where it comes from | Size | When |
|---|---|---|---|
| The page itself | inside the mod | 0.1 MB | when the app opens |
| Song list | the game's own `data/others/music_db.xml` | 0.2 MB, 2350 songs | first time the tab is opened |
| Jackets | the game's own `data/music` folder | about 24 KB each | only those on screen, the last 150 are kept |
| Jump to song | one short message with the song number | tiny | on tap |

Searching happens on the tablet, so it is instant and adds no work for the PC during play.

## What needs updating after a game update
- **App: nothing.** It only shows what the mod sends.
- **New songs: nothing.** The list is read from the game's files each time the game starts.
- **Mod: possibly.** It knows places inside `soundvoltex.dll`, and these move with each new
  game build. On an unknown build it looks for the
  places by their surrounding code, so many updates should need nothing. It cannot promise
  that for every update; if anything is not found exactly once, it still switches off.

## Ways considered (the first was built)
1. **Own finder on the tablet (recommended).** Fast, works on weak tablets, can have better
   filters than the original. Looks like the real one but is not a copy of its screen.
2. **Drive the game's own search page.** Results exactly as on the real sub screen, but every
   letter goes through the game, and it depends on many more places that break on updates.

## How the jump works (build 2026122101)
- Music select asks the sub screen window (`CSubmoniCommonWindow`, table at `0x927610`, slot 5)
  twice a frame whether a song was picked. The mod answers with the number until the wheel is
  on that song, so the game does the move itself, with its own checks.
- First the mod checks the song exists (`0x6158C0`) and may be played (`0x615E80`).
- Not taken within 1.5 seconds: the mod gives up and the page says the game is busy.

## Finding places in a new game build
- `make_places.py` writes `places.h`: 71 patterns, unique in the known build. Some exist only to
  check that memory layouts are unchanged.
- Known build: fixed addresses. Unknown build: every pattern must be found exactly once, or the
  mod does nothing and `sv_phonesub.log` names what is missing.
- Tested on the known build with the search forced on, and on five damaged copies. There is no
  second game build here to test with.
