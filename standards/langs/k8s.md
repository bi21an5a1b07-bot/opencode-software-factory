# Coding standards: Kubernetes manifests

## Checks and commands
- kubeconform -strict -summary <file> (missing schemas print an explicit WARN and fail by default)
- conftest test <file> when the repo has a policy/ folder, else kube-linter lint <file>.

## Safety
- Kubernetes manifests are verified only locally with kubeconform, kube-linter, and conftest.
- The live cluster is always "Not verified".
- Agents never run kubectl against a live cluster.

- Set restricted Pod Security Standards fields (runAsNonRoot: true, allowPrivilegeEscalation: false, capabilities.drop: ["ALL"], seccompProfile.type: RuntimeDefault), CPU and memory resource requests and limits, and liveness/readiness probes.
