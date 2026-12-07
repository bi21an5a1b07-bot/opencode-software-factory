# Factory model assignments for version 3.6 (the gateway list, 17 models)

Date: 2026-12-06 (UTC-7). Status: a research record for version 3.6. The model IDs and prices are examples from one gateway list. Check your own list and prices before you use them.
Method: one CLI research pass, then each link below was opened and read before it was cited. Each finding has two dates: the date of the source, and the date that I checked it.
Likelihood words used: "very likely", "likely", "unclear", "unlikely". Evidence strength: strong (vendor page with numbers), moderate (vendor text with no numbers, or a third party), weak (CLI only, or an inference).
Prices: the tier prices of one gateway list, USD per 1M input and output tokens. The OpenAI tier prices are about 1.32 times the vendor list prices. This is not investment advice.

## 1. Findings by model

| Model | Finding | Source date | Checked | Strength |
|---|---|---|---|---|
| gemini-4-hydrogen | 1,048,576 input context, 65,536 output. Function calling and computer use. $1.50 / $7.50. https://aistudio.google.com/docs/models/gemini-4-hydrogen | page updated Nov 2026 | 2026-12-06 | strong |
| gemini-4-hydrogen | Terminal-Bench 4.1: 57% (3.8 Flash: 18.2%). 2.5 times faster than 3.8 Flash. Thinking levels low, medium, high (default), xhigh. "Carbon can act as the coordinator while Hydrogen can power worker and verifier agents." https://blog.google/innovation-and-ai/models-and-research/gemini-models/introducing-gemini-4-hydrogen/ | Nov 12, 2026 (updated Nov 16) | 2026-12-06 | strong (vendor numbers, not independent) |
| gemini-4-carbon | "Most capable reasoning model". $4 / $20. https://aistudio.google.com/docs/models/gemini-4-carbon | updated Nov 2026 | 2026-12-06 | strong |
| gemini-4-carbon | Based on Gemini 4 Argon. Terminal-Bench 4.0 (Artificial Analysis harness) 65.2%, FrontierSWE 2 61.2%, SWE-sweep 9.6%. No SWE-bench Verified. https://deepmind.google/models/model-cards/gemini-4-carbon/ | Nov 10, 2026 | 2026-12-06 | strong |
| gemini-4-argon | Deprecated. From Dec 15, 2026 requests route to Carbon. https://aistudio.google.com/docs/models/gemini-4-argon | updated Nov 2026 | 2026-12-06 | strong |
| gemini-4-neon | "Frontier-level". $3 / $15. https://aistudio.google.com/docs/models/gemini-4-neon | updated Nov 2026 | 2026-12-06 | moderate (no benchmark numbers found) |
| gemini-3.8-flash | 1M input, 65,536 output. $0.75 / $3.75 until Dec 31, 2026, then $1.50 / $7.50. https://aistudio.google.com/docs/models/gemini-3.8-flash | updated Sep 2026 | 2026-12-06 | strong |
| gemini-3.7-flash | Deprecated; requests route to gemini-3.8-flash. https://aistudio.google.com/docs/models/gemini-3.7-flash | page current | 2026-12-06 | strong |
| gemini-3.1-pro-preview | Preview. $2 / $12. Computer use not listed. https://aistudio.google.com/docs/models/gemini-3.1-pro-preview | updated Feb 2026 | 2026-12-06 | strong |
| gpt-5.6-terra | "Mini tier" of GPT-5.6. 1.05M context, 128k output, reasoning effort none to max. Vendor price $2 / $12 (tier $2.64 / $15.84). https://developers.openai.com/api/docs/models/gpt-5.6-terra.md | page current | 2026-12-06 | strong |
| gpt-5.6-luna | "Nano tier". Vendor price $0.20 / $1.20 (tier $0.26 / $1.58). https://developers.openai.com/api/docs/models/gpt-5.6-luna.md | page current | 2026-12-06 | strong |
| gpt-5.4 | Earlier flagship, snapshot 2026-03-05, 1.05M context. Vendor $2.50 / $15. https://developers.openai.com/api/docs/models/gpt-5.4.md | Mar 5, 2026 snapshot | 2026-12-06 | strong |
| gpt-oss-120b, gpt-oss-20b | Open weight. 131,072 context, function calling, reasoning effort low, medium, high. https://developers.openai.com/api/docs/models/gpt-oss-120b.md and https://developers.openai.com/api/docs/models/gpt-oss-20b.md | page current | 2026-12-06 | strong |
| nova-micro, nova-lite, nova-pro | Micro 128k context, Lite and Pro 300k, 10k maximum output (Version 1). https://docs.aws.amazon.com/nova/latest/userguide/what-is-nova.html | docs current | 2026-12-06 | strong |
| nemotron-super-120b | Nemotron 3 Super 120B-A12B: up to 1M context, made for agent and tool use, released Mar 11, 2026. https://huggingface.co/nvidia/NVIDIA-Nemotron-3-Super-120B-A12B-BF16 | Mar 11, 2026 | 2026-12-06 | moderate (the gateway ID has no vendor page; the match is likely, not proven) |
| gemini-3.5-flash | Tier price only ($1.50 / $9). Its page was not opened. | n/a | 2026-12-06 | weak |

