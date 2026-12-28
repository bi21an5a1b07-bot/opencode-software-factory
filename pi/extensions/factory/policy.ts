import { lstatSync, readFileSync, readlinkSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { basename, dirname, isAbsolute, join, relative, resolve } from "node:path";

export type Decision = "allow" | "ask" | "deny";

export interface PermissionRule {
  action: string;
  resource: string;
  effect: Decision;
}

export interface AgentPolicy {
  key: string;
  name: string;
  description: string;
  mode: string;
  role_class: string;
  read_only: boolean;
  allow_mcp: boolean;
  require_confirm_spawn: boolean;
  tools: string[];
  permissions: PermissionRule[];
}

export interface FactoryPolicy {
  schema_version: number;
  factory_version: string;
  blocked_tools: string[];
  blocked_env_vars: string[];
  terminal_only_commands: string[];
  edit_protected_control_plane: string[];
  edit_protected_repo: string[];
  hard_policies: {
    shell: string[];
    edit: string[];
    read: string[];
    other?: PermissionRule[];
  };
  agents: Record<string, AgentPolicy>;
}

export interface EvalResult {
  decision: Decision;
  reason: string;
}

const regexCache = new Map<string, RegExp>();

/** OpenCode-compatible glob matcher (* matches any char including / and newlines). */
export function globMatch(pattern: string, value: string, caseInsensitive = false): boolean {
  const key = (caseInsensitive ? "i:" : "s:") + pattern;
  let re = regexCache.get(key);
  if (!re) {
    let out = "^";
    for (let i = 0; i < pattern.length; i++) {
      const ch = pattern[i];
      if (ch === "*") {
        out += "[\\s\\S]*";
      } else if (ch === "?") {
        out += "[\\s\\S]";
      } else if ("\\^$+?.()|[]{}".includes(ch)) {
        out += "\\" + ch;
      } else {
        out += ch;
      }
    }
    out += "$";
    re = new RegExp(out, caseInsensitive ? "i" : "");
    regexCache.set(key, re);
  }
  return re.test(value);
}

export function factoryConfigDir(): string {
  const base = process.env.XDG_CONFIG_HOME || join(homedir(), ".config");
  return join(base, "factory");
}

export function loadRenderedPolicy(cfgDir?: string): FactoryPolicy | null {
  const p = join(cfgDir || factoryConfigDir(), "rendered", "pi", "policy.json");
  try {
    return JSON.parse(readFileSync(p, "utf8")) as FactoryPolicy;
  } catch {
    return null;
  }
}

export function resolveAgentPolicy(policy: FactoryPolicy, agentName: string): AgentPolicy | null {
  if (policy.agents[agentName]) return policy.agents[agentName];
  const prefixed = agentName.startsWith("factory-") ? agentName : `factory-${agentName}`;
  return policy.agents[prefixed] || null;
}

class SymlinkLoopError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "SymlinkLoopError";
  }
}

function realOrResolve(p: string, maxSymlinks = 40): string {
  let curPath = resolve(p);
  let symlinksFollowed = 0;

  while (true) {
    try {
      return realpathSync(curPath);
    } catch (err: any) {
      if (err && err.code === "ELOOP") {
        throw new SymlinkLoopError(`Symlink loop detected while resolving '${p}'`);
      }
    }

    const missing: string[] = [];
    let cur = curPath;
    let followedLink = false;

    for (let i = 0; i < 128; i++) {
      let st = null;
      try {
        st = lstatSync(cur);
      } catch {
        st = null;
      }

      if (st && st.isSymbolicLink()) {
        symlinksFollowed++;
        if (symlinksFollowed > maxSymlinks) {
          throw new SymlinkLoopError(`Symlink depth limit (${maxSymlinks}) exceeded while resolving '${p}'`);
        }
        const linkTarget = readlinkSync(cur);
        const resolvedTarget = isAbsolute(linkTarget)
          ? resolve(linkTarget)
          : resolve(dirname(cur), linkTarget);
        curPath = missing.length > 0
          ? join(resolvedTarget, ...missing.reverse())
          : resolvedTarget;
        followedLink = true;
        break;
      }

      if (st) {
        try {
          const realAncestor = realpathSync(cur);
          return missing.length > 0 ? join(realAncestor, ...missing.reverse()) : realAncestor;
        } catch (err: any) {
          if (err && err.code === "ELOOP") {
            throw new SymlinkLoopError(`Symlink loop detected while resolving '${p}'`);
          }
        }
      }

      const parent = dirname(cur);
      if (parent === cur) {
        return curPath;
      }
      missing.push(basename(cur));
      cur = parent;
    }

    if (!followedLink) {
      return curPath;
    }
  }
}

