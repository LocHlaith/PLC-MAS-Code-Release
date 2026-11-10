# PLCverif tools

The formal workflow uses the PLCverif CLI distribution, OpenJDK 25.0.2 and NuSMV 2.7.0. `installation.json` records download provenance and selected executable/plugin hashes from the experiment. The CLI distribution URL is mutable; compare its plugin hashes when matching the recorded build.

Obtain PLCverif from its [official installation guide](https://plcverif-oss.gitlab.io/plcverif-docs/userdocs/QuickStart.html), Java from the [OpenJDK archive](https://jdk.java.net/archive/), and NuSMV from the [official distribution](https://nusmv.fbk.eu/distrib/2.7.0/NuSMV-2.7.0-win64.zip). Install them in local directories and update `agents/codex-st-formal-v1/tools.json`.

The example configuration expects `cli/`, `java/jdk-25.0.2/` and `NuSMV-2.7.0-win64/` below this directory. Absolute paths are also accepted by the tools configuration. The native engine stages models in an ASCII temporary path, runs the checker and retains the resulting evidence with the candidate-specific job.
