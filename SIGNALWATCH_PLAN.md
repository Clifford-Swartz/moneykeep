# SignalWatch — Media Intelligence Platform

## Overview

A media monitoring and analysis tool that tracks press coverage for a target organization (Anthropic as reference implementation), detects narrative trends, and delivers actionable intelligence. Three capabilities in one platform:

1. **Daily Press Clips Digest** — collect, categorize, summarize, deliver
2. **Rapid-Response Alerts** — spike detection and narrative triggers
3. **Message Pull-Through Tracker** — measure whether key messages land accurately in coverage

## Lessons Applied From MoneyKeep

| Problem in MoneyKeep | Fix in SignalWatch |
|---|---|
| Empty tests/ directory | Pytest from day one, fixtures per pipeline stage |
| ~90 root-level one-off scripts | Clean CLI with subcommands via Typer |
| Mix of loguru and stdlib logging | Single logging approach (loguru) |
| `verify=False` SSL bypasses | Proper cert handling everywhere |
| Hardcoded timeouts and batch sizes | All thresholds/schedules in config |
| Multiple fix_*/reanalyze_* scripts | Get the pipeline right the first time with validation |
| SQLite only | SQLite default, PostgreSQL-ready via config |
| No containerization | Docker Compose for one-command setup |
| Inconsistent error handling | Structured error types, no bare except |

## Analysis Engine: Claude CLI Technique

Instead of API calls, analysis runs through Claude CLI invocations. This keeps costs minimal while accessing the full model capability. The pattern:

- Pipe content into `claude` CLI via subprocess
- Use system prompts stored as text files for each analysis type (sentiment, categorization, pull-through scoring)
- Parse structured output (JSON mode)
- Batch articles into single prompts where possible to reduce invocations

Prompt templates live in `prompts/` as plain text files — easy to iterate without code changes.

```
prompts/
  sentiment.txt        # Score article sentiment toward target org
  categorize.txt       # Assign topic categories
  pullthrough.txt      # Score message accuracy and presence
  spike_narrative.txt  # Classify what narrative a spike represents
  digest_summary.txt   # Generate the morning digest summary
```

### CLI Wrapper Pattern

```python
import subprocess
import json

def analyze(content: str, prompt_template: str, system_prompt_path: str) -> dict:
    """Run analysis through Claude CLI, return structured JSON."""
    with open(system_prompt_path) as f:
        system = f.read()

    result = subprocess.run(
        ["claude", "-p", "--output-format", "json", "--system", system],
        input=f"{prompt_template}\n\n{content}",
        capture_output=True,
        text=True,
        timeout=120,
    )
    return json.loads(result.stdout)
```

This approach:
- No API key management
- No token counting or billing logic
- Leverages whatever model the user has configured in their CLI
- Prompt iteration is just editing a text file

## Architecture

```
signalwatch/
├── src/
│   ├── ingest/                # Data collection layer
│   │   ├── base.py            # Abstract source interface
│   │   ├── rss.py             # RSS/Atom feed parser (feedparser)
│   │   ├── newsapi.py         # News API client
│   │   ├── twitter.py         # X/Twitter API v2
│   │   └── registry.py        # Source registration and discovery
│   ├── analysis/              # Processing pipeline
│   │   ├── claude_runner.py   # Claude CLI wrapper
│   │   ├── sentiment.py       # Sentiment scoring
│   │   ├── topics.py          # Topic categorization
│   │   ├── pullthrough.py     # Message pull-through scoring
│   │   └── spikes.py          # Volume/narrative spike detection
│   ├── delivery/              # Output layer
│   │   ├── slack.py           # Slack webhook (requests, no SDK needed)
│   │   ├── email.py           # Email digest (SMTP)
│   │   └── templates/         # Jinja2 templates for both formats
│   ├── storage/
│   │   ├── models.py          # SQLAlchemy ORM models
│   │   └── db.py              # Session management, connection pooling
│   ├── scheduler/
│   │   └── jobs.py            # APScheduler job definitions
│   └── config/
│       └── settings.py        # Pydantic BaseSettings (env + yaml)
├── prompts/                   # Claude CLI prompt templates
├── cli.py                     # Typer CLI entry point
├── tests/
│   ├── conftest.py            # Shared fixtures (db, mock sources)
│   ├── test_ingest/
│   ├── test_analysis/
│   ├── test_delivery/
│   └── test_storage/
├── pyproject.toml             # Modern Python packaging, dependencies
├── docker-compose.yml
├── Dockerfile
└── CLAUDE.md                  # Project conventions for Claude Code
```

