"""Compile one JSON ST artifact in CODESYS; run with --noUI --runscript.

The caller supplies absolute request/result paths via environment variables.
This script never connects to a physical PLC.
"""
import io
import json
import os
import shutil
import time
import traceback
from scriptengine import *

started = time.time()
result = {'status': 'infrastructure_error', 'messages': []}
project = None
try:
    with io.open(os.environ['PLC_MAS_COMPILE_REQUEST'], encoding='utf-8') as stream:
        request = json.load(stream)
    with io.open(request['solution'], encoding='utf-8') as stream:
        solution = json.load(stream)
    # Each process opens its own copy, so the shared template is never locked.
    shutil.copyfile(request['template'], request['project'])
    project = projects.open(request['project'])
    app = project.active_application
    result['libraries'] = []
    for obj in project.get_children(True):
        if obj.is_libman:
            for reference in obj.references:
                item = {'reference': reference.name}
                if reference.is_managed:
                    item['resolved'] = str(reference.managed_library.displayname)
                result['libraries'].append(item)
    device = [o for o in project.get_children(True) if o.is_device][0]
    if not device.get_simulation_mode():
        raise RuntimeError('The template must use simulation mode')
    for dut in solution['duts']:
        obj = app.create_dut(dut['name'])
        obj.textual_declaration.replace(dut['declaration'])
    kinds = {'function_block': PouType.FunctionBlock, 'function': PouType.Function, 'program': PouType.Program}
    for pou in solution['pous']:
        if pou['kind'] == 'function':
            # CODESYS requires a return type at object creation. The complete
            # candidate declaration below replaces this temporary editor value.
            obj = app.create_function(pou['name'], 'BOOL', ImplementationLanguages.st)
        else:
            obj = app.create_pou(pou['name'], kinds[pou['kind']], ImplementationLanguages.st)
        obj.textual_declaration.replace(pou['declaration'])
        obj.textual_implementation.replace(pou['implementation'])
        if obj.build_properties.link_always_is_valid:
            obj.build_properties.link_always = True
    project.save()
    for category in system.get_message_categories():
        system.clear_messages(category)
    app.rebuild()
    for category in system.get_message_categories():
        for message in system.get_message_objects(category):
            result['messages'].append({'category': system.get_message_category_description(category),
                                       'severity': str(message.severity), 'text': message.text})
    errors = [m for m in result['messages'] if m['severity'] in ('Error', 'FatalError')]
    result['error_count'] = len(errors)
    result['warning_count'] = sum(m['severity'] == 'Warning' for m in result['messages'])
    result['status'] = 'compile_error' if errors else 'pass'
    result['device'] = str(device.get_device_identification())
    result['simulation'] = device.get_simulation_mode()
    project.save()
except Exception:
    result['error'] = traceback.format_exc()
finally:
    if project is not None:
        project.close()
    result['elapsed_seconds'] = round(time.time() - started, 3)
    with io.open(os.environ['PLC_MAS_COMPILE_RESULT'], 'w', encoding='utf-8') as stream:
        stream.write(unicode(json.dumps(result, indent=2)))
