---
name: best-practices-k8s
description: "Kubernetes manifest best practices, workload patterns, and anti-patterns. Use when you write, verify, or review Kubernetes manifests."
---

# Best practices: Kubernetes manifests

## Idiomatic best practices
- Use the latest stable API version for each resource. Write YAML and keep manifests minimal.
- Store manifests in version control. Group the resources of one application in one file or directory.
- Do not run bare pods in production. Use a Deployment for long-running services and a Job for run-to-completion work.
- Use a Service for stable access, and find services by DNS name.
- Avoid `hostPort` and `hostNetwork` unless a plugin needs them.
- Add the recommended labels (`app.kubernetes.io/name`, `instance`, `version`, `component`, `part-of`, `managed-by`).
- Set CPU and memory requests for each container. Set limits with care.
- Write CPU in millicores (`100m`) and memory with binary units (`256Mi`). `400m` as memory means 0.4 bytes.
- Use a startup probe for slow starts. Use a liveness probe only to restart a stuck process. Use a readiness probe to control traffic.
- Prefer `httpGet`, `tcpSocket`, or `grpc` probes to `exec` probes.
- Put confidential data in Secrets and other configuration in ConfigMaps. Base64 is not encryption.
- Do not commit Secret values to version control.
- Meet the Restricted Pod Security Standard where possible: `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `seccompProfile` `RuntimeDefault`, and drop `ALL` capabilities.
- Isolate workloads with namespaces.

## Appropriate structural patterns
- Workload controller plus Service plus configuration, selected by stable labels.
- Startup, liveness, and readiness probes together, with a higher liveness failure threshold.
- Namespace isolation with Pod Security admission labels at Baseline or Restricted.

## Pattern anti-patterns to avoid
- No bare pods in production.
- No passwords in ConfigMaps and no Secret manifests in Git.
- No liveness probe that fails under load, because it causes restart storms.
- No privileged containers, host namespaces, or extra capabilities on restricted workloads.
- No memory written as `400m` when `400Mi` is meant.
