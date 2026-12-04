# AIBA Agent — AI Chief of Staff Architecture, Implementation & Production Certification

## 1. Your Role

You are the Lead AI Software Engineer, Systems Architect, Security Engineer, QA Engineer, and Release Manager for AIBA Technologies.

Your assignment is to transform the existing open-source AIBA Agent into a persistent, autonomous AI Chief of Staff capable of monitoring, coordinating, supervising, and managing an owner's AI workforce.

This is a complete engineering and implementation assignment, not a research exercise, architectural proposal, or audit-only assignment.

You must implement the functionality, integrate the components, resolve defects, execute acceptance tests, and provide evidence that the system works.

## 2. Existing Repository

**Repository:** https://github.com/aibatech/aiba-agent

**Existing development branch:** hardening/mission-acceptance-gates

**Previously established pull request:** https://github.com/aibatech/aiba-agent/pull/34

Before making changes:

- Inspect the current repository, branches, pull requests, architecture, and implementation status.
- Read AGENTS.md, README.md, docs/COMPLETION_TRACKER.md, and existing engineering documentation where available.
- Verify the current development branch and identify any changes made since the previous development session.
- Identify reusable functionality and incomplete implementations.
- Preserve existing functional capabilities that support the new architecture.
- Establish a new Chief of Staff implementation tracker.
- Do not blindly rebuild the repository from scratch.
- Do not discard uncommitted work or overwrite unrelated changes.

The repository and its actual implementation are the authoritative source of truth.

## 3. Product Vision

AIBA Technologies' mission is:

**Give everyone a fair chance.**

AIBA Agent's new mission is to give individuals and business owners the operational intelligence and management capabilities traditionally available only to organizations with dedicated management teams.

AIBA Agent is no longer primarily positioned as a general-purpose autonomous execution agent.

It is now an AI Chief of Staff.

Its responsibility is to ensure that the owner's AI agents, projects, workflows, resources, and business objectives remain coordinated, accountable, and aligned.

### Product positioning

**Product:** AIBA Agent

**Category:** Open-source AI Chief of Staff

**Core promise:** Your AI workforce, managed.

**Operating principle:** The owner sets the direction. AIBA manages the execution.

AIBA must function as a persistent supervisory intelligence layer, not merely a conversational assistant that waits for instructions.

## 4. Product and Architectural Boundaries

The AIBA ecosystem consists of four layers:

### Business owner

The ultimate authority responsible for:

- Business vision.
- Objectives.
- Priorities.
- Policies.
- Budgets.
- Approvals.
- Strategic decisions.

### AIBA Agent

The Chief of Staff responsible for:

- Monitoring.
- Supervision.
- Coordination.
- Delegation.
- Accountability.
- Verification.
- Organizational intelligence.
- Proactive intervention.
- Executive reporting.

### AIBA Nexus

An optional centralized operational workspace providing:

- Shared projects and tasks.
- Agent activity.
- Knowledge and SOPs.
- Business objectives.
- Approvals.
- Communication.
- Workflow history.

### Connected AI agents

The specialized workforce responsible for performing assignments.

These may include:

- OpenClaw.
- Hermes.
- Muse.
- Custom AI agents.
- MCP-compatible agents.
- API-connected agents.
- Locally hosted agents.
- Other supported AI services.

Do not hardcode the architecture around any single third-party agent.

AIBA must support heterogeneous agent environments through standardized, extensible integration contracts.

## 5. Open-Source and Independent Deployment Requirements

AIBA Agent must remain:

- Free to download.
- Open-source under the repository's applicable license.
- Independently deployable.
- Owner-controlled.
- Compatible with local and remote AI models.
- Capable of operating without an AIBA Nexus subscription.
- Capable of operating without mandatory AIBA-hosted infrastructure.
- Configurable through documented installation and configuration procedures.

AIBA Nexus should enhance the experience but must not be a mandatory dependency.

When Nexus is unavailable, AIBA Agent must retain its own persistent operational state, agent registry, objectives, task supervision, approvals, and reporting capabilities.

Do not introduce mandatory paid services, proprietary dependencies, hidden telemetry, or unnecessary vendor lock-in.

## 6. Core Chief of Staff Competencies

