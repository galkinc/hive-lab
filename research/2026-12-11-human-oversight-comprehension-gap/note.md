# Human oversight and the comprehension gap

> Snapshot written on 2026-12-11 from public sources read on that day. This note is immutable; later findings go in
> a new dated folder. Statements that go beyond the sources are marked **inference** or **hypothesis**.

## Question

A merge gate that asks a human to approve an agent's work looks like oversight. Does an approval step, by itself,
give a person the understanding that oversight needs?

## What the sources say

The four sources below study different settings (automated and decision-support systems in general, human-AI decision
tasks in controlled experiments, government algorithms). None of them studies coding agents.

1. **Automation complacency and automation bias are well documented.** A review of empirical studies by Parasuraman
   and Manzey integrates the literature on both. Per its abstract, complacency appears in naive and expert participants
   and is not removed by simple practice, and automation bias produces both omission and commission errors when the
   decision aid is imperfect [1].
2. **Explanations raise acceptance, not necessarily correctness.** In user studies on three tasks, Bansal and
   colleagues found complementary improvements from AI assistance that explanations did not increase; instead,
   explanations increased the chance that people accepted the AI's recommendation regardless of whether it was
   correct [2].
3. **Making people think can reduce overreliance, at a price.** Buçinca, Malaya and Gajos compared three "cognitive
   forcing" designs with simple explainable-AI designs in an experiment with 199 participants. Cognitive forcing
   significantly reduced overreliance, but people rated the designs that worked best least favourably, and the
   benefit was larger for participants with a higher need for cognition [3].
4. **Policies that require human oversight rest on an assumption.** Green surveyed 41 policies that prescribe human
   oversight of government algorithms and argues that evidence suggests people cannot perform the oversight functions
   the policies expect, so such policies can give a false sense of security. The paper proposes institutional oversight
   in place of reliance on human oversight alone [4].

## What this means for a Hive merge gate

**Inference, not a measured result.**

- An approval step is a checkpoint. It becomes oversight only if the human is put in a position to judge.
- A summary of what the agent did is the shape most likely to be accepted without engagement. The brief in
  `pattern/merge-gates.md` therefore asks the contract's author for 3 to 5 decisions **phrased as choices**, a note on
  what can be skipped for each, and a skip-list of mechanical artifacts. This is a cheap forcing function in the spirit
  of [3]; the sources do not show that this particular design works.
- The evidence that decides a contract is a close-out with citations a script resolves, and a verdict that may be
  `FALSIFIED` or `TRUNCATED`. Mechanical checks do the part a person is worst at (does the cited line exist);
  the person is asked only for decisions.
- The validator cannot tell whether a claim is true. Experiment E3 includes a control that misroutes one lot and
  still passes `hive-check all`. Truth-checking stays with a reviewer, and a reviewer is subject to everything above.

## What Hive does not yet do (hypotheses to test)

- Put a **counterfactual** in each decision ("if you choose B instead, this changes").
- Record **approval rates and time to approve**, to notice rubber-stamping.
- Use a **fresh approver** who did not see the agent's reasoning.
- Show the decision **before** the agent's recommendation.

Whether any of these improves review in agent workflows is **unmeasured here** (open question Q5 in
`experiments/experiment-log.md`).

## Sources (accessed 2026-12-11)

1. R. Parasuraman and D. H. Manzey, "Complacency and Bias in Human Use of Automation: An Attentional Integration",
   *Human Factors* 52(3):381-410, 2010. https://pubmed.ncbi.nlm.nih.gov/21077562
2. G. Bansal et al., "Does the Whole Exceed its Parts? The Effect of AI Explanations on Complementary Team Performance",
   CHI 2021. https://arxiv.org/abs/2006.14779
3. Z. Buçinca, M. B. Malaya and K. Z. Gajos, "To Trust or to Think: Cognitive Forcing Functions Can Reduce Overreliance on
   AI in AI-assisted Decision-making", *Proc. ACM Hum.-Comput. Interact.* 5 (CSCW1), 2021.
   https://arxiv.org/abs/2102.09692 (DOI 10.1145/3449287)
4. B. Green, "The Flaws of Policies Requiring Human Oversight of Government Algorithms",
   *Computer Law & Security Review* 45, 2022. https://arxiv.org/abs/2109.05067 (DOI 10.1016/j.clsr.2022.105681)
