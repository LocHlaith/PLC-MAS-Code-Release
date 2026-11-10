# PLC code generation literature

This review connects the literature on PLC Structured Text (ST) generation to questions about agent design and behavioral assessment. It draws on the collection of 28 October 2026 and targeted method reading on 5 and 7 November 2026; the catalog (`catalog.md`) records source versions and reading depth.

## Code generation and behavioral checks

Early PLC work demonstrates that language models can produce plausible control code from prompts. Later work adds retrieval, compilation feedback, agents, and verification. LLM4PLC (`catalog.md#llm4plc`), Agents4PLC (`catalog.md#agents4plc`), AutoPLC (`catalog.md#autoplc`), and vendor-aware industrial agents (`catalog.md#vendor_aware_plc`) are the closest references for this progression. Their task sets, target platforms, interfaces, and verification assumptions differ, so their reported scores should not be combined into a single performance ranking.

The following synthesis distinguishes the evidence produced by each kind of check.

| Evidence | What it establishes under its conditions | What remains unresolved |
| --- | --- | --- |
| Structured output or code extraction | The response has the expected fields or code region | Whether identifiers, types, logic, or requirements are correct |
| Target compiler success | The supplied project passes a particular compiler configuration | Whether its cyclic behavior implements the intended process |
| Scenario or trace tests | Observed behavior matches an oracle on tested inputs and timing | Untested state sequences, faulty oracles, and physical-device behavior |
| Model-checker result | A stated property holds or fails under a defined model and checking method | Translation fidelity, missing properties, environmental assumptions, and unresolved solver outcomes |
| Plant simulation | Program-environment behavior satisfies the simulation's criteria | Differences between the model and a physical plant |

K-ST (`catalog.md#k_st`) and the PLC model-checking survey (`catalog.md#plc_model_survey`) make language semantics and model translation part of this discussion. PLCWorld (`catalog.md#plcworld`) adds a plant-feedback perspective. Compiling a program, passing sampled tests, and proving modeled properties answer different questions.

## Closest PLC studies

| Work | Main connection to this project | Point to inspect before reuse |
| --- | --- | --- |
| LLM4PLC (`catalog.md#llm4plc`) | Iterative PLC generation with external feedback | Which artifacts the verification checks, and how feedback reaches generation |
| Agents4PLC (`catalog.md#agents4plc`) | Multiple roles for retrieval, planning, coding, debugging, and verification | Role interfaces, iteration bounds, specification assumptions, and version differences |
| AutoPLC (`catalog.md#autoplc`) | Vendor-aware generation and compiler/retrieval tooling | CODESYS ST versus Siemens SCL, installed components, and dataset organization |
| Retrieval-augmented control code (`catalog.md#plc_rag`) | Use of proprietary control function-block libraries | Exact block signatures, library versions, and applicability of retrieved examples |
| Vendor-aware industrial agents (`catalog.md#vendor_aware_plc`) | Low-data vendor dialects and local deployment | Whether the same retrieval and model conditions exist in the target environment |
| SemaPLC (`catalog.md#semaplc`) | Completion based on checks of the current artifact | How edits invalidate prior checks and what the evaluation's pass label means |
| CycleBench (`catalog.md#cyclebench`) | Scan-by-scan behavioral comparison | Initialization, time alignment, reference behavior, and held-out cases |
| PLCWorld (`catalog.md#plcworld`) | Closed-loop interaction with a simulated plant | Separate task achievement from safety violations and simulation assumptions |
| Spec2Control (`catalog.md#spec2control`) | Industrial control narratives and plant context | Its graphical/FBD workflow differs from an ST target |
| MPC-Coder (`catalog.md#mpc_coder`) | Knowledge-graph/vector retrieval and agent verification/repair | Difference between hard constraints and retrieved implementation examples |
| Prompting benchmark (`catalog.md#prompt_plc`) | Comparison of prompting and assessment approaches | Automated similarity and LLM judgments versus executable behavior |

The graphic-language study (`catalog.md#graphic_plc`), LD-to-SFC conversion (`catalog.md#ld_to_sfc`), and P&ID-to-ST work (`catalog.md#pid_to_st`) broaden the problem definition. They should be cited as different input/output settings rather than treated as equivalent ST benchmarks. Online-feedback training (`catalog.md#st_online_feedback`) is also distinct from repairing a fixed model's output at inference time.

## Completion criteria and scan semantics