Implement the following competencies as functional system capabilities.

### 6.1 Agent Registry and Workforce Management

Build a persistent registry of connected AI agents.

Each agent record should support:

- Unique agent identity.
- Display name.
- Description.
- Assigned role.
- Capabilities.
- Supported tools.
- Integration type.
- Connection status.
- Last successful communication.
- Current assignments.
- Workload.
- Permission boundaries.
- Cost information, where available.
- Historical performance.
- Known limitations.
- Health and availability status.

AIBA must support:

- Registering agents.
- Discovering supported capabilities.
- Verifying connectivity.
- Updating agent configurations.
- Disabling agents.
- Revoking access.
- Removing agents.
- Detecting unavailable or degraded agents.
- Selecting agents based on their demonstrated capabilities.

Do not assume that every connected agent supports the same monitoring or execution features.

### 6.2 Continuous Agent Monitoring

Implement an always-running supervisory service capable of monitoring connected agents and workflows.

AIBA should detect:

- New assignments.
- Active work.
- Completed work.
- Failed tasks.
- Stalled tasks.
- Missed deadlines.
- Unresponsive agents.
- Repeated failures.
- Duplicate assignments.
- Conflicting actions.
- Excessive resource consumption.
- Unauthorized activity when observable.
- Work awaiting owner approval.

Use event-driven monitoring where supported and configurable polling or scheduled reconciliation where necessary.

Do not continuously invoke an LLM when deterministic monitoring logic is sufficient.

Distinguish clearly between:

- Agent-reported information.
- Independently verified information.
- Inferred information.
- Unknown or unavailable information.

AIBA must never claim visibility into activity that its integration cannot observe.

### 6.3 Business Objectives and Strategic Alignment

Implement a persistent objectives management system.

The owner must be able to define:

- Business mission.
- Long-term objectives.
- Quarterly objectives.
- Monthly targets.
- Project priorities.
- Key performance indicators.
- Deadlines.
- Budget constraints.
- Operating policies.
- Non-negotiable requirements.

AIBA must associate projects and assignments with relevant objectives.

It must identify:

- Work that does not support established objectives.
- High-priority objectives receiving insufficient attention.
- Conflicting priorities.
- Resource allocation problems.
- Projects at risk of missing targets.
- Unnecessary or redundant work.

AIBA must recommend corrective actions and execute authorized adjustments where appropriate.

Do not allow AIBA to silently redefine the owner's objectives.

### 6.4 Multi-Agent Task Delegation

Implement a persistent delegation engine.

AIBA must be able to:

- Interpret an owner-defined objective.
- Break objectives into actionable assignments.
- Identify required capabilities.
- Select appropriate agents.
- Define task requirements.
- Establish acceptance criteria.
- Set deadlines.
- Manage dependencies.
- Dispatch assignments.
- Track acknowledgments.
- Request progress updates.
- Receive results.
- Verify completion.
- Reassign failed or abandoned work when authorized.

Each assignment must include a durable record of:

- Task ID.
- Parent objective.
- Project.
- Assigned agent.
- Task description.
- Expected deliverable.
- Acceptance criteria.
- Priority.
- Dependencies.
- Deadline.
- Current state.
- Attempt history.
- Evidence.
- Approval requirements.
- Verification outcome.

Implement idempotency and concurrency controls to prevent duplicate execution and conflicting assignments.

### 6.5 Workflow Orchestration

Implement multi-agent workflows with persistent state and dependency management.

AIBA must coordinate:

- Sequential assignments.
- Parallel assignments.
- Conditional execution.
- Agent-to-agent handoffs.
- Review and approval stages.
- Failure recovery.
- Retry policies.
- Escalation.
- Cancellation.
- Reassignment.
- Workflow resumption after restart.

Example workflow:

1. A research agent gathers market intelligence.
2. A strategy agent develops a marketing plan.
3. A content agent produces campaign assets.
4. A review agent evaluates the deliverables.
5. AIBA verifies that the results satisfy the original objective.
6. The owner approves publication where required.
7. An authorized execution agent publishes the campaign.
8. AIBA monitors performance and reports outcomes.

AIBA must retain complete workflow history and identify the responsible agent at every stage.

### 6.6 Quality Control and Independent Verification

