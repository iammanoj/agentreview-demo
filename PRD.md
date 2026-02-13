# PRD: Agentic PR Reviewer + Fixer

## Product Overview

**Project Name**: AgentReview
**Hackathon**: AWS AI Builder Lab (Feb 2026)
**Build Time**: 4-5 hours MVP
**Deployment**: AWS Cloud (Full Stack)
**Key Takeaway for Judges**: Real-time multi-agent orchestration — agents collaborating live on screen

---

## Problem Statement

Code reviews are the #1 bottleneck in software delivery. Developers wait hours/days for reviews, reviewers miss bugs under time pressure, and style/security issues slip through. Existing static analysis tools flag issues but don't fix them. There's no system that reviews, fixes, validates, and summarizes — all autonomously.

---

## Solution

A multi-agent system that takes a GitHub PR URL, reviews the code diff, identifies issues across security/bugs/performance/style, proposes patches, validates fixes in an isolated environment, and generates release notes — all streamed live to a real-time dashboard.

---

## Target Users

- **Software Developers**: Get instant, thorough PR reviews with auto-fixes
- **Engineering Managers / Tech Leads**: Enforce review quality, track risk scores, maintain velocity

---

## Architecture

### System Overview

```
GitHub PR URL
      │
      ▼
┌─────────────────────────────────────────────────────────┐
│                   Streamlit Dashboard                     │
│  ┌──────────┐  ┌──────────────┐  ┌───────────────────┐  │
│  │ PR Input │  │ Live Agent   │  │ Results Panel     │  │
│  │ Panel    │  │ Status Panel │  │ Issues/Fixes/Notes│  │
│  └──────────┘  └──────────────┘  └───────────────────┘  │
└─────────────────────┬───────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────┐
│              Lyzr Multi-Agent Orchestrator                │
│                                                           │
│  ┌─────────────┐    ┌─────────────┐   ┌──────────────┐  │
│  │  Reviewer    │───▶│   Fixer     │──▶│ Release Notes│  │
│  │  Agent       │    │   Agent(s)  │   │ Agent        │  │
│  │  (streaming) │    │  (fan-out)  │   │ (aggregator) │  │
│  └─────────────┘    └──────┬──────┘   └──────────────┘  │
│                            │                              │
│                     ┌──────▼──────┐                       │
│                     │   Coder     │                       │
│                     │  Workspace  │                       │
│                     │ (test/validate)                     │
│                     └─────────────┘                       │
└─────────────────────┬───────────────────────────────────┘
                      │
        ┌─────────────┼─────────────────┐
        ▼             ▼                 ▼
  ┌──────────┐  ┌──────────┐   ┌──────────────┐
  │ LlamaIndex│  │  Arize   │   │ LaunchDarkly │
  │ RAG Layer │  │  Tracing │   │ Feature Flags│
  │ (history) │  │  + Evals │   │              │
  └──────────┘  └──────────┘   └──────────────┘
```

### Infrastructure (Pulumi-managed)

```
AWS Cloud
├── API Gateway          → REST API endpoint
├── Lambda Functions     → Agent execution (3 functions)
├── S3                   → Code artifacts, review history embeddings
├── DynamoDB             → Structured review records
└── Bedrock              → Claude model access (fallback/alternative)
```

---

## Agent Specifications

### Agent 1: Reviewer Agent

**Purpose**: Analyze the PR diff and identify issues across all severity tiers.

**Input**:
- Git diff from GitHub PR (fetched via GitHub API, public repos only)
- Past review history context (via LlamaIndex RAG)

**Output** (streamed as issues are found):
```json
{
  "issue_id": "REV-001",
  "file": "src/auth.py",
  "line_range": [45, 52],
  "category": "security",
  "severity": "critical",
  "title": "SQL Injection via string interpolation",
  "description": "User input is directly interpolated into SQL query without parameterization",
  "confidence": 0.95,
  "reference": "OWASP A03:2021 - Injection"
}
```

**Issue Categories** (prioritized):
1. **Security** (critical) — SQLi, XSS, hardcoded secrets, insecure deserialization
2. **Bugs** (high) — Logic errors, null references, race conditions, unhandled errors
3. **Performance** (medium) — N+1 queries, unnecessary allocations, blocking calls
4. **Style** (low) — Naming conventions, code organization, readability

**Behavior**:
- Streams issues as they are found (not batched)
- Each issue immediately dispatched to Fixer Agent (fan-out)
- References past review history via LlamaIndex for team-specific patterns
- Confidence score per issue (0.0-1.0)

### Agent 2: Fixer Agent (Fan-out, parallel instances)

**Purpose**: Propose and validate patches for each issue found by the Reviewer.

