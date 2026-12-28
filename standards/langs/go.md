# Coding standards: Go

## Checks and commands
- Format: gofmt -l . (check mode only).
- Types and lint: go vet ./... ; golangci-lint run or staticcheck ./...
- Boundaries and dead code: go-arch-lint, deadcode (when configured).
- Tests: go test ./...
- Targeted test example: go test ./pkg/parser -run TestParse
- Property-based tests: rapid.

## Build, config and suppression rules
- Build and dependency files: go.mod, go.sum.
- Lint config files (Config: allowed <file> required): .golangci.yml, .golangci.yaml.
- Suppressions blocked without task approval: nolint directives without approved Suppress tag.

## Acceptance test location (only the verifier writes these)
- tests/acceptance/ (or acceptance_test.go in the target package)

- fast and full: go build ./..., go vet ./..., and gofmt -l . (fails on any unformatted Go file).
- full: go mod verify, go test -count=1 ./..., and go test -race -count=1 ./... (set FACTORY_GO_RACE=0 only when a C compiler or CGO is unavailable).
- Approved config task recommendation: configure golangci-lint v2 (version: "2" in .golangci.yml) with reliability linters (errcheck, govet, ineffassign, staticcheck, unused, bodyclose, sqlclosecheck, errorlint, nilerr, exhaustive).
- Property-based tests: use pgregory.net/rapid with fixed seeds.
- Error handling: check every returned error, wrap errors with %w, call cancel for every cancellable context, and close HTTP response bodies and database rows.
- Skipped tests (t.Skip, t.Skipf, t.SkipNow) in changed non-approved test code are blocked.
