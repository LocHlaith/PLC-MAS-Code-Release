"""Bind HTTPS transport to one invocation without changing module globals."""
from __future__ import annotations

import json
from types import FunctionType, SimpleNamespace


def overrides():
    return {
        'model_provider': 'openai_https',
        'model_providers.openai_https.name': 'OpenAI',
        'model_providers.openai_https.requires_openai_auth': True,
        'model_providers.openai_https.supports_websockets': False,
        'model_providers.openai_https.wire_api': 'responses',
        'model_providers.openai_https.http_headers.version': '0.166.0',
    }


def invoke(function, baseline, folder, config, *args):
    """Support the baseline coder and the planner's baseline.execute call."""
    if config.get('tia_transport', 'default') == 'default':
        return function(*args)
    if config.get('tia_transport') != 'https' or config.get('authentication') != 'chatgpt':
        raise ValueError('HTTPS transport requires ChatGPT authentication')
    original = baseline.execute

    def execute(arguments, *positional, **keywords):
        settings, options = overrides(), []
        for name, value in settings.items():
            options.extend(['-c', name + '=' + json.dumps(value)])
        command = [*arguments[:2], *options, *arguments[2:]]
        baseline.write_json(folder / 'transport.json', dict(
            transport='https', overrides=settings, command=command))
        return original(command, *positional, **keywords)

    namespace = dict(function.__globals__, execute=execute,
                     baseline=SimpleNamespace(**dict(vars(baseline), execute=execute)))
    bound = FunctionType(function.__code__, namespace, function.__name__,
                         function.__defaults__, function.__closure__)
    bound.__kwdefaults__ = function.__kwdefaults__
    return bound(*args)
