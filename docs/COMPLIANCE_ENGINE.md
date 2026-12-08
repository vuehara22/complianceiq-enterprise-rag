# Compliance intelligence engine

Aster Vale Cloud is a fictional B2B SaaS company. The synthetic control framework covers ten domains and includes intentional gaps, incomplete approvals, expiring evidence records, an overdue policy, conflicting requirements, a superseded policy, and instruction-like text in an untrusted attachment. The framework is an educational example authored for ComplianceIQ.

## Assessment scope

Callers select the authorized documents before invoking the deterministic engine. At the assessment date, the engine considers active and effective documents. It links artifacts through the trusted `evidence_type` field, checks approval, owner, validity, and review dates, and records each unsatisfied evidence requirement. The evidence type records the claimed artifact category. These checks do not establish that an underlying operational activity occurred.

| Control status | Rule |
| --- | --- |
| Evidence Available | Each required evidence type has an eligible artifact and the control has an owner. |
| Partial Evidence | At least one required type has an eligible artifact, with other requirements outstanding. |
| Evidence Missing | None of the required types has a candidate artifact. |
| Review Required | Candidates exist with unusable evidence and no fully supported requirement, or a fully supported control lacks an owner. |
| Not Applicable | The catalog defines an explicit exclusion and its rationale. |

An observed evidence gap concerns the selected documents. A potential concern requires qualified review, such as a policy contradiction, an overdue policy review, or suspicious attachment content. The optional coverage percentage is fully supported controls divided by applicable controls, multiplied by 100.

## Deterministic workflow

Each stage runs after the prior stage and emits a duration and a summary based on observed inputs or outputs. The application persists eligible findings as human review requests using stable finding identifiers.

```mermaid
flowchart LR
    A[Authorized document IDs] --> B[Select effective records]
    B --> C[Index structured evidence types]
    C --> D[Evaluate mandatory requirements]
    D --> E[Compare grounded policy assertions]
    E --> F[Prioritize findings by severity]
    F --> G[Return findings for human review]
    G --> H[Generate a scoped preparation report]
```

## Policy consistency

The fixture manifest stores typed policy assertions with a requirement key, normalized scope, comparison operator, approved source excerpt, and source document. Engine comparison requires both records to be effective on the assessment date and the excerpts to appear in extracted source chunks. Exact values conflict when they differ. Numeric upper and lower bounds conflict when their intersection is empty. Jurisdictions, roles, environments, and departments must be encoded in scope. Equivalent scope wording should be normalized during governance review. The engine does not infer requirements from arbitrary uploaded text.

The sample corpus deliberately disagrees on US customer data retention and production downtime approval thresholds. Its EU retention rule and historical access policy are outside the relevant scope or effective date.

## Review lifecycle

A reviewer can record a decision, reason, owner, and due date. A remediation decision requires an owner and due date. The transition function returns a new record with appended decision history. The API is responsible for write authorization and persistence.

```mermaid
stateDiagram-v2
    [*] --> Open
    Open --> InReview
    Open --> Confirmed
    Open --> Rejected
    Open --> RemediationRequired
    InReview --> Confirmed
    InReview --> Rejected
    InReview --> RemediationRequired
    Confirmed --> RemediationRequired
    Confirmed --> Resolved
    RemediationRequired --> InReview
    RemediationRequired --> Resolved
    Resolved --> InReview
    Rejected --> InReview
```

## Customer framework mapping

Qualified governance staff would define the assessment boundary, identify applicable obligations and contractual commitments, and map each control to those requirements. A control owner would approve the evidence rubric, operating window, sampling method, exclusions, and review cadence. Human approval should cover scope changes, exceptions, and evidence reuse. The report supports internal audit preparation and records its assumptions and limits.


## Executable workflow

When `requirements-workflow.txt` is installed, the guided REST assessment invokes the typed deterministic nodes through LangGraph. The graph skips risk sorting when zero findings are present and is bounded to ten graph steps. The REST trace identifies which orchestrator executed. The minimal installation runs the same nodes in process. Human decisions are made explicitly through the review queue.