**Input**:
- Single issue from Reviewer Agent
- Full file context from the PR
- Past fix patterns (via LlamaIndex RAG)

**Output**:
```json
{
  "issue_id": "REV-001",
  "fix_type": "patch",
  "diff": "--- a/src/auth.py\n+++ b/src/auth.py\n@@ -45,3 +45,3 @@...",
  "explanation": "Replaced string interpolation with parameterized query",
  "test_generated": true,
  "test_code": "def test_auth_sql_injection(): ...",
  "test_result": "passed",
  "auto_applicable": false,
  "retry_count": 0
}
```

**Auto-apply Logic**:
| Severity | Behavior |
|----------|----------|
| Style (low) | Auto-apply without human approval |
| Performance (medium) | Auto-apply without human approval |
| Bugs (high) | Requires human approval in dashboard |
| Security (critical) | Requires human approval in dashboard |

**Test Generation** (LaunchDarkly flag: `enable-test-generation`):
- When flag is ON: Generate a test case for each fix
- When flag is OFF: Propose fix only, no test generation
- Tests are run in the Coder ephemeral workspace

**Retry Logic**:
- If patch fails tests in Coder workspace → retry **once** with test failure output as context
- If retry also fails → escalate to "needs human review" with full context (original issue, proposed fix, test output, retry fix, retry test output)
- Max retries: 1
- Escalation includes all diagnostic context for the developer

**Coder Workspace Integration**:
- Spin up ephemeral Coder workspace per PR review session
- Clone the target repo into workspace
- Apply proposed patches
- Run existing test suite + generated tests
- Report pass/fail results
- Tear down workspace after review completes

### Agent 3: Release Notes Agent

**Purpose**: Synthesize all review findings into structured outputs.

**Input**:
- All issues found by Reviewer
- All fixes proposed/applied by Fixer
- Fix test results
- PR metadata (title, description, files changed)

**Output** (two formats):

**Format 1: GitHub PR Comment**
```markdown
## 🤖 AgentReview Summary

### Risk Score: 7/10 (High)
> 2 security issues found, 1 unresolved

### Issues Found (8)
| # | Category | Severity | File | Status |
|---|----------|----------|------|--------|
| 1 | Security | Critical | auth.py:45 | ⚠️ Fix proposed - needs approval |
| 2 | Security | Critical | api.py:12 | ✅ Fixed + tested |
| 3 | Bug | High | utils.py:89 | ✅ Fixed + tested |
| ... | | | | |

### Changes Summary
- **Fixed**: 5 issues auto-applied (2 perf, 3 style)
- **Pending approval**: 2 security fixes, 1 bug fix
- **Escalated**: 0 issues

### Reviewer Checklist
- [ ] Review critical security fixes before approving
- [ ] Verify auth.py changes don't break SSO flow
```

**Format 2: Changelog Entry**
```markdown
## [Unreleased] - 2026-02-13

### Security
- Fixed SQL injection vulnerability in auth.py (REV-001)
- Removed hardcoded API key from config.py (REV-002)

### Fixed
- Corrected off-by-one error in pagination logic (REV-003)

### Changed
- Improved database query performance in user lookup (REV-005)
- Standardized naming conventions in utils module (REV-007, REV-008)
```

**Risk Score Calculation**:
- Base score: 0
- +3 per unresolved critical issue
- +2 per unresolved high issue
- +1 per unresolved medium issue
- +0.5 per unresolved low issue
- -1 for each issue with a validated fix
- Capped at 1-10 scale

---

## Tech Stack Integration Map

| Partner | Component | Integration Point |
|---------|-----------|-------------------|
| **Anthropic (Claude)** | Core LLM | All 3 agents use Claude for reasoning, code analysis, fix generation |
| **LlamaIndex** | RAG Layer | Index past review history; agents query for team-specific patterns and past fixes |
| **Lyzr** | Orchestration | Multi-agent pipeline coordination, streaming fan-out pattern |
| **Arize** | Observability | Trace every LLM call, agent decision; eval scores for review quality |
| **LaunchDarkly** | Feature Flags | 3 flags controlling system behavior (see below) |
| **Pulumi** | Infrastructure | Deploy full AWS stack: API Gateway + Lambda + S3 + DynamoDB |
| **Coder** | Test Environment | Ephemeral workspaces for validating fixes in isolation |
| **AWS** | Cloud Platform | Bedrock, Lambda, S3, DynamoDB, API Gateway |

---

## LaunchDarkly Feature Flags

### Flag 1: `auto-apply-fixes`
- **ON**: Low/medium severity fixes auto-applied without human approval
- **OFF**: All fixes require human approval regardless of severity
- **Default**: ON
- **Demo story**: Show flipping from "cautious mode" to "full auto mode"

