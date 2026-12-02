# Campaign H — interactive research studio

Single-user, local-first workspace. Reviewers are **self-reported labels**, not authenticated independent people. Two different labels must vote and a third label adjudicates. Both abstract and full-text stages require explicit adjudication; a changed vote invalidates that stage's prior adjudication. Legacy direct screening remains available only before structured review starts.

The browser is loopback-only, server-rendered, and dependency-free. Writes require POST, an unpredictable per-process form token, an exact same-origin header, and strict form size and action allowlists. No arbitrary filesystem or network endpoints. Discovery explicitly contacts selected providers; imported text is not sent to providers.

Structured extraction stores a human-entered interpretation and exact source span separately; it does not establish semantic entailment. Bias domains are user-defined and judgments are not a validated risk-of-bias instrument. Flow metrics count retrieved records, unique work IDs, additional candidates and stage outcomes; they are PRISMA-oriented, not certified PRISMA compliance or unique-study counts.

Schema v3 adds tables without replacing the existing core. Previous projects remain readable and legacy decisions remain identifiable. Export includes review history and flow counts. Live multi-person review, authenticated users, inter-rater statistics, validated domain instruments, and advanced analysis notebooks remain future work.
