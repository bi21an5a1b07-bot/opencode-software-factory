import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";

/** Read .factory/languages from the repo root and load matching standards/langs/<lang>.md files. */
export function loadLanguageContext(repoRoot: string, kitRoot: string): string {
  if (!repoRoot || !kitRoot) return "";
  const langFile = join(repoRoot, ".factory", "languages");
  if (!existsSync(langFile)) return "";
  let raw = "";
  try {
    raw = readFileSync(langFile, "utf8");
  } catch {
    return "";
  }
  const langs = raw
    .split(/\r?\n/)
    .map((s) => s.trim().toLowerCase())
    .filter((s) => /^[a-z0-9-]+$/.test(s));
  if (langs.length === 0) return "";

  const parts: string[] = [];
  for (const lang of langs) {
    const p = join(kitRoot, "standards", "langs", `${lang}.md`);
    if (!existsSync(p)) continue;
    try {
      const content = readFileSync(p, "utf8").trim();
      if (content) {
        parts.push(`## Language standard: ${lang}\n\n${content}`);
      }
    } catch {
      // ignore unreadable standard file
    }
  }
  return parts.join("\n\n");
}