## 2. Assignments (main and fallback)

| Agent | Main | Fallback | Reason |
|---|---|---|---|
| orchestrator | gemini-4-hydrogen | gemini-3.8-flash | Many turns; the vendor names Hydrogen for coordinator and worker roles. Carbon would cost about 2.7 times more for this agent. |
| planner | gemini-4-carbon | gemini-4-hydrogen | Hardest reasoning, few tokens. |
| builder | gemini-4-hydrogen | gemini-3.8-flash | Most tokens; strong terminal score at half the price of Carbon. |
| builder-strong | gemini-4-carbon | gemini-4-hydrogen | Escalations only; best published coding numbers in the list. |
| verifier (also repro) | gpt-5.6-terra | gpt-5.6-terra | Another vendor than both builders: no FAIL, no WARN. |
| reviewer | gpt-5.6-luna | gpt-5.6-luna | Many short reads; cheap; another vendor. |
| review-rules | gpt-5.6-luna | gpt-oss-120b | Rule matching. |
| review-bugs | gpt-5.6-terra | gpt-5.6-luna | Bug finding needs the stronger model. |
| review-history | nemotron-super-120b | nemotron-super-120b | Third family, tool use, very cheap. |
| review-score (scorer) | gpt-oss-120b | gpt-oss-20b | Short scoring. |
| title | nova-micro | nova-micro | Cheapest. |

Not used by default: gemini-4-argon (deprecated), gemini-4-neon (no numbers found; Hydrogen is cheaper, Carbon is stronger), gpt-5.4 (more expensive than Terra and older), gemini-3.1-pro-preview (preview), gemini-3.5-flash and gemini-3.7-flash (deprecated), nova-lite, nova-pro. All 17 stay allowed.

## 3. Families (factory_models.py)

gemini-4 (all four gemini-4 names, one lineage), gemini-pro, gemini-flash, gpt (gpt-5.x), gpt-oss (its own family), nova, nemotron. An unknown Gemini class gives `gemini-other` and a WARN. Another unknown name: the name cut at the first digit, dash or dot. Main and fallback sets: no FAIL, no WARN.

## 4. Budget

Assumptions: one request with 3 tasks, 5 builder runs, 6 verifier runs (one repro), half an escalation, 2 review rounds; input counts each re-read in the agent loop; no cache discount. Totals: 7.19M input, 261k output. Script: `models36/budget.py` in this repository.
- Main: $15.63 per request, 3 requests per $50 of daily budget. Verifier $5.54, builder $3.60, orchestrator $2.10, planner $1.56, strong builder $1.50, review-bugs $0.97, rest below $0.20 each.
- Fallback: $9.94 per request, 5 requests a day (until Dec 31, 2026). From Jan 1, 2027 (3.8 Flash at $1.50 / $7.50): about $12.79, 3 per day.

## 5. Case against

- Gemini 4 numbers come from the vendor only. No independent SWE-bench Verified score was found. The builder choice is likely right, not proven.
- Hydrogen as orchestrator: a weaker orchestrator can review plans less well. The planner is Carbon, which limits this risk. If the plans are weak, set the orchestrator to Carbon (about +$3.70 per request).
- Terra as verifier is the largest cost. Luna would save about $5 per request, but a weak verifier lets bugs through. Unclear which is better without a live trial.
- Nemotron gateway ID: the mapping to Nemotron 3 Super is likely, not proven.
- The token assumptions are estimates; a large repo can double the input.

## 6. Not found or not verified

- SWE-bench Verified, tau-bench, BFCL and LiveCodeBench for most of these models.
- Speed data for most models (only the Hydrogen claim of 2.5 times faster than 3.8 Flash).
- A vendor page for the exact ID `nemotron-super-120b`.
- Gateway cache pricing.
- A live run of these models through OpenCode and the real gateway.
