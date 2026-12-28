# Migration from Software Factory 4.5

Kits older than 4.5 must upgrade to 4.5 first.

To migrate from a 4.5 kit folder to the 4.6 Git repository:

```sh
cd /path/to/software-factory
./install --from-45 /path/to/old-factory-kit
./install --check
```

If you omit `--from-45`, `./install` also checks `~/.config/factory/kit-path` and `~/factory-kit`.

What migration does:

1. Copies `models/models.json` and `models/allowed-models.txt` (or extracts real configured model IDs from 4.5 agent files) into `~/.config/factory/`.
2. Copies `extra-permissions.json` into `~/.config/factory/`.
3. Copies `state/` day logs into `~/.config/factory/state/`.
4. Updates `~/.config/factory/kit-path`, renders agents and repo config into `~/.config/factory/rendered/`, and repoints global OpenCode symlinks.
5. Keeps the old 4.5 kit folder untouched and prints the command to remove it later.