## Data Models

### Article
The core entity. Everything flows through this.

```python
class Article(Base):
    __tablename__ = "articles"

    id: int                    # primary key
    source_type: str           # rss | newsapi | twitter
    source_name: str           # "TechCrunch RSS", "NYT API", etc.
    external_id: str           # dedupe key (URL hash or platform ID)
    url: str
    title: str
    content: str               # full text or best available
    author: str | None
    published_at: datetime
    collected_at: datetime

    # Analysis results (populated by pipeline)
    sentiment_score: float | None      # -1.0 to 1.0
    sentiment_label: str | None        # positive | negative | neutral | mixed
    topics: str | None                 # JSON array of topic tags
    relevance_score: float | None      # 0.0 to 1.0
    pullthrough_scores: str | None     # JSON: {message_key: {present: bool, accurate: bool, score: float}}
    analysis_raw: str | None           # Full JSON response from Claude

    # Alerting
    alert_fired: bool                  # Whether this article triggered an alert
```

### KeyMessage
Defines the messages to track for pull-through analysis.

```python
class KeyMessage(Base):
    __tablename__ = "key_messages"

    id: int
    label: str              # "safety", "responsible_scaling", "beneficial_ai"
    description: str        # Full description for prompt context
    keywords: str           # JSON array of related terms
    active: bool            # Toggle without deleting
```

### AlertRule
Configurable alert definitions.

```python
class AlertRule(Base):
    __tablename__ = "alert_rules"

    id: int
    name: str
    rule_type: str           # "spike" | "keyword" | "narrative" | "sentiment_shift"
    config: str              # JSON: thresholds, keywords, window sizes
    delivery_channel: str    # "slack" | "email" | "both"
    active: bool
    last_triggered: datetime | None
```

### DigestRun
Track digest generation history.

```python
class DigestRun(Base):
    __tablename__ = "digest_runs"

    id: int
    run_at: datetime
    article_count: int
    delivery_channel: str
    status: str              # "sent" | "failed" | "dry_run"
    summary: str | None      # The generated summary text
```

## CLI Interface

All operations via Typer subcommands:

```bash
# Ingest
signal ingest              # Run all configured sources
signal ingest --source rss # Run only RSS feeds
signal ingest --dry-run    # Collect but don't persist

# Analysis
signal analyze             # Analyze all unprocessed articles
signal analyze --type sentiment
signal analyze --type pullthrough
signal analyze --reprocess --since 2024-01-01

# Digest
signal digest              # Generate and send morning digest
signal digest --preview    # Generate but don't send (print to stdout)
signal digest --channel slack
signal digest --channel email

# Alerts
signal alerts check        # Evaluate all active alert rules
signal alerts list         # Show configured rules
signal alerts add          # Interactive alert rule creation
signal alerts test         # Dry-run alert evaluation

# Pull-through
signal pullthrough report              # Generate pull-through report
signal pullthrough report --days 30    # Last 30 days
signal pullthrough messages list       # Show tracked key messages
signal pullthrough messages add        # Add a new key message

# Admin
signal sources list        # Show configured sources
signal sources add         # Add a new source
signal db migrate          # Run Alembic migrations
signal db stats            # Article counts, date ranges, etc.
```

## Feature Details

### 1. Daily Press Clips Digest

**Ingest pipeline:**
- RSS: `feedparser` library, poll configured feeds on schedule
- News API: newsapi.org or similar, keyword-based queries
- Twitter/X: API v2 search endpoint, track mentions and keywords

**Processing:**
- Deduplicate by URL hash (external_id)
- Run sentiment analysis via Claude CLI
- Categorize by topic (product, policy, safety, competition, partnerships, hiring, research)
- Score relevance to target organization