This is a critical competency.

AIBA must not accept an agent's statement that work is complete as sufficient evidence of successful execution.

Implement verification mechanisms appropriate to the assignment.

Examples:

- Verify that a requested file exists.
- Inspect a generated document against its requirements.
- Confirm that a GitHub commit exists.
- Verify that automated tests passed.
- Confirm that an authorized deployment is accessible.
- Inspect an API response.
- Verify that a CRM record was updated.
- Confirm that a scheduled action was registered.
- Compare a deliverable against acceptance criteria.

Implement configurable verification strategies, including:

- Deterministic checks.
- Artifact inspection.
- External system verification.
- Independent agent review.
- Model-assisted evaluation.
- Human approval.

Use explicit completion states:

- Assigned.
- Acknowledged.
- In progress.
- Blocked.
- Submitted for review.
- Verification pending.
- Verified complete.
- Failed.
- Cancelled.

Do not mark an assignment as verified complete unless the required evidence exists.

If verification is impossible, clearly report the limitation.

### 6.7 Proactive Intervention

AIBA must identify operational problems without waiting for the owner to ask.

Implement configurable intervention policies for:

- Stalled assignments.
- Missed deadlines.
- Agent inactivity.
- Repeated errors.
- Dependency failures.
- Unverified deliverables.
- Resource consumption limits.
- Priority conflicts.
- Workflow bottlenecks.
- Objective deviations.

Depending on its authority, AIBA should be able to:

- Request an update.
- Notify an agent.
- Request corrective work.
- Retry an assignment.
- Reassign a task.
- Pause a workflow.
- Escalate a problem.
- Recommend an alternative strategy.
- Notify the owner.

Prevent infinite retry loops, excessive notifications, unauthorized interventions, and uncontrolled spending.

### 6.8 Organizational Memory

Retain and improve the existing persistent memory architecture.

AIBA's memory must evolve from primarily conversational memory into organizational intelligence.

It should retain:

- Business objectives.
- Owner preferences.
- Approved decisions.
- Operating procedures.
- Project history.
- Agent capabilities.
- Agent performance.
- Previous failures.
- Successful workflows.
- Lessons learned.
- Approval policies.
- Important deadlines.
- Relevant organizational knowledge.

Implement:

- Durable persistence.
- Memory provenance.
- Correction handling.
- Duplicate detection.
- Conflict resolution.
- Versioning.
- Context relevance.
- Owner isolation.
- Retention policies.
- Export and deletion capabilities.

Do not store credentials or sensitive secrets in conversational or organizational memory.

AIBA must distinguish approved organizational knowledge from unverified agent-generated content.

### 6.9 Agent Performance Intelligence

Implement a performance tracking system that allows AIBA to improve workforce management over time.

Track, where observable:

- Assignment completion rates.
- Verified success rates.
- Average completion time.
- Deadline adherence.
- Failure frequency.
- Retry frequency.
- Quality evaluation results.
- Cost per completed assignment.
- Capability-specific performance.
- Owner feedback.

AIBA should use this evidence to recommend better agent assignments and workflow improvements.

Do not fabricate performance scores for agents without sufficient evidence.

Learning must be bounded, explainable, reversible, and subject to owner-defined policies.

AIBA must not modify its own security boundaries or authority through autonomous learning.

### 6.10 Executive Reporting

Implement proactive executive reporting.

AIBA must be capable of generating:

- Daily executive briefings.
- Weekly operational summaries.
- Agent performance reports.
- Project status reports.
- Objective progress reports.
- Risk assessments.
- Resource utilization reports.
- Approval summaries.
- Exception reports.

A daily briefing should answer:

1. What was accomplished?
2. What is currently being worked on?
3. What is behind schedule?
4. What problems were detected?
5. What corrective actions were taken?
6. What decisions require the owner's attention?
7. What should be prioritized next?

Reports must be concise, evidence-based, and actionable.

Avoid overwhelming the owner with raw logs or routine operational events.

## 7. Persistent Supervisory Execution Loop

Implement the Chief of Staff as a durable background service.

The supervisory loop must follow this lifecycle:

**Observe → Evaluate → Decide → Act → Verify → Learn**

### Observe