/** Return candidate path strings (relative, ./relative, absolute, resolved symlink) for glob matching. */
export function pathCandidates(rawPath: string, repoRoot?: string): string[] {
  const out = new Set<string>();
  const trimmed = (rawPath || "").trim().replace(/\\/g, "/");
  if (!trimmed) return [];
  out.add(trimmed);
  if (trimmed.startsWith("./")) out.add(trimmed.slice(2));
  const abs = isAbsolute(trimmed) ? resolve(trimmed) : resolve(repoRoot || process.cwd(), trimmed);
  out.add(abs);
  const real = realOrResolve(abs);
  out.add(real);
  if (repoRoot) {
    const rr = realOrResolve(repoRoot);
    for (const cand of [abs, real]) {
      const rel = relative(rr, cand).replace(/\\/g, "/");
      if (rel && !rel.startsWith("..")) {
        out.add(rel);
        out.add("./" + rel);
      }
    }
  }
  return Array.from(out);
}

function matchesAnyPattern(
  candidates: string[],
  patterns: string[],
  caseInsensitive = false
): string | null {
  for (const pat of patterns) {
    for (const c of candidates) {
      if (globMatch(pat, c, caseInsensitive)) return pat;
    }
  }
  return null;
}

function evalPermissionList(
  rules: PermissionRule[],
  action: string,
  candidates: string[],
  caseInsensitive = false
): Decision | null {
  let matched: Decision | null = null;
  for (const r of rules) {
    if (r.action !== action) continue;
    for (const c of candidates) {
      if (globMatch(r.resource, c, caseInsensitive)) {
        matched = r.effect;
        break;
      }
    }
  }
  return matched;
}

export function evaluateToolCall(
  policy: FactoryPolicy,
  agentName: string,
  toolName: string,
  toolInput: Record<string, unknown>,
  repoRoot?: string
): EvalResult {
  try {
    return evaluateToolCallInner(policy, agentName, toolName, toolInput, repoRoot);
  } catch (err: any) {
    if (err instanceof SymlinkLoopError || err?.code === "ELOOP") {
      return { decision: "deny", reason: err.message || "Symlink loop detected (fail-closed)" };
    }
    throw err;
  }
}

