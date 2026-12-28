import { execFileSync } from "node:child_process";
import { existsSync, readFileSync, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, isAbsolute, join, sep } from "node:path";
import { fileURLToPath } from "node:url";

function loadStrippedEnvVars(): readonly string[] {
  const selfPath = realpathSync(fileURLToPath(import.meta.url));
  const jsonPath = join(dirname(selfPath), "..", "..", "..", "standards", "stripped-env-vars.json");
  const parsed = JSON.parse(readFileSync(jsonPath, "utf8"));
  if (!Array.isArray(parsed) || parsed.length === 0) {
    throw new Error("standards/stripped-env-vars.json must be a non-empty JSON array");
  }
  return parsed.map(String);
}

export const STRIPPED_ENV_VARS: readonly string[] = loadStrippedEnvVars();

function realOrSame(p: string): string {
  try {
    return realpathSync(p);
  } catch {
    return p;
  }
}

function isInside(child: string, parent: string): boolean {
  if (!parent) return false;
  return child === parent || child.startsWith(parent + sep);
}

export function findRepoRoot(cwd: string, kitReal: string): string {
  if (!cwd) return "";
  let cur = realOrSame(cwd);
  if (kitReal && isInside(cur, kitReal)) return "";
  for (let i = 0; i < 64; i++) {
    if (existsSync(join(cur, ".git"))) return cur;
    const parent = dirname(cur);
    if (parent === cur) break;
    cur = parent;
  }
  return "";
}

export function isFactoryRepo(cwd: string): string {
  if (!cwd) return "";
  const { kitReal } = readSavedPath();
  const root = findRepoRoot(cwd, kitReal);
  if (!root) return "";
  if (existsSync(join(root, ".factory"))) return root;
  try {
    const main = execFileSync("git", ["-C", root, "config", "--get", "factory.main"], {
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
    }).trim();
    return main ? root : "";
  } catch {
    return "";
  }
}

export function isSafeDir(raw: string, repoRoot: string, kitReal: string): string | null {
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

export function readSavedPath(cfgDir?: string): { dirs: string[]; kitReal: string } {
  const base = cfgDir || join(process.env.XDG_CONFIG_HOME || join(homedir(), ".config"), "factory");
  const file = join(base, "path.sh");
  let text = "";
  try {
    text = readFileSync(file, "utf8");
  } catch {
    return { dirs: [], kitReal: "" };
  }
  const dirs: string[] = [];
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

export function sanitizeEnv(
  env: Record<string, string | undefined>,
  cwd?: string,
  cfgDir?: string
): Record<string, string> {
  const cleaned: Record<string, string> = {};
  for (const [k, v] of Object.entries(env)) {
    if (v === undefined) continue;
    if ((STRIPPED_ENV_VARS as readonly string[]).includes(k)) continue;
    cleaned[k] = v;
  }
  const { dirs, kitReal } = readSavedPath(cfgDir);
  const workDir = cwd || process.cwd();
  const repoRoot = findRepoRoot(workDir, kitReal);
  const out: string[] = [];
  const seen = new Set<string>();
  const add = (raw: string) => {
    const safe = isSafeDir(raw, repoRoot, kitReal);
    if (safe && !seen.has(safe)) {
      seen.add(safe);
      out.push(safe);
    }
  };
  for (const d of dirs) add(d);
  for (const seg of (cleaned.PATH || "").split(":")) add(seg);
  cleaned.PATH = out.length > 0 ? out.join(":") : "/usr/bin:/bin";
  return cleaned;
}
