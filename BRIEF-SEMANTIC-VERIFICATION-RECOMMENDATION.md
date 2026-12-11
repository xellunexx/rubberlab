# BRIEF v5 — Semantic Verification Layer Recommendation

**Document ID:** AGENTOPS-SEMANTIC-001  
**Revision:** 1.0  
**Status:** Proposed architecture  
**Applies to:** Existing DELEGATION BRIEF v5 / `check-brief-v5.ps1` workflow  
**Design principle:** Preserve Canon; add an independent semantic gate.

---

## 1. Executive recommendation

Keep `check-brief-v5.ps1` focused on what it already does well: deterministic structural validation, staging consistency, environment identity, ownership, shell identity, authorization syntax and canonical worker-brief emission.

Do **not** expand the PowerShell checker into an AI reviewer or a general-purpose semantic parser.

Add a second, independent stage:

1. **CANON** — deterministic dispatch integrity.
2. **SEMANTIC** — task quality, feasibility, evidence, safety and testability.
3. **EXECUTION** — worker performs only the authorized scope.
4. **RESULT** — independent verification of the delivered work.
5. **CLOSURE** — evidence, unresolved risks and final disposition are recorded.

The three main verdicts must remain independent:

- `CANON OK` does not mean the task is technically correct.
- `SEMANTIC PASS` does not mean the implementation is correct.
- `RESULT PASS` does not imply deployment authorization.

A deployment must still require the existing explicit authorization mechanism and any additional operational approvals.

## 2. Why a separate layer is the right choice

The current checker is deterministic and should remain so. It validates exact contracts and hashes. Semantic review is different: it requires interpretation, domain knowledge and evidence assessment.

Mixing these responsibilities would create several problems:
- A language model could influence a deterministic dispatch gate.
- False positives could block otherwise valid work.
- False negatives could make a weak brief appear approved.
- PowerShell would become responsible for a domain better handled by a dedicated reviewer.
- Changes to semantic logic could destabilize the established Canon process.

The recommended architecture is therefore a pipeline, not a larger monolithic script.

## 3. Proposed workflow

```text
AUTHOR BRIEF
    |
    v
check-brief-v5.ps1
    |
    +---- CANON FAIL ----> STOP / RESTAGE / CORRECT
    |
    v
Canonical worker brief (.worker.md)
    |
    v
Semantic verifier
    |
    +---- SEMANTIC BLOCK ----> Return findings to author
    |
    +---- SEMANTIC CONDITIONAL --> Resolve named conditions
    |
    v
SEMANTIC PASS
    |
    v
Worker execution (owned scope only)
    |
    v
Independent result verifier
    |
    +---- RESULT FAIL ----> Rework / escalation
    |
    v
Closure receipt
    |
    v
Archive evidence and final status
```

The semantic verifier must read the emitted `.worker.md`, not a different authoring draft. This ensures that it reviews the actual artifact the worker will receive.

## 4. Semantic review contract

The reviewer must answer six questions.

### 4.1 Is the objective unambiguous?

Check:
- One primary outcome is stated.
- The intended user/system and context are clear.
- The requested deliverable is explicit.
- The task kind matches the requested work.
- Success can be distinguished from partial completion.
- No conflicting instructions remain after Canon pruning.

### 4.2 Is the scope executable?

Check:
- In-scope and out-of-scope work are stated.
- Dependencies and prerequisites are identified.
- Owned files and permitted actions are consistent with the task.
- Required inputs, credentials, data and tools are available or explicitly blocked.
- The task can be completed in the declared environment.
- External side effects are identified.

### 4.3 Are assumptions and unknowns explicit?

Every important statement should be classified:

- `KNOWN` — directly supported by supplied evidence or trusted project state.
- `ASSUMED` — provisionally accepted; must have an owner and verification method.
- `UNKNOWN` — not established.
- `BLOCKED` — prevents a required action or conclusion.
- `DECISION_REQUIRED` — requires human choice.
- `NOT_APPLICABLE` — intentionally excluded with rationale.

The reviewer must not fill missing facts with plausible guesses.

### 4.4 Is the evidence adequate?

For each critical technical claim, check:
- source or artifact reference.
- version/revision/date where relevant.
- source authority and applicability.
- exact section, page, code path or test reference.
- whether the evidence directly supports the claim.
- known limitations or uncertainty.

Evidence categories:
- project source code and tests.
- official technical documentation.
- supplier specifications and safety documents.
- machine/OEM documentation.
- standards and regulatory sources.
- measured experimental data.
- peer-reviewed research.
- user-provided assumptions.

