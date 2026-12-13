# Technical notes

## Design

The native PC engine and Xbox DLC use version 141/licensee 56 packages, but serialized data differ in byte order and platform-specific formats. The tools preserve object and name indices while reconstructing PC little-endian payloads, compressed package envelopes, and absolute lazy-array offsets. Texture conversion includes Xbox tiled DXT blocks, packed mip tails, and external bulk-catalog bindings. Audio uses native matching PC donors where validated for Museum and local FFmpeg conversion for Challenge Room XMA records. Havok 4.1 physics and animation use validated layouts and matched native donors where applicable.

The menu patch is an AVM1 SWF6 adaptation of the original PC pausePC.swf. It preserves original root frame numbers, extends the stock SlotHolder and creates a separate DLC page with native invisible DefineButton2 hit regions, explicit page visibility and dedicated map-open callbacks. This is not a full transplant of the Xbox UI; controller menu, difficulty and completion logic are outstanding.

## Pipeline

The installer creates a local work directory and extracts the supported URE PIRS container (or copies an extracted URE directory). It computes class import gaps against the local PC and Xbox script packages and builds a PC configuration with the ten locally supplied DLC quest definitions and registrations. The quest merge keeps the campaign entries and all other PC configuration members. The pipeline builds bulk content and the Museum voice companion, converts actors, geometry, tagged properties, classes, sounds, textures, level, extras, animation, physics and skeletal records, then assembles and verifies the Museum map. Challenge voice, sound, level and model stages feed the complete challenge-room converters. The final package writer rejects missing exports, verifies source identity and reverse relocations, and checks external texture hashes. Local builds produce a manifest before installation.

## Known limitations

- Original English Steam BioShock, app 7670/build 11242, only. The installer checks the stock executable, configuration, catalog and dynamic bulk. It also checks the stock PC menu when installing a menu patch.
- The source layout is a specific URE PIRS container, not arbitrary STFS packages.
- Missing challenge class imports: 9 Decoy, 12 Electric, 9 Combat. Structural coverage does not mean runtime script support.
- The quest definitions are present in the generated configuration. Display and progression in the rooms still need live verification. Older prebuilt outputs must be rebuilt to pick up this change.
- Museum uses matched native PC audio assets; exact acoustic equivalence is unverified.
- Some texture and animation layout interpretations are inferred from control records; runtime behavior is not guaranteed.
- Museum entrance and gallery rendering verified with windowed DX9 silent tests. Movement, audio and interactions remain unverified. The PC DLC main-menu entry rendered, but the first menu patch lacked mouse hit regions and a second revision returned to the stock page on click. The current revision uses separate page sprites and dedicated dispatch; structural tests pass, but manual hover, submenu and map launch verification is still required because synthetic input was denied by Windows.
- Install changes only the local content files and menu, not the executable. The shared catalog is written last. Backups and hash checks are required for restoration.

## Contributions

Submit source changes and minimal synthetic tests, not game assets, converted packages, binary patches containing original material, personal paths or logs with private details. Include version, failing stage, error message and steps to reproduce. Never commit `work/` or force-add ignored files.

## Build validation

The complete source-only pipeline was rerun using an isolated stock PC donor view and user-supplied URE container, reusing the hash-verified local audio cache. All four maps and INT companions, four level bulk files, shared catalog and dynamic texture bulk matched the previously installed build byte-for-byte. The current generated menu was then installed and verified separately. One uncached XMA clip was also transcoded successfully. All eight installer/menu tests passed with a local stock SWF fixture. A fully uncached audio build and full gameplay verification remain outstanding.
