"""Prepare the installed standard project for local CODESYS simulation."""
import hashlib
import io
import json
import os
import shutil
import traceback
from scriptengine import *


def inventory(project):
    libraries, tasks, declarations = [], [], []
    for obj in project.get_children(True):
        if obj.is_libman:
            for reference in obj.references:
                row = dict(reference=reference.name, namespace=reference.namespace,
                           qualified_only=reference.qualified_only)
                if reference.is_managed:
                    try:
                        row['resolved'] = str(reference.managed_library.displayname)
                    except Exception as error:
                        row['resolution_error'] = str(error)
                libraries.append(row)
        if obj.is_task:
            tasks.append(dict(name=obj.get_name(), interval=str(obj.interval)))
        if obj.has_textual_declaration:
            declarations.append(dict(name=obj.get_name(), declaration=obj.textual_declaration.text))
    return dict(libraries=libraries, tasks=tasks, declarations=declarations)


result = {'status': 'infrastructure_error'}
project = None
try:
    source = os.path.abspath(os.environ['PLC_MAS_STANDARD_PROJECT'])
    target = os.path.abspath(os.environ['PLC_MAS_TEMPLATE_TARGET'])
    if os.path.normcase(source) == os.path.normcase(target) or os.path.exists(target):
        raise ValueError('Select a new template output path')
    with open(source, 'rb') as stream:
        result['source_sha256'] = hashlib.sha256(stream.read()).hexdigest()
    result['source'] = source
    shutil.copyfile(source, target)
    project = projects.open(target)
    result['source_settings'] = inventory(project)
    device = [obj for obj in project.get_children(True) if obj.is_device][0]
    device.update(4096, '0000 0004', '3.5.22.40')
    device.set_simulation_mode(True)
    app = project.active_application
    for category in system.get_message_categories():
        system.clear_messages(category)
    app.rebuild()
    result['device'] = str(device.get_device_identification())
    result['simulation'] = device.get_simulation_mode()
    result['messages'] = []
    for category in system.get_message_categories():
        for message in system.get_message_objects(category):
            result['messages'].append(dict(severity=str(message.severity), text=message.text))
    result['status'] = 'compile_error' if any(m['severity'] in ('Error', 'FatalError') for m in result['messages']) else 'pass'
    result.update(inventory(project))
    project.save()
except Exception:
    result['error'] = traceback.format_exc()
finally:
    if project is not None:
        project.close()
    if result['status'] == 'pass':
        with open(target, 'rb') as stream:
            result['template_sha256'] = hashlib.sha256(stream.read()).hexdigest()
    with io.open(os.environ['PLC_MAS_TEMPLATE_RESULT'], 'w', encoding='utf-8') as stream:
        stream.write(unicode(json.dumps(result, indent=2)))
