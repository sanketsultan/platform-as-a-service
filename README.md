# Platform as a Service

Internal self-service platform enabling teams to provision and manage infrastructure end-to-end — compute clusters, databases, networking, storage, and supporting services — through a unified API with built-in guardrails and compliance.

Every resource provisioned through this platform is **Well-Architected by default** — the six pillars of the AWS Well-Architected Framework are encoded into the platform's provisioners, policies, and bootstrap processes so teams get production-grade infrastructure without needing to be infrastructure experts.

## Overview

This platform provides a single paved road for engineering teams to request, provision, and manage all the infrastructure they need — without filing tickets or waiting on a platform team. Teams interact with a standardized API (or UI/CLI), and the platform handles provisioning, security baselines, policy enforcement, and Day-2 operations behind the scenes.

### What problems does this solve?

- **Slow provisioning** — teams wait days/weeks for infrastructure requests to be fulfilled manually
- **Configuration drift** — no two clusters or databases are set up the same way
- **Security gaps** — teams skip hardening steps when doing it themselves
- **No visibility** — leadership can't see what infrastructure exists, who owns it, or what it costs
- **Toil** — platform engineers spend time on repetitive provisioning instead of improving the platform
- **Well-Architected compliance** — teams don't have time to review every AWS pillar for every resource they spin up

---

## Well-Architected Framework — Built Into the Platform

This platform treats the six AWS Well-Architected pillars not as a review checklist, but as **product guarantees**. Every resource provisioned enforces these by default.

### Pillar 1: Operational Excellence

> *Run and monitor systems to deliver business value continuously.*

**What the platform enforces:**

- Every resource ships with structured logging, metrics, and tracing (OpenTelemetry) pre-configured
- Automated runbook links attached to every alert — no alert without a documented response
- Infrastructure as Code for everything — no manual changes, full audit trail
- Change management via GitOps — all mutations go through version control
- Post-deployment health validation before marking a resource as "ready"
- Event-driven notifications: teams get notified on state changes via webhook, Slack, or email

**Platform capabilities:**

| Capability | Implementation |
|------------|----------------|
| Observability bootstrap | Prometheus, Grafana dashboards, log aggregation auto-deployed |
| Runbook automation | Runbook templates linked to every provisioned resource type |
| Change tracking | Every mutation emits events to audit log with who/what/when |
| Health monitoring | Synthetic health checks + real-time status dashboard |
| Incident context | Resource metadata (owner, cost center, dependencies) available in one query |

---

### Pillar 2: Security

> *Protect information, systems, and assets through risk assessment and mitigation.*

**What the platform enforces:**

- Encryption at rest (KMS-managed keys) and in transit (TLS 1.2+ minimum) for every resource
- Least-privilege IAM roles generated per resource — no shared credentials
- Network isolation by default — private subnets, security groups, network policies
- Secret injection via Vault/Secrets Manager — never environment variables or config files
- Automated vulnerability scanning on all container images before deployment
- Identity federation — SSO/OIDC for all cluster and database access
- Audit logging — immutable, centralized, who did what and when

**Platform capabilities:**

| Capability | Implementation |
|------------|----------------|
| Identity & Access | OIDC federation, per-team RBAC, short-lived credentials |
| Data protection | KMS encryption at rest, TLS in transit, secrets rotation |
| Network security | VPC isolation, security groups, zero-trust network policies |
| Detection | GuardDuty, CloudTrail, Falco for runtime anomaly detection |
| Vulnerability management | Trivy/Snyk scanning in CI, ECR image scanning |
| Compliance | CIS benchmarks enforced, SOC2 controls mapped to provisioners |
| Incident response | Automated containment playbooks, forensic log retention |

---

### Pillar 3: Reliability

> *Ensure a workload performs correctly and consistently when expected.*

**What the platform enforces:**

- Multi-AZ deployment by default for all production resources
- Automated backups with tested restore procedures
- Health checks (readiness + liveness) configured on every workload
- Auto-scaling policies (HPA + cluster autoscaler) pre-configured
- Circuit breakers and retry logic in all service-to-service communication
- Chaos engineering hooks — platform supports fault injection for resilience testing
- Graceful degradation patterns built into service templates

**Platform capabilities:**

