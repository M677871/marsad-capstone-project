# Mrsad documentation

Living documents about Mrsad, kept up to date as the code changes. The requirements themselves
are in [`../project idea/MRSAD_PROJECT_DOCUMENTATION.md`](../project%20idea/MRSAD_PROJECT_DOCUMENTATION.md).
That folder is the source of truth and is human-authored: it is read-only, and nothing moves
between it and this one.

| Document | What it answers |
|---|---|
| [PROGRESS.md](PROGRESS.md) | Where things stand: what is done, what is waiting on the team, what is parked, known issues, and the decisions taken along the way. **Read it first.** |
| [ARCHITECTURE.md](ARCHITECTURE.md) | What is built and how it works, system by system, with the verified behaviour, security posture and deployment requirements. |
| [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) | The plan the build followed, phase by phase, with the reason behind each design decision. |
| [ARCHITECTURE_REFACTOR.md](ARCHITECTURE_REFACTOR.md) | The 2026-09/10 refactor into feature modules: the audit, the target layout, the plan, and what each step settled. |
| [CLEANUP_REPORT.md](CLEANUP_REPORT.md) | The cleanup after the refactor: each candidate, its evidence, what was moved to `marsad/_cleanup_trash/`, and what waits on the team. |
| [FRONTEND.md](FRONTEND.md) | How the dashboard's code is organised: the folder rules, adding a feature, routing and guards, the API and WebSocket layer, state, styling and testing. |
| [ARCHITECTURE_STANDARD.md](ARCHITECTURE_STANDARD.md) | The layered layout (2026-10-26): every feature's layer folders, the rules and patterns, the frozen pieces and exceptions, how each batch was proved, and every file's old and new path. |
| [ADDING_A_FEATURE.md](ADDING_A_FEATURE.md) | Adding a feature to the backend and the dashboard, step by step, and the checks to run. |
| [CONFIGURATION.md](CONFIGURATION.md) | Every setting by name: where it is read, whether it is required or secret, and how to add one. |
| [MIDDLEWARE.md](MIDDLEWARE.md) | CORS, the security headers and the exception handlers: what each does and the order they run in. |
| [FRONTEND_STRUCTURE_PLAN.md](FRONTEND_STRUCTURE_PLAN.md) | The 2026-10 move of the frontend to the reference repo's layout: the reference's conventions, every file's old and new path, and where Mrsad deliberately differs. |
| [ML_EVALUATION.md](ML_EVALUATION.md) | How the face model was measured, and why the platform runs on stock VGGFace2 with the thresholds it uses. |
| [ML_ARCHITECTURE.md](ML_ARCHITECTURE.md) | The `mrsad_ml` package by feature and layer (2026-11-01): the rules, each decision and its reason, every old definition's new place, the backend call sites, how each batch was proved. |
| [ML_PIPELINE.md](ML_PIPELINE.md) | The ML pipelines' measurements and experiments: Part 1 (2026-10-14), and Part 2 (2026-11-02: a held-out TEST set, the two improvements now on, and every rejected idea with its numbers). |
| [ML_DATA_COLLECTION.md](ML_DATA_COLLECTION.md) | How to record and label proctoring footage (and classroom recognition video) so the harness can measure it. |
| [RECOGNITION_FLOW.md](RECOGNITION_FLOW.md) | How a student gets marked present, step by step, from the instructor's click to the database: the files to follow, and answers to likely questions. |
| [AI.md](AI.md) | Every AI, ML, computer-vision and automation piece, in the order you would build it, each with its inputs, outputs and logic. |
| [architecture/system_architecture.md](architecture/system_architecture.md) | The team's one-page system overview, with its diagram. |
| [pgadmin/README.md](pgadmin/README.md) | The database diagram (ERD) and how to open it in pgAdmin. It predates the two evidence-clip tables (see CLEANUP_REPORT.md). |

**Raw measurements** behind those documents:
- `ml_evaluation_results.json`: the LFW evaluation (`ML/evaluation/evaluate_lfw_aligned.py`);
- `ml_improvement_results.json`: the 2026-11-02 measurements behind ML_PIPELINE.md Part 2 (DEV
  and TEST, intervals, conditions, cost) (`ML/evaluation/recognition_eval.py`);
- `false_accept_results.json`: the 2026-11-05 false-accept measurements behind ML_PIPELINE.md
  Part 3 (DEV and TEST, sessions, scenes, the real run) (`ML/evaluation/false_accept_eval.py`);
- `proctoring_throughput.json`: frames per second for an exam hall
  (`ML/evaluation/measure_proctoring_throughput.py`);
- `clip_encode_contention.json`: what encoding evidence clips costs the live proctoring pipeline,
  measured during the evidence-clip work (ARCHITECTURE.md §8.10).

Conventions for working in the code are in [`../CLAUDE.md`](../CLAUDE.md). How to install, run
and test each part is in the READMEs beside the code: [`../README.md`](../README.md),
[`../backend/`](../backend/README.md), [`../frontend/`](../frontend/README.md) and
[`../ML/`](../ML/README.md).
