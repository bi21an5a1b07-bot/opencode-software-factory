import { spawn } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { isFactoryRepo, sanitizeEnv } from "./path-guard.ts";
import { factoryConfigDir, loadRenderedPolicy, resolveAgentPolicy } from "./policy.ts";

export const ALLOWED_SUBAGENTS = new Set([
  "factory-planner",
  "factory-builder",
  "factory-builder-strong",
  "factory-verifier",
  "factory-reviewer",
  "factory-review-rules",
  "factory-review-bugs",
  "factory-review-history",
  "factory-review-score",
]);

export const MAX_CONCURRENT_SUBAGENTS = 4;
let activeSubagents = 0;

export function modelFamily(modelId: string): string {
  const m = (modelId || "").toLowerCase();
  const base = m.includes("/") ? m.split("/").slice(1).join("/") : m;
  if (base.startsWith("gemini")) return "gemini";
  if (base.startsWith("gpt") || base.startsWith("o1") || base.startsWith("o3") || base.startsWith("o4")) return "openai";
  if (base.startsWith("claude")) return "anthropic";
  if (base.startsWith("nemotron") || base.startsWith("llama")) return "meta-nvidia";
  if (base.startsWith("nova")) return "amazon";
  if (base.startsWith("grok")) return "xai";
  return base.split("-")[0] || "unknown";
}

export function loadRenderedModels(cfgDir?: string): Record<string, string> {
  const p = join(cfgDir || factoryConfigDir(), "rendered", "pi", "models.json");
  try {
    const parsed = JSON.parse(readFileSync(p, "utf8")) as { agents?: Record<string, string> };
    return parsed.agents || {};
  } catch {
    return {};
  }
}

export function checkVerifierFamilySeparation(models: Record<string, string>): string | null {
  const v = models["verifier"] || "";
  const b = models["builder"] || "";
  if (!v || !b) return null;
  if (modelFamily(v) === modelFamily(b)) {
    return `Verifier model (${v}) must use a different model family than builder (${b})`;
  }
  return null;
}

export function parsePiJsonlOutput(stdout: string): string {
  const chunks: string[] = [];
  let lastText = "";
  for (const line of stdout.split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    try {
      const ev = JSON.parse(trimmed) as Record<string, unknown>;
      if (typeof ev.text === "string" && (ev.type === "assistant" || ev.type === "result" || ev.type === "text")) {
        lastText = ev.text;
        chunks.push(ev.text);
      } else if (ev.type === "message_end" && typeof ev.message === "object" && ev.message !== null) {
        const msg = ev.message as { role?: string; content?: Array<{ type?: string; text?: string }> | string };
        if (msg.role === "assistant") {
          if (typeof msg.content === "string") {
            lastText = msg.content;
          } else if (Array.isArray(msg.content)) {
            const joined = msg.content
              .filter((c) => c.type === "text" && typeof c.text === "string")
              .map((c) => c.text)
              .join("");
            if (joined) lastText = joined;
          }
        }
      }
    } catch {
      // Non-JSON line (fallback)
      chunks.push(trimmed);
    }
  }
  return lastText || chunks.join("\n");
}

export interface SubagentRunOptions {
  agent: string;
  task: string;
  cwd?: string;
  signal?: AbortSignal;
  cfgDir?: string;
  piBin?: string;
  extensionDir?: string;
  hasUI?: boolean;
  confirm?: (title: string, message: string) => Promise<boolean>;
}