| Capability | Implementation |
|------------|----------------|
| Fault isolation | Multi-AZ spread, pod anti-affinity, blast-radius containment |
| Auto-healing | Node auto-repair, pod restart policies, self-healing clusters |
| Backup & recovery | Automated snapshots, cross-region replication, tested restores |
| Scaling | HPA on custom metrics, cluster autoscaler, predictive scaling |
| Dependency management | Circuit breakers, bulkheads, timeout propagation |
| Disaster recovery | RTO/RPO targets per environment tier, automated failover |
| Change management | Canary deployments, automatic rollback on error-rate spike |

---

### Pillar 4: Performance Efficiency

> *Use computing resources efficiently to meet requirements and maintain efficiency as demand changes.*

**What the platform enforces:**

- Right-sized defaults — t-shirt sizes (S/M/L) tuned to workload profiles with benchmarking data
- Instance type selection optimized for workload class (compute, memory, GPU, general)
- Caching layers (Redis/ElastiCache) available as catalog items with pre-tuned configs
- CDN and edge caching for web-facing services
- Connection pooling and keep-alive configured on all database and service connections
- Performance baselines established at provision time — drift detected automatically

**Platform capabilities:**

| Capability | Implementation |
|------------|----------------|
| Compute selection | Workload-profiled instance families, Graviton/ARM where applicable |
| Right-sizing | Continuous recommendations based on utilization data |
| Caching | Redis/Memcached as catalog items, pre-configured eviction policies |
| Database optimization | Read replicas, connection pooling, query performance insights |
| Network optimization | VPC endpoints, placement groups, enhanced networking |
| Benchmarking | Automated load tests on provision, performance regression detection |

---

### Pillar 5: Cost Optimization

> *Avoid unnecessary costs and run systems at the lowest price point.*

**What the platform enforces:**

- Mandatory tagging — team, environment, cost center, project on every resource
- TTL (time-to-live) required for all non-production resources — auto-decommission on expiry
- Spot/preemptible instances for non-critical workloads by default
- Reserved capacity recommendations surfaced per team
- Budget alerts — teams get notified at 50%, 80%, 100% of their allocated budget
- Idle resource detection — unused resources flagged and auto-scheduled for cleanup
- Cost dashboards per team, per environment, per resource type

**Platform capabilities:**

| Capability | Implementation |
|------------|----------------|
| Tagging enforcement | Policy engine rejects untagged resources |
| Lifecycle management | TTL-based expiry, scheduled scale-down (nights/weekends) |
| Pricing optimization | Spot for dev/test, Reserved/Savings Plans for prod |
| Budget controls | Per-team quotas, alerts at thresholds, hard caps optional |
| Visibility | Real-time cost dashboard, monthly reports, anomaly detection |
| Waste elimination | Idle resource scanner, orphaned volume cleanup, right-sizing alerts |
| Chargeback | Automated cost allocation reports to finance/leadership |

---

### Pillar 6: Sustainability

> *Minimize environmental impact of running cloud workloads.*

**What the platform enforces:**

- Efficient region selection — prefer regions with lower carbon intensity where latency allows
- Auto-scale-to-zero for non-production workloads outside business hours
- Graviton/ARM-based instances preferred for better performance-per-watt
- Container image optimization — minimal base images reduce compute waste
- Shared infrastructure where safe — multi-tenant clusters for dev/test environments
- Utilization targets — alert when resources are consistently under 20% utilized

**Platform capabilities:**

| Capability | Implementation |
|------------|----------------|
| Carbon-aware scheduling | Prefer low-carbon regions, time-shift batch workloads |
| Efficient compute | Graviton/ARM by default, right-sized instances |
| Scale-to-zero | Karpenter/KEDA for event-driven scaling, no idle capacity |
| Resource sharing | Namespace-per-team in shared clusters for non-prod |
| Optimization reports | Monthly sustainability metrics per team |
| Image efficiency | Distroless/Alpine base images, layer optimization |

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Consumer Layer                            │
│            CLI / UI / Backstage Plugin / API Client              │
└────────────────────────────┬────────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────────┐
│                     API Gateway (Layer 1)                        │
│  Authentication · Authorization · Validation · Rate Limiting    │
│  Quota checks · Idempotency · Request tracing                   │
└────────────────────────────┬────────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────────┐
│              Well-Architected Policy Engine (Layer 2)            │
│  Validates every request against all 6 pillars before approval  │
│  - Security: IAM least-privilege, encryption requirements       │
│  - Reliability: Multi-AZ, backup policies                       │
│  - Cost: Budget checks, TTL enforcement, tagging               │
│  - Performance: Right-sizing validation                         │
│  - Sustainability: Region selection, instance type preference   │
│  - Operational: Observability requirements met                  │
└────────────────────────────┬────────────────────────────────────┘
                             │