**Digest generation:**
- Jinja2 template renders a formatted summary
- Sections: top stories, by-topic breakdown, sentiment snapshot, notable quotes
- Claude CLI generates a narrative summary paragraph at the top
- Deliver via Slack webhook (POST with blocks payload) or SMTP email

**Schedule:**
- APScheduler cron trigger: ingest every 2 hours, digest at 7am

### 2. Rapid-Response Alerts

**Spike detection:**
- Sliding window: compare current hour's article count to trailing 24h average
- Z-score threshold (configurable, default 2.0) triggers alert
- Group spike articles and ask Claude CLI to classify the narrative

**Keyword/narrative alerts:**
- Configurable keyword lists per alert rule
- Regex or exact match against title + content
- Optional: Claude CLI classification for nuance ("is this a regulatory concern?")

**Sentiment shift alerts:**
- Rolling average sentiment per topic
- Alert when sentiment drops below threshold or shifts significantly

**Delivery:**
- Slack: formatted message with article links, sentiment indicator, narrative classification
- Email: HTML template with same content
- Cooldown period per rule to prevent alert fatigue

### 3. Message Pull-Through Tracker

**Key messages defined in config/DB:**
```yaml
key_messages:
  safety:
    description: "Anthropic prioritizes AI safety research and responsible development"
    keywords: ["safety", "responsible", "alignment", "interpretability"]
  responsible_scaling:
    description: "Anthropic follows a Responsible Scaling Policy for model deployment"
    keywords: ["responsible scaling", "RSP", "deployment", "safeguards"]
  beneficial_ai:
    description: "Anthropic's mission is building AI that is safe and beneficial"
    keywords: ["beneficial", "helpful", "harmless", "honest"]
```

**Pull-through scoring (via Claude CLI):**
For each article, the prompt asks Claude to evaluate:
- **Present:** Is the message mentioned or referenced? (bool)
- **Accurate:** Is the representation accurate to the org's actual position? (bool)
- **Prominent:** Is it a central theme or a passing mention? (1-5 scale)
- **Distortion:** Any misrepresentation or spin? (description if yes)

**Reporting:**
- Aggregate scores over time windows (7d, 30d, 90d)
- Per-message breakdown: presence rate, accuracy rate, average prominence
- Trend lines: are messages landing more or less over time?
- Source breakdown: which outlets carry messages most accurately?

## Configuration

Single `config.yaml` + `.env` for secrets:

```yaml
# config.yaml
target:
  name: "Anthropic"
  aliases: ["Anthropic PBC", "anthropic.com"]

sources:
  rss:
    - name: "TechCrunch AI"
      url: "https://techcrunch.com/category/artificial-intelligence/feed/"
      interval_minutes: 120
    - name: "The Verge AI"
      url: "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml"
      interval_minutes: 120
  newsapi:
    query: "Anthropic OR Claude AI"
    language: "en"
    interval_minutes: 60
  twitter:
    queries:
      - "Anthropic"
      - "@AnthropicAI"
    interval_minutes: 30

analysis:
  claude_cli_timeout: 120
  batch_size: 10          # Articles per Claude invocation
  prompts_dir: "prompts/"

alerts:
  cooldown_minutes: 60
  spike_zscore_threshold: 2.0
  spike_window_hours: 24

digest:
  schedule: "0 7 * * *"   # 7am daily
  channel: "slack"         # slack | email | both
  timezone: "US/Pacific"

delivery:
  slack:
    webhook_url: "${SLACK_WEBHOOK_URL}"
  email:
    smtp_host: "smtp.gmail.com"
    smtp_port: 587
    from: "${EMAIL_FROM}"
    to: ["comms-team@company.com"]
    password: "${EMAIL_PASSWORD}"

database:
  url: "sqlite:///data/signalwatch.db"

key_messages:
  safety:
    description: "Anthropic prioritizes AI safety research"
    keywords: ["safety", "responsible", "alignment", "interpretability"]
  responsible_scaling:
    description: "Anthropic follows a Responsible Scaling Policy"
    keywords: ["responsible scaling", "RSP", "safeguards"]
  beneficial_ai:
    description: "Building AI that is safe and beneficial"
    keywords: ["beneficial", "helpful", "harmless", "honest"]
```

