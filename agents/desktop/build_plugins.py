"""Build the three native plugins and their nine explicit model choices."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from catalog import AGENTS, MODELS, ROOT

HERE = Path(__file__).resolve().parent

WORKFLOW = '''# Run the selected PLC agent

Use the PLC-MAS MCP tools in the current native Codex conversation. The selected
skill fixes both the agent and underlying model. Preserve those choices; the
conversation's hosting model does not replace the selected execution model.

1. Reuse the user's task ID or supplied requirements. Default to CODESYS when
   no platform is specified. Compiler and intent agents also support TIA Portal.
   Formal work targets CODESYS and accepts catalog task IDs with their fixed
   public contracts. Custom requirements are supported by Compiler and Intent.
   For Intent, express the user's exact interface as a Markdown table with
   Direction, Name and Type columns. If an interface is missing, clarify only
   what is needed to define it. Never invent inputs or outputs.
   Keep specifications hidden during generation unless
   the user requests visibility; intent clarification always uses hidden mode.
2. Call the selected start tool with the exact model. Supply one task_id OR one
   prompt. Use clarification="interactive" unless the user requests no replies
   or the catalog's automatic answer bank. Do not start a batch or other models.
   Generate one UUID hex request_id before the call and retain it. Reuse that
   request_id and the exact arguments on any retry; it is also the run_id.
   If tools are missing or a call times out, use the same local implementation:
   save the tool arguments as UTF-8 JSON, then run
   `python -B agents/desktop/control.py TOOL --arguments-file PATH` in the checkout.
   The launcher probes an installed compatible CPython; do not trust `py -3.13`
   or another launcher's version label. Do not invoke worker.py manually.
   After a start timeout, inspect read_run with the retained request_id first.
   If it is unknown, retry start through control.py with that same request_id.
   This returns the existing run if a delayed MCP request has already started it.
   Use control.py for subsequent calls on the broken connection, without
   repeating MCP timeouts. Repair registration with `python -B agents/desktop/install.py`;
   a fresh chat/reload discovers the updated connection. Existing runs continue.
3. Retain the run_id and use read_run with after_revision and wait_seconds=25.
   Continue until a terminal outcome or real user input is required. Report
   phase changes using the returned title and the selected agent's icon. Keep
   compilation, requirements, proof construction, native checking and review
   distinct. Never report estimated percentages as measured progress.
4. At clarification, show the returned question text and alternatives using
   the native request_user_input_async control (or the available native question
   control). Forward replies verbatim with answer_questions, keyed by Q1/Q2/Q3.
   Keep waiting for required replies; elapsed time is not a reply. An explicit
   decline maps to an empty string. Do not answer from private tests or other
   generated candidates. A user's stop request calls stop_run; poll to confirm.
5. At awaiting_web, read the web_handoff.skill and the fixed handoff inputs.
   Execute the existing PLCModelChecker browser skill on that same candidate.
   The browser is only the verification tool; agent selection, clarification,
   progress and delivered results remain in the native conversation. Save the
   actual observation in web_handoff.output_directory, including a fresh BLOCKED
   record when access is unavailable. Never reuse an old website preflight as
   today's observation. Then call collect_web_result.
6. Return the code and clickable absolute artifact paths. Name the exact model
   and compiler outcome. For formal work, report local, website and combined
   outcomes separately, including assumptions and bounds. An available artifact,
   completed process or compiler acceptance alone is not a proof. If the run
   fails, report its recorded reason and retain its evidence.
'''


def files():
    result = {}
    entries = []
    for key, info in AGENTS.items():
        name = info['id']
        base = HERE / 'plugins' / name
        display = {'compile': 'PLC Compiler', 'intent': 'PLC Intent', 'formal': 'PLC Formal'}[key]
        interface = dict(displayName=display, shortDescription=info['description'],
                         longDescription=info['description'] + ' Choose gpt-6.1-sol, deepseek-v4-pro or kimi-k3.1-pro inside Codex.',
                         developerName='PLC-MAS', category='Developer tools', capabilities=['Read', 'Write'],
                         defaultPrompt=[f'Use {name} with {m} for my PLC requirements.' for m in MODELS],
                         brandColor=info['color'], composerIcon='./assets/icon.svg', logo='./assets/icon.svg')
        manifest = dict(name=name, version='1.0.0', description=info['description'], skills='./skills/', interface=interface)
        # The installed 0.166.0 desktop loader supports this compatibility format.
        result[base / '.codex-plugin/plugin.json'] = json.dumps(manifest, indent=2) + '\n'
        result[base / 'assets/icon.svg'] = (HERE / 'assets' / (key + '.svg')).read_text(encoding='utf-8')
        result[base / 'workflow.md'] = WORKFLOW
        for model in MODELS:
            slug = key + '-' + {'gpt-6.1-sol': 'gpt', 'deepseek-v4-pro': 'deepseek', 'kimi-k3.1-pro': 'kimi'}[model]
            skill = base / 'skills' / slug
            result[skill / 'SKILL.md'] = f'''---
name: {slug}
description: Run {name} with {model} in the native Codex conversation for PLC requirements.
---

# {info['title']} with {model}

Read `../../workflow.md` for the execution workflow.
Use the `start_{key}` tool with `model="{model}"`.
The selected agent is `{name}`. Keep this model for every role in the run.
'''
            result[skill / 'agents/openai.yaml'] = f'''interface:
  display_name: "{model} · {display}"
  short_description: "{info['title']} using {model}"
  icon_small: "./assets/icon.svg"
  icon_large: "./assets/icon.svg"
  brand_color: "{info['color']}"
  default_prompt: "Use ${slug} for my PLC requirements."
'''
            result[skill / 'assets/icon.svg'] = result[base / 'assets/icon.svg']
        entries.append(dict(name=name, source=dict(source='local', path='./' + base.relative_to(ROOT).as_posix()),
                            policy=dict(installation='AVAILABLE', authentication='ON_INSTALL'), category='Developer tools'))
    result[ROOT / '.agents/plugins/marketplace.json'] = json.dumps(dict(name='plc-mas', plugins=entries), indent=2) + '\n'
    return result


def build(check=False):
    outputs = files()
    for path, value in outputs.items():
        if check:
            if not path.is_file() or path.read_text(encoding='utf-8') != value:
                raise ValueError('Generated plugin differs: ' + str(path))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value, encoding='utf-8', newline='\n')
    return len(outputs)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    print(json.dumps(dict(files=build(args.check), status='pass')))
