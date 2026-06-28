from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify
from app import db
from app.models import Prompt, Project
from datetime import datetime

prompts_bp = Blueprint('prompts', __name__, url_prefix='/prompts')

BUILTIN_PROMPTS = [
    # ── UI / UX ──────────────────────────────────────────────────────────────
    {
        'title': 'Premium UI Upgrade',
        'category': 'UI/UX',
        'description': 'Instantly elevates any component or page to Awwwards-level quality with precise aesthetic and technical constraints.',
        'content': (
            'Create a [component/page] that looks like it belongs on Awwwards. '
            'Use [glassmorphism / bento grid / neo-brutalist] style, the [palette name + hex codes] color palette, '
            '[headline font] for display and [body font] for body text, and smooth micro-interactions on hover. '
            'Reference quality: Linear, Stripe, Framer. '
            'Use shadcn/ui with custom variants, semantic design tokens (never raw `bg-black`/`text-white`), '
            'real content (no lorem ipsum), and mobile-first responsive breakpoints.'
        ),
        'tags': 'ui-generation,glassmorphism,design-system,shadcn,tailwind',
        'project_type_hint': 'website,web_app,saas',
    },
    {
        'title': 'Section-by-Section Build',
        'category': 'UI/UX',
        'description': 'Builds landing pages modularly, one section at a time, so each piece is reviewable before moving on.',
        'content': (
            'Build this as modular sections, one at a time: '
            '1) Hero 2) Feature grid 3) Social proof/testimonials 4) Pricing 5) CTA/footer. '
            'Build and show me the Hero first. Don\'t move to the next section until I approve this one.'
        ),
        'tags': 'landing-page,component-driven,iterative-design',
        'project_type_hint': 'website,saas',
    },
    {
        'title': 'Responsive / Accessibility Pass',
        'category': 'UI/UX',
        'description': 'A recurring lint-style pass for accessibility and responsiveness — run after every feature ship.',
        'content': (
            'Audit this component for accessibility and responsiveness: '
            'check color contrast ratios (WCAG AA minimum), keyboard navigation, ARIA labels/roles, focus states, and screen-reader text. '
            'Then check mobile breakpoints (sm/md/lg) for overflow, tap-target size, and text scaling. '
            'List issues by severity, then fix them without changing the visual design language.'
        ),
        'tags': 'accessibility,a11y,responsive-design,wcag',
        'project_type_hint': 'website,web_app,saas,mobile_app',
    },
    {
        'title': 'Dashboard Redesign',
        'category': 'UI/UX',
        'description': 'Transforms internal tools and admin panels into premium SaaS-quality dashboards.',
        'content': (
            'Redesign this dashboard using a glass sidebar with backdrop-blur, card-based layout with subtle shadows, '
            'interactive charts with gradient fills, floating action buttons, and dark-mode-optimized contrast. '
            'Make it feel like a premium SaaS product, not an internal tool. '
            'Split into `components/ui/`, `components/layout/`, `components/features/`.'
        ),
        'tags': 'dashboard,admin-ui,dark-mode,data-viz',
        'project_type_hint': 'saas,web_app',
    },
    {
        'title': 'Glassmorphism Hero / Landing Page Generator',
        'category': 'UI/UX',
        'description': 'The most copy-pasted landing-page starter across prompt packs — reliably produces demo-ready UI.',
        'content': (
            'Design a SaaS landing page hero that feels premium and cinematic: '
            'glassmorphism card with gradient overlay, layered depth, floating feature cards with hover animation, '
            'bento-grid testimonials section. Palette: [hex codes]. '
            'Reference quality: Linear, Stripe, Framer. Fully responsive, mobile-first.'
        ),
        'tags': 'landing-page,hero-section,glassmorphism,saas',
        'project_type_hint': 'website,saas',
    },

    # ── Backend ───────────────────────────────────────────────────────────────
    {
        'title': 'API Endpoint Generator with Constraints',
        'category': 'Backend',
        'description': 'Forces the AI to match existing architecture instead of inventing new patterns per endpoint.',
        'content': (
            'Add a new [REST/GraphQL] endpoint: [method] [path]. '
            'Goal: [one sentence]. '
            'Constraints: follow the existing controller/service pattern in `[file]`, validate input with [zod/pydantic/etc.], '
            'return errors in our existing error-envelope format, no new dependencies. '
            'Output: list of files to change, then implement in that order, then list the tests you added.'
        ),
        'tags': 'api-design,rest,backend-architecture,scaffolding',
        'project_type_hint': 'api,web_app,saas',
    },
    {
        'title': 'Database Schema Design',
        'category': 'Backend',
        'description': 'Produces both the conceptual model and the runnable migration in one prompt, skipping manual ERD.',
        'content': (
            'Design a normalized database schema for [feature/domain]. '
            'List entities, fields with types, primary/foreign keys, indexes, and any required constraints (unique, not-null, check). '
            'Flag any denormalization tradeoffs and explain why. '
            'Output as a migration file using [Prisma/SQLAlchemy/Drizzle/raw SQL].'
        ),
        'tags': 'database,schema-design,migrations,sql',
        'project_type_hint': 'api,web_app,saas',
    },
    {
        'title': 'Authentication System Scaffold',
        'category': 'Backend',
        'description': 'Builds a secure auth system and explicitly surfaces security tradeoffs for human review.',
        'content': (
            'Implement [JWT / session-based] authentication for this [framework] app: '
            'signup, login, logout, refresh-token rotation, password hashing with bcrypt/argon2, '
            'and middleware to protect routes. '
            'Use environment variables for secrets (never hardcode). '
            'Add rate limiting on the login route. '
            'List security tradeoffs you made and what I should review before production.'
        ),
        'tags': 'authentication,jwt,security,middleware',
        'project_type_hint': 'web_app,saas,api',
    },
    {
        'title': 'Backend Refactor — Don\'t Change the Interface',
        'category': 'Backend',
        'description': 'The most copy-pasted inline-edit refactor prompt — minimal diffs, keeps PRs reviewable.',
        'content': (
            'Refactor this for readability. '
            'Extract complex logic into well-named helper functions. '
            'Simplify deeply nested conditionals. '
            'Use descriptive variable names. '
            'Do not change the external interface or behavior. '
            'Make minimal diffs — only change what\'s necessary, keep existing style/comments. '
            'Output as SEARCH/REPLACE blocks.'
        ),
        'tags': 'refactoring,minimal-diff,search-replace,readability',
        'project_type_hint': '',
    },
    {
        'title': 'Performance Optimization Pass',
        'category': 'Backend',
        'description': 'Standard pre-launch bottleneck analysis targeting concrete categories, not vague "make it faster".',
        'content': (
            'Identify execution bottlenecks in this code: '
            'nested loops, blocking I/O, expensive DB calls, serialization overhead, repeated computations. '
            'For each, recommend a precise fix with before/after complexity or expected latency impact. '
            'Don\'t change behavior — only performance characteristics.'
        ),
        'tags': 'performance,optimization,bottlenecks,profiling',
        'project_type_hint': '',
    },

    # ── Security ──────────────────────────────────────────────────────────────
    {
        'title': 'OWASP Top 10 Audit',
        'category': 'Security',
        'description': 'Standardized, checklist-anchored security pass — easy to act on and repeat each release.',
        'content': (
            'Audit this codebase against the OWASP Top 10: '
            'injection, broken auth, sensitive data exposure, XXE, broken access control, security misconfiguration, '
            'XSS, insecure deserialization, vulnerable components, insufficient logging. '
            'For each category found, report: severity, file/line, exploit scenario, and a concrete fix. '
            'Skip categories with no findings — don\'t pad the report.'
        ),
        'tags': 'owasp,security-audit,vulnerability-scan,compliance',
        'project_type_hint': 'cybersecurity,web_app,saas,api',
    },
    {
        'title': 'JWT / Auth Token Security Review',
        'category': 'Security',
        'description': 'Targets JWT misconfiguration specifically — one of the most common AI-generated-code security defects.',
        'content': (
            'Review this authentication implementation specifically for: '
            'token storage location (localStorage vs httpOnly cookie), '
            'token expiry and refresh rotation, '
            'signature algorithm (reject \'none\'/weak algos), '
            'secret management, '
            'CSRF protection if cookies are used, '
            'and replay-attack resistance. '
            'Report only exploitable issues, ranked by severity.'
        ),
        'tags': 'jwt,token-security,csrf,session-management',
        'project_type_hint': 'cybersecurity,web_app,api',
    },
    {
        'title': 'Pre-Release Production Audit (Adversarial)',
        'category': 'Security',
        'description': 'Switches the model\'s frame from author to attacker — documented to catch real production bugs.',
        'content': (
            'Pretend you are performing a final pre-release audit, thinking like an attacker, not the author. '
            'Identify anything that could break in production, cause a data leak, race condition, or crash under load. '
            'Provide exact fixes, not just descriptions. '
            'Only report high/critical severity — no nitpicks.'
        ),
        'tags': 'adversarial-review,race-conditions,pre-release,critical-bugs',
        'project_type_hint': 'cybersecurity,web_app,saas',
    },
    {
        'title': 'Rate Limiting Implementation',
        'category': 'Security',
        'description': 'The standard "we forgot this" gap-filler for MVP backends before production traffic.',
        'content': (
            'Add rate limiting to [route(s)/API]: [N requests per window] per [IP/user/API key]. '
            'Use [Redis/in-memory/middleware library] appropriate for our stack. '
            'Return proper 429 responses with `Retry-After` headers. '
            'Make it configurable via environment variables, and add a bypass for internal/health-check routes.'
        ),
        'tags': 'rate-limiting,ddos-protection,middleware,api-security',
        'project_type_hint': 'api,web_app,saas',
    },
    {
        'title': 'Dependency / Supply-Chain Vulnerability Scan',
        'category': 'Security',
        'description': 'Mitigates supply-chain attack risk — flagged as a top 2026 risk for AI-assisted projects.',
        'content': (
            'Scan `package.json`/`requirements.txt`/`go.mod` for known-vulnerable or abandoned dependencies. '
            'Flag anything with no updates in 18+ months, known CVEs, or typosquatting risk. '
            'Recommend safe upgrade paths and note any breaking changes I should expect.'
        ),
        'tags': 'supply-chain,dependency-audit,cve,vibe-coding-security',
        'project_type_hint': '',
    },

    # ── Project Audit ─────────────────────────────────────────────────────────
    {
        'title': 'Full Technical Debt Assessment',
        'category': 'Project Audit',
        'description': 'Structured repeatable audit with urgency tiers — better than open-ended "review my code".',
        'content': (
            'Perform a comprehensive technical debt assessment: '
            '1) outdated dependencies/framework versions '
            '2) deprecated API calls '
            '3) hardcoded config values that should be env vars '
            '4) copy-pasted duplicate code blocks '
            '5) critical modules lacking unit tests '
            '6) overly complex functions (cyclomatic complexity > 15). '
            'Sort findings by urgency: Blocker > High > Medium > Low.'
        ),
        'tags': 'technical-debt,codebase-audit,maintainability',
        'project_type_hint': '',
    },
    {
        'title': 'PR / Diff Review — Senior Engineer Lens',
        'category': 'Project Audit',
        'description': 'Mirrors exactly what a human reviewer checks on every PR, keeping signal-to-noise high.',
        'content': (
            'Review the diff between this branch and main as a senior engineer would: '
            '1) What\'s the purpose of this PR (inferred from the diff)? '
            '2) Is the change complete — anything missing? '
            '3) Does it introduce regressions? '
            '4) Is test coverage sufficient? '
            '5) Any unnecessary changes (debug code, formatting noise)? '
            'Report only High/Critical issues. Do not nitpick style.'
        ),
        'tags': 'pr-review,code-review,diff-analysis,regression-check',
        'project_type_hint': '',
    },
    {
        'title': 'Dead Code / Unused Asset Finder',
        'category': 'Project Audit',
        'description': 'High-value, low-risk cleanup task — tedious by hand but mechanical for an agent with full-repo context.',
        'content': (
            'Audit the codebase for all unused files, functions, classes, and variables that can be safely deleted. '
            'Cross-reference imports/exports across the whole repo, not just a single file. '
            'List each finding with confidence level (safe to delete / needs verification) before removing anything.'
        ),
        'tags': 'dead-code,cleanup,unused-exports,repo-hygiene',
        'project_type_hint': '',
    },
    {
        'title': 'Scalability / Architecture Review',
        'category': 'Project Audit',
        'description': 'Forces a concrete "what breaks first" answer — useful before fundraising or launch.',
        'content': (
            'Assess whether this architecture can handle [target: e.g., 10x current traffic / thousands of concurrent users]. '
            'Highlight weak points: locking issues, message-queue design, caching strategy, database query patterns, single points of failure. '
            'State explicitly whether the system can scale horizontally or vertically, and what would break first under load.'
        ),
        'tags': 'scalability,architecture-review,load-testing,bottlenecks',
        'project_type_hint': 'saas,api,web_app',
    },
    {
        'title': 'CLAUDE.md / Project-Memory Generation',
        'category': 'Project Audit',
        'description': 'Solves the "re-explaining my project every session" problem — written once, read automatically.',
        'content': (
            'Analyze this codebase and generate a `CLAUDE.md` (or `AGENTS.md`) file: '
            'project overview, tech stack, directory structure, coding conventions actually observed in the code (not assumed), '
            'how to run tests/lint/build, and any \'gotchas\' a new contributor should know. '
            'Keep it concise — this gets loaded into every future session.'
        ),
        'tags': 'project-memory,claude-md,agent-context,onboarding',
        'project_type_hint': '',
    },

    # ── GitHub / DevOps ───────────────────────────────────────────────────────
    {
        'title': 'Dockerize an Existing App',
        'category': 'GitHub / DevOps',
        'description': 'Standard "make this deployable" prompt with the non-root/multi-stage/slim constraints AI often skips.',
        'content': (
            'Containerize this app: write a multi-stage Dockerfile (build stage + slim runtime stage), '
            'a `.dockerignore`, and a `docker-compose.yml` including [db/cache/etc.] services. '
            'Use the smallest reasonable base image, run as a non-root user, and expose only the necessary port. '
            'Explain any environment variables required at runtime.'
        ),
        'tags': 'docker,containerization,multi-stage-build,dockerfile',
        'project_type_hint': 'web_app,saas,api',
    },
    {
        'title': 'CI/CD Pipeline Generation',
        'category': 'GitHub / DevOps',
        'description': 'One of the highest time-savings prompts — CI/CD YAML is tedious and error-prone to hand-write.',
        'content': (
            'Generate a [GitHub Actions/GitLab CI] pipeline that: '
            'installs deps with caching, runs lint + typecheck + tests on every PR, builds the app, '
            'and deploys to [Vercel/Render/etc.] only on merge to main. '
            'Fail fast on any step. Include a status badge snippet for the README.'
        ),
        'tags': 'ci-cd,github-actions,automated-deploy,pipeline',
        'project_type_hint': '',
    },
    {
        'title': 'One-Click Deploy Prep',
        'category': 'GitHub / DevOps',
        'description': 'Turns "ready to deploy" into a checklist the agent executes — no more hunting for missed env vars.',
        'content': (
            'Prepare this repo for deployment on [Vercel/Render]: '
            'identify all required environment variables and generate a `.env.example`, '
            'add build/start scripts if missing, '
            'flag anything hardcoded that should be config, '
            'and write a short DEPLOYMENT.md with the exact steps.'
        ),
        'tags': 'vercel,render,deployment-checklist,env-vars',
        'project_type_hint': 'website,web_app,saas',
    },
    {
        'title': 'Production Hardening Pass',
        'category': 'GitHub / DevOps',
        'description': 'Codifies "things every prod app needs but vibe-coded MVPs skip" into one repeatable pass.',
        'content': (
            'Harden this app for production: enforce HTTPS, set secure/HttpOnly/SameSite cookie flags, '
            'add security headers (CSP, HSTS, X-Frame-Options), disable debug mode and verbose error messages, '
            'ensure secrets come from env/secret manager (not committed files), '
            'and add basic health-check + readiness endpoints.'
        ),
        'tags': 'production-hardening,security-headers,env-config,observability',
        'project_type_hint': 'web_app,saas,api',
    },
    {
        'title': 'Environment Configuration Cleanup',
        'category': 'GitHub / DevOps',
        'description': 'Fixes config drift between .env files — run before onboarding new devs or new environments.',
        'content': (
            'Audit all environment variable usage across the codebase. '
            'Generate a single `.env.example` covering every variable referenced, '
            'grouped by concern (db, auth, third-party APIs, feature flags). '
            'Flag any secrets that may be hardcoded instead of using env vars.'
        ),
        'tags': 'env-config,secrets-management,onboarding,devops',
        'project_type_hint': '',
    },

    # ── AI / Prompt Engineering ───────────────────────────────────────────────
    {
        'title': 'Plan Then Implement Loop',
        'category': 'AI / Prompt Engineering',
        'description': 'The most cited fix for "the agent rewrote half my codebase for a small change." Forces deliberate scoping.',
        'content': (
            'Don\'t write any code yet. '
            'First, explore the relevant files and give me a plan: '
            'what files you\'ll touch, what you\'ll change in each, and any open questions. '
            'Wait for my approval before implementing.'
        ),
        'tags': 'plan-mode,agent-workflow,scoping,guardrails',
        'project_type_hint': '',
    },
    {
        'title': 'Scoped Bug-Fix Prompt',
        'category': 'AI / Prompt Engineering',
        'description': 'Combines precise file targeting, minimal context, and constrained output — cuts token spend 40–70%.',
        'content': (
            '`@buggy-file.ts` — this throws \'[error message]\' on line [N] when [condition]. '
            'Fix it safely, add a guard, and add a unit-test snippet. '
            'Be concise: only SEARCH/REPLACE blocks plus a 1–2 sentence explanation. '
            'No chit-chat, no markdown fluff.'
        ),
        'tags': 'bug-fix,token-efficiency,search-replace,debugging',
        'project_type_hint': '',
    },
    {
        'title': 'Test-First Verify Loop',
        'category': 'AI / Prompt Engineering',
        'description': 'Creates a tight, low-token feedback loop — human runs tests and pastes failing output back.',
        'content': (
            'For this feature: '
            '1) First write unit tests that would pass if it works correctly (happy path, edge cases — empty/null/boundary, error cases). '
            '2) Then implement the minimal code to make those tests pass. '
            '3) Output tests and implementation separately so I can run them myself.'
        ),
        'tags': 'tdd,test-first,verification-loop,unit-tests',
        'project_type_hint': '',
    },
    {
        'title': 'Dedicated Security-Reviewer Subagent',
        'category': 'AI / Prompt Engineering',
        'description': 'Separates "can edit" agents from "can only audit" agents — an essential guardrail against prompt injection.',
        'content': (
            'You are a read-only security reviewer. You cannot write or edit files. '
            'Review the requested commit/diff/codebase for security issues only. '
            'Report findings with severity and exact location. '
            'You may say \'no issues found\' but may not approve a fix — only report. '
            'Be invoked as: "Use the security-reviewer subagent to review my last commit."'
        ),
        'tags': 'subagent,security-reviewer,agent-guardrails,prompt-injection-defense',
        'project_type_hint': 'cybersecurity',
    },
    {
        'title': 'Multi-File Batch Refactor / Orchestration',
        'category': 'AI / Prompt Engineering',
        'description': 'Per-file confirmation prevents silently inconsistent changes across large mechanical refactors.',
        'content': (
            'This change needs to be applied consistently across [N] files matching [pattern]. '
            'First, identify every file affected and the exact change needed per file. '
            'Then apply the change file-by-file, confirming each diff before moving to the next. '
            'Stop and ask if any file doesn\'t match the expected pattern.'
        ),
        'tags': 'batch-refactor,multi-file-edit,large-scale-change,orchestration',
        'project_type_hint': '',
    },
    {
        'title': 'Index of Functions (Context-Saving Pattern)',
        'category': 'AI / Prompt Engineering',
        'description': 'Cuts token usage dramatically on large codebases — agent reads the index instead of full files.',
        'content': (
            'For each large source file (>300 lines), generate a sibling `.md` file listing every function/class '
            'with its signature, parameters, and a one-line purpose description. '
            'Keep these updated as the file changes, and reference them instead of re-reading the full file in future sessions.'
        ),
        'tags': 'context-management,token-efficiency,large-codebases,function-index',
        'project_type_hint': '',
    },
    {
        'title': '.cursorrules / CLAUDE.md House Rules Template',
        'category': 'AI / Prompt Engineering',
        'description': 'Eliminates restating house conventions in every prompt — the most universally adopted "set it once" pattern.',
        'content': (
            'Tech stack: [list]. '
            'Coding standards: follow ESLint/Prettier config; commit messages follow Conventional Commits; '
            'use the repository pattern in `services/` for data access; minimum 80% test coverage on new code. '
            'Local runbook: run `[lint cmd]` and `[test cmd]` before marking any task done. '
            'Off-limits: never touch `[dir]` without explicit approval.'
        ),
        'tags': 'cursorrules,claude-md,house-rules,project-conventions',
        'project_type_hint': '',
    },

    # ── Productivity ──────────────────────────────────────────────────────────
    {
        'title': 'Feature → Task Breakdown',
        'category': 'Productivity',
        'description': 'Converts vague feature requests into a sequenced backlog without a PM — solo/small-team essential.',
        'content': (
            'Break down this feature into atomic, implementable tasks: [feature description]. '
            'Each task should be completable in <4 hours. '
            'Group by: Backend, Frontend, Testing, DevOps/Infra. '
            'Flag dependencies (task B requires task A). '
            'Output as a prioritized checklist, not prose.'
        ),
        'tags': 'task-breakdown,project-planning,backlog,agile',
        'project_type_hint': '',
    },
    {
        'title': 'Sprint Planning Prompt',
        'category': 'Productivity',
        'description': 'Turns a messy backlog into a structured sprint with realistic capacity planning.',
        'content': (
            'I have [N hours] available this sprint. '
            'Here are my backlog tasks: [paste tasks]. '
            'Rank by impact/effort ratio. '
            'Suggest a sprint plan that fits within my capacity, includes one buffer task, '
            'and leaves 20% slack for unexpected issues. '
            'Flag any tasks with unclear scope that need refinement before starting.'
        ),
        'tags': 'sprint-planning,capacity-planning,backlog-refinement,solo-dev',
        'project_type_hint': '',
    },
    {
        'title': 'Daily Standup Generator',
        'category': 'Productivity',
        'description': 'Structured daily reflection that catches blockers early — especially useful for async teams.',
        'content': (
            'Based on my recent commits/tasks, generate my daily standup: '
            '1) What I completed yesterday '
            '2) What I\'m working on today '
            '3) Any blockers or dependencies I\'m waiting on. '
            'Keep it to 3 bullet points per section. Flag anything that looks stuck (no commits in 2+ days).'
        ),
        'tags': 'standup,daily-planning,async-team,blockers',
        'project_type_hint': '',
    },

    # ── Documentation ─────────────────────────────────────────────────────────
    {
        'title': 'README Generator',
        'category': 'Documentation',
        'description': 'Generates a complete, structured README that reads like a real open-source project.',
        'content': (
            'Generate a complete README.md for this project. '
            'Include: project description (what it does, who it\'s for, why it exists), '
            'tech stack badges, installation steps (with actual commands), '
            'usage examples with real sample output, '
            'environment variable table, '
            'contributing guide (one paragraph), '
            'and license. '
            'Use real content from the codebase — no placeholders.'
        ),
        'tags': 'readme,documentation,open-source,project-docs',
        'project_type_hint': '',
    },
    {
        'title': 'API Documentation Generator',
        'category': 'Documentation',
        'description': 'Produces OpenAPI-compatible documentation from existing route code — faster than hand-writing.',
        'content': (
            'Document all API endpoints in this codebase. '
            'For each endpoint, include: HTTP method, path, auth requirement, '
            'request body schema (with types and required fields), '
            'response schema (success and error cases), '
            'and one curl example. '
            'Format as OpenAPI 3.0 YAML or a structured Markdown doc.'
        ),
        'tags': 'api-docs,openapi,swagger,endpoint-documentation',
        'project_type_hint': 'api,web_app,saas',
    },
    {
        'title': 'Architecture Decision Record (ADR)',
        'category': 'Documentation',
        'description': 'Captures the "why" of important decisions — reduces future "why did we do this?" confusion.',
        'content': (
            'Write an Architecture Decision Record (ADR) for this decision: [decision]. '
            'Include: '
            'Status (Proposed/Accepted/Deprecated), '
            'Context (why this decision was needed), '
            'Decision (what we chose), '
            'Consequences (what this enables and what it makes harder), '
            'Alternatives considered (with brief pros/cons). '
            'Keep it under one page.'
        ),
        'tags': 'adr,architecture,decisions,documentation',
        'project_type_hint': '',
    },
]


