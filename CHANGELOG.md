# Changelog

## Development preview

- Converted all Museum and Challenge Room map export records into PC-format packages.
- Corrected Museum BSP zone-mask endianness; entrance and gallery rendering verified.
- Added experimental native PC Downloadable Content entry and map-selection code.
- Added local-only guided build and installer with Steam discovery, source selection, integrity checks, original-file backups and uninstall.
- Separated public source from all original and generated game assets.
- Outstanding: full menu input verification, challenge script-class support and end-to-end gameplay testing.

- Corrected missing native hover/click regions; isolated DLC page visibility from stock menu reset logic and added dedicated click callbacks. Manual runtime retest remains pending.
- Completed an isolated end-to-end build with cached audio; all 14 non-menu output files matched the installed mod. Eight local installer and SWF structural tests passed.
