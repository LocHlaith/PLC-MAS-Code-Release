# Task scheduling

`parallel.py` runs up to eight independent CODESYS tasks, with two native compiler slots. Each task uses the unchanged `runner.run_task` procedure, including public-only planning, bounded clarification, fresh coding and compiler repairs. Scheduling settings belong to the controller and do not add task attributes. Functional evaluation retains the existing sequential simulator procedure.

The controller preserves terminal records and starts only absent task directories. It prepares the shared ChatGPT account configuration once before dispatch. Three consecutive infrastructure errors stop new submissions while existing calls drain. Answered conditions retain the same completed no-answer planner dependency and fixed task order.

For a prepared or stopped batch:

```powershell
powershell -ExecutionPolicy Bypass -File agents/codex-st-intent-v1/start_parallel.ps1 -Batch evaluation/batches/codex-st-intent-v1-codesys-clarification-20261107 -Continue
```

For a live handoff, stop only the old batch owner, leaving its generation child alive, then supply that child's PID with `-AdoptPid`. One task and compiler slot remain reserved until it exits. The new controller claims pending tasks through the existing atomic directory creation. After finishing its current task, the old loop stops at the first directory already claimed by the new controller. Its saved task result is retained. Until that worker exits, the new controller writes `dispatch-status.json` and leaves the old aggregate files under its ownership. New source files are added to the frozen batch snapshot; existing frozen sources remain unchanged.