def _seed_prompts():
    """Seed built-in prompts if none exist."""
    if Prompt.query.filter_by(is_builtin=True).first():
        return
    for p in BUILTIN_PROMPTS:
        prompt = Prompt(
            title=p['title'],
            category=p['category'],
            description=p.get('description', ''),
            content=p['content'],
            tags=p.get('tags', ''),
            project_type_hint=p.get('project_type_hint', ''),
            is_builtin=True,
        )
        db.session.add(prompt)
    db.session.commit()


@prompts_bp.route('/')
def index():
    _seed_prompts()

    search = request.args.get('q', '').strip()
    category_filter = request.args.get('category', '')
    sort = request.args.get('sort', 'category')
    show_favorites = request.args.get('favorites', '0') == '1'
    project_id = request.args.get('project_id', type=int)

    q = Prompt.query

    if search:
        q = q.filter(
            db.or_(
                Prompt.title.ilike(f'%{search}%'),
                Prompt.description.ilike(f'%{search}%'),
                Prompt.content.ilike(f'%{search}%'),
                Prompt.tags.ilike(f'%{search}%'),
            )
        )
    if category_filter:
        q = q.filter_by(category=category_filter)
    if show_favorites:
        q = q.filter_by(is_favorite=True)

    # Suggested prompts for project type
    suggested = []
    project = None
    if project_id:
        project = Project.query.get(project_id)
        if project:
            suggested = Prompt.query.filter(
                Prompt.project_type_hint.ilike(f'%{project.project_type}%')
            ).limit(6).all()

    sort_map = {
        'category': [Prompt.category, Prompt.title],
        'recent': [Prompt.last_used_at.desc().nullslast(), Prompt.created_at.desc()],
        'popular': [Prompt.use_count.desc(), Prompt.title],
        'favorites': [Prompt.is_favorite.desc(), Prompt.use_count.desc()],
    }
    order = sort_map.get(sort, [Prompt.category, Prompt.title])
    for col in order:
        q = q.order_by(col)

    prompts = q.all()

    categories = sorted(set(p.category for p in Prompt.query.all()))
    recent_prompts = Prompt.query.filter(
        Prompt.last_used_at.isnot(None)
    ).order_by(Prompt.last_used_at.desc()).limit(5).all()

    projects = Project.query.filter_by(archived=False).order_by(Project.title).all()

    return render_template('prompts/index.html',
        prompts=prompts,
        categories=categories,
        category_filter=category_filter,
        search=search,
        sort=sort,
        show_favorites=show_favorites,
        suggested=suggested,
        project=project,
        project_id=project_id,
        recent_prompts=recent_prompts,
        projects=projects,
    )


