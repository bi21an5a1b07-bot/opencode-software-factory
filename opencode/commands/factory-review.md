---
description: "Run the review step for a finished request: four read-only reviewers and a scorer; findings stay local"
agent: "factory-orchestrator"
---
$ARGUMENTS

Run the review step (step 9 of your flow) for the request named above. If no name is
given, use the only request in the table that shows DONE; if there is more than one,
ask the user which. Do not start the review before factory-sync <request> --check prints
DONE. Nothing is posted to GitLab or GitHub.

Factory status:
!`factory-status`
