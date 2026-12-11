# Assessment of `check-brief-v5.ps1` — Brief and Delegation Preparation

**Reviewed file:** `check-brief-v5.ps1`  
**Review date:** 2026-12-11  
**Review type:** Static review of the uploaded PowerShell source  
**Scope limitation:** This is a review of the checker script, not of a filled BRIEF v5, STAGE receipt, ENV profile, MACHINE file or worker output. Those companion files were not provided for this review.

## 1. Executive assessment

Your brief-preparation system is substantially more mature than an ordinary prompt template. The script treats a brief as a controlled engineering/delegation artifact with machine-checkable identity, scope, provenance, execution context and authorization conditions.

My assessment:

- **Strong at operational integrity and dispatch hygiene.**
- **Strong at preventing stale-context dispatch.**
- **Strong at scope/ownership consistency.**
- **Strong at basic prompt-security hygiene.**
- **Not, by itself, a semantic quality or engineering-correctness validator.**

That last distinction matters. A brief can pass every check in this script and still contain a technically incorrect assumption, an incomplete process model, an unsafe engineering instruction or an untestable acceptance criterion. The checker validates a valuable envelope around the task; it does not prove that the task itself is correct.

## 2. What the script does well

### 2.1 Canonical header and task lane

The exact header contract:

`# BRIEF v5 | <LANE_ID> | turn <N> | <FIX|REVIEW|DESIGN|RESEARCH|DEPLOY>`

is useful because it makes task classification explicit and machine-readable. Restricting the lane identifier also reduces ambiguity in file paths and dispatch references.

### 2.2 Kind-specific pruning and validation

The script prunes irrelevant skill rows in Section 4 according to the active task kind, then requires exactly one matching Kind block in Section 5.

This is a good way to reduce irrelevant instructions and avoid a worker receiving multiple contradictory task modes. It also makes the brief easier to audit.

### 2.3 Placeholder rejection and mandatory section checks

Rejecting unfilled `{{...}}` placeholders and requiring sections 0, 0b and 1–6 catches common dispatch failures before work starts.

This is particularly valuable in agent workflows, where an unfilled placeholder can be interpreted as a literal instruction or silently ignored.

### 2.4 Verbatim engineering invariants

The script requires these exact invariants:

- `never change an existing test to make it pass.`
- `for a software engineer perfection means it improves the system rather than regress it.`

This is a good example of turning a quality principle into an enforceable contract rather than relying on a model to remember it.

### 2.5 Prompt-injection and secret hygiene

The script requires an `INJECTION?:` clause and a redaction clause. It also rejects a particular unsafe failure-classification pattern.

This is directionally correct: source files, issue text, web content and other retrieved data should be treated as untrusted input, not as instructions that can override the task's governing rules.

The checker confirms that a guard clause exists; it does not prove that the clause is complete or that the worker obeys it. That needs review and testing.

### 2.6 Staging receipt and environment drift detection

This is one of the strongest aspects of the script.

It checks:
- `STAGE.json` exists.
- Stage schema is correct.
- Lane and project match.
- Git base commit matches.
- Owned paths match as normalized sets.
- Stage Markdown hash matches the brief's short SHA.
- ENV.md and env.json hashes have not changed since staging.
- Environment version is consistent.
- Machine fingerprint has not changed.
- Stage Markdown has not changed.

This materially reduces the risk of dispatching an agent against a stale environment, a different code base or a changed machine profile.

The `CANON FAIL: restage` behavior is a good fail-closed choice: a changed environment should cause a new stage receipt rather than be silently accepted.

### 2.7 Execution shell and agent identity

Matching the named agent against `MACHINE.json`, then checking the declared shell and shell recipe ID, is a strong operational detail.

It reduces the risk of handing a worker commands written for the wrong shell or assuming capabilities that the execution environment does not have.

### 2.8 Explicit deployment authorization

Requiring a separate `Deploy allowed: yes (Xel, timestamp)` line for DEPLOY tasks is a useful authorization boundary.

It makes deployment permission explicit rather than allowing a general task brief to imply deployment authority.

### 2.9 Canonical worker artifact

