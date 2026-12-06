<p align="center">
  <img src="https://raw.githubusercontent.com/kobba-studios/caltrop/main/assets/caltrop_logo.jpg" alt="CALTROP" width="420">
</p>

<p align="center">
  <a href="https://pypi.org/project/caltrop/"><img src="https://img.shields.io/pypi/v/caltrop" alt="PyPI"></a>
  <a href="https://pypi.org/project/caltrop/"><img src="https://img.shields.io/badge/python-3.12%2B-blue" alt="Python 3.12+"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-green" alt="License: Apache-2.0"></a>
</p>

**Caltrop is a deterministic evaluation harness for AI agents in finance, healthcare, and regulatory compliance. Graded by code (not LLM judges), with exact decimal oracles, hard-fail invariants, and disjoint PRNG seeds for contamination-free evals and RLVR. Built in Sweden by [Kobba Studios](https://github.com/kobba-studios).**

## Quickstart

```bash
# 10-second offline smoke test (Python >=3.12)
pip install caltrop
caltrop run --pack eu-vat --baseline-mock naive
```

```text
           Caltrop Report: eu-vat (Example Agent Run)
┏━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
│ Total Scenarios           │                                               25 │
│ Passed                    │                                               16 │
│ Pass Rate                 │                                           64.00% │
│ Hard-Fail Gate Violations │                                                4 │
└───────────────────────────┴──────────────────────────────────────────────────┘
```

```bash
# Run against any model endpoint (e.g., OpenAI, Anthropic, Gemini)
caltrop run --pack eu-vat --endpoint https://api.openai.com/v1 --model gpt-6.2-sol --api-key "$OPENAI_API_KEY" --fail-under 0.85
caltrop run --pack eu-vat --endpoint https://api.anthropic.com/v1 --model claude-sonnet-5-5 --api-key "$ANTHROPIC_API_KEY" --fail-under 0.85
caltrop run --pack eu-vat --endpoint https://generativelanguage.googleapis.com/v1beta/openai --model gemini-4-hydrogen --api-key "$GEMINI_API_KEY" --fail-under 0.85

# Private Team / Lab weekly Git drop
caltrop run --pack eu-vat --dataset path/to/drop.jsonl --model gpt-6.2-sol --api-key "$OPENAI_API_KEY" --fail-under 0.90

# Grade pre-computed offline predictions with failing check diffs
caltrop grade --pack customs-cbam --predictions preds.jsonl --verbose
```

## 4-Engine × 5-Pack Coverage

| Pack ID | Domain Scope | `ledger-math` | `doc-reconcile` | `rule-triage` | `wire-protocol` | Public |
|---|---|:---:|:---:|:---:|:---:|:---:|
| `eu-vat` | Cross-border EU VAT & e-invoicing (Art. 141/138, UBL 2.1) | ✓ | ✓ | ✓ | ✓ | 25 |
| `cre-lease` | Commercial real estate leases (CAM, 95% gross-up, CPI caps) | ✓ | ✓ | — | — | 10 |
| `customs-cbam` | Import tariffs & EU CBAM carbon (WTO GRI, FTA origin, emissions) | ✓ | — | ✓ | — | 10 |
| `med-coding` | US medical billing & claims (NCCI bundling, MUE caps, X12-837P) | — | — | ✓ | ✓ | 10 |
| `claims-adjudication` | Property & casualty insurance claims (sub-limits, deductibles, ACV/RCV) | ✓ | — | ✓ | — | 10 |

- **Engines:** `ledger-math` (`StrictDecimal` `ROUND_HALF_UP`, rejects `float`/`NaN`/`Inf`) · `doc-reconcile` (authoritative overrides & OCR noise) · `rule-triage` (statutory cascades & `0.0000` hard-fail gates) · `wire-protocol` (UBL 2.1 / X12-837P strict schemas).

## Licensing

| Tier | Scope | License |
|---|---|---|
| **Public** | `pip install caltrop` — 65 static smoke-test traps across 5 packs | `Apache-2.0` |
| **Team** | Weekly private Git drop — `500` traps/wk for 1 chosen pack | [Subscribe on Polar.sh](https://buy.polar.sh/polar_cl_bvXaDA5ObtZsfA2X6ccptOuHbzyO2KSTR6z1G0Q7DjK) · Eval-Only |
| **Lab** | Weekly private Git drop — `500` traps/wk total (`100`/pack × 5 packs) | [Subscribe on Polar.sh](https://buy.polar.sh/polar_cl_JIOHy5dItfP2kpH4AgZS8RyrPSFJeFpn8U0zb2NTnt6) · Eval-Only |
| **Frontier** | Dedicated private Git repo — exclusive disjoint PRNG seed (`50,000` trajectories + `verifier.py` + `Dockerfile`) | [Request Invoice](https://buy.polar.sh/polar_cl_5mfN3iboHPWuRfSGWRK9zrBtuLCjexjGMfZMF1VFHK8) · SFT, Distillation & RLVR |

> **Eval-Only Fence:** Team and Lab weekly drops carry per-subscriber O(1) UUIDv8 / `ct-` canary watermarks and are licensed strictly for internal evaluation and CI/CD (`caltrop-eval-only-1.0`). Pre-training, SFT, distillation, and RL/RLVR require a Frontier license.

## Security & Contributing

- **Clean-room generated, zero PII:** Procedurally built invoices, leases, BOMs, and claims — never scraped or customer data.
- **Local VPC & zero telemetry:** Runs offline or directly against your own model endpoint with deterministic `Decimal` oracles (zero LLM-as-a-judge calls).
- **Development:** See [CONTRIBUTING.md](CONTRIBUTING.md) (`caltrop list-engines` / `caltrop list-packs` / `caltrop inspect` for CLI discovery).
