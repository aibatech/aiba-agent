# E1/L1 implementation and evidence

Implementation: `9d7412f6c9232d40727b897908c450f8d8ed0890` on
`codex/production-readiness`. E1 and general L1 acceptance are **not certified**.
The existing planning report is BLOCKED, not a measured failure or a passing run.

Verified defects repaired:

- Skill accounting counted `ok` without independent verification as success.
  A reproduced unobserved extension effect was credited once before this change;
  it now records zero verified successes and one unknown outcome. Legacy rows
  without sufficient verification evidence remain retained and labeled unknown.
- Trusted read-only observations were usable for task completion but could be
  rejected as learning evidence because the raw `verified` field was absent.
  Learning now uses the existing common completion-evidence rules and refuses
  cohorts with unresolved journal effects.
- Stored owner feedback was not consulted on subsequent requests. The engine now
  reads a bounded, owner-scoped view of existing task feedback/journal data for an
  explicitly named workflow. It uses successes, failures, unknown effects and the
  latest nonempty owner correction. Three recent accepted verified traces can
  recommend a consistent tool sequence; a later correction immediately fences
  that recommendation. Current tool availability is checked. No past arguments,
  permission grants or executable skills are inferred or automatically installed.
  Current requests follow the advisory evidence in message order.

Existing matched project-note cases demonstrated **0/3 before consultation and
3/3 after owner correction** using a scripted selector and actual runtime, files,
approval gates and journals. This isolates feedback propagation; it is not a
real-model quality result. Existing nine-outcome/three-intent learning tests still
pass. Restart, correction invalidation, cross-owner/intent exclusion, bounded
context and erasure regressions pass. Focused validation: **66 tests and 6
subtests passed**, plus the final message-order follow-up's seven tests. Project
Pyright reported zero errors/warnings; the existing secret scan passed.

The original planning and learning corpora/thresholds are unchanged. The planning
harness now retains plan states, action outcome metadata, model-call counts,
provider error classes, exact commit and timestamp. It stops after a provider
interface failure instead of spending calls on the remaining cases or implying
a model planning-quality score. No E1 plan-generation prompt or execution-control
logic was tuned without a real observed model failure.

## Required real-model continuation

No supported provider keys are present in this execution environment. The GitHub
repository's named OpenAI/Anthropic/OpenRouter secret lookup returned no entries;
the live-provider-certification environment lookup returned HTTP 404 (missing or
inaccessible, not proof about all organizational secrets). No local model API was
running. The installed `lms` CLI points to a missing LM Studio application. Plugin
discovery did not provide an authorized inference endpoint. No live inference or
paid evaluation was run, and no scripted result was relabeled as real.

Owner input needed: an authorized provider and exact model identifier, spending
cap and existing secret-manager/CI reference, or an approved running local endpoint
and model. Use OPENAI_API_KEY or ANTHROPIC_API_KEY through the environment/secret
manager, never chat. The existing planning-acceptance.yml uses the protected
live-provider-certification environment and explicit provider/model inputs.
Locally, run the existing evaluate_planning.py with those approved inputs; its
local-mlx option supports a loopback OpenAI-compatible endpoint and explicit port.

Next: run the unchanged three-case planning corpus once with that connection,
inspect real plan/action/artifact failures, then make only demonstrated runtime
repairs and repeat after meaningful changes. General adaptive quality needs that
real-model evidence as well; the bounded advisory implementation does not close
all broader L1 requirements by itself. Existing authorization, replay fences,
owner review and production HOLD remain enforced.

Existing [Production Gate 48562780399](https://github.com/aibatech/aiba-agent/actions/runs/48562780399)
passed all 14 jobs on exact implementation 9d7412f.
[MCP 48562780543](https://github.com/aibatech/aiba-agent/actions/runs/48562780543)
passed. Concise evidence is retained in docs/certification/e1-l1-9d7412f/evidence.json.
These CI results do not constitute the pending real-model evaluation.