@prompts_bp.route('/create', methods=['GET', 'POST'])
def create():
    _seed_prompts()
    categories = sorted(set(p.category for p in Prompt.query.all()))

    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        content = request.form.get('content', '').strip()
        if not title or not content:
            flash('Title and content are required.', 'error')
            return render_template('prompts/create.html', categories=categories, form=request.form)

        prompt = Prompt(
            title=title,
            category=request.form.get('category', 'Productivity'),
            description=request.form.get('description', ''),
            content=content,
            tags=request.form.get('tags', ''),
            project_type_hint=request.form.get('project_type_hint', ''),
        )
        db.session.add(prompt)
        db.session.commit()
        flash('Prompt created!', 'success')
        return redirect(url_for('prompts.index'))

    return render_template('prompts/create.html', categories=categories, form={})


@prompts_bp.route('/<int:prompt_id>/edit', methods=['GET', 'POST'])
def edit(prompt_id):
    prompt = Prompt.query.get_or_404(prompt_id)
    categories = sorted(set(p.category for p in Prompt.query.all()))

    if request.method == 'POST':
        prompt.title = request.form.get('title', prompt.title).strip()
        prompt.category = request.form.get('category', prompt.category)
        prompt.description = request.form.get('description', prompt.description)
        prompt.content = request.form.get('content', prompt.content)
        prompt.tags = request.form.get('tags', prompt.tags)
        prompt.project_type_hint = request.form.get('project_type_hint', prompt.project_type_hint or '')
        prompt.updated_at = datetime.utcnow()
        db.session.commit()
        flash('Prompt updated!', 'success')
        return redirect(url_for('prompts.index'))

    return render_template('prompts/edit.html', prompt=prompt, categories=categories)