┌────────────────────────────▼────────────────────────────────────┐
│                  Orchestrator / State Machine (Layer 3)          │
│  Lifecycle management · Retry logic · Event emission            │
│  States: requested → validated → approved → provisioning →      │
│          bootstrapping → ready → updating → decommissioning →   │
│          deleted                                                 │
└─────────┬──────────────────┬───────────────────┬────────────────┘
          │                  │                   │
┌─────────▼─────┐  ┌────────▼────────┐  ┌──────▼───────────────┐
│ Provisioners  │  │  Bootstrapper   │  │  Day-2 Operator      │
│ (Layer 4)     │  │  (Layer 5)      │  │  (Layer 6)           │
│               │  │                 │  │                       │
│ - Terraform   │  │ - RBAC setup    │  │ - Auto-upgrades       │
│ - Crossplane  │  │ - Observability │  │ - Backup validation   │
│ - Helm        │  │ - Network policy│  │ - Cost optimization   │
│ - Cloud APIs  │  │ - GitOps agent  │  │ - Scaling adjustments │
│               │  │ - Security agent│  │ - TTL enforcement     │
│               │  │ - Cost tags     │  │ - Drift detection     │
└───────────────┘  └─────────────────┘  └───────────────────────┘
```

---

## Service Catalog

| Resource Type | Description | Well-Architected Defaults | Status |
|---------------|-------------|---------------------------|--------|
| Kubernetes Clusters | EKS / AKS / GKE | Multi-AZ, private API, OIDC auth, network policies, pod security | Planned |
| Databases | RDS, Aurora, Cloud SQL | Encrypted, multi-AZ, automated backups, connection pooling | Planned |
| Networking | VPCs, subnets, DNS zones, LBs | Private subnets, flow logs, NACLs, VPC endpoints | Planned |
| Storage | S3, EFS, persistent volumes | Encryption, lifecycle policies, versioning, access logging | Planned |
| Caching | ElastiCache, Memorystore | Multi-AZ, encryption in transit, auth enabled | Planned |
| Message Queues | SQS, SNS, Kafka (MSK) | Encryption, DLQ configured, retention policies | Planned |
| CI/CD Pipelines | GitHub Actions templates | Security scanning, artifact signing, SLSA compliance | Planned |
| Secrets Management | Vault, Secrets Manager | Auto-rotation, audit logging, lease-based access | Planned |
| Observability Stack | Prometheus, Grafana, Loki | Per-team dashboards, alert routing, retention policies | Planned |
| CDN / Edge | CloudFront, Cloud CDN | TLS, WAF rules, caching policies, origin protection | Planned |

---

## Key Design Principles

1. **Well-Architected by default** — every pillar is enforced at provision time, not as a post-hoc review. The platform *is* the Well-Architected Review.

2. **Golden path over golden cage** — provide an opinionated default that works for 90% of cases. Allow escape hatches for the remaining 10%, but make them explicit and auditable.

3. **Interface-first** — the API contract is the product. Implementation details (Terraform vs Crossplane, EKS vs GKE) are hidden behind stable interfaces.

4. **Safe defaults everywhere** — security, reliability, cost controls are opt-OUT, never opt-in. Teams must explicitly request weaker guarantees with documented justification.

5. **Async and event-driven** — provisioning takes minutes. The platform uses a state machine with events, not synchronous request/response for mutations.

6. **Idempotent operations** — every provisioner call can be safely retried. No partial states that require manual cleanup.

7. **Version all interfaces** — API versioning from day one. Never break existing consumers.

8. **Cost-aware by design** — tagging, TTLs, budget alerts, and right-sizing are not add-ons. They are core platform features.

9. **Observable from birth** — every resource is born with metrics, logs, traces, and dashboards. Observability is not something teams add later.

10. **Continuous compliance** — drift detection runs continuously. Resources that fall out of compliance are flagged, reported, and auto-remediated where safe.

---

## Project Structure

```
platform-as-a-service/
├── api/                        # API layer — routes, schemas, middleware
│   ├── schema/                 # OpenAPI specs, request/response models
│   ├── routes/                 # HTTP/gRPC handlers
│   └── middleware/             # Auth, rate-limit, request-id propagation
├── core/                       # Domain logic — no framework dependencies
│   ├── models/                 # Domain entities (Cluster, Database, Network)
│   ├── state_machine.py        # Lifecycle state transitions
│   ├── policies/               # Validation, quota, approval rules
│   └── events.py               # Domain event definitions
├── well_architected/           # Well-Architected pillar enforcement
│   ├── security.py             # Security policy checks and defaults
│   ├── reliability.py          # Reliability requirements and validation
│   ├── cost_optimization.py    # Cost controls, tagging, TTL enforcement
│   ├── performance.py          # Right-sizing, caching, scaling policies
│   ├── operational.py          # Observability, runbooks, change management
│   ├── sustainability.py       # Carbon-aware scheduling, efficiency rules
│   └── validator.py            # Unified validator (all pillars)
├── provisioners/               # Infrastructure backends (pluggable)
│   ├── base.py                 # Provisioner protocol/interface
│   ├── terraform/              # Terraform runner + modules
│   │   ├── modules/
│   │   │   ├── eks-cluster/    # EKS with Well-Architected defaults
│   │   │   ├── rds-instance/   # RDS with encryption, multi-AZ, backups
│   │   │   ├── vpc-network/    # VPC with private subnets, flow logs
│   │   │   └── s3-bucket/      # S3 with encryption, versioning, lifecycle
│   │   └── runner.py           # Terraform execution engine
│   ├── crossplane/             # Crossplane compositions (future)
│   └── helm/                   # Helm chart deployments
├── bootstrap/                  # Post-provision setup
│   ├── rbac.py                 # Team RBAC provisioning
│   ├── observability.py        # Monitoring/logging/tracing agents
│   ├── network_policies.py     # Zero-trust network setup
│   ├── security_agents.py      # Falco, GuardDuty, vulnerability scanning
│   ├── cost_controls.py        # Budget alerts, idle detection, scale-down
│   └── gitops.py               # ArgoCD/Flux bootstrapping
├── day2/                       # Day-2 operations automation
│   ├── upgrades.py             # Automated version upgrades
│   ├── backup_validator.py     # Backup verification (test restores)
│   ├── drift_detector.py       # Configuration drift detection
│   ├── cost_optimizer.py       # Right-sizing recommendations
│   ├── ttl_enforcer.py         # Auto-decommission expired resources
│   └── compliance_scanner.py   # Continuous Well-Architected compliance
├── infrastructure/             # IaC for the platform itself
│   ├── terraform/              # Platform infra (DB, queues, secrets)
│   └── kubernetes/             # Platform service deployments
├── cli/                        # CLI client for teams
├── tests/
│   ├── unit/
│   ├── integration/
│   └── e2e/
├── docs/
│   ├── adr/                    # Architecture Decision Records
│   ├── runbooks/               # Operational runbooks
│   ├── well-architected/       # Pillar implementation details
│   └── api-reference.yaml      # Generated API docs
├── Makefile                    # Build, test, lint, deploy targets
├── docker-compose.yaml         # Local development environment
└── README.md
```

---

## API Example

### Request a Kubernetes Cluster

```bash
curl -X POST https://platform.internal/api/v1/resources \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "kind": "KubernetesCluster",
    "team": "payments",
    "environment": "production",
    "spec": {
      "size": "medium",
      "region": "us-east-1",
      "kubernetes_version": "1.29",
      "addons": ["ingress-nginx", "cert-manager", "external-dns"]
    }
  }'