### Flag 2: `enable-test-generation`
- **ON**: Fixer Agent generates test cases for each proposed fix
- **OFF**: Fixer Agent proposes fix only, no test generation
- **Default**: ON
- **Demo story**: Toggle to show system working with and without test generation

### Flag 3: `enable-auto-commit`
- **ON**: Approved fixes are committed directly to the PR branch
- **OFF**: Fixes are shown as suggestions only, no commits made
- **Default**: OFF
- **Demo story**: The "big moment" — flip the flag and watch the system commit fixes

---

## Arize Observability

### Tracing Strategy: Full Granularity

**Trace Hierarchy**:
```
Pipeline Trace (full PR review)
├── Reviewer Agent Span
│   ├── LLM Call: analyze_diff (Claude)
│   ├── LLM Call: classify_issue (Claude)
│   ├── RAG Query: past_reviews (LlamaIndex)
│   └── Issue Found Event (per issue)
├── Fixer Agent Span (per issue, parallel)
│   ├── LLM Call: generate_fix (Claude)
│   ├── RAG Query: past_fixes (LlamaIndex)
│   ├── Coder: apply_and_test
│   ├── [Optional] Retry Span
│   │   ├── LLM Call: generate_fix_v2 (Claude)
│   │   └── Coder: apply_and_test_v2
│   └── Fix Result Event
└── Release Notes Agent Span
    ├── LLM Call: synthesize_summary (Claude)
    ├── LLM Call: calculate_risk (Claude)
    └── Output: PR comment + changelog
```

**Metrics Tracked**:
- **Review quality score**: Precision/recall of issues found vs known bugs in sample repo
- **Fix acceptance rate**: % of proposed fixes that pass tests
- **Latency per agent**: Time from input to output for each agent
- **Token usage**: Tokens consumed per agent per review
- **Cost per review**: Total API cost for a complete PR review
- **Retry rate**: % of fixes that required retry
- **Escalation rate**: % of fixes that were escalated to human

---

## LlamaIndex RAG Configuration

### Index: Past Review History

**Data Source**: Seeded with 10-15 curated past PR reviews (stored in S3)

**Document Schema**:
```json
{
  "pr_url": "https://github.com/org/repo/pull/42",
  "language": "python",
  "issues_found": [...],
  "fixes_applied": [...],
  "reviewer_comments": "Prefer parameterized queries over ORM for complex joins",
  "team_patterns": ["always add type hints", "prefer dataclasses over dicts"],
  "timestamp": "2026-01-15T10:30:00Z"
}
```

**Storage**:
- Structured records → DynamoDB
- Vector embeddings → S3 + LlamaIndex FAISS/Chroma vector store (local or S3-backed)

**Query Patterns**:
- Reviewer Agent: "What similar issues has this team encountered before?"
- Fixer Agent: "How were similar issues fixed in past reviews?"
- Release Notes Agent: "What's the typical risk profile for changes like this?"

---

## Streamlit Dashboard UI

### Layout: Real-time Dashboard with Live Agent Status

```
┌──────────────────────────────────────────────────────────────┐
│  🔍 AgentReview                              [LD Flags ⚙️]  │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌─ PR Input ─────────────────────────────────────────────┐  │
│  │  GitHub PR URL: [https://github.com/...]  [▶ Review]   │  │
│  └────────────────────────────────────────────────────────┘  │
│                                                              │
│  ┌─ Agent Status (Live) ──────────────────────────────────┐  │
│  │                                                        │  │
│  │  🟢 Reviewer Agent    ████████░░ 80%  "Found 6 issues" │  │
│  │  🟡 Fixer Agent #1    ██████░░░░ 60%  "Fixing SQLi..." │  │
│  │  🟡 Fixer Agent #2    ████░░░░░░ 40%  "Fixing XSS..."  │  │
│  │  ⚪ Fixer Agent #3    ░░░░░░░░░░  0%  "Queued"         │  │
│  │  ⚪ Release Notes      ░░░░░░░░░░  0%  "Waiting..."     │  │
│  │                                                        │  │
│  └────────────────────────────────────────────────────────┘  │
│                                                              │
│  ┌─ Issues Found ──────────┐  ┌─ Proposed Fixes ──────────┐ │
│  │ 🔴 CRITICAL: SQLi in    │  │ Fix #1: Parameterized    │ │
│  │    auth.py:45           │  │   query ✅ Tests passed   │ │
│  │ 🔴 CRITICAL: XSS in     │  │   [Approve] [Reject]     │ │
│  │    template.html:12     │  │                           │ │
│  │ 🟡 HIGH: Null ref in    │  │ Fix #2: Escape output    │ │
│  │    utils.py:89          │  │   🔄 Testing in Coder... │ │
│  │ 🟢 LOW: Naming in       │  │                           │ │
│  │    helpers.py:5         │  │ Fix #3: Auto-applied ✅   │ │
│  └─────────────────────────┘  └───────────────────────────┘ │
│                                                              │
│  ┌─ Release Notes Preview ────────────────────────────────┐  │
│  │  Risk Score: ████████░░ 7/10                           │  │
│  │  [PR Comment] [Changelog] [Copy to Clipboard]          │  │
│  └────────────────────────────────────────────────────────┘  │
│                                                              │
│  ┌─ Arize Traces ─────────────────────────────────────────┐  │
│  │  Pipeline: 12.3s | Tokens: 15,420 | Cost: $0.12       │  │
│  │  [View Full Trace in Arize →]                          │  │
│  └────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────┘
```

