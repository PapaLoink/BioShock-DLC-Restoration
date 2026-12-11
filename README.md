> [!CAUTION]
> **WORK IN PROGRESS — DO NOT INSTALL OR USE THIS MOD.**
>
> This repository is for development and source review only. Do not build, install, or use the mod until the maintainers remove this warning. The DLC menu and gameplay are not yet fully verified, and unfinished builds may cause crashes or other problems.

# BioShock DLC Restoration

Unofficial source-based restoration of the Xbox 360 Ultimate Rapture Edition Museum of Orphaned Concepts and Challenge Rooms for the original 2007 Windows Steam release of BioShock.

This repository contains conversion and installation tools only. **No original or converted DLC, audio, textures, game executable, script packages or Flash movies are included.** You must supply your own legally obtained Xbox 360 URE DLC package and original PC game. No download links or instructions for acquiring copyrighted DLC are provided.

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

## Current status

| Content | Structural exports converted | Runtime evidence |
|---|---:|---|
| Museum of Orphaned Concepts | 17,742 / 17,742 | Entrance and gallery rendered in the original engine |
| The I in Team | 25,826 / 25,826 | Structurally assembled; full gameplay unverified |
| A Shocking Turn of Events | 31,255 / 31,255 | Structurally assembled; full gameplay unverified |
| Worlds of Hurt | 47,920 / 47,920 | Structurally assembled; full gameplay unverified |

**Experimental development build, not a finished gameplay port.** Some challenge-specific native script imports are absent from the original PC executable/script packages. Challenge timers, interactions, awards, completion, audio and traversal are not fully tested. The PC menu entry rendered in-game. Earlier menu revisions had mouse and page-transition bugs; the current revision includes native hit regions and dedicated submenu callbacks. Manual runtime retesting is still required. The Xbox controller UI and original challenge result screens are not yet ported. The original executable is unchanged.

## Direct launch fallback

In Steam, right-click BioShock Ã¢â€ â€™ Properties Ã¢â€ â€™ General Ã¢â€ â€™ Launch Options. Use one of:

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