```

### Response

```json
{
  "id": "clstr-a1b2c3d4",
  "status": "validated",
  "kind": "KubernetesCluster",
  "team": "payments",
  "environment": "production",
  "created_at": "2026-07-29T10:30:00Z",
  "estimated_ready_at": "2026-07-29T10:45:00Z",
  "well_architected": {
    "security": "enforced",
    "reliability": "enforced",
    "cost_optimization": "enforced",
    "performance": "enforced",
    "operational_excellence": "enforced",
    "sustainability": "enforced"
  },
  "applied_defaults": {
    "multi_az": true,
    "encryption_at_rest": true,
    "encryption_in_transit": true,
    "private_api_endpoint": true,
    "network_policies": "deny-all-default",
    "observability": "full-stack",
    "backup_enabled": true,
    "auto_scaling": true,
    "cost_tags": ["team:payments", "env:production", "managed-by:platform"]
  },
  "links": {
    "self": "/api/v1/resources/clstr-a1b2c3d4",
    "credentials": "/api/v1/resources/clstr-a1b2c3d4/credentials",
    "events": "/api/v1/resources/clstr-a1b2c3d4/events",
    "compliance": "/api/v1/resources/clstr-a1b2c3d4/compliance",
    "cost": "/api/v1/resources/clstr-a1b2c3d4/cost"
  }
}
```

### Request a Database

```bash
curl -X POST https://platform.internal/api/v1/resources \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "kind": "Database",
    "team": "payments",
    "environment": "production",
    "spec": {
      "engine": "postgresql",
      "version": "15",
      "size": "medium",
      "region": "us-east-1",
      "high_availability": true
    }
  }'