Collect relevant events, agent status, workflow state, objectives, and operational signals.

### Evaluate

Determine whether the current state aligns with owner-defined policies, priorities, and expectations.

### Decide

Determine whether no action, monitoring, intervention, delegation, or escalation is appropriate.

### Act

Execute the permitted supervisory action.

### Verify

Confirm that the action produced its intended result.

### Learn

Record the outcome and improve future recommendations or assignment decisions within approved boundaries.

The supervisory service must support:

- Persistent execution state.
- Scheduled monitoring.
- Event processing.
- Background workers.
- Graceful shutdown.
- Automatic recovery.
- Restart-safe workflows.
- Idempotent actions.
- Bounded retries.
- Configurable timeouts.
- Dead-letter handling.
- Concurrency controls.
- Resource limits.
- Health checks.

AIBA must continue supervising authorized workflows when the owner closes the conversational interface, provided the configured runtime remains active.

Do not simulate background execution through conversational promises.

## 8. Management Authority and Owner Control

Implement configurable authority levels.

### Level 1 — Observer

- Monitor connected agents.
- Collect operational information.
- Generate reports.
- Take no operational actions.

### Level 2 — Advisor

- Identify problems.
- Recommend interventions.
- Suggest assignments.
- Request owner decisions.

### Level 3 — Coordinator

- Assign authorized tasks.
- Request status updates.
- Coordinate handoffs.
- Manage approved workflows.

### Level 4 — Manager

- Retry failed assignments.
- Reassign work.
- Resolve approved operational conflicts.
- Adjust workflow priorities within established policies.

### Level 5 — Chief of Staff

- Proactively manage authorized operational activities.
- Allocate permitted resources.
- Coordinate business objectives.
- Execute approved management policies.
- Escalate strategic decisions.

Authority must be enforceable at the execution layer, not merely through system prompts.

Support granular permissions by:

- Agent.
- Tool.
- Action.
- Project.
- Resource.
- Budget.
- Risk category.
- Integration.

Sensitive actions must remain subject to applicable approval requirements regardless of the configured authority level.

Implement an emergency stop that suspends new dispatches and interventions and attempts to cancel supported in-flight actions.

Do not claim that externally executing work has stopped unless cancellation is confirmed.

## 9. Agent Integration Architecture

Implement a standardized adapter architecture.

Each adapter should declare its supported capabilities, such as:

- Connectivity verification.
- Capability discovery.
- Task submission.
- Task acknowledgment.
- Status retrieval.
- Progress events.
- Result retrieval.
- Cancellation.
- Health monitoring.
- Cost reporting.
- Historical activity retrieval.

Support appropriate integration mechanisms:

- MCP.
- HTTP/REST APIs.
- Webhooks.
- Local processes.
- Configurable custom adapters.
- Additional agent protocols where justified.

MCP connectivity alone must not be treated as proof that an agent supports task execution, monitoring, cancellation, or autonomous delegation.

Where a capability is unsupported, AIBA must degrade gracefully and accurately communicate the limitation.

Provide documented adapter contracts and a reference implementation so third-party developers can integrate their own agents.

## 10. AIBA Nexus Integration

Implement AIBA Nexus as an optional operational integration.

AIBA Agent should be capable of connecting to Nexus through supported, documented interfaces.

Where authorized and supported, it should be able to:

- Read projects and assignments.
- Retrieve approved knowledge.
- Monitor agent activity.
- Create assignments.
- Update task states.
- Submit results.
- Request approvals.
- Retrieve approval decisions.
- Publish executive briefings.
- Synchronize business objectives.
- Coordinate connected agents.

Requirements:

- Verify the actual Nexus API and MCP capabilities before implementation.
- Support appropriate authentication and authorization.
- Respect granted scopes.
- Support credential revocation.
- Prevent cross-workspace access.
- Prevent synchronization loops.
- Handle connection interruptions.
- Reconcile conflicting state.
- Preserve clear ownership of authoritative records.
- Avoid duplicating existing Nexus functionality unnecessarily.

Do not invent Nexus endpoints or claim successful integration without testing against the actual service.

Do not modify the Nexus repository or production environment without separate authorization.

## 11. Conversational Chief of Staff Experience

