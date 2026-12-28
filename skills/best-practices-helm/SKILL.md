---
name: best-practices-helm
description: "Helm chart best practices, template patterns, and anti-patterns. Use when you write, verify, or review Helm charts."
---

# Best practices: Helm

## Idiomatic best practices
- Use chart names that are valid DNS-1123 labels: lowercase letters, digits, and dashes, 63 characters at most.
- Use semantic versioning 2 for `version`. In labels, replace `+` with `_`.
- Indent YAML with two spaces.
- Do not set `metadata.namespace` in templates. Let the release set the namespace.
- Name value keys in lower camel case. Keep values flat unless related keys need nesting.
- Quote string values. Prefer maps to lists, so `--set` can address single entries.
- Document each `values.yaml` key with a comment that starts with the key name.
- Put one resource in each template file, and name the file with dashes and the kind (`deployment.yaml`).
- Put template helpers in `_helpers.tpl` and namespace each `define` name (`mychart.fullname`).
- Put spaces inside template braces (`{{ .Values.x }}`) and trim whitespace with `-`.
- Use labels for identity that selectors and queries use, and annotations for other metadata.
- Use the recommended labels: `app.kubernetes.io/name`, `app.kubernetes.io/instance`, `app.kubernetes.io/managed-by`, `helm.sh/chart`.
- Use a fixed image tag or a digest. Do not use `latest`, `head`, or `canary`.
- Make `selector.matchLabels` match the pod template labels. Do not use a version label as a selector.
- Put custom resource definitions in `crds/` without templating.
- Pin dependencies to a patch range (`~1.2.3`). Enable optional dependencies with `condition` or `tags`.
- Keep `rbac.create` and `serviceAccount.create` separate, and use a helper for the service account name.

## Appropriate structural patterns
- Namespaced helpers for names, labels, and the service account name.
- Values as maps for image, resources, and lists of servers.
- Subcharts or dependencies for reusable parts, with a condition for optional parts.

## Pattern anti-patterns to avoid
- No hard-coded namespace in templates.
- No unnamespaced `define` names such as `fullname`.
- No hyphenated value keys.
- No floating image tags.
- No templated custom resource definitions.
- No deep nesting of values without a need.
