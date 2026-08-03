# Deployment Guide

## Prerequisites

- AWS account with admin access (for initial bootstrap)
- Terraform 1.5+
- Docker
- AWS CLI configured (`aws configure`)
- Domain for the platform API (e.g., `platform.internal`)

## Architecture for Production

```
                    ┌─────────────────┐
                    │   CloudFront    │
                    │   (Portal UI)   │
                    └────────┬────────┘
                             │
┌────────────────────────────▼──────────────────────────────┐
│                    ALB (HTTPS only)                        │
└────────────────────────────┬──────────────────────────────┘
                             │
┌────────────────────────────▼──────────────────────────────┐
│              ECS Fargate / EKS                             │
│         Platform API (FastAPI containers)                  │
│  ┌─────────┐  ┌─────────┐  ┌─────────┐                   │
│  │ API Pod │  │ API Pod │  │ API Pod │  (auto-scaled)     │
│  └────┬────┘  └────┬────┘  └────┬────┘                   │
└───────┼─────────────┼───────────┼─────────────────────────┘
        │             │           │
   ┌────▼─────────────▼───────────▼────┐
   │          Private Subnets          │
   │  ┌──────┐  ┌───────┐  ┌───────┐  │
   │  │ RDS  │  │ Redis │  │ Queue │  │
   │  └──────┘  └───────┘  └───────┘  │
   └───────────────────────────────────┘
```

## Step 1: Bootstrap State Backend

```bash
cd infrastructure/terraform
terraform init
terraform apply -target=aws_s3_bucket.terraform_state \
               -target=aws_dynamodb_table.terraform_locks
```

## Step 2: Create Platform IAM Role

```bash
terraform apply -target=aws_iam_role.platform_service
```

## Step 3: Configure Environment

Copy and fill in the production env:

```bash
cp .env.example .env.production
```

Key settings to change:
```
APP_ENV=production
APP_DEBUG=false
JWT_SECRET_KEY=<generate-strong-secret>
DATABASE_URL=postgresql+asyncpg://<rds-endpoint>
REDIS_URL=redis://<elasticache-endpoint>
TERRAFORM_WORKING_DIR=/data/terraform-workspaces
POLICY_STRICT_MODE=true
```

## Step 4: Build & Deploy

```bash
# Build
docker build -t platform-as-a-service:latest .

# Push to ECR
aws ecr get-login-password | docker login --username AWS --password-stdin <account>.dkr.ecr.<region>.amazonaws.com
docker tag platform-as-a-service:latest <account>.dkr.ecr.<region>.amazonaws.com/platform:latest
docker push <account>.dkr.ecr.<region>.amazonaws.com/platform:latest
```

## Step 5: Deploy Portal

```bash
cd portal
npm run build
# Upload dist/ to S3 behind CloudFront
aws s3 sync dist/ s3://platform-portal-<account>/
```

## Security Checklist

- [ ] JWT_SECRET_KEY is a cryptographically random 256-bit key
- [ ] Database credentials are in Secrets Manager (not env vars)
- [ ] ALB enforces HTTPS only (redirect HTTP → HTTPS)
- [ ] Platform IAM role uses least-privilege policies
- [ ] VPC has no public subnets for workloads
- [ ] Redis has AUTH enabled + encryption in transit
- [ ] API rate limiting is tuned for production load
- [ ] CORS is restricted to actual portal domain
- [ ] Terraform state bucket has versioning + encryption
- [ ] CloudTrail is logging all API calls

## RBAC in Production

In production, replace the token endpoint with OIDC integration:

1. Configure your IdP (Okta, AWS SSO, Azure AD)
2. Map IdP groups to platform roles:
   - `eng-*` groups → `user` role (scoped to their team)
   - `platform-admins` group → `admin` role
   - `platform-sre` group → `platform-admin` role
3. Set `OIDC_ISSUER_URL` and `OIDC_CLIENT_ID` in env
4. The `/api/v1/auth/token` endpoint becomes OIDC token exchange

## Monitoring

The platform monitors itself with:
- Prometheus metrics on `/metrics`
- Structured JSON logs to CloudWatch
- OpenTelemetry traces to X-Ray
- Healthcheck at `/health` and `/ready`
- PagerDuty alerts for critical failures