function evaluateToolCallInner(
  policy: FactoryPolicy,
  agentName: string,
  toolName: string,
  toolInput: Record<string, unknown>,
  repoRoot?: string
): EvalResult {
  const agent = resolveAgentPolicy(policy, agentName);
  if (!agent) {
    return { decision: "deny", reason: `Unknown factory agent: ${agentName}` };
  }

  const normTool = (toolName || "").trim().toLowerCase();

  // 1. Blocked built-in/extension tools (e.g. codemode), case-insensitive
  if (policy.blocked_tools.some((t) => t.toLowerCase() === normTool)) {
    return { decision: "deny", reason: `Tool '${toolName}' is disabled by Software Factory policy` };
  }

  // 2. MCP / devtools tools on read-only reviewers, case-insensitive
  const isMcp = normTool.startsWith("mcp__") || normTool.startsWith("chrome-devtools_");
  if (isMcp && !agent.allow_mcp) {
    return { decision: "deny", reason: `MCP tool '${toolName}' is denied for read-only agent ${agent.name}` };
  }

  // 3. Read-only agents cannot edit or write, except Step 9 review subagents
  // whose writes are strictly confined to regular files under .factory/review/raw/*.
  if (agent.read_only && agent.role_class !== "review" && (normTool === "edit" || normTool === "write")) {
    return { decision: "deny", reason: `${agent.name} is read-only and cannot use '${toolName}'` };
  }

  // 4. File edit / write checks
  if (normTool === "edit" || normTool === "write") {
    const rawPath = String(toolInput.path ?? toolInput.file_path ?? "");
    let cands = pathCandidates(rawPath, repoRoot);
    if (cands.length === 0) {
      return { decision: "deny", reason: "Missing target path for file edit/write" };
    }
    if (agent.read_only && agent.role_class === "review") {
      const trimmed = rawPath.trim().replace(/\\/g, "/");
      const rr = realOrResolve(repoRoot || process.cwd());
      const abs = isAbsolute(trimmed) ? resolve(trimmed) : resolve(rr, trimmed);
      const real = realOrResolve(abs);
      const absRel = relative(rr, abs).replace(/\\/g, "/");
      const realRel = relative(rr, real).replace(/\\/g, "/");
      if (
        abs !== real ||
        !realRel ||
        realRel.startsWith("..") ||
        isAbsolute(realRel) ||
        !absRel.startsWith(".factory/review/raw/") ||
        !realRel.startsWith(".factory/review/raw/") ||
        realRel === ".factory/review/raw/" ||
        realRel.split("/").includes("..")
      ) {
        return {
          decision: "deny",
          reason: `Review agent ${agent.name} may only write inside .factory/review/raw/* (denied '${rawPath}')`,
        };
      }
      // Fail closed if any existing ancestor or target inside repoRoot is a symlink.
      let cur = rr;
      for (const seg of realRel.split("/")) {
        cur = join(cur, seg);
        try {
          const st = lstatSync(cur);
          if (st.isSymbolicLink()) {
            return {
              decision: "deny",
              reason: `Symlink path component denied for review agent ${agent.name} ('${rawPath}')`,
            };
          }
        } catch {
          // Non-existent intermediate or target leaf is safe once parents are verified.
        }
      }
      cands = [realRel];
    }
    const cpHit = matchesAnyPattern(cands, policy.edit_protected_control_plane, true);
    if (cpHit) {
      return {
        decision: "deny",
        reason: `Control-plane path '${rawPath}' is protected (${cpHit}) and cannot be edited by any agent`,
      };
    }
    const hardEditHit = matchesAnyPattern(cands, policy.hard_policies.edit, true);
    if (hardEditHit) {
      return {
        decision: "deny",
        reason: `Path '${rawPath}' is denied by hard repo policy (${hardEditHit})`,
      };
    }
    const repoHit = matchesAnyPattern(cands, policy.edit_protected_repo, true);
    if (repoHit) {
      if (agent.role_class === "builder") {
        return {
          decision: "ask",
          reason: `Protected repo file '${rawPath}' (${repoHit}) requires explicit user confirmation`,
        };
      }
      return {
        decision: "deny",
        reason: `Protected repo file '${rawPath}' (${repoHit}) is denied for ${agent.name}`,
      };
    }
    const permDec = evalPermissionList(agent.permissions, "edit", cands, true);
    if (permDec === "deny") {
      return { decision: "deny", reason: `Edit on '${rawPath}' denied by ${agent.name} permissions` };
    }
    if (permDec === "ask") {
      return { decision: "ask", reason: `Edit on '${rawPath}' requires confirmation for ${agent.name}` };
    }
    return { decision: "allow", reason: "Allowed by edit policy" };
  }

  // 5. File read / grep / find / ls checks
  if (normTool === "read" || normTool === "grep" || normTool === "find" || normTool === "ls") {
    const rawPath = String(toolInput.path ?? toolInput.file_path ?? "");
    if (normTool === "grep") {
      const extra = JSON.stringify(toolInput);
      if (extra.includes("--no-ignore") || extra.includes("--unrestricted")) {
        return { decision: "deny", reason: "grep with --no-ignore or --unrestricted is denied" };
      }
    }
    if (rawPath) {
      const cands = pathCandidates(rawPath, repoRoot);
      const hardReadHit = matchesAnyPattern(cands, policy.hard_policies.read, true);
      if (hardReadHit) {
        return {
          decision: "deny",
          reason: `Reading secret path '${rawPath}' is denied (${hardReadHit})`,
        };
      }
      const permDec = evalPermissionList(agent.permissions, "read", cands, true);
      if (permDec === "deny") {
        return { decision: "deny", reason: `Read on '${rawPath}' denied by ${agent.name} permissions` };
      }
      if (permDec === "ask") {
        return { decision: "ask", reason: `Read on '${rawPath}' requires confirmation` };
      }
    }
    return { decision: "allow", reason: "Allowed by read policy" };
  }

  // 6. Bash / shell command checks
  if (normTool === "bash" || normTool === "shell") {
    const cmd = String(toolInput.command ?? "").trim();
    if (!cmd) {
      return { decision: "deny", reason: "Empty shell command" };
    }

    // Terminal-only commands
    for (const toc of policy.terminal_only_commands) {
      if (cmd === toc || cmd.includes(toc)) {
        return {
          decision: "deny",
          reason: `'${toc}' is terminal-only and cannot be run by an agent`,
        };
      }
    }

    // Blocked env var injections (SF46-H5)
    for (const ev of policy.blocked_env_vars) {
      if (cmd.includes(ev)) {
        return {
          decision: "deny",
          reason: `Environment variable '${ev}' is blocked by security policy`,
        };
      }
    }

    // Read-only reviewer shell metacharacter deny set (SF46-C2)
    if (agent.read_only && /[;&|><$`\r\n]/.test(cmd)) {
      return {
        decision: "deny",
        reason: `Shell metacharacters are denied for read-only agent ${agent.name}`,
      };
    }

    // Hard repo shell policies (checks.txt, rg --no-ignore/--unrestricted, gate/checks/integrity chaining, etc.)
    const hardShellHit = matchesAnyPattern([cmd], policy.hard_policies.shell, false);
    if (hardShellHit) {
      return {
        decision: "deny",
        reason: `Command denied by hard repo policy (${hardShellHit})`,
      };
    }

    // Agent ordered shell permissions (last-match-wins)
    const permDec = evalPermissionList(agent.permissions, "shell", [cmd], false);
    if (permDec === "allow") {
      return { decision: "allow", reason: `Allowed by ${agent.name} shell permissions` };
    }
    if (permDec === "deny") {
      return { decision: "deny", reason: `Denied by ${agent.name} shell permissions` };
    }
    if (permDec === "ask") {
      return { decision: "ask", reason: `Confirmation required by ${agent.name} shell permissions` };
    }
    return agent.read_only
      ? { decision: "deny", reason: `Unlisted command denied for read-only agent ${agent.name}` }
      : { decision: "ask", reason: "Unlisted command requires user confirmation" };
  }

  return { decision: "allow", reason: "Allowed" };
}
