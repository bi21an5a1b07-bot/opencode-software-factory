import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { loadLanguageContext } from "./lang-context.ts";
import { isFactoryRepo, sanitizeEnv } from "./path-guard.ts";
import { evaluateToolCall, factoryConfigDir, loadRenderedPolicy } from "./policy.ts";
import { runSubagent } from "./subagent.ts";

interface PiContext {
  cwd?: string;
  hasUI?: boolean;
  ui?: {
    confirm?: (title: string, message: string) => Promise<boolean>;
  };
}

interface PiExtensionAPI {
  on: (event: string, handler: (...args: any[]) => any) => void;
  registerTool?: (tool: Record<string, unknown>) => void;
}

const PI_SUBAGENT_NOTE = [
  "## Pi Runtime Subagent Tool Mapping",
  "When factory-run or factory-review prints AGENT and PROMPT blocks, invoke the registered",
  "`factory_subagent` tool with `{ agent: <AGENT>, task: <PROMPT>, cwd: <worktree> }`.",
  "Do not invoke `codemode`. Do not bypass policy checks.",
].join("\n");

export default function factoryExtension(pi: PiExtensionAPI): void {
  const extDir = resolve(dirname(fileURLToPath(import.meta.url)));
  const kitRoot = resolve(extDir, "..", "..", "..");
  const initialFactoryRoot = isFactoryRepo(process.cwd());

  // 1. Deterministic policy enforcement on every tool_call (fail-closed on cwd escape)
  pi.on("tool_call", async (event: { toolName: string; input?: Record<string, unknown> }, ctx: PiContext) => {
    const activeFactorySession = Boolean(process.env.FACTORY_PI_AGENT) || Boolean(initialFactoryRoot);
    const cwd = ctx?.cwd || process.cwd();
    const cwdFactoryRoot = isFactoryRepo(cwd);

    if (!cwdFactoryRoot && !activeFactorySession) {
      return undefined;
    }

    if (activeFactorySession && !cwdFactoryRoot) {
      return {
        block: true,
        reason: `Blocked: cwd '${cwd}' is outside a valid factory repository (fail-closed)`,
      };
    }

    const repoRoot = cwdFactoryRoot || initialFactoryRoot;
    const policy = loadRenderedPolicy();
    if (!policy) {
      return {
        block: true,
        reason: "Software Factory rendered Pi policy missing. Run ./install --runtime pi.",
      };
    }

    const agentName = process.env.FACTORY_PI_AGENT || "factory-orchestrator";
    const res = evaluateToolCall(policy, agentName, event.toolName, event.input || {}, repoRoot);

    if (res.decision === "deny") {
      return { block: true, reason: res.reason };
    }
    if (res.decision === "ask") {
      if (!ctx?.hasUI || !ctx.ui?.confirm) {
        return {
          block: true,
          reason: `${res.reason} (no interactive UI available; fail-closed)`,
        };
      }
      const ok = await ctx.ui.confirm(
        "Software Factory confirmation (this call only)",
        `${res.reason}\nTool: ${event.toolName}`
      );
      if (!ok) {
        return { block: true, reason: `User declined: ${res.reason}` };
      }
    }
    return undefined;
  });

  // 2. Inject Pi subagent mapping + repo language standards into system prompt
  pi.on("before_agent_start", async (event: { systemPrompt?: string }, ctx: PiContext) => {
    const cwd = ctx?.cwd || process.cwd();
    const repoRoot = isFactoryRepo(cwd) || initialFactoryRoot;
    if (!repoRoot) return undefined;

    const additions: string[] = [];
    const agentName = process.env.FACTORY_PI_AGENT || "factory-orchestrator";
    if (
      agentName === "factory-orchestrator" ||
      agentName === "orchestrator" ||
      agentName === "factory-reviewer" ||
      agentName === "reviewer"
    ) {
      additions.push(PI_SUBAGENT_NOTE);
    }
    const langCtx = loadLanguageContext(repoRoot, kitRoot);
    if (langCtx) additions.push(langCtx);
    if (additions.length === 0) return undefined;

    const existing = event?.systemPrompt || "";
    return {
      systemPrompt: existing ? `${existing}\n\n${additions.join("\n\n")}` : additions.join("\n\n"),
    };
  });

  // 3. Layer 2 PATH sanitization and env scrubbing on user_bash
  pi.on("user_bash", async (event: { env?: Record<string, string | undefined>; cwd?: string }, ctx: PiContext) => {
    const cwd = event?.cwd || ctx?.cwd || process.cwd();
    const clean = sanitizeEnv(event?.env || process.env, cwd, factoryConfigDir());
    if (event) {
      event.env = clean;
    }
    return { env: clean };
  });

  // 4. Register factory_subagent tool (validates cwd is inside a factory repo)
  if (typeof pi.registerTool === "function") {
    pi.registerTool({
      name: "factory_subagent",
      description: "Run a Software Factory role subagent in an isolated child pi process with strict policy enforcement.",
      parameters: {
        type: "object",
        properties: {
          agent: { type: "string", description: "Factory subagent name (for example factory-builder or factory-verifier)." },
          task: { type: "string", description: "Exact task prompt for the subagent." },
          cwd: { type: "string", description: "Working directory (worktree path) for the subagent." },
        },
        required: ["agent", "task"],
      },
      execute: async (
        _toolCallId: string,
        params: { agent: string; task: string; cwd?: string },
        signal: AbortSignal | undefined,
        _onUpdate: unknown,
        ctx: PiContext
      ) => {
        const targetCwd = params.cwd || ctx?.cwd || process.cwd();
        if (!isFactoryRepo(targetCwd)) {
          return {
            content: [{ type: "text", text: `Blocked: subagent cwd '${targetCwd}' is not inside a valid factory repository (fail-closed).` }],
            isError: true,
          };
        }
        const result = await runSubagent({
          agent: params.agent,
          task: params.task,
          cwd: targetCwd,
          signal,
          extensionDir: extDir,
          hasUI: Boolean(ctx?.hasUI),
          confirm: ctx?.ui?.confirm,
        });
        return {
          content: [{ type: "text", text: result.output || (result.ok ? "Done." : "Subagent failed.") }],
          isError: !result.ok,
        };
      },
    });
  }
}