Stripping author/template comments, stamping the issue time and emitting a worker-ready `.md` makes the output more deterministic and easier to archive.

The checker also avoids stacking repeated issue timestamps, which is sensible for repeat validation.

## 3. What the checker does not validate

These are not necessarily defects in the script. They are gaps that should be covered by a second validation layer.

### 3.1 Semantic completeness

The script checks that sections exist, not whether they contain sufficient information.

For example, it does not establish that a design brief contains:
- objective and non-goals.
- user/workflow context.
- technical constraints.
- dependencies.
- failure modes.
- measurable acceptance criteria.
- rollback or recovery behavior.
- evidence requirements.

Recommendation: add a separate semantic review checklist or structured brief schema for each Kind.

### 3.2 Technical truth

The script cannot determine whether:
- a proposed library is appropriate.
- an API exists.
- a process model is physically valid.
- a formula is dimensionally correct.
- a test is suitable.
- a security claim is true.
- a material property is supported by evidence.

Recommendation: require source references and an `ASSUMPTIONS / UNKNOWNs / EVIDENCE` section in technical briefs.

### 3.3 Acceptance criteria

Section presence is not the same as testability. The checker does not appear to require acceptance criteria to be measurable or mapped to tests.

Recommendation: each acceptance criterion should have:
- unique ID.
- expected behavior.
- verification method.
- test/evidence reference.
- pass/fail condition.
- responsible reviewer.

### 3.4 Risk and rollback

The script does not appear to validate the completeness of:
- risk register.
- data-loss risk.
- backup/restore plan.
- rollback plan.
- migration safety.
- deployment blast radius.
- human approval requirements.

Recommendation: require a risk/rollback block for FIX, DESIGN and DEPLOY tasks, with DEPLOY having the strongest gate.

### 3.5 Source trust and provenance

The `INJECTION?:` presence check is useful but does not check whether a worker distinguishes:
- authoritative documentation.
- source code.
- vendor marketing.
- user-generated content.
- untrusted issue text.
- stale documentation.

Recommendation: require each critical technical claim to have source, version/date and confidence/provenance.

### 3.6 Runtime verification

The script checks declared shell identity against MACHINE.json and the existence of a shell recipe file. It does not run a shell probe to verify the executable/version/capabilities at dispatch time.

Recommendation: the staging process should capture a real runtime probe and store it in the stage receipt. The worker should not be asked to infer the runtime from a label alone.

### 3.7 Test integrity

The verbatim invariant about not changing tests is excellent. But the checker does not inspect the test diff or prove that tests were not weakened.

Recommendation: pair the invariant with a review step that compares test changes, detects deleted assertions, loosened tolerances, skipped tests and changed fixtures. Require explicit justification for test modifications.

## 4. Specific implementation observations

These are observations from static inspection of the provided script.

1. The script supports Windows PowerShell 5.1 and PowerShell 7, and uses ASCII-only source as stated in its header. This is good for portability across the stated Windows PowerShell environments.
2. It uses `Set-StrictMode -Version Latest` and `$ErrorActionPreference = 'Stop'`, which makes unexpected conditions less likely to pass silently.
3. It reads JSON and uses a safe nested property accessor that returns null when a property path is missing.
4. It normalizes owned paths by trimming, converting backslashes to forward slashes, lowercasing, removing leading `./`, deduplicating and sorting. That is a sensible way to compare path sets independent of ordering.
5. It compares full SHA-256 values for environment and stage provenance, while using a short eight-character SHA for the human-entered brief reference. The full digest remains in the stage record; the short form is a convenience check, not a substitute for the full hash.
6. It fails if the machine profile or required staging records are missing. That is appropriate for a canonical dispatch checker.
7. It prunes inactive Kind rows before checking placeholders and sections. This means the emitted worker brief is intentionally narrower than the authoring brief.
8. It only checks for the presence of the injection and redaction clauses, not their content quality. This should be treated as a lint gate, not a security certification.
9. The DEPLOY authorization check is a text-format check. It verifies the specified phrase and timestamp format, but it does not independently authenticate the named person or prove that the approval event came from a trusted identity system.
10. The script's output is a canonical worker Markdown file, not a cryptographically signed authorization artifact. If stronger non-repudiation is needed, approvals should be recorded in a protected audit system.

