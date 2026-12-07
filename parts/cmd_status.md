Show the factory status. Run: factory-status --summary
Then reply in this form, using only its output:
- Active agent: factory-orchestrator (this command always runs on it)
- Configured model: <from the summary line "agent factory-orchestrator">
  (the model in use is in the prompt footer; they must match)
- Repo: <repo>, main checkout <path>, default branch <main|master>
- This folder: home on <branch> (the base of a new request), or a request worktree
- Factory: on, or NOT A FACTORY REPO with the /factory-init hint
- Requests: the request table as printed
