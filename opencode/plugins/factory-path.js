// ~/factory-kit/opencode/plugins/factory-path.js
// Layer 2 global OpenCode plugin: sets env.PATH for direct agent shell commands
// from ~/.config/factory/path.sh via shell.create.before.
// Parses path.sh as plain text (never executes shell code).
// Also enforces shared factory deny rules when no repository policy is loaded.
// Rejects empty, relative, ".", "..", and repo-internal paths.
import { existsSync, readFileSync, realpathSync } from "fs";
import { homedir } from "os";
import { dirname, isAbsolute, join } from "path";
import { fileURLToPath } from "url";

// Physical path. If the leaf does not exist, resolve the nearest existing parent
// and append the rest, so a parent symlink into a repo is still detected.
function realOrSame(p) {
  let probe = p;
  let tail = "";
  for (;;) {
    try {
      const real = realpathSync(probe);
      return tail ? (real === "/" ? "" : real) + tail : real;
    } catch {
      const idx = probe.lastIndexOf("/");
      if (idx < 0 || probe === "/") return p;
      tail = "/" + probe.slice(idx + 1) + tail;
      probe = idx === 0 ? "/" : probe.slice(0, idx);
    }
  }
}

function isInside(p, root) {
  if (!root) return false;
  return p === root || p.startsWith(root + "/");
}

function findRepoRoot(startDir, kitReal) {
  if (!startDir) return "";
  let cur = realOrSame(startDir);
  while (cur && cur !== "/") {
    if (existsSync(join(cur, ".git"))) {
      const real = realOrSame(cur);
      if (kitReal && real === kitReal) return "";
      return real;
    }
    const parent = dirname(cur);
    if (parent === cur) break;
    cur = parent;
  }
  return "";
}

function isSafeDir(raw, repoRoot, kitReal) {
  if (!raw || typeof raw !== "string") return null;
  let d = raw.trim();
  if (!d || !d.startsWith("/") || !isAbsolute(d)) return null;
  const parts = d.split("/");
  if (parts.includes(".") || parts.includes("..")) return null;
  while (d.length > 1 && d.endsWith("/")) d = d.slice(0, -1);
  if (repoRoot) {
    if (isInside(d, repoRoot) && !isInside(d, kitReal)) return null;
    const real = realOrSame(d);
    if (isInside(real, repoRoot) && !isInside(real, kitReal)) return null;
  }
  return d;
}

function readSavedPath() {
  const base = process.env.XDG_CONFIG_HOME || join(homedir(), ".config");
  const file = join(base, "factory", "path.sh");
  let text = "";
  try {
    text = readFileSync(file, "utf8");
  } catch {
    return { dirs: [], kitReal: "" };
  }
  const dirs = [];
  let kitReal = "";
  for (const rawLine of text.split(/\r?\n/)) {
    if (rawLine.startsWith("kit=/") && !kitReal) {
      kitReal = realOrSame(rawLine.slice(4));
    } else if (rawLine.startsWith("dir=/")) {
      dirs.push(rawLine.slice(4));
    }
  }
  return { dirs, kitReal };
}

const FACTORY_AGENTS = new Set([
  "factory-orchestrator", "factory-planner", "factory-builder", "factory-builder-strong",
  "factory-verifier", "factory-reviewer", "review-rules", "review-bugs",
  "review-history", "review-score",
  "factory-review-rules", "factory-review-bugs", "factory-review-history", "factory-review-score",
]);

function sharedDenies() {
  const plugin = realpathSync(fileURLToPath(import.meta.url));
  const data = JSON.parse(readFileSync(join(dirname(plugin), "..", "permission-merge.json"), "utf8"));
  const rules = data.moved_to_repo_policies;
  if (!Array.isArray(rules) || rules.length === 0) {
    throw new Error("Shared factory deny rules are missing from opencode/permission-merge.json");
  }
  return rules.map(([action, resource]) => {
    const backslash = String.fromCharCode(92);
    let pattern = "";
    for (const c of resource.replaceAll(backslash, "/")) {
      if (c === "*") pattern += ".*";
      else if (c === "?") pattern += ".";
      else if (".+^${}()|[]".includes(c) || c === backslash) pattern += backslash + c;
      else pattern += c;
    }
    if (pattern.endsWith(" .*")) pattern = pattern.slice(0, -3) + "( .*)?";
    return { action, regex: new RegExp("^" + pattern + "$", "s"),
             insensitive: new RegExp("^" + pattern + "$", "si") };
  });
}

export default {
  id: "factory.path",
  setup: async (ctx) => {
    if (ctx.permission && typeof ctx.permission.hook === "function") {
      let rules = null;
      try {
        rules = sharedDenies();
      } catch (e) {
        rules = null;
      }
      await ctx.permission.hook("evaluate", async (e) => {
        if (!e || (e.action !== "shell" && e.action !== "edit") || e.effect === "deny") return;
        let agent = e.agent;
        if (!agent) {
          try {
            const session = await ctx.session.get({ sessionID: e.sessionID });
            agent = session && session.agent;
          } catch (err) {
            agent = null;
          }
        }
        if (agent && !FACTORY_AGENTS.has(agent)) return;
        const resources = Array.isArray(e.resources) ? e.resources : [];
        if (!rules) {
          if (agent && FACTORY_AGENTS.has(agent)) {
            e.effect = "deny";
            e.message = "Shared factory deny rules could not be loaded";
          }
          return;
        }
        for (const resource of resources) {
          const value = String(resource).replaceAll("\\", "/");
          const insensitive = e.action === "edit" &&
            (process.platform === "darwin" || process.platform === "win32" ||
             /^[A-Za-z]:\//.test(value) || value.startsWith("//"));
          if (rules.some((r) => r.action === e.action && (insensitive ? r.insensitive : r.regex).test(value))) {
            e.effect = "deny";
            e.message = "Blocked by shared factory deny rule";
            return;
          }
        }
      });
    }
    let strippedEnvVars = [];
    try {
      const pluginPath = realpathSync(fileURLToPath(import.meta.url));
      const rawVars = JSON.parse(
        readFileSync(join(dirname(pluginPath), "..", "..", "standards", "stripped-env-vars.json"), "utf8")
      );
      if (Array.isArray(rawVars)) strippedEnvVars = rawVars.map(String);
    } catch {
      strippedEnvVars = [
        "FACTORY_MODELS_CMD",
        "_FACTORY_PATH_APPLIED",
        "FACTORY_HOOK",
        "FACTORY_STATE_FILE",
        "FACTORY_GATE_PENDING",
      ];
    }
    await ctx.shell.hook("create.before", (e) => {
      if (!e || !e.env) return;
      for (const k of strippedEnvVars) {
        delete e.env[k];
      }
      const { dirs, kitReal } = readSavedPath();
      let cwd = "";
      try {
        cwd = e.cwd || process.cwd();
      } catch {
        cwd = "";
      }
      const repoRoot = findRepoRoot(cwd, kitReal);
      const out = [];
      const seen = new Set();
      const add = (raw) => {
        const cleaned = isSafeDir(raw, repoRoot, kitReal);
        if (cleaned && !seen.has(cleaned)) {
          seen.add(cleaned);
          out.push(cleaned);
        }
      };
      for (const d of dirs) add(d);
      for (const seg of (e.env.PATH || "").split(":")) add(seg);
      if (out.length > 0) {
        e.env.PATH = out.join(":");
      }
    });
  },
};