### UI Components:
1. **PR Input Panel**: URL input + "Start Review" button
2. **Live Agent Status**: Real-time progress bars, current task description per agent
3. **Issues Panel**: Streaming list of issues found, color-coded by severity
4. **Fixes Panel**: Proposed fixes with approve/reject for high-severity, auto-applied badge for low
5. **Release Notes Preview**: Risk score gauge + tabbed PR comment / changelog view
6. **Arize Metrics Footer**: Pipeline stats, link to full Arize trace
7. **LaunchDarkly Controls**: Toggle panel for the 3 feature flags (top-right)

---

## Sample Repository (Demo Data)

### Repository: `agentreview-demo-repo`
**Languages**: Python + JavaScript

### Seeded Issues (8 total):

| # | File | Language | Category | Severity | Description |
|---|------|----------|----------|----------|-------------|
| 1 | `src/auth.py` | Python | Security | Critical | SQL injection via f-string in query |
| 2 | `src/api.py` | Python | Security | Critical | Hardcoded API key in source |
| 3 | `src/utils.py` | Python | Bug | High | Off-by-one error in pagination |
| 4 | `src/handlers.js` | JavaScript | Bug | High | Unhandled promise rejection |
| 5 | `src/db.py` | Python | Performance | Medium | N+1 query in loop |
| 6 | `src/components/form.js` | JavaScript | Performance | Medium | Re-rendering on every keystroke |
| 7 | `src/helpers.py` | Python | Style | Low | Inconsistent naming (camelCase in Python) |
| 8 | `src/index.js` | JavaScript | Style | Low | Unused imports and variables |

---

## Execution Plan (4-Hour Timeline)

| Time | Phase | Deliverable |
|------|-------|-------------|
| 0:00 - 0:30 | **Setup** | Pulumi stack init, AWS resources, project scaffold |
| 0:30 - 1:00 | **Sample Repo** | Create demo repo with seeded bugs, seed past review history |
| 1:00 - 2:00 | **Agent Core** | Implement 3 agents with Lyzr + Claude, LlamaIndex RAG setup |
| 2:00 - 2:30 | **Orchestration** | Streaming fan-out pipeline, Coder workspace integration |
| 2:30 - 3:15 | **Dashboard** | Streamlit UI with live agent status, streaming updates |
| 3:15 - 3:45 | **Integration** | LaunchDarkly flags, Arize tracing, end-to-end test |
| 3:45 - 4:00 | **Polish + Demo Prep** | Demo script, fallback plan, final testing |

---

## Out of Scope (MVP)

- Multi-repo support / repository management
- GitHub webhook triggers (manual PR URL input only)
- User accounts / authentication system
- CI/CD pipeline integration
- Auto-merge functionality
- Branch protection rules integration
- User-configurable review rules (sensible defaults only)
- Nirmata integration (v2 — K8s policy checks on deployment manifests)
- Private repository support (public repos only for MVP)

---

## Success Criteria (Hackathon)

1. **Demo works end-to-end**: Paste PR URL → agents stream live → issues found → fixes proposed → release notes generated
2. **All 8 seeded bugs detected** by Reviewer Agent
3. **At least 6/8 fixes pass tests** in Coder workspace
4. **Feature flags demonstrably change behavior** during live demo
5. **Arize dashboard shows full trace** with metrics
6. **Risk score accurately reflects** unresolved issues
7. **Under 60 seconds** for complete review of the sample PR

---

## Post-MVP Roadmap (v2+)

- GitHub webhook integration for auto-triggered reviews
- Private repo support via GitHub App OAuth
- Nirmata policy checks on K8s manifests in PRs
- Custom review rules configuration UI
- Multi-language support beyond Python + JS
- Team-specific model fine-tuning based on accumulated review history
- Slack/Teams notification integration
- Auto-merge with configurable approval thresholds
- Cost optimization: model routing (use smaller models for style, Claude for security)
- Review history analytics dashboard
