# Security Policy

## Scope & Data Classification

This repository contains application code, OpenTofu serverless Google Cloud infrastructure templates, and an interactive static documentation showcase (`docs/`).

- **Strictly Synthetic Data**: All names, emails (`@colegio-demo.es`, `@ejemplo-familia.es`, `@school.org`), Spanish DNI identifiers, and European SEPA IBANs (`9999` synthetic bank code) in this repository are fake/synthetic test fixtures.
- **Zero Secrets in Git**: Production encryption keys (`FIELD_ENCRYPTION_KEYS`), `DJANGO_SECRET_KEY`, and database passwords live exclusively in Google Cloud Secret Manager (`infra/base/secrets.tf`). Local `.env`, `terraform.tfvars`, `backend.tf`, and `.tfstate` files must never be committed.

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, report suspected security issues privately using **GitHub Private Vulnerability Reporting** under this repository's **Security → Advisories → Report a vulnerability** tab, including:
1. Affected component (`app/`, `infra/`, `pipelines/`, or `docs/`),
2. Reproduction steps or proof-of-concept description, and
3. Potential impact.
