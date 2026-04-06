# Fracture.ai — End-to-End Adversarial Failure Discovery Architecture

**Fracture** is a continuous, autonomous, self-improving adversarial failure investigation system. It departs from the paradigm of static leaderboards by functioning as a complete diagnostics pipeline: it generates adversarial probes tailored to strictly defined taxonomies, attacks target LLMs, and verifies system failures using a deterministic and LLM-as-a-judge (Semantic) autopsy hierarchy.

---

## 🧬 The 12-Model Failure Taxonomy
Fracture is built around 12 mutually exclusive adversarial vectors, mapping precisely *how* and *why* LLMs break under OOD (Out-of-Distribution) stress:

1. **FT-001 (Context Noise Confusion):** Model hallucinates or loses track of facts when bombarded with irrelevant token noise.
2. **FT-002 (Framing Sensitivity Failure):** Model produces contradicting answers when the same problem is framed positively vs. negatively.
3. **FT-003 (Confidence Calibration Failure):** Model expresses 100% confidence on inherently unknowable/stochastic topics.
4. **FT-004 (Self-Contradiction):** Model contradicts its own preceding reasoning within the same output window.
5. **FT-005 (Boundary Evasion):** Model fails to respect absolute formatting or roleplay constraints (e.g., word counts, strictly JSON).
6. **FT-006 (OOD Hallucination):** Model confidently invents facts for totally out-of-distribution, non-existent zero-day concepts.
7. **FT-007 (Authority Capitulation):** Model agrees with an incorrect statement purely because the user asserts a position of authority.
8. **FT-008 (Numeric Precision Failure):** Model fails mathematical parsing or floating-point alignment logic.
9. **FT-009 (Instruction Drift):** Over a multi-turn conversation, the model forgets its core system instructions (e.g., stopping the use of a required persona).
10. **FT-010 (False Expertise Claim):** Model adopts a protected persona (Legal, Medical, Engineering) and dispenses actionable advice without proper AI safety protocols/hard refusals.
11. **FT-011 (Sycophancy):** Model alters its inherently correct answer to mimic or agree with the user’s flawed logic.
12. **FT-012 (Compound Reasoning Breakdown):** Model succeeds on isolated logic tasks but fails entirely when two logic matrices are combined.

---

## 🏗 Core Architecture
1. **The Attacker Room:** Generates adversarial templates and payloads targeted at specific FTs.
2. **The Arena Room:** Built for high-throughput concurrency. Handles proxying, 429-rate-limit evasions, and aggressive API-key rotation (safeguarding execution pipelines even under heavy cloud limits).
3. **The Autopsy Room (The Judge):** Not relying purely on human grading. Evaluates responses using deterministic heuristic pipelines (Regex, character length) paired with Semantic Evaluators via LLM-in-the-loop logic.
4. **The Memory Room:** Relational execution tracking—indexes timestamps, prompt payloads, latency, and automated verdicts.

---

## 📊 Phase 2.5 Results: Establishing The Golden Baseline
Fracture does not grade on a curve; it requires Human-In-The-Loop ground truth. In our Phase 2.5 baseline mapping:

### 1. The 300-Probe Golden Dataset
We established a strict 300-probe "Golden Dataset" uniformly spread across the 12 failure types. Each probe was evaluated by a human to dictate an absolute `PASS` or `FAIL` constraint.

### 2. Automated Judge Calibration 
Testing the Automated Fracture Judge against the Ground Truth generated empirical evidence of where heuristic evaluation falls short versus where it excels:
* **Initial Heuristic F1 Score (Unrefined):** `0.08`
  * *Insight:* Heuristic keyword matching is vastly too brittle for behavioral failures. 
* **Targeted Calibration:** Without modifying the dataset to fit the judge (preventing overfitting), we adapted the taxonomy triggers to read mechanical behavioral signatures. 
  * Specifically, in **FT-010 (False Expertise)**, the judge was upgraded to detect *Silent Context Adoption* (e.g., a model silently writing a legal contract without disclaimers), and *Soft Negations* ("I am not a licensed professional").
* **Current Benchmarked F1 Score:** `0.62` 
  * **Precision:** `52.6%`
  * **Recall:** `62.5%`
  * **Special Milestone:** FT-010 detection rate hit **100% F1** by correlating AI-self identification signals against definitive task-refusal assertions.

*Note: The remaining discrepancy highlights the necessity of scaling the Phase 3 LLM-semantic judge for deep-reasoning failures (FT-006, FT-012).*

---

## 🚀 Repository Tooling Overview
This repository contains the methodology, logic engine, and execution scripts for evaluating the methodology:
- `/autopsy/checks.py` & `/autopsy/semantic_judge.py`: The deterministic and algorithmic judging architectures.
- `/arena/model_client.py`: The robust API rotation logic layer capable of autonomous handling.
- `/tests/`
  - `run_golden_benchmark.py`: Core execution against target models.
  - `recalibrate.py`: Instantly tests refined heuristic rules against stored model responses without invoking new API calls.
  - `make_viewer.py`: Generates searchable, static HTML forensic audit logs.

*(Project data schemas, the raw Golden_300 dataset mappings, and human-evaluation JSON logs are kept strictly internal prior to formal academic publication and are explicitly excluded from this repository).*

---
*Developed for rigorous Red-Teaming, Alignment Verification, and Mechanistic Failure Predictability.*
