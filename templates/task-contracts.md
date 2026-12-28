# T-contracts-1: add the contract files of this repository

status: DRAFT (not approved). Made by factory-init --contracts because the scan found no contract file
and .factory/contracts.txt has no "none:" line. Read it with factory-approve --show T-contracts-1.
The planner can refine it first. Approve it like any task.

## Decision first
If this repository has no public surface of a type (no HTTP API, no messages, no database, no
library for other teams), write one line for each such type in .factory/contracts.txt and close
this draft. Example: `none: openapi no HTTP API`. Then no draft is made again.

## Goal
1. Add the contract files that fit the repository:
   - HTTP API: generate the OpenAPI file from the code with the generator of the framework
     (for example openapi.yaml at the repository root) and commit it.
   - Messages: commit the .proto, .avsc or .graphql schema files.
   - Database: keep the migrations in one folder (migrations/ or the folder of the framework).
   - Library: a public interface snapshot (etc/<name>.api.md for API Extractor, api/<name>.api for
     Kotlin, or .factory/public-packages.txt with the public Python or Rust packages).
2. Commit a base snapshot on this branch.
3. Make the contracts layer of factory-checks pass: run factory-checks and read the contracts lines.

## Acceptance criteria
- AC1: factory-checks --contracts-scan lists each new contract file.
- AC2: factory-checks shows "OK contracts" lines (or a WARN for a tool that is not installed).
- AC3: no production code changes.

## Files
- The contract files above, and nothing else.

Reverse: skip (contract files only)
