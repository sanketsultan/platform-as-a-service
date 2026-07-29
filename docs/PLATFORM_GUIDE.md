# Platform as a Service — Developer Guide

> Provision production-grade, Well-Architected infrastructure in minutes, not weeks.

---

## Quick Start

### 1. Start the platform locally

```bash
cd platform-as-a-service
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
make dev
```

API is now running at `http://localhost:8000`

### 2. Authenticate

```bash
# Via CLI
platform login --user your.name --team your-team --role admin

# Or get a token directly
curl -s -X POST http://localhost:8000/api/v1/auth/token \
  -H "Content-Type: application/json" \
  -d '{"user": "your.name", "team": "your-team", "roles": ["admin"]}'
```

### 3. Create your first resource

```bash
# Via CLI
platform create database --team payments --env development --size small --engine postgresql

# Via curl
curl -X POST http://localhost:8000/api/v1/resources \
  -H "Content-Type: application/json" \
  -d '{
    "kind": "Database",
    "team": "payments",
    "environment": "development",
    "region": "us-east-1",
    "size": "small",
    "spec": {"engine": "postgresql", "version": "15"},
    "metadata": {"ttl_hours": 48}
  }'
```

### 4. Provision it

```bash
platform provision <resource-id>
```

---

## Concepts

### Resource Kinds

| Kind | Description | Supported |
|------|-------------|-----------|
| `KubernetesCluster` | EKS cluster with managed node groups | ✓ |
| `Database` | RDS PostgreSQL/Aurora with all WA defaults | ✓ |
| `Network` | VPC with private subnets, NAT, flow logs | Planned |
| `Storage` | S3 with encryption, versioning, lifecycle | Planned |
| `Cache` | ElastiCache Redis with encryption, HA | Planned |
| `MessageQueue` | SQS/SNS with DLQ, encryption | Planned |

### Resource Lifecycle

```
┌──────────┐    ┌───────────┐    ┌──────────┐    ┌──────────────┐    ┌───────────────┐    ┌───────┐
│ REQUESTED│───►│ VALIDATED │───►│ APPROVED │───►│ PROVISIONING │───►│ BOOTSTRAPPING │───►│ READY │
└──────────┘    └───────────┘    └──────────┘    └──────────────┘    └───────────────┘    └───────┘
                      │                                                                       │
                      │ (needs manual approval)                                               │
                      ▼                                                                       ▼
                 wait for POST /approve                                               DECOMMISSIONING
                                                                                              │
                 Any state ───► FAILED (on error)                                             ▼
                                  │                                                        DELETED
                                  ├──► REQUESTED (retry)
                                  └──► DECOMMISSIONING (give up)
```

### Environments

| Environment | Behavior |
|-------------|----------|
| `production` | Multi-AZ, 30-day backups, deletion protection, manual approval for clusters, on-demand instances |
| `staging` | Multi-AZ optional, 7-day backups, spot instances, auto-approve for small/medium |
| `development` | Single-AZ, 3-day backups, spot instances, auto-approve, TTL required, scale-to-zero nights/weekends |

### Sizes

| Size | Cluster Nodes | DB Instance | Use Case |
|------|--------------|-------------|----------|
| `small` | 2 nodes (t4g.medium) | db.t4g.medium | Dev/testing |
| `medium` | 3 nodes (m6g.large) | db.r6g.large | Standard workloads |
| `large` | 5 nodes (m6g.xlarge) | db.r6g.xlarge | High-throughput |
| `xlarge` | 8 nodes (m6g.2xlarge) | db.r6g.2xlarge | Large-scale (requires approval) |

---

## Well-Architected Enforcement

Every resource is validated against all 6 pillars **before** provisioning:

### Security
- Encryption at rest (KMS) and in transit (TLS 1.2+)
- Private endpoints only (no public access)
- Per-resource IAM roles (least privilege)
- Secrets in Secrets Manager with auto-rotation
- Audit logging on all access
- Vulnerability scanning (Trivy, Falco)

### Reliability
- Multi-AZ for production
- Automated backups with tested restores
- Auto-scaling (cluster autoscaler, storage auto-grow)
- Health checks (readiness + liveness)
- Auto-healing (node replacement, pod restart)

### Cost Optimization
- Mandatory tagging (team, environment, cost center)
- TTL required for non-production (auto-decommission)
- Spot instances for dev/staging
- Scheduled scale-down (nights/weekends for non-prod)
- Budget alerts at 50%, 80%, 100%
- Right-sizing validation

### Performance Efficiency
- Graviton (ARM) instances by default
- Connection pooling (RDS Proxy)
- Performance Insights enabled
- VPC endpoints (no internet traversal)
- Right-sized defaults per workload profile

### Operational Excellence
- Full observability stack (Prometheus, Grafana, OTel)
- Structured logging with centralized aggregation
- Alert rules with linked runbooks
- GitOps change management (ArgoCD)
- Health monitoring dashboards

### Sustainability
- Graviton instances (better perf-per-watt)
- Scale-to-zero for non-production
- Carbon-aware region preferences
- Utilization monitoring (alert < 20%)

---

## API Reference

Interactive docs: `http://localhost:8000/docs` (Swagger UI) or `http://localhost:8000/redoc`

Full OpenAPI spec: `docs/api-reference.yaml`

### Key Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/api/v1/auth/token` | Get JWT access token |
| `POST` | `/api/v1/resources` | Create a resource |
| `GET` | `/api/v1/resources` | List resources (filterable) |
| `GET` | `/api/v1/resources/{id}` | Get resource details |
| `POST` | `/api/v1/resources/{id}/approve` | Manually approve |
| `POST` | `/api/v1/resources/{id}/provision` | Start provisioning |
| `DELETE` | `/api/v1/resources/{id}` | Decommission |
| `GET` | `/api/v1/resources/{id}/compliance` | Compliance report |
| `GET` | `/api/v1/resources/{id}/events` | Event audit trail |

