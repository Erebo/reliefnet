---
title: ReliefNet
emoji: 🌊
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
pinned: false
---

<p align="center">
  <h1 align="center">ReliefNet (ত্রাণনেট)</h1>
  <strong>Production-Grade AI Emergency Coordination & Spatial Gap Intelligence Platform</strong><br>
  <em>Engineered for Monsoon Flood Disasters in Bangladesh</em>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Status-Production--Ready-success?style=for-the-badge&logo=statuspage" alt="Status" />
  <img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/FastAPI-0.110+-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" />
  <img src="https://img.shields.io/badge/React-18.2-61DAFB?style=for-the-badge&logo=react&logoColor=black" alt="React" />
  <img src="https://img.shields.io/badge/TypeScript-5.2-3178C6?style=for-the-badge&logo=typescript&logoColor=white" alt="TypeScript" />
  <img src="https://img.shields.io/badge/MapLibre_GL-4.1-3969E4?style=for-the-badge&logo=maplibre&logoColor=white" alt="MapLibre" />
  <img src="https://img.shields.io/badge/BanglaBERT-csebuetnlp-FFB300?style=for-the-badge&logo=huggingface&logoColor=black" alt="BanglaBERT" />
  <img src="https://img.shields.io/badge/SAR-Sentinel--1_C-Band-003399?style=for-the-badge" alt="SAR Radar" />
  <img src="https://img.shields.io/badge/Protocol-MCP-8A2BE2?style=for-the-badge" alt="MCP" />
</p>

<p align="center">
  <a href="#table-of-contents">Contents</a> ·
  <a href="#system-architecture">Architecture</a> ·
  <a href="#nlu-engine--banglabert-sms-model">NLU Model</a> ·
  <a href="#dataset">Dataset</a> ·
  <a href="#model-context-protocol-mcp-integration">MCP</a> ·
  <a href="#rest-api-specification">API</a> ·
  <a href="#deployment--setup-guide">Deploy</a>
</p>

---

## Executive Summary

**ReliefNet** is an autonomous, high-availability disaster response management and spatial gap detection platform designed specifically for the humanitarian operating realities of Bangladesh.

During catastrophic flash floods and river embankment failures — such as the August 2024 Muhuri and Feni basin inundations — traditional humanitarian logistics break down because of **optical satellite cloud blindness**, **severe telecommunication degradation**, **asymmetric aid clustering**, and **manual untracked resource distribution**.

ReliefNet integrates **Copernicus Sentinel-1 Synthetic Aperture Radar (SAR)** satellite data, a **fault-tolerant bilingual NLU parser** for low-bandwidth SMS, a **ground-truthing network anchored to BANBEIS institutional facilities**, and a **double-entry resource ledger** exposed via the **Model Context Protocol (MCP)** to provide zero-hallucination command-and-control intelligence.

| Dimension | This Platform |
| :--- | :--- |
| **Ingestion** | Multilingual SMS (Bangla / Banglish / English) with Bengali numerals, typos, and code-switching |
| **Understanding** | `csebuetnlp/banglabert` multi-task model — 6 heads, 1 shared label space |
| **Corpus** | 6,000 synthetic labelled messages, stratified into 4 splits + a 16-message human-written golden set |
| **Spatial** | 3 SAR flood scenarios, 43 BANBEIS ground-truth anchors, 4-level administrative hierarchy |
| **Decision** | 4 explainable intelligence services + a 4-rule deterministic gap engine |
| **Ledger** | Double-entry resource accounting — `available + reserved + delivered = total` |
| **Interoperability** | 5 MCP tools over JSON-RPC 2.0 stdio, sharing one service layer with the REST API |
| **Surface** | React 18 + TypeScript + MapLibre GL, 55 REST operations across 15 routers |

---

## Table of Contents

