# Research Library

This directory is the compact entry point for research and reverse-engineering evidence.

## Read this first

1. [Adjudicated research summary — 2026-12-04](RESEARCH_SUMMARY_2026-12-04.md) — concise cross-agent conclusions, disagreements, evidence boundaries, and next actions.
2. [Parallel research reconciliation — 2026-12-04](PARALLEL_RESEARCH_RECONCILIATION_2026-12-04.md) — detailed Task A–F adjudication.
3. [CDB 10071800 synthesis](CDB_10071800_RESEARCH_SYNTHESIS.md) — CDB/Coneshell-specific evidence and Phase B gates.

## Original independent reports

The original GPT, Mistral, and Qwen reports are preserved without rewriting in [archive/2026-12-04](archive/2026-12-04/).

| Track | GPT | Mistral | Qwen |
|---|---|---|---|
| A — Story coverage / provenance | [TaskA_GPT.md](archive/2026-12-04/TaskA_GPT.md) | [TaskA_Mistral.md](archive/2026-12-04/TaskA_Mistral.md) | [TaskA_Qwen.txt](archive/2026-12-04/TaskA_Qwen.txt) |
| B — Monster text source | [TaskB_GPT.md](archive/2026-12-04/TaskB_GPT.md) | [TaskB_Mistral.md](archive/2026-12-04/TaskB_Mistral.md) | [TaskB_Qwen.txt](archive/2026-12-04/TaskB_Qwen.txt) |
| C — Certificate transform | [TaskC_GPT.md](archive/2026-12-04/TaskC_GPT.md) | [TaskC_Mistral.md](archive/2026-12-04/TaskC_Mistral.md) | [TaskC_Qwen.txt](archive/2026-12-04/TaskC_Qwen.txt) |
| D — Real CDB replay | [TaskD_GPT.md](archive/2026-12-04/TaskD_GPT.md) | [TaskD_Mistral.md](archive/2026-12-04/TaskD_Mistral.md) | [TaskD_Qwen.txt](archive/2026-12-04/TaskD_Qwen.txt) |
| E — SQL reconciliation | [TaskE_GPT.md](archive/2026-12-04/TaskE_GPT.md) | [TaskE_Mistral.md](archive/2026-12-04/TaskE_Mistral.md) | [TaskE_Qwen.txt](archive/2026-12-04/TaskE_Qwen.txt) |
| F — Secondary CDN text/assets | [TaskF_GPT.md](archive/2026-12-04/TaskF_GPT.md) | [TaskF_Mistral.md](archive/2026-12-04/TaskF_Mistral.md) | [TaskF_Qwen.md](archive/2026-12-04/TaskF_Qwen.md) |

## Evidence handling

- The archive files are source reports. Do not silently edit them to match later conclusions.
- If an adjudication changes, update the summary/reconciliation and retain the original report as historical evidence.
- Preserve each report's limitations. A blocked fetch is not a negative result; synthetic tests are not retail sample tests; a research candidate is not an integrated Kyouka feature.
- Record platform and TruthVersion alongside manifest hashes and pool tokens.
- For current implementation claims, inspect source/tests and current GitHub state. Research documents do not override the implementation status.

## Archive contents

- 18 original reports: six tasks × three agents.
- The curated reconciliation and CDB synthesis remain at this directory's top level for quick access.