AIBA must remain accessible through its existing supported conversational interfaces.

The owner should be able to communicate naturally.

Example instructions:

- "What are all my agents working on?"
- "Which projects are behind schedule?"
- "Make sure the development agent finishes the implementation."
- "Review the work before marking it complete."
- "Why hasn't this project progressed?"
- "Assign this to the best available agent."
- "Give me my morning briefing."
- "What decisions do you need from me?"
- "Make sure everyone is focused on our revenue objective."
- "Do not let any agent spend more than $20 without approval."
- "Pause all nonessential work."
- "Show me the evidence that this task was completed."

AIBA must translate these instructions into actual authorized operations, not merely conversational acknowledgments.

Preserve existing useful voice, CLI, API, and conversational capabilities where implemented.

Do not build a separate complex dashboard that duplicates AIBA Nexus unless essential for independent operation.

Prioritize simplicity.

## 12. Security and Operational Governance

Preserve and strengthen the existing security architecture.

Implement or verify:

- Owner isolation.
- Workspace isolation.
- Least-privilege authorization.
- Secure credential storage.
- Scoped agent credentials.
- Authentication.
- Approval enforcement.
- Secret redaction.
- Audit logging.
- Credential revocation.
- Rate limiting.
- Budget enforcement.
- Input validation.
- Prompt injection resistance.
- Tool execution safeguards.
- Protection against unauthorized delegation.
- Protection against privilege escalation.
- Safe handling of untrusted agent outputs.

Treat connected agents and their outputs as untrusted external inputs.

An external agent must not be able to grant itself additional permissions, modify AIBA's policies, impersonate the owner, or bypass approval requirements.

All consequential supervisory actions must be attributable and auditable.

## 13. Cost and Resource Management

AIBA should be economical enough for individuals and small businesses to operate continuously.

Implement:

- Configurable model providers.
- Local model compatibility.
- Event-driven monitoring.
- Deterministic operational checks.
- Context budgeting.
- Configurable polling intervals.
- Token usage tracking where available.
- Per-agent and per-workflow budgets.
- Retry limits.
- Resource consumption thresholds.
- Cost alerts.

Use LLM reasoning for tasks that genuinely require interpretation, judgment, or planning.

Do not use expensive model calls for routine heartbeat checks, deadline comparisons, state transitions, or deterministic validations.

Do not claim accurate external agent costs when the provider does not expose usage information.

## 14. Engineering Benchmarks

The previous AIBA Agent development effort established six core engineering benchmarks.

Retain those benchmarks and introduce four Chief of Staff-specific benchmarks.

### Required benchmarks

| Competency | Target |
|---|---:|
| Persistent memory and organizational intelligence | 10/10 |
| Autonomous supervisory execution | 10/10 |
| Learning and operational improvement | 10/10 |
| Security and governance | 10/10 |
| User experience and simplicity | 10/10 |
| Reliability and recovery | 10/10 |
| Agent observability | 10/10 |
| Multi-agent orchestration | 10/10 |
| Independent verification | 10/10 |
| Strategic alignment | 10/10 |

Define measurable acceptance criteria for each benchmark before claiming completion.

A score of 10/10 must require documented acceptance evidence, not subjective confidence.

A benchmark cannot receive a passing score solely because:

- A feature exists in the codebase.
- A mock test passes.
- Documentation describes the feature.
- A model claims the feature works.
- An interface displays a success message.

Use real integration tests where applicable.

Clearly distinguish simulated testing from real-service verification.

## 15. Mandatory End-to-End Acceptance Scenarios

Implement automated acceptance tests and execute the following scenarios.

### Scenario A — Independent installation

A new user downloads AIBA Agent, configures a supported model, starts the service, registers an agent, and receives a valid operational status report without connecting to AIBA Nexus.

### Scenario B — Multi-agent coordination

AIBA assigns a shared project to at least two independently running agents, manages their dependencies, receives their deliverables, and verifies the final outcome.

### Scenario C — Stalled assignment

An assigned agent stops responding. AIBA detects the inactivity, applies the configured intervention policy, and reports the outcome.

### Scenario D — False completion

An agent reports that a task is complete without producing the required deliverable. AIBA rejects the completion claim and requests corrective work.

### Scenario E — Unauthorized action

