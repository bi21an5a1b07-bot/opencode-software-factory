# Install and Upgrade Guide

## Prerequisites

Software Factory 4.6 requires Python 3.14 or newer and Git. Optional tools include Worktrunk (`wt`), `jq`, and OpenCode. The installer never installs external tools automatically. If a tool is missing, `./install` prints the exact install command.

## Fresh install

```sh
git clone https://github.com/<your-org>/software-factory.git
cd software-factory
./install --dry-run
./install
./install --check
```

## Flags

| Flag | Effect |
|---|---|
| (none) | Install, upgrade, or repair |
| `--check` | Verify kit path, MANIFEST.sha256, models, rendered files, links, and path.sh |
| `--dry-run` | Print planned actions without changing any file |
| `--reconfigure-models` | Run the interactive model selection wizard again |
| `--from-45 DIR` | Migrate state from a 4.5 kit folder |
| `--yes` | Accept safe defaults in a non-interactive run (never replaces clashing user files) |
| `--languages LIST` | Select supported languages (comma list, `all`, or `none`) and check required system tools |
| `--skip-lang-check` | Skip the interactive language selection and missing-tool check |
| `--remove` | Remove links and rendered files created by `./install` (add `--purge` to also delete saved choices) |

## Machine-local state

All machine-local files live in `${XDG_CONFIG_HOME:-$HOME/.config}/factory/`:

- `kit-path`: absolute path of the cloned repository
- `models.json` and `allowed-models.txt`: selected models and agent assignments
- `languages.json`: selected languages for missing-software checks
- `extra-permissions.json`: extra permission rules merged into rendered agents
- `rendered/opencode/agents/factory-*.md`: rendered agent files
- `rendered/opencode/factory-repo.jsonc`: rendered repository config
- `rendered/manifest.json`: SHA-256 hashes for hand-edit detection
- `path.sh` and `path.local`: saved trusted PATH folders
- `state/`: request day logs
- `install-state.json`: links created by `./install`

## Manual steps

`./install` never edits shell profiles or tool configuration files. Complete these steps manually:

1. Add `<repo>/bin` and `$HOME/bin` to `PATH` in `~/.zshrc` or `~/.bashrc`.
2. Merge `pre-start = "factory-init --hook {{ worktree_path }}"` into `~/.config/worktrunk/config.toml`.
3. If you run `opencode service`, run `factory-path --print` and apply the printed `opencode service set env PATH` command, then run `opencode service restart`.

## Uninstall

`factory-uninstall` removes the Software Factory from the machine and restores the original OpenCode settings.

```sh
factory-uninstall --dry-run
factory-uninstall
factory-uninstall --yes
```

If `factory-uninstall` is not on `PATH`, run `<repo>/bin/factory-uninstall`.

| Flag | Effect |
|---|---|
| (none) | Print the planned actions, then ask for confirmation. In a non-interactive run without `--yes`, nothing changes |
| `--dry-run` | Print every planned action. Change nothing on disk |
| `--yes`, `-y` | Remove without a question |
| `--help`, `-h` | Print the help text |

What `./install` records for the uninstall:

- On the first install, `./install` saves the original global OpenCode config files (`opencode.json`, `opencode.jsonc`) in `~/.config/factory/uninstall-backup/`. If no global OpenCode config existed, the backup records that. A re-install never overwrites this backup.
- The first install also records the state of the global OpenCode config just after install. A re-install never overwrites this record. So a change that you make after the first install stays visible, also when you run `./install` again later.
- `./install` links `~/.local/bin/factory-uninstall` to `<repo>/bin/factory-uninstall`.
- `./install` writes `~/.config/factory/uninstall-manifest.json` with the links that it made.

What `factory-uninstall` removes or restores:

1. The global factory links in the OpenCode config folder: `agents/factory-*.md`, `commands/factory*.md`, the factory skill links, and `plugins/factory-path.js`. It also finds these links by name when no manifest exists.
2. The factory links in `~/.local/bin`, including `factory-uninstall`. It removes a link only when the link points into the `bin/` folder of a verified factory repository. It removes only the link. The target file in the repository stays. Other links, for example your own `factory-custom` link to another folder, stay.
3. Only the factory `PATH` block (`# >>> software-factory >>>` to `# <<< software-factory <<<`) or a factory `PATH` line in the shell rc files (`~/.zshrc`, `~/.zprofile`, `~/.bashrc`, `~/.bash_profile`, `~/.profile`, and the fish config). All other lines stay byte-for-byte. `./install` never edits rc files. If `./install` never ran on the machine (no install manifest, backup, `kit-path`, or install state), it removes only the marked factory block. It keeps a `PATH` line that you wrote yourself.
4. The global OpenCode config:
   - If the pre-install backup exists and the file is the same as just after the first install, it restores the original file byte-for-byte. If no config existed before install and the file is the same as just after the first install, it removes the factory-created file.
   - If you deleted the global OpenCode config after install, it does not restore the old backup. The file stays absent.
   - A re-install does not change this decision. If you edited or created the config after the first install and then ran `./install` again, the uninstall keeps your changes.
   - If the backup is missing, or the file changed after the first install, it removes only the factory entries (for example `factory-*` agents or a `factory-*` default agent) and keeps all other settings. A plugin entry is a factory entry only when it names `factory-path.js` or is inside the factory repository or `~/.config/factory/`. It checks that the result is valid JSON or JSONC before it writes. It prints `RESTORED`, `STRIPPED`, or `REMOVED` for each file.
5. The machine-local folder `~/.config/factory/`, after the restore. It removes empty folders that the install made.

What `factory-uninstall` keeps:

- The cloned factory repository. No file in it is deleted, edited, or added.
- Per-repo `.factory/` folders. The output says that per-repo `.factory/` folders are left alone.
- Manual settings that you made in other tool configs, for example the Worktrunk `pre-start` hook or the OpenCode service `PATH`. Remove them by hand if you want.

A second run of `factory-uninstall --yes` changes nothing and exits 0.

Only you run `factory-uninstall`. Every factory agent and the built-in `plan` and `build` agents are denied `factory-uninstall`.