---

## CLI Reference

```bash
# Authentication
platform login --user <name> --team <team> --role admin

# Create resources
platform create cluster --team payments --env production --size medium --region us-east-1 --cost-center eng-001
platform create database --team orders --env development --size small --engine postgresql

# Lifecycle management
platform list --team payments --env production
platform get <resource-id>
platform approve <resource-id>
platform provision <resource-id>
platform delete <resource-id>

# Compliance & observability
platform compliance <resource-id>
platform events <resource-id>

# JSON output for scripting
platform list --json-output
platform get <resource-id> --json-output
```

### Configuration

| Env Variable | Default | Description |
|-------------|---------|-------------|
| `PLATFORM_API_URL` | `http://localhost:8000` | API base URL |

Token is stored at `~/.platform/token` after `platform login`.

---

## Approval Rules

| Condition | Decision |
|-----------|----------|
| Non-production, small/medium | Auto-approved |
| Non-production, large | Auto-approved |
| Non-production, xlarge | Manual approval required |
| Production, small/medium Database/Storage | Auto-approved |
| Production, KubernetesCluster or Network | Manual approval required |
| Production, large/xlarge | Manual approval required |
| Any team over budget | Blocked |

---

## Bootstrap Steps

After infrastructure is provisioned, these steps run automatically:

### All Resources
1. **RBAC** — Namespace, team roles, resource quotas
2. **Network Policies** — Zero-trust deny-all, allow DNS/monitoring
3. **Observability** — Prometheus, Grafana dashboards, OTel, Fluentbit
4. **Security Agents** — Falco, Trivy Operator, OPA Gatekeeper
5. **Cost Controls** — Budget alerts, idle detection, scheduled scaling
6. **GitOps** — ArgoCD with env-aware sync policy

### Database-Specific (additional)
7. **Connection Pooler** — RDS Proxy with IAM auth + TLS
8. **Secrets Rotation** — Automatic rotation (30/60/90 days by env)
9. **Performance Insights** — Grafana dashboards + alert rules
10. **Application Users** — app/readonly/migration users in Secrets Manager
11. **Backup Verification** — Weekly test restores (production only)

---

## Project Structure

```
platform-as-a-service/
├── api/                        # FastAPI service
│   ├── app.py                  # Application factory
│   ├── schema/                 # Pydantic request/response models
│   ├── routes/                 # HTTP endpoints
│   │   ├── auth.py             # Token issuance
│   │   ├── health.py           # Liveness/readiness
│   │   └── resources.py        # Resource CRUD + lifecycle
│   └── middleware/             # Auth, rate-limit, request-id
├── core/                       # Domain logic (no framework deps)
│   ├── config.py               # Settings (pydantic-settings)
│   ├── models/                 # Domain entities
│   ├── orchestrator.py         # Lifecycle coordination
│   ├── state_machine.py        # State transitions
│   ├── events.py               # Domain events + event bus
│   └── policies/               # Validation, quota, approval
├── well_architected/           # 6-pillar policy engine
│   ├── validator.py            # Unified entry point
│   ├── security.py             # Pillar 2
│   ├── reliability.py          # Pillar 3
│   ├── performance.py          # Pillar 4
│   ├── cost_optimization.py    # Pillar 5
│   ├── operational.py          # Pillar 1
│   └── sustainability.py       # Pillar 6
├── provisioners/               # Infrastructure backends
│   ├── base.py                 # Provisioner interface + MockProvisioner
│   └── terraform/
│       ├── runner.py           # Terraform CLI executor
│       ├── provisioner.py      # Provisioner implementation
│       └── modules/
│           ├── eks-cluster/    # EKS Terraform module
│           └── rds-instance/   # RDS Terraform module
├── bootstrap/                  # Post-provision setup
│   ├── base.py                 # Step interface + orchestrator
│   ├── rbac.py                 # Kubernetes RBAC
│   ├── network_policies.py     # Zero-trust networking
│   ├── observability.py        # Monitoring stack
│   ├── security_agents.py      # Runtime security
│   ├── cost_controls.py        # Budget & scaling
│   ├── gitops.py               # ArgoCD
│   └── database.py             # DB-specific steps
├── cli/                        # CLI client
│   ├── main.py                 # Click commands
│   └── client.py               # HTTP client wrapper
├── tests/
│   ├── unit/                   # 55 unit tests
│   └── integration/            # 20 integration tests
├── Makefile                    # Dev commands
├── Dockerfile                  # Multi-stage production build
├── docker-compose.yaml         # Local dev (API + Postgres + Redis)
└── pyproject.toml              # Dependencies + tooling config
```

---

## Development

```bash
make setup           # Install dependencies
make dev             # Start API (hot-reload)
make test            # Run all 75 tests
make test-cov        # Tests with coverage
make lint            # Run ruff linter
make format          # Auto-format code
make docker-up       # Start with Docker Compose
```

---

## Roadmap

- [x] Phase 1: Domain models, state machine, Well-Architected engine, API
- [x] Phase 2: Terraform provisioner, EKS module, orchestrator, bootstrap
- [x] Phase 3: RDS provisioning, JWT auth, CLI client
- [ ] Phase 4: Day-2 operations (drift detection, TTL enforcement, upgrades)
- [ ] Phase 5: Networking & storage resources
- [ ] Phase 6: Developer portal UI
- [ ] Phase 7: Multi-cloud support (AKS, GKE)
- [ ] Phase 8: Cost dashboard & chargeback
