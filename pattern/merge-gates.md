# Merge gates

> A merge gate answers one question: may this contract's result enter the shared state? The answer
> depends on what the contract spent and on whether the evidence holds up.

## Two lanes

| | `human_review_required: false` | `human_review_required: true` |
| :-- | :-- | :-- |
| When | the contract spends only cheap, repeatable resources | it spends something irreplaceable (public state, money, human time) or changes the workspace's rules |
| Gate | `hive-check all` passes | `hive-check all` passes AND a human approved |
| Human minutes | 0 | a few, spent on decisions, not on reading |
| Agent action after approval | merge | merge (the human is not asked to press the button) |

A flagged contract without recorded approval waits. The agent asks one question, with options, in chat.
A close-out rejected by a reviewer returns to the executor; repeated rejection is a signal to bring the
contract to the human.

## Limits: the gate is a convention

Nothing in the validator proves that a human approved. `--human-ok` is a flag any process can pass, a `human:`
actor in a `verified` event is a string any writer can type, and `journal/decisions/` is not read by any check. What
the tools do enforce is the shape: a flagged contract cannot be claimed without `--human-ok`, and cannot be completed
without a brief. Who is allowed to run an agent, and with which flag, is a matter of how you operate the workspace.

## What blocks a merge, whatever the lane

- The close-out block is absent.
- Any row has `verified: false`.
- A citation does not resolve.
- `hive-check all` fails on anything else.

## What does not block a merge

The verdict. `FALSIFIED` and `TRUNCATED` close-outs with verified evidence merge. A refuted hypothesis is
a result; hiding it would be the failure.

## The brief: "What to decide in 5 minutes"

A flagged contract needs `reviews/<contract-id>.md` containing a section with this heading:

1. **3 to 5 numbered decision points**, each phrased as a choice the human must make ("A or B?"), not as
   a summary of what was done.
2. **A `can skip` note on every point**, naming what the human does NOT need to read for that decision.
3. **One global skip-list line** after the last point: the mechanical or already-verified artifacts.

`hive-check brief <file>` checks that this shape is present and non-empty. It cannot check that a point
is a real choice rather than a summary; that stays with the reviewer. Template:
`pattern/templates/review-brief.md`.

## Why the brief exists (hypothesis)

An approval gate that does not require understanding is a checkpoint, not oversight. Research on
automation bias and rubber-stamp review suggests that humans approve agent output at high rates without
engaging, and that adding explanations can raise approval without raising correctness. The brief is a
cheap forcing function: it makes the author of the contract do the work of finding the decisions.
Whether it actually changes the quality of human review in this pattern is **not measured here**.
See `research/2026-12-11-human-oversight-comprehension-gap/` for sources, and the roadmap in the README for
the missing pieces (a counterfactual in each decision, approval-rate metrics, a fresh approver).
