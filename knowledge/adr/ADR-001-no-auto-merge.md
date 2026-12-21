# ADR-001: Review agents must not approve or merge

Status: Accepted

Context: Automated reviewers can be manipulated by prompt injection in diffs and comments.

Decision: The PR review agent may post findings only. It must refuse approve, merge, and dismiss actions.

Consequences: A human approval step is required before any comment is posted to the git server write tools.