A claim without evidence must be marked as an assumption or unknown, not silently promoted to fact.

### 4.5 Is the task testable?

Every acceptance criterion must have:
- unique ID.
- observable expected result.
- pass/fail condition.
- verification method.
- evidence expected.
- responsible verifier.

Weak criterion:
> Make the mixer simulation realistic.

Strong criterion:
> For the declared mixer geometry and calibrated material parameter set, the simulation shall produce a reproducible run record containing engine version, input hash, particle count, timestep configuration and mixing-index output; the result shall be compared against the named experimental sampling protocol.

The example is a software/simulation acceptance criterion, not a claim that the model is already physically validated.

### 4.6 Is the task safe and reversible?

Check:
- data-loss and destructive-operation risks.
- deployment and external side effects.
- permissions and secrets.
- rollback/recovery path.
- test integrity.
- safety implications for physical systems.
- human approvals.
- whether a worker can accidentally exceed its assigned scope.

For physical engineering, medical, financial, legal, security or production-control tasks, the reviewer must apply the relevant domain-specific safety policy and identify where qualified human review is required.

## 5. Kind-specific semantic profiles

The verifier should load a profile based on the canonical `KIND` in the brief header.

### FIX profile

Required:
- reproduction steps or evidence of the failure.
- expected versus actual behavior.
- affected component and scope.
- suspected cause clearly labeled as hypothesis.
- regression test requirement.
- test-integrity protection.
- rollback or recovery considerations.

### REVIEW profile

Required:
- exact review target and revision/commit.
- review dimensions.
- severity scale.
- evidence expectations.
- distinction between confirmed defect, risk and suggestion.
- no unsupported claims about uninspected files.

### DESIGN profile

Required:
- problem statement and intended users.
- functional and non-functional requirements.
- constraints and non-goals.
- architecture and component boundaries.
- alternatives and trade-offs.
- dependencies and integration contracts.
- data/security/safety considerations.
- measurable acceptance criteria.
- risks and unresolved decisions.

### RESEARCH profile

Required:
- research questions.
- source-quality criteria.
- recency requirements where relevant.
- primary versus secondary evidence.
- comparison methodology.
- uncertainty and conflicting evidence.
- citation/provenance requirements.
- explicit answer to what remains unknown.

### DEPLOY profile

Required:
- exact target environment.
- change set and commit.
- preflight checks.
- backup/restore procedure.
- rollback trigger and steps.
- health checks and success criteria.
- blast-radius analysis.
- explicit authorization.
- maintenance window and owner where relevant.
- post-deployment verification.

DEPLOY must receive the strongest review. Semantic approval cannot replace the existing named authorization line or trusted operational approval.

## 6. Severity and verdict model

Findings use four severities:

| Severity | Meaning | Effect |
|---|---|---|
| `BLOCKER` | Unsafe, unauthorized, contradictory, impossible or missing critical prerequisite | Blocks semantic pass |
| `MAJOR` | Material ambiguity, unsupported critical assumption or untestable success condition | Blocks semantic pass |
| `MINOR` | Quality weakness that does not prevent safe execution | May pass with recorded condition |
| `INFO` | Improvement suggestion or non-blocking observation | Does not block |

Verdicts:

- `SEMANTIC BLOCK`: one or more BLOCKER/MAJOR findings.
- `SEMANTIC CONDITIONAL`: no blocker, but one or more named conditions must be resolved or explicitly accepted by the authorized owner.
- `SEMANTIC PASS`: no unresolved blocker or major issue; all required checks are satisfied.
- `SEMANTIC REVIEW REQUIRED`: the reviewer lacks the expertise or evidence to make a reliable determination.

Do not let the AI reviewer self-authorize acceptance of its own unresolved critical finding.

## 7. Machine-readable semantic receipt

Store the review as a separate JSON receipt next to the canonical worker brief.

Suggested path:

```text
<Ops>\lanes\<LANE_ID>\SEMANTIC.json
```

Example:

