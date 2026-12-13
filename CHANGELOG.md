# Changelog

## Development preview

- Merge the ten locally supplied DLC quest definitions and their registrations into the PC configuration without replacing campaign entries.
- Prepare and verify a complete backup before marking an install active. Menu-free installs leave separately managed menu files outside the backup and uninstall checks.
- Use five keyboard selections in the DLC submenu and restore seven on return to the main menu.

- Converted all Museum and Challenge Room map export records into PC-format packages.
- Corrected Museum BSP zone-mask endianness; entrance and gallery rendering verified.
- Added experimental native PC Downloadable Content entry and map-selection code.
- Added local-only guided build and installer with Steam discovery, source selection, integrity checks, original-file backups and uninstall.
- Separated public source from all original and generated game assets.
- Outstanding: full menu input verification, challenge script-class support and end-to-end gameplay testing.

- Corrected missing native hover/click regions; isolated DLC page visibility from stock menu reset logic and added dedicated click callbacks. Manual runtime retest remains pending.
- Completed an isolated end-to-end build with cached audio; all 14 non-menu output files matched the installed mod. Eight local installer and SWF structural tests passed.