```bash
# .env
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/xxx
NEWSAPI_KEY=xxx
TWITTER_BEARER_TOKEN=xxx
EMAIL_FROM=alerts@company.com
EMAIL_PASSWORD=xxx
```

## Dependencies

```toml
[project]
name = "signalwatch"
version = "0.1.0"
requires-python = ">=3.11"

dependencies = [
    "typer>=0.9",
    "sqlalchemy>=2.0",
    "alembic>=1.13",
    "pydantic-settings>=2.0",
    "feedparser>=6.0",
    "requests>=2.31",
    "jinja2>=3.1",
    "apscheduler>=3.10",
    "pyyaml>=6.0",
    "python-dotenv>=1.0",
    "loguru>=0.7",
    "beautifulsoup4>=4.12",
]

[project.optional-dependencies]
dev = [
    "pytest>=7.4",
    "pytest-cov>=4.1",
    "ruff>=0.1",
    "mypy>=1.7",
]

[project.scripts]
signal = "signalwatch.cli:app"
```

## Implementation Order

### Phase 1: Foundation
- [ ] Project scaffolding (pyproject.toml, directory structure, CLAUDE.md)
- [ ] Pydantic settings + config loading
- [ ] SQLAlchemy models + Alembic setup
- [ ] Claude CLI wrapper (claude_runner.py)
- [ ] Tests for config and db layer

### Phase 2: Ingest
- [ ] Base source interface
- [ ] RSS ingest with feedparser
- [ ] News API client
- [ ] Deduplication logic
- [ ] CLI: `signal ingest`
- [ ] Tests for each source + dedup

### Phase 3: Analysis
- [ ] Sentiment analysis prompt + pipeline
- [ ] Topic categorization prompt + pipeline
- [ ] Batch processing (multiple articles per CLI call)
- [ ] CLI: `signal analyze`
- [ ] Tests with mock Claude responses

### Phase 4: Digest
- [ ] Jinja2 templates (Slack blocks + HTML email)
- [ ] Digest generation logic
- [ ] Slack webhook delivery
- [ ] Email delivery
- [ ] CLI: `signal digest` + `--preview`
- [ ] Tests for rendering and delivery

### Phase 5: Alerts
- [ ] Spike detection (z-score over sliding window)
- [ ] Keyword matching rules
- [ ] Alert rule evaluation engine
- [ ] Cooldown logic
- [ ] CLI: `signal alerts`
- [ ] Tests for spike detection and rule evaluation

### Phase 6: Pull-Through
- [ ] Pull-through scoring prompt
- [ ] Per-article scoring pipeline
- [ ] Aggregation and reporting
- [ ] CLI: `signal pullthrough`
- [ ] Tests for scoring and aggregation

### Phase 7: Polish
- [ ] Scheduler integration (APScheduler)
- [ ] Docker Compose setup
- [ ] README with setup instructions
- [ ] End-to-end integration test
- [ ] Dry-run modes for all commands

## CLAUDE.md For the New Project

Drop this in the project root so Claude Code has context:

```markdown
# SignalWatch

Media intelligence platform. Monitors press coverage, detects narrative trends, delivers digests and alerts.

## Stack
- Python 3.11+, Typer CLI, SQLAlchemy 2.0, APScheduler
- Analysis via Claude CLI (subprocess), not API
- Slack webhooks + SMTP for delivery

## Conventions
- All config in config.yaml + .env for secrets
- Pydantic BaseSettings for config validation
- loguru for logging (no stdlib logging)
- Tests required for every module (pytest)
- Ruff for linting, mypy for type checking
- No bare except blocks — catch specific exceptions
- No verify=False or SSL bypasses
- Prompt templates in prompts/ as plain text files

## Key Commands
- `signal ingest` — collect from all sources
- `signal analyze` — run Claude analysis on unprocessed articles
- `signal digest` — generate and send daily digest
- `signal alerts check` — evaluate alert rules
- `signal pullthrough report` — message tracking report
```