- [Empirical Problem Analysis](#empirical-problem-analysis)
- [Architectural Innovations & Solutions](#architectural-innovations--solutions)
- [System Architecture](#system-architecture)
  - [Component Topology](#component-topology)
  - [Data Model](#data-model)
- [Operational Lifecycles & Workflows](#operational-lifecycles--workflows)
  - [End-to-End Triage & Dispatch Pipeline](#end-to-end-triage--dispatch-pipeline)
  - [Automated Gap & Duplication Intelligence Engine](#automated-gap--duplication-intelligence-engine)
  - [Product Intelligence Layer](#product-intelligence-layer)
  - [Double-Entry Inventory Accounting Model](#double-entry-inventory-accounting-model)
- [NLU Engine — BanglaBERT SMS Model](#nlu-engine--banglabert-sms-model)
  - [Why Classification, Not Regression](#why-classification-not-regression)
  - [Architecture](#architecture)
  - [Training](#training)
  - [Evaluation](#evaluation)
  - [Model + Regex Union](#model--regex-union)
- [Dataset](#dataset)
  - [Corpus Construction](#corpus-construction)
  - [Label Schema](#label-schema)
  - [Splits](#splits)
  - [Label Distributions](#label-distributions)
  - [Validation & Limitations](#validation--limitations)
- [Core Technical Subsystems](#core-technical-subsystems)
  - [1. SAR Hydrological Inundation Profiling](#1-sar-hydrological-inundation-profiling)
  - [2. BANBEIS Institutional Anchor Geofencing](#2-banbeis-institutional-anchor-geofencing)
  - [3. Role-Based Access Control (RBAC) Matrix](#3-role-based-access-control-rbac-matrix)
- [Model Context Protocol (MCP) Integration](#model-context-protocol-mcp-integration)
  - [Registered Agent Tools](#registered-agent-tools)
  - [Tool Layer Architecture](#tool-layer-architecture)
  - [Connecting an MCP Client](#connecting-an-mcp-client)
- [Repository Anatomy](#repository-anatomy)
- [REST API Specification](#rest-api-specification)
- [Deployment & Setup Guide](#deployment--setup-guide)
- [Verification & Test Automation](#verification--test-automation)
- [Team & Acknowledgments](#team--acknowledgments)
- [Legal & Copyright](#legal--copyright)

---

## Empirical Problem Analysis

Monsoon flooding in the deltaic basins of Bangladesh creates humanitarian failure modes that render generic disaster management tools ineffective:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        CRITICAL DISASTER FAILURE MODES IN BANGLADESH                   │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 1. OPTICAL CLOUD BLINDNESS                                                             │
│    Monsoon weather systems bring 95–100% thick cumulonimbus cloud decks. Optical       │
│    satellites (MODIS, Landsat, Sentinel-2) return empty or unusable imagery for weeks. │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 2. ASYMMETRIC AID CONVERGENCE & DUPLICATION                                            │
│    Relief providers converge on accessible highway intersections and district towns    │
│    (over-supplying dry rations by 300%+), while cut-off rural unions receive 0 aid.    │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 3. CITIZEN TELECOMMUNICATION & SCRIPT FRAGMENTATION                                    │
│    Cellular network damage forces citizens onto 2G SMS. Messages arrive in mixed-mode  │
│    Bangla (বাংলা), phonetic Banglish (e.g., "pani utheche rescue lagbe"), or English, │
│    with native Bangla numerals (১, ২, ৩) unparseable by legacy CRM software.          │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 4. "PHANTOM" REQUESTS & GROUND-TRUTH BLACKOUTS                                         │
│    Unverified social media rumors trigger panic deployments of precious boat squads to  │
│    safe locations, wasting life-saving fuel and emergency rescue capacity.             │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 5. DISASTER AID LEAKAGE & DOUBLE-SPENDING                                              │
│    Without double-entry resource reservations, multiple commanders claim the same      │
│    ration packs, resulting in inventory phantom runs and untracked supply losses.       │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## Architectural Innovations & Solutions

ReliefNet solves these challenges through six foundational design principles:

| Capability | Engineering Implementation | Operational Impact |
| :--- | :--- | :--- |
| **Monsoon-Proof SAR Sensing** | Copernicus Sentinel-1 C-Band SAR ($10\text{ m}$ GSD, dual-pol $\text{VV}+\text{VH}$, calibrated radiometric backscatter $\sigma^0 < -16.2\text{ dB}$) | 100% cloud & rain penetration; instant water classification during torrential storms. |
| **Learned Bilingual NLU** | `csebuetnlp/banglabert` encoder with 6 task heads over one shared label space, trained on a 6,000-message corpus | 97.8% exact-match on household counts; 75.6% on location — versus 60.3% / 32.4% for the regex parser it replaces. |
| **BANBEIS Anchor Ground-Truthing** | Direct spatial snapping of citizen distress vectors to verified schools, colleges, and cyclone shelters | Prevents phantom runs; responders call pre-registered headmasters and union chairmen to verify conditions. |
| **Heuristic Gap & Duplication Engine** | Real-time multi-variable scoring across demand ($R$), verification ($V$), allocation ($A$), and delivery ($D$) | Automatically flags unreached sectors as `CRITICAL_GAP` and over-served hubs as `AID_DUPLICATION`. |
| **Double-Entry Relief Ledger** | Two-phase commit inventory reservation with append-only immutable audit trail | Mathematically guarantees zero resource double-spending and full financial transparency. |
| **Explainable Decision Support** | Triage, recommendation, duplicate and forecast services that return their contributing signals | Every score is auditable; an operator sees *why* a report was escalated rather than trusting a black box. |

---

## System Architecture

### Component Topology

ReliefNet is a three-tier platform: an edge ingestion tier that tolerates degraded networks, an analytical tier that owns all domain logic, and a persistence tier that is the single source of truth. The Model Context Protocol (MCP) layer exposes that same tier to autonomous agents, so there is never a second copy of the truth.

```mermaid
graph TB
    %% External Actors & Protocols
    subgraph INGRESS["Edge Ingestion & Inbound Protocols"]
        direction TB
        CITIZEN["Affected Citizen<br/>2G SMS / Voice"]
        TELCO["Telco Cellular Gateway<br/>Grameenphone / Robi / Banglalink"]
        WEB_USER["Humanitarian Operators<br/>Field Commanders / NGOs"]
        AGENT_CLIENT["Autonomous LLM Agents<br/>Claude Desktop / Cursor / Custom"]
    end

    %% Edge Security & Gateway
    subgraph GATEWAY["Ingress Gateway & Security Layer"]
        REVERSE_PROXY["Reverse Proxy<br/>Uvicorn :8000 / NGINX :80"]
        JWT_AUTH["JWT Authentication & 5-Tier RBAC<br/>OAuth2 Bearer · Passlib bcrypt"]
        CORS_FILTER["CORS & Rate Limiting Middleware"]
    end

    %% Core Application Engines
    subgraph COMPUTE["Core Application & Domain Services — FastAPI"]
        direction TB
        subgraph NLP_SERVICE["Ingestion & Triage Pipeline"]
            SMS_NORM["Unicode & Bangla Numeral Normalizer<br/>Bengali digits to ASCII"]
            NLU_MODEL["BanglaBERT Multi-Task NLU<br/>location · needs · severity · quantities"]
            SEV_CLASSIFIER["Deterministic Urgency Classifier<br/>CRITICAL / SEVERE / MODERATE"]
        end

        subgraph SPATIAL_SERVICE["Spatial Intelligence Pipeline"]
            SAR_PROCESSOR["Sentinel-1 SAR C-Band Raster Parser<br/>Sigma0 water mask"]
            SNAPPER["BANBEIS Anchor Snapping Engine<br/>Nearest-neighbour Euclidean"]
            SCENARIO_MGR["Scenario Orchestrator<br/>Feni · Noakhali · Sylhet"]
        end

        subgraph DECISION_SERVICE["Analytical & Ledger Services"]
            GAP_ENGINE["Real-Time Gap & Duplication Engine<br/>Rules A, B, C, D"]
            LEDGER_SERVICE["Double-Entry Resource Allocator<br/>Available to Reserved to Delivered"]
            AUDIT_SERVICE["Immutable Audit Pipeline<br/>Append-only event stream"]
        end
    end

    %% Interoperability
    subgraph INTEROP["Agent Interoperability Layer"]
        MCP_SERVER["ReliefNet MCP Server v1.0.0<br/>JSON-RPC 2.0 over stdio"]
        TOOL_SET["MCP Tools<br/>get_flood_inundation_extents<br/>search_nearby_shelters<br/>check_relief_inventory<br/>detect_spatial_gaps<br/>parse_distress_sms"]
    end

    %% Persistence Layer
    subgraph PERSISTENCE["Persistence & State Store"]
        DB[("SQLite 3 / PostgreSQL 15 + PostGIS<br/>SQLAlchemy 2.0 ORM + GeoAlchemy2")]
        GEOJSON_STORE["Administrative Boundary Hierarchy<br/>Division, District, Upazila, Union"]
        SAR_VECTORS["Vectorized Flood Extents<br/>GeoJSON MultiPolygons"]
    end

    %% Presentation Layer
    subgraph PRESENTATION["Presentation & Visualization Layer — React 18 + TypeScript"]
        UI_SHELL["AppLayout & Protected Routes"]
        MAP_LIBRE["MapLibre GL GPU Engine<br/>SAR layers + cluster markers"]
        OVERVIEW_PIPE["Command Pipeline & SMS Triage Queue"]
        OPS_CONSOLE["Fleet Allocation & Ledger Reconciliation"]
        INTEL_DRAWER["Intelligence Side Drawer<br/>triage, duplicates, forecast"]
    end

    %% Wiring Connections
    CITIZEN -->|Raw SMS| TELCO
    TELCO -->|HTTP POST Webhook| REVERSE_PROXY
    WEB_USER -->|HTTPS REST| REVERSE_PROXY
    AGENT_CLIENT <==>|JSON-RPC 2.0 stdio| MCP_SERVER

    REVERSE_PROXY --> CORS_FILTER
    CORS_FILTER --> JWT_AUTH
    JWT_AUTH --> COMPUTE

    SMS_NORM --> NLU_MODEL --> SEV_CLASSIFIER
    SEV_CLASSIFIER --> SNAPPER
    SAR_PROCESSOR --> SCENARIO_MGR
    SNAPPER --> GAP_ENGINE

    GAP_ENGINE --> LEDGER_SERVICE
    LEDGER_SERVICE --> AUDIT_SERVICE

    COMPUTE <==> DB
    SCENARIO_MGR <--> SAR_VECTORS
    SNAPPER <--> GEOJSON_STORE

    MCP_SERVER <--> TOOL_SET
    TOOL_SET <--> COMPUTE

    COMPUTE ==> PRESENTATION
    PRESENTATION ==> MAP_LIBRE
    PRESENTATION ==> OVERVIEW_PIPE
    PRESENTATION ==> OPS_CONSOLE
    PRESENTATION ==> INTEL_DRAWER

    style INGRESS fill:#0f172a,stroke:#3b82f6,stroke-width:2px,color:#f8fafc
    style GATEWAY fill:#1e293b,stroke:#64748b,stroke-width:2px,color:#f8fafc
    style COMPUTE fill:#0f172a,stroke:#10b981,stroke-width:2px,color:#f8fafc
    style INTEROP fill:#1e1e38,stroke:#8b5cf6,stroke-width:2px,color:#f8fafc
    style PERSISTENCE fill:#1c1917,stroke:#f59e0b,stroke-width:2px,color:#f8fafc
    style PRESENTATION fill:#092e20,stroke:#059669,stroke-width:2px,color:#f8fafc
```

### Data Model

Fourteen ORM tables across thirteen model modules. The relational core follows the operational lifecycle — a report becomes a verification, a verification triggers a gap, a gap is answered by an assignment, and an assignment is closed by a delivery that mutates the ledger.

```mermaid
erDiagram
    USERS ||--o{ COMMUNITY_REPORTS : files
    USERS ||--o{ VERIFICATION_RECORDS : verifies
    USERS ||--o{ RELIEF_ASSIGNMENTS : dispatches
    USERS ||--o{ AUDIT_LOGS : writes
    USERS ||--o{ COMMUNICATIONS : logs

    ADMINISTRATIVE_AREAS ||--o{ ADMINISTRATIVE_AREAS : contains
    ADMINISTRATIVE_AREAS ||--o{ INSTITUTIONS : hosts

    INSTITUTIONS ||--o{ COMMUNICATIONS : logs
    INSTITUTIONS ||--o{ RELIEF_ASSIGNMENTS : hosts
    INSTITUTIONS ||--o{ VERIFICATION_RECORDS : confirms

    RELIEF_PROVIDERS ||--o{ RELIEF_RESOURCES : stocks
    RELIEF_PROVIDERS ||--o{ RELIEF_ASSIGNMENTS : fulfils
    RELIEF_PROVIDERS ||--o{ COMMUNICATIONS : informs

    COMMUNITY_REPORTS ||--o{ VERIFICATION_RECORDS : confirmed_by
    COMMUNITY_REPORTS ||--o{ RELIEF_ASSIGNMENTS : triggers
    COMMUNITY_REPORTS ||--o{ SMS_MESSAGES : originates_from

    RELIEF_ASSIGNMENTS ||--o{ RELIEF_DELIVERIES : closed_by
    RELIEF_DELIVERIES ||--o{ DELIVERY_ITEMS : contains
    RELIEF_RESOURCES ||--o{ DELIVERY_ITEMS : allocates
```

**Relations.** Every foreign key in the schema is listed above. Two links are intentionally *not* foreign keys: `community_reports` addresses its location through the `division` / `district` / `upazila` / `union` string columns rather than a join to `administrative_areas`, and `flood_simulations` stores `affected_district` and a JSON array of `affected_upazilas` as text. Both are read by name-matching in the service layer, which is why the boundary and institution files are loaded into a gazetteer at startup rather than being queried relationally.

## Operational Lifecycles & Workflows


### End-to-End Triage & Dispatch Pipeline

A single inbound SMS travels through six stages before a relief unit is dispatched. Every stage is idempotent and writes to the audit trail, so the same message can never produce two dispatches.

```mermaid
sequenceDiagram
    autonumber
    participant C as Citizen<br/>(2G SMS)
    participant T as Telco Gateway
    participant API as FastAPI<br/>/sms/webhook
    participant N as NLU Engine<br/>BanglaBERT
    participant G as Gap Engine
    participant L as Ledger Service
    participant P as Relief Provider
    participant O as Field Officer
    participant D as Driver

    C->>T: "Companiganj, 50 poribar, 200 jonto, pani + boat"
    T->>API: POST /api/v1/sms/webhook
    API->>N: normalise numerals + classify

    rect rgb(15, 118, 110)
        Note over N: Multi-task heads decode<br/>location, needs, severity,<br/>households, people, trapped
        N-->>API: {location: Companiganj Sadar, needs: [Water, Boat Rescue],<br/>severity: CRITICAL, households: 50, people: 200, is_trapped: false}
    end

    API->>API: Upsert CommunityReport<br/>(dedupe on sender + hash)
    API->>G: evaluate sector gap
    G-->>API: no active assignment → CRITICAL_GAP

    O->>API: POST /api/v1/assignments
    API->>L: reserve(BOAT, qty) + reserve(FOOD, qty)
    L->>L: available -= q, reserved += q
    L-->>API: AssignmentStatus.DISPATCHED

    API->>P: Notify provider + driver
    P->>D: dispatch unit
    D->>API: PATCH /assignments/{id}/status → IN_TRANSIT
    D->>API: POST /api/v1/deliveries
    API->>L: reserved -= q, delivered += q
    L-->>API: AssignmentStatus.DELIVERED
    API->>API: write audit_logs entry
```

**Key properties**

- **Idempotent ingestion.** A report is keyed on the sender plus a content hash, so a telco retry cannot create a second report.
- **Reservation before dispatch.** Resources move from `available` to `reserved` at assignment time, not at delivery time. Two commanders cannot claim the same ration pack.
- **Field confirmation.** A delivery must be confirmed with household and people counts before the assignment closes, which closes the loop back into the gap engine's demand signal.

### Automated Gap & Duplication Intelligence Engine

The gap engine is deliberately **deterministic and rule-based** rather than probabilistic. During a disaster, a coordinator needs a number they can defend to a government minister, not a probability.

```mermaid
flowchart TD
    START["Sector evaluated<br/>(upazila or union)"] --> LOAD["Load reports, verifications,<br/>assignments, deliveries"]

    LOAD --> RULE_A{"Rule A — Critical Gap<br/>verified OR report_count >= 5<br/>AND no assignment exists?"}
    RULE_A -->|Yes| GAP_A["Emit CRITICAL_GAP<br/>Priority 1"]
    RULE_A -->|No| RULE_B

    RULE_B{"Rule B — Verification Gap<br/>report_count >= 4<br/>AND NOT verified<br/>AND no assignment?"}
    RULE_B -->|Yes| GAP_B["Emit VERIFICATION_GAP<br/>Needs ground check"]
    RULE_B -->|No| RULE_C

    RULE_C{"Rule C — Aid Duplication<br/>active_assignments >= 2<br/>AND allocated_food > 3 x<br/>estimated households?"}
    RULE_C -->|Yes| GAP_C["Emit AID_DUPLICATION<br/>Redirect scarce resources"]
    RULE_C -->|No| RULE_D

    RULE_D{"Rule D — Response Gap<br/>active assignment is<br/>DISPATCHED or IN_TRANSIT<br/>AND past its expected<br/>delivery time?"}
    RULE_D -->|Yes| GAP_D["Emit RESPONSE_GAP<br/>Needs relief unit"]
    RULE_D -->|No| CLEAN["No gap — sector served"]

    GAP_A --> OUT["GapAlert records"]
    GAP_B --> OUT
    GAP_C --> OUT
    GAP_D --> OUT
    CLEAN --> OUT

    style GAP_A fill:#fee2e2,stroke:#dc2626,color:#7f1d1d
    style GAP_B fill:#fef3c7,stroke:#d97706,color:#78350f
    style GAP_C fill:#ede9fe,stroke:#7c3aed,color:#4c1d95
    style GAP_D fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    style CLEAN fill:#dcfce7,stroke:#16a34a,color:#14532d
```

### Product Intelligence Layer

Four services sit above the raw data. Each returns the signals that produced its score, so a ranking is never a black box.

#### Auto-Triage — Transparent Priority Scoring

Every pending report is scored 0–100 from five weighted signals. A perfect report scores exactly 100.

| Signal | Weight | Scoring rule |
| :--- | ---: | :--- |
| **Severity** | 30 | `CRITICAL` = 1.0, `SEVERE` = 0.7, `MODERATE` = 0.3, else 0.0 |
| **Trapped** | 25 | Full weight when the reporter states people are cut off or stranded |
| **People affected** | 20 | Logarithmic: `min(1, ln(1+n) / ln(1+200))` — saturates at 200 people |
| **Life-safety needs** | 15 | `Boat Rescue` / `Shelter` = full weight; any other need = 0.5 |
| **Location confidence** | 10 | `HIGH` = 1.0, `MEDIUM` = 0.6, `LOW` = 0.3 |

| Score | Priority |
| :--- | :--- |
| ≥ 70 | `CRITICAL` |
| ≥ 45 | `HIGH` |
| ≥ 25 | `MEDIUM` |
| < 25 | `LOW` |

> **Design note:** the people term is logarithmic on purpose. A linear scale would let one 5,000-person report monopolise the queue, while a linear *floor* would bury a 12-person trapped family under every large village in the district.

#### Duplicate Detection — Same Incident, Twice

Two reports are scored as duplicates from four independent signals, combined into a single similarity score:

| Signal | Rule |
| :--- | :--- |
| **Spatial proximity** | Linear falloff over a 300 m radius — identical coordinates score 1.0, the 300 m edge scores 0.0. Beyond 300 m the pair is rejected outright. |
| **Temporal proximity** | Linear falloff over a 6-hour window — simultaneous reports score 1.0, the 6-hour edge scores 0.0. |
| **Shared needs** | Jaccard overlap of the need-type sets. |
| **Shared terms** | Token overlap of the message bodies. |

A pair is flagged as a duplicate when the combined score reaches **0.72**. Pairs are then grouped into clusters, and each cluster keeps one representative report so that downstream triage counts the incident once.

#### Resource Recommendation — Sector ↔ Provider Matching

For a requested upazila, the engine computes sector requirements per category and ranks every provider by whether they operate in the area, how much of the shortfall they can cover, and how well their category mix matches what the sector actually needs. The output includes a `reasoning` string and a per-category `shortfall` map.

#### Demand vs Capacity Forecast
### Double-Entry Inventory Accounting Model

Resource movement is modelled as a strict three-state ledger, mirroring double-entry bookkeeping so that no quantity can be spent twice.

```mermaid
stateDiagram-v2
    [*] --> Available: Provider stocks resources<br/>quantity_available += q
    Available --> Reserved: Assignment created<br/>available -= q, reserved += q
    Reserved --> Delivered: Delivery confirmed<br/>reserved -= q, delivered += q
    Reserved --> Available: Assignment cancelled<br/>reserved -= q, available += q

    Available --> [*]: Fully consumed
    Delivered --> [*]

    note right of Available
        Free stock.
        Computed as:
        total - reserved - delivered
    end note
    note right of Reserved
        Committed to a specific
        assignment but not yet
        handed over.
    end note
    note right of Delivered
        Physically handed over
        and field-confirmed.
    end note
```

**The invariant**

```text
available + reserved + delivered  ==  total_ingested
```

is asserted on every read path, so an accounting drift surfaces as an explicit error rather than a quietly wrong number. Every transition also appends an immutable `audit_logs` record with the actor, entity, and before/after quantities.

---

    RELIEF_ASSIGNMENTS ||--o{ DELIVERIES : fulfilled_by
    RELIEF_ASSIGNMENTS ||--o{ DELIVERY_ITEMS : comprises
    RELIEF_ASSIGNMENTS }o--|| RELIEF_PROVIDERS : dispatched_to

    USERS {
        int id PK
        string email UK
        string role
        string hashed_password
    }
    COMMUNITY_REPORTS {
        int id PK
        string need_type
        int households_affected
        int people_affected
        string severity
        boolean is_trapped
        string status
    }
    RELIEF_ASSIGNMENTS {
        int id PK
        string status
        int households_target
        string priority
    }
    RELIEF_RESOURCES {
        int id PK
        string category
        int quantity_available
        int quantity_reserved
        int quantity_delivered
    }
    VERIFICATION_RECORDS {
        int id PK
        string status
        float flood_level
    }
    AUDIT_LOGS {
        int id PK
        string action
        string entity_type
        json payload
    }
```

> **Note:** `ReliefResource` carries three independent quantity columns (`quantity_available`, `quantity_reserved`, `quantity_delivered`). The invariant `available + reserved + delivered = total_ingested` is enforced at the service layer, and every transition writes an `audit_logs` row.

---

## NLU Engine — BanglaBERT SMS Model

The ingestion layer runs a **multi-task sequence classifier** fine-tuned from `csebuetnlp/banglabert`, a monolingual BERT checkpoint trained on 27.5 GB of Bangla text. One encoder, one forward pass, six prediction heads — all trained jointly against one shared label space.

| Property | Value |
| :--- | :--- |
| Base encoder | [`csebuetnlp/banglabert`](https://huggingface.co/csebuetnlp/banglabert) |
| Max sequence length | 96 tokens (truncating) |
| Heads | location (BIO token), needs (multi-label), severity, confidence, households, people |
| Pooling | mean ⊕ max ⊕ location-span soft attention → `3 × hidden_size` |
| Dropout | 0.1 |
| Parameters | shared encoder + 6 linear heads |

### Why Classification, Not Regression

The quantity heads are the part worth explaining, because the first implementation got it wrong.

The corpus states household counts from a **fixed vocabulary** — the same 18 values recur across every split:

```text
households: 3, 5, 8, 10, 12, 15, 20, 25, 30, 40, 50, 60, 75, 100, 120, 150, 200, 300
people:     12, 20, 32, 40, 48, 60, 80, 100, 120, 160, 200, 240, 300, 400, 480, 600, 800, 1200
```

(The people vocabulary is the household vocabulary × 4, the corpus's people-per-household convention.)

Treating this as free regression asks a continuous output to land exactly on one of 18 integers. Measured on the golden set, the regression head produced predictions that were consistently **near** the target but almost never **on** it — a household MAE of 22.19 with only 23% exact-match. A coordinator reading "52 households" when the citizen wrote "50" has no way to tell that the model was close.

Replacing both regression heads with **18-way classification** makes the model choose a member of the vocabulary directly. Out-of-vocabulary quantities are snapped to the nearest listed value at decode time, which is the correct behaviour for a discrete quantity space.

```mermaid
flowchart LR
    subgraph REGRESSION["Before — free regression"]
        R1["households_head<br/>scalar output"] --> R2["continuous value<br/>e.g. 52.4"] --> R3["rounded to 52<br/>exact-match 23%<br/>MAE 22.19"]
    end

    subgraph CLASSIFICATION["After — discrete classification"]
        C1["households_logits<br/>18-class softmax"] --> C2["argmax over the<br/>fixed vocabulary"] --> C3["exact vocabulary value<br/>e.g. 50<br/>exact-match 97.8%<br/>MAE 1.76"]
    end

    REGRESSION -.->|"corpus is discrete,<br/>so the head must be too"| CLASSIFICATION

    style REGRESSION fill:#fef2f2,stroke:#dc2626,color:#7f1d1d
    style CLASSIFICATION fill:#f0fdf4,stroke:#16a34a,color:#14532d
```

> **Reproducibility:** the vocabulary is defined once in `scripts/nlp/label_space.py` and imported by corpus generation, encoding, training, metadata writing, inference, evaluation, the REST API, and the MCP tool layer. There is no second copy to drift.

### Architecture

```mermaid
graph TB
    INPUT["Raw SMS<br/>Bangla / Banglish / English"] --> NORM["Unicode + Bangla numeral<br/>normalization (১২ → 12)"]
    NORM --> TOK["AutoTokenizer<br/>csebuetnlp/banglabert<br/>max_len 96, offsets kept"]

    TOK --> ENC["BanglaBERT Encoder<br/>shared backbone"]

    ENC --> POOL["Pooling<br/>mean ⊕ max ⊕ span-attention"]
    POOL --> DENSE["Dropout 0.1<br/>→ linear heads"]

    DENSE --> H_LOC["Location head<br/>4 token labels<br/>PAD / O / B-LOC / I-LOC"]
    DENSE --> H_NEED["Needs head<br/>5 classes, multi-label BCE"]
    DENSE --> H_SEV["Severity head<br/>3 classes"]
    DENSE --> H_CONF["Confidence head<br/>3 classes"]
    DENSE --> H_HH["Households head<br/>18 classes"]
    DENSE --> H_PP["People head<br/>18 classes"]

    H_LOC --> DEC_LOC["Span decode →<br/>gazetteer resolution"]
    H_NEED --> DEC_NEED["Threshold →<br/>need set"]
    H_SEV --> DEC_SEV["Severity"]
    H_CONF --> DEC_CONF["HIGH / MEDIUM / LOW"]
    H_HH --> DEC_QTY["Vocabulary value<br/>(+ regex union)"]
    H_PP --> DEC_QTY

    DEC_LOC --> OUT["NluPrediction"]
    DEC_NEED --> OUT
    DEC_SEV --> OUT
    DEC_CONF --> OUT
    DEC_QTY --> OUT

    style ENC fill:#0f172a,stroke:#3b82f6,stroke-width:2px,color:#f8fafc
    style POOL fill:#1e293b,stroke:#64748b,color:#f8fafc
    style H_LOC fill:#1e1e38,stroke:#8b5cf6,color:#f8fafc
    style H_NEED fill:#1e1e38,stroke:#8b5cf6,color:#f8fafc
    style H_SEV fill:#1e1e38,stroke:#8b5cf6,color:#f8fafc
    style H_CONF fill:#1e1e38,stroke:#8b5cf6,color:#f8fafc
    style H_HH fill:#052e16,stroke:#16a34a,stroke-width:2px,color:#f8fafc
    style H_PP fill:#052e16,stroke:#16a34a,stroke-width:2px,color:#f8fafc
    style OUT fill:#0f172a,stroke:#10b981,stroke-width:2px,color:#f8fafc
```

**Loss composition.** The six heads are trained jointly with weighted cross-entropy:

| Head | Loss | Weight |
| :--- | :--- | ---: |
| Location | Cross-entropy (`ignore_index=-100`) | 1.0 |
| Needs | Binary cross-entropy with logits | 1.0 |
| Severity | Cross-entropy | 1.0 |
| Quantity (households + people) | Masked cross-entropy over class indices | 0.5 |
| Confidence | Cross-entropy | 0.3 |

The quantity loss is **masked**: a message that states no count is excluded from that term rather than being forced toward a default value.

### Training

| Hyper-parameter | Value |
| :--- | :--- |
| Optimizer | AdamW |
| Learning rate | 3 × 10⁻⁵ |
| Batch size | 16 |
| Epochs | 5 |
| Seed | 20260226 (fully deterministic) |
| Best epoch | 5 |
| Best `val_total` | **0.7080** |

**Per-epoch convergence**

| Epoch | `train_total` | `val_total` |
| ---: | ---: | ---: |
| 1 | 4.7664 | 3.6000 |
| 2 | 3.4343 | 2.5231 |
| 3 | 1.8506 | 0.9738 |
| 4 | 1.0120 | 0.7296 |
| 5 | 0.8788 | **0.7080** |

```mermaid
xychart-beta
    title "Validation loss convergence (5 epochs)"
    x-axis ["Epoch 1", "Epoch 2", "Epoch 3", "Epoch 4", "Epoch 5"]
    y-axis "val_total" 0 --> 4
    line [3.6000, 2.5231, 0.9738, 0.7296, 0.7080]
```

> **Operational hardening.** `training_history.json` is written after **every** epoch rather than once after the loop, so an externally killed run still leaves a usable record. `scripts/nlp/rebuild_meta.py` reconstructs `model_meta.json` from a surviving checkpoint, so a completed checkpoint never needs a full retrain to become usable.

**Reproduce**

```bash
python scripts/nlp/build_dataset.py --n 6000 --seed 20260226
python scripts/nlp/split_dataset.py
python scripts/nlp/train.py --epochs 5 --batch-size 16 --lr 3e-5
python scripts/nlp/evaluate.py
```

### Evaluation

Measured by `scripts/nlp/evaluate.py` against the held-out splits and the hand-written golden set.

| Split | n | Location | Needs (exact) | Severity | Trapped | Households | People | HH MAE |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **test** | 599 | **0.756** | 0.192 | **1.000** | 0.935 | **0.978** | **0.978** | **1.76** |
| **hard_test** | 353 | **0.691** | 0.198 | **1.000** | 0.960 | **0.989** | **0.989** | **1.73** |
| **golden set** | 16 | **0.875** | 0.062 | **0.938** | **1.000** | **1.000** | **1.000** | **0.00** |

**Model vs. the regex baseline it replaces**

| Split | Metric | Model | Regex | Winner |
| :--- | :--- | ---: | ---: | :--- |
| test | Location exact | **0.756** | 0.324 | model, 2.3× |
| test | Severity exact | **1.000** | 0.943 | model |
| test | Trapped exact | **0.935** | 0.858 | model |
| test | Households exact | **0.978** | 0.603 | model |
| test | People exact | **0.978** | 0.577 | model |
| test | Household MAE | **1.76** | 22.19 | model |
| test | Needs exact | 0.192 | **0.351** | regex |

### Model + Regex Union

Production does not use the model alone. `backend/app/nlp/inference.py` computes the model's needs and unions them with the regex parser's needs, so a secondary need is never lost when the model's multi-label head is uncertain.

```mermaid
flowchart LR
    SMS["Inbound SMS"] --> MODEL["BanglaBERT<br/>needs head"]
    SMS --> REGEX["Regex parser<br/>keyword patterns"]
    MODEL --> UNION{"Union<br/>model ∪ regex"}
    REGEX --> UNION
    UNION --> FIN["Final need set<br/>+ model location,<br/>severity, quantities"]
    FIN --> REPORT["CommunityReport"]

    style MODEL fill:#0f172a,stroke:#3b82f6,color:#f8fafc
    style REGEX fill:#1e293b,stroke:#64748b,color:#f8fafc
    style UNION fill:#1e1e38,stroke:#8b5cf6,color:#f8fafc
```

| Engine | Needs F1 (test) |
| :--- | ---: |
| Model only | 0.435 |
| Regex only | 0.652 |
| **Union (production)** | **0.656** |

The union matches the regex baseline on its own while retaining every advantage the model brings on the other five fields.

### The Known Weakness

Needs extraction remains the one capability the model does not own. The global threshold sweep is already exhausted: lowering `NEEDS_THRESHOLD` from 0.30 raises recall but **halves exact-match**, because the model's secondary-need probabilities are not ranked high enough to be separated from noise. The threshold is a symptom, not the cause.

The remaining options, in the order worth trying:

1. **Relative decoding** — decode secondary needs against a ratio of the top-need probability rather than an absolute floor.
2. **Needs-head-specific training** — a dedicated multi-label objective, or class-balanced sampling against the dominant `Water` class, instead of a 0.3-weighted term inside a shared loss.
3. **Per-need thresholds** tuned on the validation split rather than one global value.

Until one of these closes the gap, the union stays in production. It is documented in `docs/nlp-status.md` with the full metric breakdown.

---

A forward-looking view over a configurable window that projects, per upazila, the households in need, the quantity required, the capacity available, the coverage ratio, and the projected shortfall — plus a `trend` of `SHORTFALL`, `STEADY`, or `COVERED`, and a category-level breakdown.

## Dataset

The corpus is a **6,000-example labelled dataset** of code-switched distress SMS, generated by a template-and-slot-filling pipeline with controlled linguistic perturbation. Every label traces back to a file already committed to this repository — no external scraping was performed.

| Attribute | Value |
| :--- | :--- |
| **Version** | 1.0 |
| **Size** | 6,000 labelled examples |
| **Generator** | `scripts/nlp/build_dataset.py` (seed `20260226`) |
| **Validator** | `scripts/nlp/validate_dataset.py` |
| **Splitter** | `scripts/nlp/split_dataset.py` |
| **Dataset card** | [`data/nlp/dataset_card.md`](data/nlp/dataset_card.md) |

### Corpus Construction

```mermaid
flowchart TD
    SOURCES["Source files in-repo<br/>bangladesh_admin.json — 8 divisions, 8 districts,<br/>10 upazilas, 6 unions, pcode, centroids<br/>bangladesh_institutions.json — 43 BANBEIS anchors"]
    GAZ["Gazetteer build<br/>75 canonical locations<br/>4 admin levels + landmarks<br/>281 alias entries"]
    PLAN["Generation plan<br/>location · needs · quantity · severity · trapped"]
    RENDER["Surface rendering<br/>Bangla / Banglish / English<br/>natural request frames"]
    COMPOSE["Composition<br/>opener + location + need clauses<br/>+ quantity + depth + severity cue + filler"]
    CORRUPT["Controlled corruption<br/>hard slice (23.6%) gets a full<br/>whole-message pass; 40% of the<br/>rest are typo-eligible<br/>typo:drop · swap · duplicate<br/>qwerty · benglish"]
    PROTECT["Label-bearing tokens protected<br/>from destructive corruption"]
    OUT["6,000 labelled examples<br/>labels come from the plan,<br/>never re-derived from text"]

    SOURCES --> GAZ --> PLAN --> RENDER --> COMPOSE --> CORRUPT --> PROTECT --> OUT

    style SOURCES fill:#1c1917,stroke:#f59e0b,color:#f8fafc
    style GAZ fill:#1e293b,stroke:#64748b,color:#f8fafc
    style PLAN fill:#0f172a,stroke:#10b981,color:#f8fafc
    style CORRUPT fill:#1e1e38,stroke:#8b5cf6,color:#f8fafc
    style OUT fill:#052e16,stroke:#16a34a,stroke-width:2px,color:#f8fafc
```

**Label integrity.** Labels are produced by the generation plan and never re-derived from the rendered text. Label-bearing tokens are protected from destructive corruption, so every example is textually self-consistent — and the validator independently re-derives each label to confirm it.

**Location surface forms — 281 alias entries (263 distinct strings) over 75 canonical locations**, each tagged with its provenance:

| Provenance tag | Meaning | Count |
| :--- | :--- | ---: |
| `canonical:data/boundaries` | Literally present in the boundary JSON | 64 |
| `canonical:data/institutions` | Literally present in the institution JSON | 86 |
| `mechanical:variant` | Generated romanisation variants (v↔b, ch↔c, vowel drift, syllable spacing) | 41 |
| `handbook:colloquial` | Hand-curated colloquial spellings (`sonagaji`, `feni sdar`, `chagalnaiya`) | 67 |
| `handbook:bangla` | Bangla-script spellings and common transliterations | 23 |

The 75 canonical locations are 8 divisions, 8 districts, 10 upazilas, 6 unions, and 43 institution landmarks.

**Failure modes the corpus deliberately targets.** Each row below is a documented weakness of the legacy regex parser, with the corpus construction that addresses it.

| Legacy parser failure | What the corpus provides |
| :--- | :--- |
| Alias dictionary breaks on typos (`sonagj`, `feni sdar`, `Munshiirhat`) | Systematic single-character corruption across the hard slice (23.6%) and token-level typos on 40% of the remaining examples |
| Unknown location silently defaults to `Sonagazi` with Feni coordinates | 14.5% of examples have **no** location, labelled as such, so the model learns to abstain |
| Severity not derived from needs — `panibondi` messages score MODERATE | Severity is a strict function of needs + trapped state, always textually grounded |
| No handling of code-switched Banglish | 94.9% of messages code-switch across Bangla / Banglish / English |
| Only 10 hard-coded upazilas in the alias list | 75 canonical locations across 4 administrative levels plus institution landmarks |
| No relative-reference handling (`amar bazarer dike`) | Landmark and deictic reference frames |
| Household extraction depends on an exact `\d+\s*(পরিবার\|family)` match | Quantity expressions with Bangla numerals, corrupted markers, and a people-vs-household distinction |

### Label Schema

```json
{
  "id": "reliefnet-sms-000123",
  "text": "SOS. Sonagazi Sadar. khabar lagbe, 50 poribar, panibondi",
  "labels": {
    "location_canonical": "Sonagazi Sadar",
    "location_level": "union",
    "location_context": "Sonagazi Sadar, Sonagazi",
    "division": "Chittagong",
    "district": "Feni",
    "upazila": "Sonagazi",
    "union": "Sonagazi Sadar",
    "lat": 22.852,
    "lon": 91.392,
    "needs": ["Food", "Boat Rescue"],
    "severity": "CRITICAL",
    "households": 50,
    "people": 200,
    "is_trapped": true,
    "location_confidence": "HIGH"
  },
  "meta": {
    "phenomena": ["script:code_switched", "typo:drop"],
    "is_hard": true,
    "location_surface_form": "Sonagazi Sadar",
    "need_surface_forms": { "Food": "khabar", "Boat Rescue": "panibondi" },
    "protected_tokens": ["khabar", "panibondi"]
  }
}
```

`labels.location_canonical` is `""` when the message carries no location. The needs vocabulary is the same five categories used by the production contract in `backend/app/schemas/sms.py` → `SMSParseResult.need_types`, so a trained model drops straight into the existing API response shape.

### Splits

| Partition | Size | Purpose |
| :--- | ---: | :--- |
| `train` | 4,503 | Model fitting |
| `validation` | 545 | Early stopping, hyper-parameter selection |
| `test` | 599 | Generalisation estimate |
| `hard_test` | 353 | Robustness to typos and code-switching |
| `golden_set` | 16 | Hand-written, human-labelled regression set |

Splits are **stratified** on (severity, location level, has-location, need count) so label distributions match across partitions. The `hard_test` slice is drawn from the corrupted subset and is **excluded from train and validation entirely**, so a model cannot score well on it by memorisation.

**The golden set** holds 16 messages written and labelled by a human rather than by the generator. It exists to catch the case where the generator and the model share a blind spot: a model can score well on the synthetic test split and still fail on messages a person wrote. The set deliberately covers the parser's known failure modes — a misspelled location, a message with no resolvable location, Bangla numerals, a landmark-relative reference, and single-need versus multi-need severity.

Files: `data/nlp/splits/{train,validation,test,hard_test}.jsonl`, `data/nlp/golden_set.jsonl`

### Label Distributions

```mermaid
pie showData
    title "Severity distribution (6,000 examples)"
    "CRITICAL" : 2135
    "SEVERE" : 1656
    "MODERATE" : 2209
```

```mermaid
pie showData
    title "Location level distribution"
    "union" : 2340
    "upazila" : 2003
    "district" : 565
    "division" : 224
    "no location" : 868
```

| Dimension | Breakdown |
| :--- | :--- |
| **Severity** | CRITICAL 2,135 (35.6%) · SEVERE 1,656 (27.6%) · MODERATE 2,209 (36.8%) |
| **Needs** (multi-label, 10,514 total) | Boat Rescue 2,135 · Shelter 2,097 · Water 2,096 · Medicine 2,094 · Food 2,092 |
| **Location level** | union 2,340 · upazila 2,003 · district 565 · division 224 · no location 868 |
### Validation & Limitations

`scripts/nlp/validate_dataset.py` re-derives every label from the text using an independent implementation, over the full 6,000-example corpus:

| Label | Agreement | Unmatched |
| :--- | ---: | ---: |
| Location | 98.1% | 116 |
| Needs | 97.7% | 138 |
| Severity | 97.2% | 169 |
| Households | **100%** | 0 |
| People | **100%** | 0 |
| Trapped | 99.9% | 6 |

The residual unmatched cases are **deliberately hard** — multi-character typos (`dochtor`, `ashrroy`, `Munshiirhat`) that a subword tokeniser can learn but a string matcher cannot. They are the point of the hard slice.

**Known limitations of the corpus**

1. **Synthetic.** Every message is template-generated. The corpus covers the phenomena it was designed for, but it does not contain idiosyncratic human phrasing, regional vocabulary from outside the three covered districts, or genuine typos that were not modelled.
2. **Coverage.** 75 locations across 8 divisions — the institution and boundary files cover a small fraction of Bangladesh's ~495 upazilas. Locations outside this set are out-of-distribution.
3. **Severity is synthetic by construction.** Severity is derived from the needs, so the model learns the generator's severity policy rather than any external humanitarian triage standard. If that policy is wrong, the model reproduces the error faithfully.
4. **No speech channel.** Voice transcripts are not represented.
5. **No adversarial or spam examples.** The corpus contains only genuine distress messages, so it cannot train a model to reject non-distress traffic — that needs a separate negative set.


---

**The honest assessment:** the model now owns location, severity, trapped state, and both quantity fields — decisively. It does **not** own needs extraction. Model-only needs F1 is 0.435 against the regex parser's 0.652. This is a real, documented limitation, not a solved problem; see [Needs Extraction](#the-known-weakness) below.

## Core Technical Subsystems

### 1. SAR Hydrological Inundation Profiling

Optical satellite imagery is effectively useless during Bangladeshi monsoon flooding — persistent cumulonimbus decks hide the surface for weeks. ReliefNet therefore models inundation from **Sentinel-1 C-Band Synthetic Aperture Radar**, which penetrates cloud and rain.

| Parameter | Value |
| :--- | :--- |
| Mission | Copernicus Sentinel-1A/1B, C-Band SAR |
| Resolution | 10 m ground sample distance |
| Polarisation | Dual-pol VV + VH |
| Water signature | Calibrated backscatter $\sigma^0 < -16.2$ dB — open water is dark in C-Band |
| Inundation model | Foreshore flattening against administrative centroid elevation |
| Storage | Vectorised GeoJSON MultiPolygons per scenario, in `flood_simulations` |

**Three active scenarios**, each a distinct hydrological failure mode:

| Scenario | Failure mode | Coverage |
| :--- | :--- | ---: |
| Muhuri & Feni River Severe Basin Inundation | River embankment breach → basin-wide sheet flooding | 5 districts |
| Lower Meghna Coastal Surge Inundation | Tidal surge + salinity intrusion from the Bay of Bengal | 3 districts |
| Sylhet Surma River Flash Flood | Upstream rainfall-driven flash flooding | 3 districts |

> **Honest labelling.** The MCP tool that serves these extents returns them explicitly as **simulation data**, not as live satellite observations. The platform ships a modelled, deterministic scenario set for demonstration and testing; connecting real Copernicus SAR requires the ingest pipeline in `backend/app/services/geo_service.py` to be pointed at a live STAC endpoint. The distinction is preserved in the API response so no consumer can mistake one for the other.

### 2. BANBEIS Institutional Anchor Geofencing

Every citizen distress vector is snapped to the nearest **verified** institution — a school, college, or cyclone shelter with a confirmed capacity and a registered contact. This is the mechanism that stops phantom deployments: a report is only escalated to a boat squad once a human at a known anchor has confirmed conditions on the ground.

| Property | Value |
| :--- | :--- |
| Anchors | 43 institutions in the seed file (BANBEIS / OSM sourced), 21 verified and 22 pending |
| Coordinates | Direct from the source registry — never inferred |
| Snapping | Nearest-neighbour Euclidean, with a maximum-distance guard |
| Verification | Only `VerificationStatus.VERIFIED` records are returned to MCP consumers |
| Contact log | Every outreach is recorded against the institution (`communications`) |

### 3. Role-Based Access Control (RBAC) Matrix

Authentication is stateless JWT (OAuth2 Bearer). Authorization is role-based, enforced at the route dependency layer.

| Role | Scope |
| :--- | :--- |
| `ADMIN` | Full platform access — all resources, all mutations, audit log |
| `OFFICER` | Field operations — reports, verifications, assignments, deliveries |
| `NGO` | Provider-scoped — own inventory, own assignments, delivery confirmation |
| `VIEWER` | Read-only across the operational surface |
| `SYSTEM` | Service account — ingest webhooks and automated agents |

---

## Model Context Protocol (MCP) Integration

ReliefNet exposes its operational surface to autonomous agents through the **Model Context Protocol** — a JSON-RPC 2.0 transport over stdio. An LLM agent with ReliefNet connected can query flood extents, locate shelters, audit inventory, detect gaps, and parse distress SMS **without inventing a single number**.

### Registered Agent Tools

All five tools read live platform data. None of them returns a hardcoded or echoed response.

| Tool | Required args | Optional args | Returns |
| :--- | :--- | :--- | :--- |
| `get_flood_inundation_extents` | `district` | — | Active flood scenarios and their inundation polygons for a district, explicitly labelled as simulation data |
| `search_nearby_shelters` | `district` | `upazila`, `limit` (1–100, default 20) | Verified BANBEIS schools, colleges and cyclone shelters for ground-truthing |
| `check_relief_inventory` | — | `category` (FOOD/WATER/MEDICINE/SHELTER/BOAT/HYGIENE), `upazila` | Provider and resource ledger totals — `available`, `reserved`, `delivered`, and derived `free` |
| `detect_spatial_gaps` | — | `district` | Gap alerts from the production gap engine; omit `district` for the global picture |
| `parse_distress_sms` | `sms_body` | `sender` | Full NLU extraction — location, needs, severity, households, people, trapped flag |

**Inventory arithmetic.** `free` is derived, not stored:

```text
free = available - reserved
```

where `available` is the quantity still in stock after reservations, `reserved` is committed to assignments but not yet handed over, and `delivered` is field-confirmed. This mirrors the double-entry ledger exactly, so an agent can never infer a positive stock figure the platform would refuse to dispatch.

### Tool Layer Architecture

The MCP layer is a **thin transport over the same service layer the REST API uses**. There is no second copy of the domain logic and no separate database path — a tool and a REST endpoint cannot disagree.

```mermaid
graph TB
    AGENT["LLM Agent<br/>Claude Desktop / Cursor / Custom"]
    TRANSPORT["scripts/reliefnet_mcp_server.py<br/>thin JSON-RPC 2.0 stdio transport<br/>stdout = JSON-RPC frames only<br/>logs go to stderr"]

    AGENT <==>|stdin / stdout| TRANSPORT

    TRANSPORT --> DISPATCH["call_tool(name, arguments)<br/>dispatch + argument validation"]

    DISPATCH --> TOOLS["backend/app/mcp/tools.py<br/>5 tool implementations"]

    TOOLS --> GAPSVC["gap_service<br/>detect_operational_gaps"]
    TOOLS --> NLUSVC["nlp.inference<br/>model + regex union"]
    TOOLS --> DB["SQLAlchemy session<br/>FloodSimulation · Institution<br/>ReliefProvider · ReliefResource"]

    GAPSVC --> DB
    NLUSVC --> DB

    TOOLS --> RESULT["Structured result<br/>{status: SUCCESS, ...}"]
    DISPATCH --> RESULT
    RESULT --> TRANSPORT
    TRANSPORT -->|JSON-RPC response| AGENT

    ERR["Error handling<br/>unknown tool / bad args / service failure"] -.->|"{status: ERROR, ...}"| DISPATCH

    style TRANSPORT fill:#1e1e38,stroke:#8b5cf6,stroke-width:2px,color:#f8fafc
    style TOOLS fill:#0f172a,stroke:#10b981,stroke-width:2px,color:#f8fafc
    style RESULT fill:#052e16,stroke:#16a34a,color:#f8fafc
    style ERR fill:#1c1917,stroke:#f59e0b,color:#f8fafc
```

**Design guarantees**
### Connecting an MCP Client

```json
{
  "mcpServers": {
    "reliefnet": {
      "command": "python",
      "args": ["scripts/reliefnet_mcp_server.py"],
      "cwd": "/absolute/path/to/ReliefNet",
      "env": {
        "PYTHONPATH": "/absolute/path/to/ReliefNet",
        "HF_HUB_OFFLINE": "1"
      }
    }
  }
}
```

The server speaks JSON-RPC 2.0 over stdin/stdout. A minimal handshake:

```json
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"demo","version":"1.0"}}}
```

```json
{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"detect_spatial_gaps","arguments":{"district":"Noakhali"}}}
```

> **Note:** the MCP server imports the same application package as the REST API, so `PYTHONPATH` must point at the repository root, and the model checkpoint must be present under `backend/app/nlp/artifacts/`.

---
| **Script mix** | code-switched 5,692 · dominant-Latin 3,436 · dominant-Bangla 2,256 · Banglish 182 · pure English 43 · Bangla-numerals 118 |
| **Phenomena** | typo:benglish 545 · typo:duplicate 490 · typo:qwerty 283 · typo:swap 175 · typo:drop 172 |
| **Hard slice** | 1,415 (23.6%) |
| **No-location examples** | 868 (14.5%) |

## Repository Anatomy

```
ReliefNet/
├── backend/
│   ├── app/
│   │   ├── main.py                    # FastAPI app factory, CORS, lifespan seeding
│   │   ├── core/
│   │   │   ├── config.py              # Pydantic Settings, CORS origins, DB URL
│   │   │   ├── database.py            # SQLAlchemy engine + session factory
│   │   │   └── security.py            # JWT encode/decode, bcrypt hashing
│   │   ├── models/                    # 14 ORM tables across 13 modules
│   │   │   ├── user.py                # users
│   │   │   ├── geo.py                 # administrative_areas (4-level hierarchy)
│   │   │   ├── institution.py         # institutions (BANBEIS anchors)
│   │   │   ├── flood.py               # flood_simulations
│   │   │   ├── provider.py            # relief_providers, relief_resources
│   │   │   ├── report.py              # community_reports
│   │   │   ├── sms.py                 # sms_messages
│   │   │   ├── verification.py        # verification_records
│   │   │   ├── assignment.py          # relief_assignments
│   │   │   ├── delivery.py            # relief_deliveries, delivery_items
│   │   │   ├── communication.py       # communications
│   │   │   ├── audit.py               # audit_logs
│   │   │   └── enums.py               # shared enums
│   │   ├── schemas/                   # Pydantic request/response contracts
│   │   ├── api/v1/
│   │   │   ├── api.py                 # 15 router registrations
│   │   │   └── endpoints/             # health, auth, geo, flood, institutions,
│   │   │                             # providers, reports, sms, verification,
│   │   │                             # assignments, deliveries, gaps,
│   │   │                             # intelligence, audit, overview
│   │   ├── services/                  # Domain logic — shared by REST and MCP
│   │   │   ├── triage_service.py      # Explainable 0–100 priority scoring
│   │   │   ├── gap_service.py         # 4-rule gap & duplication engine
│   │   │   ├── duplicate_service.py   # Spatial + temporal + textual similarity
│   │   │   ├── recommendation_service.py # Sector ↔ provider matching
│   │   │   ├── forecast_service.py    # Demand vs capacity projection
│   │   │   ├── audit_service.py       # Append-only audit trail
│   │   │   └── geo_service.py         # Boundary + anchor resolution
│   │   ├── sms/
│   │   │   └── parser.py              # Deterministic regex NLU (fallback + union)
│   │   ├── nlp/
│   │   │   ├── inference.py           # BanglaBERT runtime + union strategy
│   │   │   └── artifacts/             # model_state.pt, model_meta.json (gitignored)
│   │   └── mcp/
│   │       ├── tools.py               # 5 MCP tool implementations
│   │       └── __init__.py
│   ├── tests/                         # 103 tests across 10 files
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.tsx                    # Router + providers + error boundary
│   │   ├── main.tsx                   # React root
│   │   ├── index.css                  # Tailwind layers + drawer animations
│   │   ├── api/
│   │   │   ├── client.ts              # Axios instance + response guards
│   │   │   ├── intelligence.ts        # Intelligence payload types
│   │   │   └── intelligenceApi.ts     # Typed intelligence endpoints
│   │   ├── components/
│   │   │   ├── layout/                # AppLayout, Navbar, Sidebar
│   │   │   └── ui/                    # Modal, SideDrawer, StatusBadge, ErrorBoundary
│   │   ├── context/                   # AuthContext, MapStateContext, ScenarioContext
│   │   ├── features/
│   │   │   ├── map/MapLibreMap.tsx    # SAR layers, clustering, verification
│   │   │   └── intelligence/          # Dashboard content, drawer wrapper, shape guard
│   │   ├── pages/                     # Overview, Map, Operations, About, Login
│   │   ├── types/                     # Shared domain types
│   │   └── lib/utils.ts
│   ├── dist/                          # Production build output
│   ├── vercel.json                    # SPA rewrite, /api excluded
│   ├── nginx.conf                     # Docker: proxies /api to the backend
│   └── package.json
├── scripts/
│   ├── reliefnet_mcp_server.py        # MCP JSON-RPC 2.0 stdio transport
│   ├── seed_demo_data.py              # Idempotent demo dataset seeding
│   └── nlp/                           # 19 modules — corpus, training, evaluation
│       ├── label_space.py             # SINGLE SOURCE OF TRUTH for all label spaces
│       ├── build_dataset.py           # Corpus generator
│       ├── split_dataset.py           # Stratified partitioning
│       ├── validate_dataset.py        # Independent label re-derivation
│       ├── encoding.py                # Tokenization + collation
│       ├── model.py                   # Multi-task architecture + heads
│       ├── train.py                   # Training loop
│       ├── evaluate.py                # Metrics vs. the regex baseline
│       ├── rebuild_meta.py            # Rebuild metadata from a checkpoint
│       ├── gazetteer.py               # Location alias resolution
│       ├── golden_set.py              # 16 hand-written labelled messages
│       └── ...                        # compare_baseline, compare_needs, measure_union,
│                                      # score_golden, show_eval, sweep_thresholds,
│                                      # taxonomy, validate_dataset
├── data/
│   ├── boundaries/bangladesh_admin.json
│   ├── institutions/bangladesh_institutions.json
│   ├── flood/flood_simulations.json
│   └── nlp/
│       ├── dataset_card.md            # Full corpus documentation
│       ├── banglish_sms_dataset.jsonl # 6,000 generated examples
│       ├── golden_set.jsonl
│       ├── eval_report.json
│       └── splits/{train,validation,test,hard_test}.jsonl
├── docs/
│   ├── nlp-status.md                  # NLP architecture, metrics, known weakness
│   └── logo.png
├── tests/                             # (integration suites)
├── docker-compose.yml                 # PostGIS + backend + frontend
├── start_dev.bat / start_dev.sh
├── .env.example
└── README.md
```

---

## REST API Specification

**55 operations across 45 paths and 15 routers.** Authentication is declared per operation, not per path, so the split is:

| Coverage | Paths | Notes |
| :--- | ---: | :--- |
| Fully authenticated | 6 | Every method requires a bearer token |
| Fully open | 31 | Public ingestion, read-only lookups, health |
| Mixed | 8 | Read open, write authenticated (e.g. `GET /api/v1/reports` open, `POST` authenticated) |

That is 14 paths carrying at least one authenticated operation and 39 carrying at least one open operation.

| Router | Prefix | Operations |
| :--- | :--- | :---: |
| System & Health | `/api/v1/system` | 2 |
| Authentication | `/api/v1/auth` | 3 |
| Geospatial & Boundaries | `/api/v1/geo` | 5 |
| Flood Simulation | `/api/v1/flood` | 1 |
| Institutions & Anchors | `/api/v1/institutions` | 5 |
| Relief Providers & Resources | `/api/v1/providers` | 8 |
| Community Reports | `/api/v1/reports` | 6 |
| SMS Gateway & Simulator | `/api/v1/sms` | 3 |
| Ground-Truth Verification | `/api/v1/verification` | 3 |
| Relief Assignments | `/api/v1/assignments` | 4 |
| Relief Deliveries | `/api/v1/deliveries` | 2 |
| Gap & Duplication Intelligence | `/api/v1/gaps` | 2 |
| Triage, Recommendations & Forecasting | `/api/v1/intelligence` | 5 |
| Audit Log | `/api/v1/audit` | 1 |
| Command Overview | `/api/v1/overview` | 2 |
| Root | `/` | 1 |
| Health probes | `/health`, `/ready` | 2 |

Interactive documentation: `http://localhost:8000/api/v1/docs` (Swagger UI) and `/api/v1/redoc`.

**Authentication.** All protected routes require an `Authorization: Bearer <token>` header. Obtain a token with `POST /api/v1/auth/login`. The SMS ingestion webhook and the health probes are deliberately open so a telco gateway can push during a network outage.

---

## Deployment & Setup Guide

### System Prerequisites
* **Python**: `3.11` or higher
* **Node.js**: `18.x` or `20.x` LTS
* **Package Managers**: `pip` and `npm`

### 1. Environment Configuration

Create a `.env` file in the root workspace directory:

```env
ENVIRONMENT=development
PROJECT_NAME="ReliefNet Bangladesh"
PORT=8000
HOST=0.0.0.0
DATABASE_URL=sqlite:///./reliefnet.db
JWT_SECRET="change-me-in-production"
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES="60"
MAP_STYLE_URL=https://demotiles.maplibre.org/style.json
```

### 2. Backend Initialization

```bash
# 1. Create and activate a Python virtual environment
python -m venv .venv

# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

# 2. Install dependencies
pip install -r backend/requirements.txt

# 3. (Optional) Install the NLU extras — needed only for the ML model
pip install transformers torch

# 4. Start the FastAPI development server with hot-reload
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload
```

*API Swagger documentation:* `http://localhost:8000/api/v1/docs`

> **The ML extras are optional.** `transformers` and `torch` are **not** declared in `backend/requirements.txt` — they are only needed for the BanglaBERT model. Without them the platform still runs, and the SMS parser falls back to the deterministic regex NLU. Install them when you want the model, and place a checkpoint at `backend/app/nlp/artifacts/model_state.pt`.

### 3. Frontend Initialization

```bash
cd frontend
npm install
npm run dev
```

*Web Application:* `http://localhost:5173`

### 4. Production Frontend Build

```bash
cd frontend
npm run build          # tsc && vite build -> frontend/dist
```

The built app calls the backend through `VITE_API_BASE_URL`, falling back to the relative path `/api/v1`:

```bash
# frontend/.env.production   (see frontend/.env.production.example)
VITE_API_BASE_URL=https://your-backend-host/api/v1
```

**How the API is routed depends on the host:**

| Host | Mechanism | Notes |
| :--- | :--- | :--- |
| Docker Compose | `frontend/nginx.conf` proxies `/api/` to `backend:8000/api/` | Works out of the box. |
| Vercel | `frontend/vercel.json` rewrites every non-`/api` path to `/index.html` | `/api` is excluded from the rewrite so it can reach the backend. |
| Static host | Set `VITE_API_BASE_URL` to the absolute backend URL | The host must allow CORS from the frontend origin. |

> **The Vercel rewrite must never swallow `/api`.** If it does, the host answers API calls with `200 OK` and the SPA shell; the client detects the `text/html` response and surfaces an explicit error instead of failing silently.

> **On a static host**, the relative `/api/v1` fallback resolves to the frontend's own domain, so every API call returns `404` and the intelligence dashboard reports "Intelligence unavailable". Set an absolute `VITE_API_BASE_URL` and rebuild.

### 5. Docker Compose (Full Stack)

```bash
docker compose up --build
```

Brings up PostGIS (`localhost:5433`), the backend (`localhost:8000`), and the frontend (`localhost:3000`).

---

## Verification & Test Automation

### Backend Test Suite

**103 tests across 10 files**, covering security, geospatial models, the SMS/NLU contract, the intelligence services, the MCP tool layer, and the full operational lifecycle.

```bash
pytest backend/tests/ -v --tb=short
```

| Test file | Tests | Covers |
| :--- | ---: | :--- |
| `test_mcp_tools.py` | 28 | All 5 MCP tools, error paths, stdout purity |
| `test_intelligence.py` | 22 | Triage scoring, gap rules, duplicates, forecast |
| `test_nlp_dataset.py` | 16 | Shared vocabulary, corpus alignment, index snapping |
| `test_nlp_model.py` | 15 | Architecture, heads, loss masking, decoding |
| `test_nlp_runtime.py` | 11 | Inference contract, checkpoint loading, union behaviour |
| `test_geo_institutions.py` | 3 | Boundary hierarchy, anchor resolution |
| `test_regressions.py` | 3 | Previously-fixed crash regressions |
| `test_auth.py` | 2 | Login, JWT issuance, RBAC enforcement |
| `test_sms.py` | 2 | Webhook ingestion, report persistence |
| `test_operational_loop.py` | 1 | End-to-end triage → assign → deliver |

### Frontend Type Check

```bash
cd frontend && npx tsc --noEmit
```

### NLP Pipeline Verification

```bash
python scripts/nlp/validate_dataset.py     # independent label re-derivation
python scripts/nlp/evaluate.py              # model vs. regex on all splits
python scripts/nlp/show_eval.py             # human-readable metric report
```

---

## Team & Acknowledgments

ReliefNet was engineered as a demonstration of applying modern GIS, deep learning, and agent interoperability protocols to low-resource humanitarian logistics.

**Advisory Context.** The platform's operational design draws on established humanitarian coordination frameworks, including the UN OCHA Humanitarian Data Exchange standards and INSARAG's principles for accountable resource allocation in disaster response.

### Scientific & Data Acknowledgments

* **BANBEIS** (Bangladesh Bureau of Educational Information and Statistics) — institutional shelter geometries, capacities, and administrative identifiers.
* **Survey of Bangladesh (SoB)** and **OpenStreetMap contributors** — administrative boundary and anchor coordinate data.
* **European Space Agency / Copernicus** — Sentinel-1 C-Band SAR mission specification and the radiometric basis for the inundation model.

The generated SMS corpus is a synthetic composition produced by `scripts/nlp/build_dataset.py`. **No real citizen message, phone number, or personally identifying information was collected, stored, or used** in building this repository.

---

## Legal & Copyright

© 2026 ReliefNet — Academic and humanitarian demonstration project.

* This software is provided for **educational, research, and humanitarian-simulation purposes**.
* It is **not** an officially sanctioned governmental emergency-management system, and it must not be deployed as a live life-safety system without formal institutional validation, human-in-the-loop verification, and appropriate regulatory oversight.
* All geographic and institutional datasets remain the property of their respective original publishers (BANBEIS, Survey of Bangladesh, OpenStreetMap contributors) and are redistributed here under their respective open-data terms.
* The NLP corpus is fully synthetic and carries no third-party personal data.

---

<p align="center">
  <sub><strong>ReliefNet</strong> — Built for the responders who have to decide in minutes, with incomplete information, during the worst week of a year's worth of rain.</sub>
</p>

| Guarantee | How it is enforced |
| :--- | :--- |
| **Stdout purity** | stdout carries only JSON-RPC frames; all logging goes to stderr. The MCP logger gets its own stderr handler and root propagation is disabled — harness-owned handlers are never mutated. |
| **Errors never kill the session** | Unknown tools, invalid arguments and service failures return `{"status": "ERROR", ...}` instead of terminating the connection. |
| **No hallucinated numbers** | Every tool reads the same ORM rows the REST API reads. |
| **Verified-only shelters** | `search_nearby_shelters` filters to `VerificationStatus.VERIFIED` — unverified institutions are never offered as ground truth. |
| **Explicit provenance** | Flood extents are labelled as simulation data in the response body. |