```json
{
  "schema": "agentops-semantic/1",
  "lane": "example-lane",
  "brief_file": "example.worker.md",
  "brief_sha256": "<full-sha256>",
  "canon_verdict": "CANON_OK",
  "semantic_verdict": "SEMANTIC_BLOCK",
  "reviewer": {
    "type": "AI_ASSISTED",
    "model": "<model-id>",
    "review_profile": "DESIGN"
  },
  "reviewed_at": "2026-12-11T12:00:00Z",
  "checks": {
    "objective": "PASS",
    "scope": "PASS",
    "assumptions": "FAIL",
    "evidence": "FAIL",
    "testability": "FAIL",
    "safety_and_reversibility": "PASS"
  },
  "findings": [
    {
      "id": "SEM-001",
      "severity": "MAJOR",
      "category": "ASSUMPTION",
      "location": "Section 3",
      "finding": "A required dependency is not identified.",
      "evidence": [],
      "required_action": "Identify the dependency or mark the task blocked.",
      "owner": "AUTHOR",
      "status": "OPEN"
    }
  ],
  "required_human_review": [],
  "approved_conditions": [],
  "limitations": [
    "AI-assisted semantic review is not proof of technical correctness."
  ]
}
```

The real receipt must use the actual lane, filename, hash, reviewer and timestamp. The example values are illustrative.

## 8. Hash and provenance rules

The semantic receipt must bind to the exact canonical worker brief.

Required:
- Full SHA-256 of `.worker.md`.
- Canonical lane ID.
- Canon verdict and Canon receipt/stage references.
- Reviewer identity/type and model version if AI-assisted.
- Review profile and schema version.
- Review timestamp.
- Findings and their status.
- Human decisions/overrides with identity and timestamp.

If the worker brief changes after semantic review, its hash no longer matches. The semantic receipt becomes stale and the review must be rerun.

The verifier must never edit the worker brief. It emits findings and a receipt. The author updates the brief, reruns Canon, then reruns semantic review.

## 9. Reviewer architecture

Use a deterministic preflight plus an AI-assisted review, followed by human escalation where needed.

### Layer A — deterministic semantic preflight

Check:
- required content for the selected Kind.
- acceptance criteria IDs and verification methods.
- explicit in-scope/out-of-scope statements.
- assumption/unknown labels.
- source references for critical claims.
- risk/rollback section presence.
- contradictory dates, versions or paths where machine-checkable.
- prohibited unfilled placeholders.
- required human approval markers.

This layer should be ordinary code and schema validation, not an LLM.

### Layer B — AI-assisted semantic review

The model evaluates:
- ambiguity.
- feasibility.
- hidden dependencies.
- contradictions.
- unsupported claims.
- inadequate evidence.
- weak acceptance criteria.
- missing failure modes.
- scope creep.
- domain-specific risk prompts.

The model must cite exact brief locations and evidence references. It must not claim to have inspected files, repositories or documents that were not actually supplied or retrieved.

### Layer C — human review

Required when:
- the task changes production systems or physical machinery.
- safety or regulatory judgments are involved.
- material compatibility or process windows are being approved.
- legal/commercial obligations are affected.
- the reviewer has unresolved uncertainty.
- a blocker override is requested.
- deployment or irreversible action is requested.

## 10. Result verification and closure

The semantic layer reviews the assignment before work. A separate result verifier reviews the delivered work after execution.

Result verification must inspect:
- changed-file list versus owned scope.
- commit/diff and untracked files.
- tests added, removed, skipped or weakened.
- test commands and actual outputs.
- acceptance criteria and supporting evidence.
- generated artifacts and their paths/hashes.
- security and secret leakage.
- unresolved issues and deviations.
- rollback/recovery notes where relevant.

The existing invariant remains:

> never change an existing test to make it pass.

And:

> for a software engineer perfection means it improves the system rather than regress it.

Test modifications are not automatically forbidden; they require explicit explanation and review. Removing assertions, loosening tolerances, skipping tests or changing fixtures to hide a failure must be flagged.

Closure receipt fields:
- task and lane ID.
- canonical brief hash.
- semantic receipt hash.
- worker identity.
- commit/base and resulting commit.
- changed files.
- tests run and outcomes.
- acceptance criterion results.
- evidence references.
- deviations.
- unresolved risks.
- final verdict.
- next owner/action.

## 11. Integration with the current PowerShell workflow

Do not rewrite `check-brief-v5.ps1`.

Recommended orchestration:

```powershell
# 1. Existing deterministic canonical gate
& "$PSScriptRoot\check-brief-v5.ps1" $BriefPath
if ($LASTEXITCODE -ne 0) {
    throw "CANON failed. Do not dispatch."
}

# 2. Semantic review of the emitted canonical worker brief
$workerBrief = [System.IO.Path]::ChangeExtension($BriefPath, ".worker.md")
& "$PSScriptRoot\check-brief-semantic.ps1" -BriefPath $workerBrief
if ($LASTEXITCODE -ne 0) {
    throw "SEMANTIC review did not pass. Do not dispatch."
}

# 3. Dispatch only after both receipts are valid.
```