export async function runSubagent(opts: SubagentRunOptions): Promise<{ ok: boolean; output: string; exitCode: number }> {
  const agentName = opts.agent.startsWith("factory-") ? opts.agent : `factory-${opts.agent}`;
  if (!ALLOWED_SUBAGENTS.has(agentName)) {
    return { ok: false, output: `Blocked: unknown or disallowed subagent '${opts.agent}'`, exitCode: 2 };
  }

  const cfgDir = opts.cfgDir || factoryConfigDir();
  const policy = loadRenderedPolicy(cfgDir);
  if (!policy) {
    return { ok: false, output: "Blocked: rendered Pi policy not found. Run ./install --runtime pi first.", exitCode: 2 };
  }
  const agentPol = resolveAgentPolicy(policy, agentName);
  if (!agentPol) {
    return { ok: false, output: `Blocked: no policy entry for ${agentName}`, exitCode: 2 };
  }

  // Escalation confirmation for factory-builder-strong (never persisted, fail-closed without UI)
  if (agentPol.require_confirm_spawn) {
    if (!opts.hasUI || !opts.confirm) {
      return {
        ok: false,
        output: "Blocked: factory-builder-strong requires explicit user confirmation (no interactive UI; fail-closed).",
        exitCode: 2,
      };
    }
    const approved = await opts.confirm(
      "Confirm strong builder escalation",
      `Allow spawning ${agentName} for this task? (This approval is for this call only.)`
    );
    if (!approved) {
      return { ok: false, output: "Blocked: user declined factory-builder-strong escalation.", exitCode: 2 };
    }
  }

  const models = loadRenderedModels(cfgDir);
  if (agentName === "factory-verifier") {
    const familyErr = checkVerifierFamilySeparation(models);
    if (familyErr) {
      return { ok: false, output: `Blocked: ${familyErr}`, exitCode: 2 };
    }
  }

  if (activeSubagents >= MAX_CONCURRENT_SUBAGENTS) {
    return {
      ok: false,
      output: `Blocked: maximum concurrent subagents (${MAX_CONCURRENT_SUBAGENTS}) reached. Wait for one to finish.`,
      exitCode: 2,
    };
  }

  const promptPath = join(cfgDir, "rendered", "pi", "agents", `${agentName}.md`);
  if (!existsSync(promptPath)) {
    return { ok: false, output: `Blocked: rendered prompt not found at ${promptPath}`, exitCode: 2 };
  }

  const roleKey = agentPol.key;
  const modelId = models[roleKey] || "";
  const extDir = opts.extensionDir || resolve(dirname(fileURLToPath(import.meta.url)));
  const toolsList = agentPol.tools.filter((t) => !policy.blocked_tools.includes(t)).join(",");
  const args = [
    "--mode", "json",
    "-p",
    "--no-session",
    "--tools", toolsList,
    "--system-prompt", promptPath,
    "--extension", extDir,
  ];
  const workDir = opts.cwd || process.cwd();
  if (!isFactoryRepo(workDir)) {
    return {
      ok: false,
      output: `Blocked: subagent cwd '${workDir}' is not inside a valid factory repository (fail-closed).`,
      exitCode: 2,
    };
  }

  if (modelId) {
    args.push("--model", modelId);
  }
  // PI-SEC-2: pi honors '--' as end-of-options (packages/coding-agent/src/cli/args.ts),
  // and still treats leading '@' as a file attachment, so guard both.
  const safeTask = opts.task.startsWith("@") ? " " + opts.task : opts.task;
  args.push("--", safeTask);
  const childEnv = sanitizeEnv(process.env, workDir, cfgDir);
  childEnv.FACTORY_RUNTIME = "pi";
  childEnv.FACTORY_PI_AGENT = agentName;

  activeSubagents++;
  try {
    return await new Promise((resolvePromise) => {
      const child = spawn(opts.piBin || "pi", args, {
        cwd: workDir,
        env: childEnv,
        stdio: ["ignore", "pipe", "pipe"],
      });

      let stdout = "";
      let stderr = "";
      child.stdout.on("data", (d: Buffer) => { stdout += d.toString("utf8"); });
      child.stderr.on("data", (d: Buffer) => { stderr += d.toString("utf8"); });

      const onAbort = () => {
        try { child.kill("SIGTERM"); } catch { /* ignore */ }
      };
      if (opts.signal) {
        if (opts.signal.aborted) {
          onAbort();
        } else {
          opts.signal.addEventListener("abort", onAbort, { once: true });
        }
      }

      child.on("error", (err) => {
        if (opts.signal) opts.signal.removeEventListener("abort", onAbort);
        resolvePromise({ ok: false, output: `Failed to spawn pi subagent: ${err.message}`, exitCode: 127 });
      });

      child.on("close", (code) => {
        if (opts.signal) opts.signal.removeEventListener("abort", onAbort);
        const parsed = parsePiJsonlOutput(stdout);
        const out = parsed || stderr.trim();
        resolvePromise({ ok: code === 0, output: out, exitCode: code ?? 1 });
      });
    });
  } finally {
    activeSubagents = Math.max(0, activeSubagents - 1);
  }
}
