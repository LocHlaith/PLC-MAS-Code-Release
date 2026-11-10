# External dependencies

Native experiments require the installed tools below. This directory retains versions, source identifiers and relevant notices. The dependency distributions are obtained from their publishers.

| Component | Experiment version | Configuration |
| --- | --- | --- |
| Codex CLI | 0.166.0; source revision `6ff1e1ca3b30fc8b914720681fcf5fe62e95f856` | `codex_executable` in evaluation/agent configuration |
| CODESYS | V3.5 SP22 Patch 4, 3.5.22.40; Standard 3.5.22.0 | Executable, profile and native template |
| TIA Portal / S7-PLCSIM | V21, Portal build 2100.0.121.1 | Openness API, C# compiler, CPU/template and runtime credentials |
| PLCverif CLI | Recorded plugin hashes in `plcverif/installation.json` | `plcverif` in formal tools configuration |
| OpenJDK | 25.0.2 | `java` in formal tools configuration |
| NuSMV | 2.7.0 | `nusmv` in formal tools configuration |

The datasets retain upstream task-snapshot licenses with their source files. The Codex source notice and version record are under `codex/`.