@prompts_bp.route('/<int:prompt_id>/delete', methods=['POST'])
def delete(prompt_id):
    prompt = Prompt.query.get_or_404(prompt_id)
    db.session.delete(prompt)
    db.session.commit()
    flash('Prompt deleted.', 'success')
    return redirect(url_for('prompts.index'))


@prompts_bp.route('/<int:prompt_id>/favorite', methods=['POST'])
def toggle_favorite(prompt_id):
    prompt = Prompt.query.get_or_404(prompt_id)
    prompt.is_favorite = not prompt.is_favorite
    db.session.commit()
    return jsonify({'success': True, 'is_favorite': prompt.is_favorite})


@prompts_bp.route('/<int:prompt_id>/use', methods=['POST'])
def use_prompt(prompt_id):
    """Track prompt usage for recency and popularity."""
    prompt = Prompt.query.get_or_404(prompt_id)
    prompt.use_count = (prompt.use_count or 0) + 1
    prompt.last_used_at = datetime.utcnow()
    db.session.commit()
    return jsonify({'success': True, 'content': prompt.content, 'use_count': prompt.use_count})


@prompts_bp.route('/<int:prompt_id>/duplicate', methods=['POST'])
def duplicate(prompt_id):
    """Duplicate a prompt for customization."""
    original = Prompt.query.get_or_404(prompt_id)
    copy = Prompt(
        title=f'{original.title} (Copy)',
        category=original.category,
        description=original.description,
        content=original.content,
        tags=original.tags,
        project_type_hint=original.project_type_hint or '',
        is_builtin=False,
    )
    db.session.add(copy)
    db.session.commit()
    flash(f'Duplicated "{original.title}". Edit your copy below.', 'success')
    return redirect(url_for('prompts.edit', prompt_id=copy.id))
