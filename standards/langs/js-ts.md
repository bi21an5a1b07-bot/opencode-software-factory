# Coding standards: JavaScript and TypeScript

## Checks and commands
- The package.json scripts first: lint, typecheck (or type-check), test.
- If there is no script: node_modules/.bin/eslint . (or biome) and node_modules/.bin/tsc --noEmit.
- Format: prettier or biome in check mode.
- Boundaries and dead code: dependency-cruiser, knip (when configured).
- The project's test runner (Jest, Vitest or Mocha) through the test script.
- Targeted test example: npm run test -- parser
- Property-based tests: fast-check.
- Optional, FACTORY_MUTATION=1: Stryker (stryker run --incremental).
- .only, .skip, xit, xdescribe, fit and .todo in tests are blocked.

## Build, config and suppression rules
- Build and dependency files: package.json, tsconfig files, bundler config, lock files (package-lock.json, pnpm-lock.yaml, yarn.lock, bun.lock).
- Test config files (ask before edit): jest, vitest or vite config, test setup files.
- Lint config files (Config: allowed <file> required): eslint config, biome.json.
- Suppressions blocked without task approval: eslint-disable, @ts-ignore, biome-ignore.
- Agents never run npm publish.

## Acceptance test location (only the verifier writes these)
- tests/acceptance/

- Error handling: no floating promises (every Promise must be awaited, returned, or explicitly handled), no empty catch blocks, and validate unknown caught error values before property access.
