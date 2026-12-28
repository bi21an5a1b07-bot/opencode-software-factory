# Coding standards: Helm

## Checks and commands
- helm lint --strict <chart> (set FACTORY_HELM_STRICT=0 only for legacy charts with known warnings)
- Provide a values.schema.json file to validate chart values.
- helm template <chart> -f <each values file>
- kubeconform -strict -summary <rendered.yaml> (missing schemas print an explicit WARN and fail by default)
- kube-linter lint <chart>
- Never use helm template --validate (it contacts the cluster).
- Refactor check: helm template with the same values must produce identical output before and after.

## Safety and protected files
- Production values (any values file with "prod" in its name) change only by the user. On a factory/* branch, factory-integrity fails.
- Agents never run helm install, helm upgrade, helm uninstall, helm rollback, or helm test.
- Chart files (Chart.yaml, Chart.lock, non-prod values files, templates) may be edited when the task asks for them.