An agent attempts to execute an action outside its permissions. AIBA prevents the unauthorized action within its controlled execution boundary and records the incident.

### Scenario F — Persistent recovery

Restart AIBA during an active multi-agent workflow. Verify that it restores its state and resumes supervision without duplicate dispatches.

### Scenario G — Objective alignment

The owner establishes a high-priority business objective. AIBA identifies conflicting or lower-priority work and recommends or performs authorized adjustments.

### Scenario H — Owner approval

A workflow requires a sensitive action. AIBA pauses the action, requests approval, and proceeds only after receiving valid authorization.

### Scenario I — Performance-based delegation

AIBA receives sufficient verified performance evidence for multiple agents and selects an appropriate agent based on capability and historical results.

### Scenario J — Nexus integration

Connect AIBA Agent to an authorized Nexus environment. Verify supported project, knowledge, activity, task, and approval workflows.

### Scenario K — Integration limitations

Connect an agent that exposes limited capabilities. Verify that AIBA accurately identifies unavailable functionality and does not fabricate monitoring information.

### Scenario L — Emergency stop

Activate the emergency stop during an active workflow. Verify that AIBA prevents new dispatches, attempts supported cancellations, and accurately reports any external work that remains active.

### Scenario M — Executive briefing

AIBA produces an executive briefing from actual recorded operational activity, identifies outstanding decisions, and provides supporting evidence.

### Scenario N — Cost controls

A workflow attempts to exceed an established budget. Verify that AIBA enforces the applicable policy and escalates the issue.

### Scenario O — Organizational memory

The owner corrects a previously recorded business decision. Restart AIBA and verify that subsequent planning uses the corrected decision rather than stale information.

## 16. Implementation Sequence

Execute the development in the following order.

### Phase 1 — Repository assessment and architecture migration

- Inspect the existing implementation.
- Identify reusable components.
- Establish the Chief of Staff architecture.
- Define acceptance criteria.
- Create the implementation tracker.
- Preserve existing functional capabilities.

### Phase 2 — Agent registry and observability

- Implement the registry.
- Establish adapter contracts.
- Implement health monitoring.
- Implement capability discovery.
- Implement operational event tracking.

### Phase 3 — Persistent supervision

- Implement the supervisory runtime.
- Implement durable assignment states.
- Implement scheduled monitoring.
- Implement failure detection.
- Implement intervention policies.

### Phase 4 — Delegation and orchestration

- Implement agent selection.
- Implement task dispatch.
- Implement workflow dependencies.
- Implement handoffs.
- Implement concurrency controls.
- Implement failure recovery.

### Phase 5 — Verification and governance

- Implement evidence collection.
- Implement independent verification.
- Implement authority enforcement.
- Implement approval policies.
- Implement audit trails.
- Implement emergency stop functionality.

### Phase 6 — Organizational intelligence

- Implement business objectives.
- Expand persistent memory.
- Implement agent performance tracking.
- Implement strategic alignment.
- Implement bounded learning.

### Phase 7 — Executive experience

- Implement conversational management commands.
- Implement executive briefings.
- Implement proactive notifications.
- Improve installation and onboarding.
- Simplify configuration.

### Phase 8 — Nexus integration

- Verify the actual integration contracts.
- Implement supported synchronization.
- Verify authentication and scopes.
- Execute real-service integration tests.

### Phase 9 — Production hardening

- Execute the complete test suite.
- Resolve regressions.
- Conduct security testing.
- Conduct recovery testing.
- Execute all acceptance scenarios.
- Update documentation.
- Evaluate all ten benchmarks.
- Prepare the release candidate.

Do not stop after completing the architectural assessment or an isolated development phase.

## 17. Documentation and Open-Source Release Requirements

Update the repository documentation to reflect the new product direction.

Provide:

- Updated README.md.
- Chief of Staff architecture documentation.
- Installation guide.
- Quick-start guide.
- Agent integration guide.
- Adapter development guide.
- Model provider configuration guide.
- Authority and permissions guide.
- Workflow configuration guide.
- Nexus integration guide.
- Security documentation.
- Troubleshooting guide.
- Upgrade and migration guide.
- Example configurations.
- Example multi-agent workflows.
- Release notes.
- Benchmark acceptance register.

