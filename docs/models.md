# Model Discovery and Selection

Software Factory 4.6 contains no hardcoded provider or gateway names.

Run `factory-models setup` (or `./install --reconfigure-models`) to discover available models from `opencode models`, select providers and models, and assign models to each factory agent.

Saved choices live in `~/.config/factory/models.json` and `~/.config/factory/allowed-models.txt`. Rendered agent files and the repository config live in `~/.config/factory/rendered/opencode/`.

Run `factory-status --models` to verify that all configured models are valid and that the verifier uses a different model family from the builder.