In the consulted SemaPLC material, completion checks are associated with the current artifact, and later edits can invalidate them. Its evaluation separates agent-visible checks from held-out properties. However, the reported function-level **verified pass** uses a threshold of at least 80% satisfied properties; that label does not mean all properties were proved. Unsupported checks and timeouts are not evidence that a property holds. The method and evaluation sections of [arXiv v2](https://arxiv.org/html/2608.18565v2#S4), together with v1 results and limitations, were consulted; the library does not reproduce its experiments.

CycleBench emphasizes comparing outputs on each scan under aligned inputs, initialization, and timing. This is especially relevant to resets, edges, timers, and persistent state. Its generated tests are useful for candidate selection but are not automatically an independent correctness oracle. This distinction follows the consulted [CycleBench method material](https://arxiv.org/html/2610.28675v1) and is consistent with the need for stronger tests illustrated by EvalPlus (`catalog.md#evalplus`).

## Agents and execution harnesses

This review uses three working definitions: an agent loop selects actions from observations, a multi-agent system (MAS) coordinates multiple participants, and a harness supplies execution and control mechanisms.

ReAct (`catalog.md#react`) motivates explicit action/observation cycles. Reflexion (`catalog.md#reflexion`) and Self-Refine (`catalog.md#self_refine`) offer feedback and revision patterns, with different assumptions about memory and evaluation. Toolformer (`catalog.md#toolformer`) concerns learning API use, so adding a tool wrapper to an existing model should not be described as reproducing Toolformer. Planning and search alternatives include Plan-and-Solve (`catalog.md#plan_solve`), Tree of Thoughts (`catalog.md#tree_of_thoughts`), and LATS (`catalog.md#lats`).

AutoGen (`catalog.md#autogen`), MetaGPT (`catalog.md#metagpt`), ChatDev (`catalog.md#chatdev`), and CAMEL (`catalog.md#camel`) organize collaboration differently. Roles, messages, shared artifacts, and termination criteria are more informative descriptions than an agent count alone. Multi-agent failure analysis (`catalog.md#mas_failures`) is a useful counterweight: coordination and verification can themselves introduce failures. More Agents Is All You Need (`catalog.md#more_agents`) is an ensemble-scaling reference, not a general mandate to add roles.

For the harness, SWE-agent (`catalog.md#swe_agent`) makes the tool interface an object of study; OpenHands (`catalog.md#openhands`) supplies a broader environment reference. Recent harness anatomy (`catalog.md#harness_anatomy`), harness effects (`catalog.md#harness_effects`), and harness testing (`catalog.md#harness_tests`) papers help formulate questions about runtime structure and defects, but are recent preprints. Framework-specific findings need confirmation on PLC tasks.

These studies motivate comparing mechanisms with the model and budget held constant. Agentless (`catalog.md#agentless`) provides a simple workflow reference. Additional models, samples, tool calls, or search depth can confound a gain attributed to collaboration.

## Retrieval and platform context

RAG (`catalog.md#rag`), DPR (`catalog.md#dpr`), and the RAG survey (`catalog.md#rag_survey`) establish retrieval concepts. The PLC-specific retrieval papers and RepoCoder (`catalog.md#repo_coder`) suggest a more concrete use: find applicable interfaces, declarations, examples, and project context. Retrieval usefulness depends on whether a source matches the vendor, language dialect, library version, and task.

Engineering sources therefore need interface and version metadata. Repoformer (`catalog.md#repoformer`) and Self-RAG (`catalog.md#self_rag`) study trained selective-retrieval policies, a different mechanism from a prompt that occasionally requests documents. Lost in the Middle (`catalog.md#lost_middle`) motivates examining how context length and evidence position affect retrieval use.

For the literature collection itself, the same principle means stable citation IDs, versioned links, reading depth, and explicit evidence scope. LongHarness (`catalog.md#longharness`) is a research connection for evidence-to-claim state management; the local JSON and Markdown workflow is a lightweight project-specific implementation choice.

## Evaluation and verification

Several general programming studies contribute evaluation ideas without supplying PLC-ready metrics. HumanEval (`catalog.md#humaneval`) explains execution-based assessment and pass@k; CodeT (`catalog.md#codet`) studies generated tests for selection; self-debugging (`catalog.md#self_debug`) studies repair from explanations and feedback. LiveCodeBench (`catalog.md#livecodebench`) and SWE-rebench (`catalog.md#swe_rebench`) motivate tracking data provenance and contamination risk.

Evaluation design needs to account for the following distinctions:

- **Sampling versus repeatability:** pass@k concerns at least one success among candidates. The repeated-run perspective in tau-bench (`catalog.md#tau_bench`), including pass^k, asks a different question. The symbols and estimators must be defined before comparing them.
- **Repair feedback versus final assessment:** the model may use compiler diagnostics and selected tests during repair; final assessment should state which checks were withheld and why they provide independent evidence.
- **Program error versus infrastructure error:** compiler unavailability, timeouts, malformed tool responses, and stale check records should not silently become semantic program failures or successes.
- **Bounded versus unbounded verification:** bounded model checking (`catalog.md#bounded_checking`) does not turn the absence of a counterexample at a finite bound into an unconditional proof.
- **Real versus spurious counterexamples:** CEGAR (`catalog.md#cegar`) refines abstraction when necessary; it is not merely another name for prompting a model to repair code.

PLCverif (`catalog.md#plcverif_paper`), nuXmv (`catalog.md#nuxmv`), and FRET integration (`catalog.md#fret_plc`) are key formal-methods references. They make the specification, frontend translation, and backend result explicit. Property mining (`catalog.md#user_friendly_plc`) can help suggest specifications, but properties inferred from observed behavior may omit intended behavior. The single temporal-logic foundation entry (`catalog.md#temporal_logic`) has metadata-only status in this collection and requires further reading before detailed theoretical claims are made from it.

## Industrial context and platform versions

Traditional manufacturing MAS research such as PROSA (`catalog.md#prosa`) and ADACOR (`catalog.md#adacor`) concerns production organization and control. It is relevant context, but does not demonstrate that a collection of LLM coding roles improves ST generation. The manufacturing review (`catalog.md#manufacturing_review`) helps connect agent research with deployment concerns.

The current standard entry is IEC 61131-3:2025 (`catalog.md#iec61131_2025`); the 2013 edition (`catalog.md#iec61131_2013`) is retained to interpret older papers. Neither public product page establishes the precise subset implemented by a particular installation. CODESYS ST (`catalog.md#codesys_st`), task configuration (`catalog.md#codesys_tasks`), and scripting documentation (`catalog.md#codesys_scripting`) are the appropriate technical starting points. The scripting page describes IronPython ScriptEngine, not ordinary CPython automation.

RuSTy (`catalog.md#rusty`) and Beremiz/MatIEC (`catalog.md#beremiz`) provide open-toolchain context. Comparisons with CODESYS need to account for differences in compilation, libraries, and timing behavior.

## Improving initial compilation

The first submitted program needs usable target-language knowledge before compiler feedback exists. The following method sections were read on 5 November 2026 to select an intervention for the pinned CODESYS template.

| Source and consulted version | Mechanism | Local design consequence |
| --- | --- | --- |
| [AutoPLC, arXiv v2, sections III and IV-C](https://arxiv.org/html/2412.02410v2) | Vendor API metadata, natural-language planning, case retrieval and declaration-first compiler repair | Supply precise CODESYS rules; review interfaces and declarations before the body. |
| [Control-code RAG, sections 3-4](https://llm4code.github.io/2024/assets/pdf/papers/39.pdf) | Retrieval chunks preserve function-block interfaces and parameter information | Keep each language/API note coherent and small enough to inspect. |
| [Vendor-aware industrial agents, v2, sections II-III](https://arxiv.org/html/2511.09122v2) | Manual/API retrieval and explicit dialect constraints | Qualify rules against the installed template rather than transfer Mitsubishi details. |
| [Agents4PLC, v1, section III](https://arxiv.org/html/2410.14209v1#S3) | Retrieval, planning and coding followed by compiler/debugger interaction | Separate context preparation from measured native compilation. |
| [LLM4PLC, v1, sections 3.3-4](https://arxiv.org/html/2401.05443v1) | Iteration using syntax and verification feedback | Preserve compiler-guided repairs but report their outcomes separately from initial attempts. |
| [Self-Refine, v2, section 2](https://arxiv.org/html/2303.17651v2#S2) | Separate model calls generate feedback and refine a draft | An extra review call would change the first-submission budget; this version uses an in-response checklist instead. |

The project adapts these ideas as a fixed language guide plus deterministic selection of API notes from public question text. This is a small retrieval corpus with explicit rules, not an implementation of the cited embedding or multi-agent systems. Native positive and negative controls determine which local syntax facts enter the guide. The compiler-context agent (`../agents/codex-st-compile-v1/README.md`) records the resulting method, diagnostic analysis and experiment conditions.

Case retrieval would introduce overlap with the libraries from which these tasks were constructed. Additional reviewers or candidate ensembles would introduce extra model calls. Compiler repair before counting the initial attempt would change the metric. The selected procedure therefore changes the context and in-response review guidance while retaining one model invocation per attempt and the original repair limit. Its effectiveness remains an experimental question; the existing papers' aggregate success rates do not establish a gain for this smaller intervention.

## Planning observable behavior

The CODESYS failure analysis (`../evaluation/analysis/intent-design-20261107/report.md`) finds a larger gap in complete-task functional success than in final compilation. This motivates a behavior-planning intervention that retains the compiler-context agent's language guidance.

| Source and reading scope, 7 November 2026 | Supported mechanism | Adaptation and distinction |
| --- | --- | --- |
| [Agents4PLC, arXiv v1, section III](https://arxiv.org/html/2410.14209v1#S3) | A planner passes structured plans to a coding role; compiler and verifier feedback drive bounded iteration | Use distinct planner/coder contexts; hidden-mode planning receives no evaluator formal contract or verification answer. |
| [AutoPLC, arXiv v2, sections III-A/B](https://arxiv.org/html/2412.02410v2) | Natural-language state-machine plans represent process control; sequential plans suit data processing | Preserve the state/data-flow distinction without copying solved examples or pseudocode syntax. |
| [CycleBench/CycleGen, v1, sections 3.5 and 4.1](https://arxiv.org/html/2610.28675v1) | Candidate-blind model tests carry requirement anchors but remain a fallible selection signal | Record source anchors and discriminating traces. The new agent uses unexecuted sketches, not CycleGen's multi-candidate runtime selection. |
| [SemaPLC, v2, sections III and IV-A/B/E](https://arxiv.org/html/2608.18565v2) | Completion depends on checks attached to the current artifact; edits invalidate earlier evidence | Bind candidate, plan and compiler records with hashes. A plan or self-review cannot establish functional completion. |
| [FRET integration, NASA author manuscript, sections 2 and 3](https://ntrs.nasa.gov/api/citations/20220019339/downloads/FINAL%20NFM23_NASA_FRET_PLCverif.pdf) | Structured requirements expose timing and scope, with simulation to inspect intended semantics | Make scan timing and alternatives explicit. The proposed JSON plan is not FRETish and has no automatic temporal-logic semantics. |

These works support structured intermediate artifacts and separate behavioral evidence. They do not show that an LLM can uniquely reconstruct an undisclosed evaluator convention. In particular, an exact source quote establishes where a decision is anchored, not that the quote entails it. The planner must identify assumptions and unresolved alternatives, and the evaluation must distinguish those from explicit requirements.

The proposed behavior-planning agent (`../agents/codex-st-intent-v1/README.md`) records eight semantic dimensions and source excerpts before generation. Its additional planning call changes the inference budget. The current comparison shares one frozen planner output between two answer conditions, keeping question selection fixed. The intended contribution is an empirical study of source-supported interpretation under hidden specifications, with a separate platform-incompatibility outcome. Planning, role separation and compiler repair themselves are established techniques. Performance and generalization remain unmeasured.

[Official OpenAI guidance](https://learn.chatgpt.com/docs/non-interactive-mode) describes ephemeral `codex exec` invocations and structured output. The [iterative-repair example](https://developers.openai.com/cookbook/examples/codex/build_iterative_repair_loops_with_codex) distinguishes review, repair and validation artifacts. These support the transport and traceable handoff design. Actual flags and event handling follow the locally pinned Codex 0.166.0 evaluator rather than assuming every current documentation feature exists in that version.

## Asking for missing intent

The historical clarification audit (`../evaluation/analysis/clarification-design-20261107/report.md`) found no outward question in the six hidden-contract CODESYS conditions. Their noninteractive transport could not deliver a user answer. An explicit question artifact and host response channel are therefore needed before answer availability can be compared.

ClarifyGPT (`catalog.md#clarifygpt`) motivates focused clarification before generation, but its read preprint uses ground-truth tests for simulated replies. ClarifyCodeBench (`catalog.md#clarifycodebench`) supplies annotated question-answer pairs and a bounded dialogue, with model-based question matching. ClarifyCoder (`catalog.md#clarifycoder`) separates asking behavior from useful questioning and final code success. Exact versions and consulted sections are recorded in the catalog.

The PLC adaptation uses frozen natural-language clauses, deterministic topic-and-identifier routing and at most three questions in one round. Both conditions share the pre-answer plan; one withholds replies and the other returns matched clauses. This avoids giving the answerer candidate code or tests. Selective answers still disclose contract semantics and must be counted as additional information. The contribution being investigated concerns PLC scan semantics, reproducible disclosure and answer use, rather than the established idea of asking questions. Question relevance, routing accuracy and functional gain remain to be measured.

## Research questions

| Question | Starting evidence | What remains to establish |
| --- | --- | --- |
| Which PLC artifacts and checks should define completion? | SemaPLC, Agents4PLC, AutoPLC | Exact target-project artifacts, applicable checks, and invalidation rules |
| Does role separation help at comparable cost? | MetaGPT, AutoGen, Agentless, multi-agent failures | A PLC-specific comparison controlling model, samples, retries, and tools |
| Which context improves generation? | Vendor-aware agents, PLC RAG, RepoCoder | Retrieval applicability by vendor/library version and failure cases |
| How should cyclic behavior be assessed? | CycleBench, PLCWorld, CODESYS task configuration | Aligned execution semantics, trusted oracles, and independent scenarios |
| What can a formal result actually justify? | K-ST, PLCverif, FRET, nuXmv | Supported language subset, translation assumptions, complete properties, solver outcome handling |

The final column identifies the additional evidence needed to answer each question.