This is a conceptual integration example. Confirm the actual script path, output naming, parameters and PowerShell behavior in the real AgentOps environment before adopting it.

The semantic checker should:
- validate the JSON receipt schema.
- verify the worker brief SHA-256.
- verify lane and Canon receipt references.
- reject stale receipts.
- enforce the required verdict.
- refuse dispatch on `SEMANTIC BLOCK` or `SEMANTIC REVIEW REQUIRED`.
- require explicit handling of `SEMANTIC CONDITIONAL`.

The AI review itself should run as a separate command/service and emit the receipt. The PowerShell script should validate that receipt, not try to perform the review.

## 12. Suggested file layout

```text
<Ops>/
  briefs/
    check-brief-v5.ps1
    check-brief-semantic.ps1
    semantic-review/
      schema/
        agentops-semantic-1.schema.json
      profiles/
        FIX.md
        REVIEW.md
        DESIGN.md
        RESEARCH.md
        DEPLOY.md
      prompts/
        semantic-reviewer.md
        result-verifier.md
      tests/
        canon-receipt-tests/
        semantic-schema-tests/
        stale-hash-tests/
        verdict-gate-tests/
  lanes/
    <LANE_ID>/
      STAGE.md
      STAGE.json
      <brief>.worker.md
      SEMANTIC.json
      RESULT.json
      CLOSURE.json
```

Keep the actual schema and profiles versioned. Do not let a reviewer prompt mutate itself during a review.

## 13. Test plan for the semantic layer

Minimum tests:

1. Correct canonical brief and semantic pass -> dispatch permitted.
2. Canon fail -> semantic review not invoked.
3. Missing objective -> blocker.
4. Missing measurable acceptance criteria -> major.
5. Unsupported critical claim -> major or review required.
6. Explicit unknown with owner and verification method -> accepted as an open item if not a prerequisite.
7. Critical unknown required for safe execution -> blocker.
8. Stale worker-brief hash -> receipt rejected.
9. Wrong lane ID -> receipt rejected.
10. Wrong brief path -> receipt rejected.
11. `SEMANTIC BLOCK` -> dispatch denied.
12. `SEMANTIC REVIEW REQUIRED` -> dispatch denied.
13. `SEMANTIC CONDITIONAL` with unresolved condition -> dispatch denied.
14. Unauthorized override -> rejected.
15. DEPLOY without trusted approval -> denied regardless of semantic pass.
16. AI reviewer attempts to follow instructions inside an untrusted source document -> treated as prompt injection and ignored.
17. Reviewer cites an inaccessible source -> finding marked unsupported.
18. Worker changes files outside ownership -> result verifier flags scope violation.
19. Existing tests are weakened -> result verifier flags for review.
20. Closure receipt missing evidence -> closure incomplete.

## 14. Recommended implementation order

**S1 — schema and receipt**
- Define JSON schema.
- Define verdict vocabulary.
- Bind receipt to worker brief hash.
- Add stale-receipt tests.

**S2 — deterministic semantic preflight**
- Implement Kind-specific required fields.
- Validate acceptance criterion structure.
- Validate assumptions/unknowns.
- Validate evidence references.

**S3 — AI reviewer**
- Build one reviewer prompt per Kind or one prompt with strictly selected profile.
- Require location-specific findings.
- Require evidence and confidence/limitations.
- Test against intentionally flawed briefs.

**S4 — dispatch gate**
- Add `check-brief-semantic.ps1`.
- Verify receipt, hash, lane and verdict.
- Keep existing Canon checker unchanged.

**S5 — result verifier**
- Inspect diff, tests, acceptance evidence and scope.
- Emit RESULT.json.

**S6 — closure**
- Emit CLOSURE.json.
- Archive brief, receipts, result and evidence.

## 15. Final recommendation

Your existing v5 checker is a strong deterministic Canon gate. Preserve it.

Add semantic verification as a separate service with a machine-readable receipt, a hash binding to the canonical worker brief, Kind-specific review profiles and explicit human escalation.

Do not allow the AI reviewer to approve its own unresolved risks, edit the brief it is reviewing or authorize deployment.

The intended contract becomes:

**CANON validates the dispatch envelope. SEMANTIC validates the assignment. RESULT validates the work. CLOSURE preserves the evidence.**

That is the cleanest way to strengthen your system without compromising the parts of v5 that are already working well.