```

### Check Compliance Status

```bash
curl https://platform.internal/api/v1/resources/clstr-a1b2c3d4/compliance \
  -H "Authorization: Bearer $TOKEN"
```

```json
{
  "resource_id": "clstr-a1b2c3d4",
  "overall_status": "compliant",
  "last_scanned_at": "2026-07-29T11:00:00Z",
  "pillars": {
    "security": {
      "status": "compliant",
      "checks_passed": 24,
      "checks_total": 24
    },
    "reliability": {
      "status": "compliant",
      "checks_passed": 18,
      "checks_total": 18
    },
    "cost_optimization": {
      "status": "warning",
      "checks_passed": 11,
      "checks_total": 12,
      "findings": [
        {
          "check": "right_sizing",
          "severity": "low",
          "message": "Node group utilization at 35% — consider scaling down",
          "recommendation": "Reduce node count from 6 to 4"
        }
      ]
    },
    "performance": { "status": "compliant", "checks_passed": 15, "checks_total": 15 },
    "operational_excellence": { "status": "compliant", "checks_passed": 20, "checks_total": 20 },
    "sustainability": { "status": "compliant", "checks_passed": 8, "checks_total": 8 }
  }
}
```

---

## Tech Stack

| Component | Technology | Rationale |
|-----------|-----------|-----------|
| API Service | Python (FastAPI) | Async-native, strong typing, Pydantic validation |
| State Management | PostgreSQL | ACID transactions for lifecycle state |
| Event Bus | Apache Kafka / AWS SNS+SQS | Async event propagation, audit trail |
| Provisioning | Terraform + provider modules | Multi-cloud, mature ecosystem |
| Policy Engine | OPA (Open Policy Agent) | Declarative policy, widely adopted |
| Compliance | AWS Config + custom rules | Continuous compliance monitoring |
| Secrets | HashiCorp Vault / AWS Secrets Manager | Dynamic secrets, rotation |
| Observability | OpenTelemetry → Prometheus + Grafana | Vendor-neutral instrumentation |
| Security Scanning | Trivy, Snyk, Falco | Image, dependency, and runtime security |
| Cost Management | AWS Cost Explorer + custom dashboards | Real-time cost attribution |
| CI/CD | GitHub Actions | Native to repo, extensible |

---

## Getting Started

### Prerequisites

- Python 3.11+
- Docker and Docker Compose
- Terraform 1.5+
- AWS CLI (configured) or equivalent cloud CLI
- OPA CLI (for policy development)

### Local Development

```bash
# Clone the repository
git clone https://github.com/sanketsultan/platform-as-a-service.git
cd platform-as-a-service

# Set up local environment
make setup

# Run the platform locally (API + DB + policy engine)
make dev

# Run tests
make test

# Run Well-Architected compliance checks locally
make compliance-check

# Lint and type-check
make lint
```

---

## Roadmap

- [ ] Phase 1: Domain models, state machine, Well-Architected policy engine
- [ ] Phase 2: Kubernetes cluster provisioning (EKS, single region)
- [ ] Phase 3: API layer with auth, validation, and pillar enforcement
- [ ] Phase 4: Bootstrap layer (observability, security, cost tagging)
- [ ] Phase 5: Database provisioning (RDS/Aurora)
- [ ] Phase 6: Day-2 operations (drift detection, TTL enforcement, upgrades)
- [ ] Phase 7: Networking and storage resources
- [ ] Phase 8: CLI and developer portal UI
- [ ] Phase 9: Multi-cloud support (AKS, GKE)
- [ ] Phase 10: Cost management dashboard and chargeback reporting
- [ ] Phase 11: Continuous compliance scoring and remediation

---

## Contributing

See [CONTRIBUTING.md](docs/CONTRIBUTING.md) for development guidelines, architecture decisions, and how to add new provisioners to the service catalog.

## License

See [LICENSE](LICENSE) for details.
