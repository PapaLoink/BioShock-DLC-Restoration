> [!CAUTION]
> **WORK IN PROGRESS — DO NOT INSTALL OR USE THIS MOD.**
>
> This repository is for development and source review only. Do not build, install, or use the mod until the maintainers remove this warning. The DLC menu and gameplay are not yet fully verified, and unfinished builds may cause crashes or other problems.

# BioShock DLC Restoration

This unofficial project brings the Museum of Orphaned Concepts and all three Challenge Rooms from the Xbox 360 Ultimate Rapture Edition DLC to the original 2007 Windows Steam release of BioShock. The tools convert your own copy of the DLC into files the original PC engine can load.

## Why the 2007 version?

The goal is to let people who prefer the original PC release visit these levels with its rendering and presentation. We use “restoration” to refer to filling that gap in the 2007 PC edition. BioShock Remastered already includes the Museum and Challenge Rooms. [2K’s edition comparison](https://store.2k.com/game/buy-bioshock?drm=steam)

The repository contains conversion and installation tools and screenshots from playtests. You need your own Xbox 360 Ultimate Rapture Edition DLC package and original PC game. The repository does not distribute game files or ready-to-install DLC.

## What works so far

These screenshots were captured in the original Windows release. Click a thumbnail to open the full-size image.

| Museum of Orphaned Concepts | Downloadable Content menu | The I in Team | A Shocking Turn of Events |
| --- | --- | --- | --- |
| [![Museum gallery](docs/screenshots/museum-thumb.jpg)](docs/screenshots/museum.jpg) | [![DLC submenu](docs/screenshots/menu-thumb.jpg)](docs/screenshots/menu.jpg) | [![Big Daddy by the door in The I in Team](docs/screenshots/team-thumb.jpg)](docs/screenshots/team.jpg) | [![Grand Carnival entrance](docs/screenshots/carnival-thumb.jpg)](docs/screenshots/carnival.jpg) |

- **Museum of Orphaned Concepts** — The entrance and gallery render, and an in-engine movement test reached the gallery. Exhibit interactions still need testing.
- **The I in Team** — The room loads and keyboard movement works in the opening area.
- **A Shocking Turn of Events** — The Grand Carnival entrance renders. Puzzle progression and Ferris wheel behavior still need testing.
- **Worlds of Hurt** — The opening area renders after dismissing an unexpected research notification. Combat waves and challenge completion still need testing.
- **Downloadable Content menu** — The PC submenu displays all four entries. Launching each map through it, navigating back, and controller support still need testing.

The challenge rooms still reference some Xbox-specific scripting classes that are missing from the 2007 PC release. Timers, objectives, awards, result screens, and full playthroughs remain unverified. Audio playback also needs its own test pass.

## Planned quick start (Windows)

These instructions are retained for documentation only. Do not follow them while the warning above remains.

1. Install the **original BioShock (2007)** on Steam, not BioShock Remastered. The currently supported English Steam build is app 7670, build 11242. Start from an unmodified game, close it, and remove custom Steam launch options.
2. Download the repository ZIP and extract it to a writable folder. Double-click **Setup-Dependencies.bat** for optional guided dependency installation through Windows Package Manager, or install Python 3.12 or newer from [python.org](https://www.python.org/downloads/windows/) with Tkinter and PATH enabled. Install FFmpeg with XMA2 decoding and libmp3lame encoding support. From a terminal, you can use:
   ```powershell
   winget install --id Python.Python.3.12 -e
   winget install --id Gyan.FFmpeg -e
   ```
   Reopen your terminal or File Explorer after installing dependencies.
3. Double-click **Install-Mod.bat**.
4. The installer locates Steam automatically (or prompts for the game folder). Select your own URE DLC PIRS container when the file picker opens. The supported container is 2,017,894,400 bytes; the extractor verifies the format and block SHA-1 checks. An extracted URE folder is also accepted through the command line below.
5. Review the build result and type **INSTALL** when asked. The converter makes local game files, verifies the records, backs up original assets and installs the generated files. Allow at least 10 GiB free in the project drive and 3 GiB in the game drive; conversion involves several gigabytes of local data and many audio clips.
6. Start BioShock normally in Steam. The experimental **Downloadable Content** entry appears on the PC mouse/keyboard menu. If selection fails, use direct map launch options below.

If installation reports access denied, close the game and run the batch file as administrator only if you trust the source code and understand the installation target. Do not disable antivirus or replace the original executable.

## Direct launch fallback

In your Steam Library, right-click **BioShock** and choose **Properties**. On the **General** tab, enter one of these lines in **Launch Options**.

```text
museum.bsm -windowed -nointro -dx9
ChallengeRoomDecoy.bsm -windowed -nointro -dx9
ChallengeRoomElectric.bsm -windowed -nointro -dx9
ChallengeRoomCombat.bsm -windowed -nointro -dx9
```

Remove the options to return to the standard campaign.

## Build options and uninstall

```powershell
python setup_mod.py --game "D:\SteamLibrary\steamapps\common\Bioshock" --dlc "D:\MyOwnDLC\package"
python setup_mod.py --dlc "D:\MyOwnDLC\ExtractedURE" --build-only
python setup_mod.py --dlc "D:\MyOwnDLC\package" --no-menu
python setup_mod.py --dlc "D:\MyOwnDLC\package" --resume
```

Use the same paths and options with `--resume` to retry a failed build or reuse verified audio cache entries. The default workflow re-runs deterministic conversion stages. If you change the input, rename the local `work` folder before starting over. Build-only does not modify the game. To install a completed local build without converting again, run `Install-Mod.bat --install-built` (use the same game folder). The installer refuses unknown original file hashes, pre-existing DLC files and existing restoration backups.

To uninstall, close the game and double-click **Uninstall-Mod.bat**. If needed, use `python setup_mod.py --game "D:\SteamLibrary\steamapps\common\Bioshock" --uninstall`. The original files are hash-checked and restored from the game-local `BioShockDLC-Restoration-backup` directory. Keep that directory until uninstall completes. The same command can recover a partially installed transaction if its manifest and originals were written. Saves and per-user settings are not removed. If external modifications or Steam verification changed installed files, the installer stops instead of overwriting them.

## Development

See [technical notes](docs/TECHNICAL.md) and [changelog](CHANGELOG.md). Python tools use the standard library; FFmpeg performs local XMA audio transcoding. All inputs, caches and outputs belong in the ignored `work/` directory. Never commit them, even in a private repository.

Run source-only tests with `python -m unittest discover -s tests -v`.

## Rights and affiliation

This independent, unofficial compatibility project is not affiliated with 2K, Irrational Games, or Microsoft. BioShock and its assets belong to their respective rights holders. Users are responsible for obtaining and using their game files lawfully. A source-code license must be selected by the repository owner before a public release; no license to redistribute the game content is granted.