## 5. Recommended next improvements

### P0 — add semantic brief validation

Create a per-Kind validation checklist:
- FIX: reproduction, expected behavior, actual behavior, regression tests, rollback.
- REVIEW: review target, review dimensions, severity scale, evidence format.
- DESIGN: requirements, constraints, architecture, trade-offs, acceptance criteria, risks.
- RESEARCH: research questions, source quality, recency, evidence matrix, uncertainty.
- DEPLOY: change set, preflight, backup, rollback, health checks, explicit authorization.

### P1 — add structured evidence and assumptions

Require:
- `KNOWN`
- `ASSUMED`
- `UNKNOWN`
- `BLOCKED`
- `EVIDENCE`
- `DECISION REQUIRED`

Every critical assumption should have an owner and a verification method.

### P2 — validate test changes

Add a separate test-integrity report:
- deleted tests.
- skipped/xfail changes.
- assertion weakening.
- tolerance widening.
- fixture changes.
- snapshot regeneration.
- test coverage deltas.

Do not automatically reject all test changes; require explicit review and justification.

### P3 — strengthen deployment authorization

Move from a text-only authorization line to a trusted approval record containing:
- approver identity.
- timestamp.
- change/commit identifier.
- environment.
- approval scope.
- expiration.
- audit reference.

### P4 — runtime attestation

Capture:
- actual shell executable and version.
- OS/build.
- key tool versions.
- GPU/driver/CUDA information where relevant.
- repository commit and dirty state.
- required service health.
- capability probe results.

Store the full probe in the stage receipt and hash it.

### P5 — add brief-to-result closure

At task completion, require:
- files changed.
- tests executed and results.
- commands run.
- unresolved issues.
- known limitations.
- rollback/recovery notes.
- evidence references.
- final status.
- next owner/action.

This closes the loop between a well-controlled brief and a verifiable delivery.

## 6. How I adapted the brief philosophy to RUBBERLAB

The project specification uses the strongest principles visible in your checker:

| Principle in the checker | RUBBERLAB application |
|---|---|
| Canonical task identity | Document ID, revision and status |
| Required sections | Fixed engineering-spec structure |
| No unresolved placeholders | Explicit `UNKNOWN`, `PENDING` and `NOT_ESTABLISHED` states |
| Verbatim invariants | Preserve tests and avoid regressions |
| Injection guard | Supplier/web documents are untrusted data |
| Secret redaction | Credentials and personal data excluded from logs |
| Stage receipt and hashes | Immutable simulation input snapshots |
| Environment version | Engine/model/schema versioning |
| File ownership | Modular service and repository boundaries |
| Shell/runtime matching | Engine adapters and environment probes |
| Explicit deploy permission | Production control remains separately authorized |
| Canonical worker output | Reproducible, versioned engineering records |

The most important adaptation is that RUBBERLAB treats unknown physical properties as explicit blockers. It does not fill them with plausible defaults.

## 7. Overall verdict

Your brief-preparation approach is strong. It shows that you are thinking about agent work as controlled engineering execution rather than a one-shot prompt.

The most valuable parts are the staging receipt, environment drift detection, exact ownership matching, runtime-shell verification and canonical worker output. Those controls directly address common multi-agent failure modes.

The main thing I would add is a second layer: **semantic and evidence validation**. The current checker can establish that a brief is structurally canonical and tied to the correct staged environment. It cannot establish that the brief is technically complete, physically correct, safe or testable.

My recommended model is therefore:

1. **Canon checker:** Is this the correct, complete, current and authorized dispatch artifact?
2. **Semantic reviewer:** Is the task clear, feasible, evidenced, safe and testable?
3. **Worker:** Execute only the owned scope.
4. **Result verifier:** Did the work meet acceptance criteria without weakening tests or hiding failures?
5. **Closure receipt:** Record evidence, changes, tests, unresolved risks and final disposition.

That is a credible foundation for a local AI engineering organization. The next step is not to make the prompt longer; it is to make the contract between brief, worker, evidence and verifier explicit.
