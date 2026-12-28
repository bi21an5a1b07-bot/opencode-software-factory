# PATH Resolution

Software Factory 4.6 uses three PATH layers so hooks and OpenCode tools find required binaries without editing user shell profiles:

1. Layer 1 (`bin/factory-env.sh` and `bin/factory_env.py`): every factory script loads `~/.config/factory/path.sh` at startup.
2. Layer 2 (`opencode/plugins/factory-path.js`): linked into `~/.config/opencode/plugins/` to supply trusted PATH entries inside OpenCode.
3. Layer 3 (`bin/factory-path`): run `factory-path --refresh` to update `~/.config/factory/path.sh`, `factory-path --check` (or `factory-status --doctor`) to diagnose PATH issues, and `factory-path --print` to print the `opencode service set env PATH` command.