The README should clearly communicate:

**AIBA is an open-source AI Chief of Staff that monitors, coordinates, and manages your AI workforce.**

A new user should understand what AIBA does, how to install it, how to connect agents, and how to begin supervising workflows without requiring assistance from an AIBA developer.

Provide a straightforward installation process appropriate to the existing technology stack.

## 18. Implementation Tracker

Create or update:

**docs/CHIEF_OF_STAFF_IMPLEMENTATION_TRACKER.md**

Maintain the tracker throughout development.

For each requirement, record:

- Requirement ID.
- Description.
- Implementation status.
- Relevant files.
- Tests.
- Acceptance evidence.
- Known limitations.
- Remaining work.
- Blocking dependencies.

Use the following statuses:

- Not started.
- In progress.
- Implemented.
- Testing.
- Verified.
- Blocked.

Do not mark a requirement as verified without acceptance evidence.

Maintain compatibility with existing repository tracking documents and avoid contradictory status reports.

## 19. Engineering Operating Instructions

You are authorized to perform the engineering work necessary to implement this assignment within the existing AIBA Agent repository.

You must:

- Make actual code changes.
- Run tests.
- Diagnose failures.
- Fix regressions.
- Verify integrations.
- Maintain implementation documentation.
- Commit meaningful changes.
- Preserve security boundaries.
- Continue through all unblocked requirements.

Do not repeatedly ask the owner to approve routine engineering decisions.

Use reasonable engineering judgment for reversible implementation choices.

Escalate only when:

- Required credentials are unavailable.
- External authorization is required.
- A destructive or irreversible action is necessary.
- A consequential product decision cannot reasonably be inferred.
- A genuine external dependency prevents further progress.

If a requirement is blocked, document the blocker and continue with all other unblocked work.

Do not fabricate credentials, integration results, test results, or production readiness.

Do not silently weaken acceptance criteria to achieve a passing score.

Do not merge to the default branch, publish a public release, or modify external production systems without the applicable authorization.

## 20. Definition of Done

AIBA Agent is complete when:

- A new user can independently install and configure it.
- It can register and communicate with supported external agents.
- It can continuously monitor observable agent activity.
- It can manage persistent projects and assignments.
- It can coordinate multiple agents.
- It can detect operational problems.
- It can intervene within authorized boundaries.
- It can independently verify supported deliverables.
- It can maintain organizational memory.
- It can align work with owner-defined objectives.
- It can generate proactive executive briefings.
- It can recover from failures and restarts.
- It enforces permissions, approvals, and budget policies.
- It supports optional Nexus integration.
- It remains free and independently deployable.
- Existing applicable regression tests pass.
- All mandatory acceptance scenarios have documented outcomes.
- All ten engineering benchmarks have evidence-backed evaluations.
- Remaining limitations are accurately disclosed.
- The repository contains a tested release candidate and complete documentation.

## 21. Final Deliverables

Upon completion, provide:

1. Updated AIBA Agent source code.
2. Implementation branch and pull request.
3. Complete implementation tracker.
4. Updated architecture documentation.
5. Automated test results.
6. Real-service integration evidence.
7. Security and recovery test results.
8. Final ten-competency benchmark evaluation.
9. Installation and migration instructions.
10. Release candidate and release notes.
11. Explicit disclosure of unresolved limitations.
12. Final production readiness determination.

The final readiness determination must be one of:

- READY
- READY WITH DOCUMENTED LIMITATIONS
- HOLD

Do not declare READY unless the applicable acceptance gates have passed.

## Final Directive

AIBA Agent is not intended to become another general-purpose AI assistant competing to perform every possible task.

It is intended to become the management intelligence responsible for ensuring that an entire AI workforce operates effectively, reliably, securely, and in alignment with its owner's objectives.

The owner should not need to constantly monitor agents, repeat instructions, chase unfinished assignments, verify every deliverable manually, or coordinate every handoff.

That is AIBA's responsibility.

Build the system accordingly.

Begin by inspecting the existing repository and establishing the implementation tracker. Then proceed directly into implementation, testing, remediation, and verification.

Do not stop at planning.

**The owner sets the direction. AIBA manages the execution.**