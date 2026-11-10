"""Execute an instrumented candidate in the CODESYS simulator (IronPython)."""
import io
import json
import os
import time
import traceback
from scriptengine import *

started = time.time()
result = {'status': 'infrastructure_error', 'messages': []}
project = None
def phase(name):
    with io.open(os.environ['PLC_MAS_TEST_RESULT'] + '.progress', 'w', encoding='utf-8') as stream:
        stream.write(unicode(name))

try:
    with io.open(os.environ['PLC_MAS_TEST_REQUEST'], encoding='utf-8') as stream:
        request = json.load(stream)
    with io.open(request['solution'], encoding='utf-8') as stream:
        solution = json.load(stream)
    phase('open')
    system.script_prompt_handling = ScriptPromptHandling.LogPrompts
    system.log_prompt_details = True
    project = projects.open(request['template'])
    app = project.active_application
    device = [obj for obj in project.get_children(True) if obj.is_device][0]
    if not device.get_simulation_mode():
        raise RuntimeError('Functional tests require a simulation-only template')
    result['simulation'] = True
    result['device'] = str(device.get_device_identification())
    result['tasks'] = []
    for obj in project.get_children(True):
        if obj.is_task:
            obj.interval = request['task_interval']
            result['tasks'].append(dict(name=obj.get_name(), interval=str(obj.interval)))
    for dut in solution['duts']:
        obj = app.create_dut(dut['name'])
        obj.textual_declaration.replace(dut['declaration'])
    for pou in solution['pous']:
        if pou['kind'] == 'function':
            obj = app.create_function(pou['name'], 'BOOL', ImplementationLanguages.st)
        else:
            kind = PouType.FunctionBlock if pou['kind'] == 'function_block' else PouType.Program
            obj = app.create_pou(pou['name'], kind, ImplementationLanguages.st)
        obj.textual_declaration.replace(pou['declaration'])
        obj.textual_implementation.replace(pou['implementation'])
        if obj.build_properties.link_always_is_valid:
            obj.build_properties.link_always = True
    host = [obj for obj in app.get_children(True) if obj.get_name() == 'PLC_PRG'][0]
    host.textual_declaration.replace(request['declaration'])
    host.textual_implementation.replace(request['implementation'])
    project.save_as(request['project'])
    for category in system.get_message_categories():
        system.clear_messages(category)
    phase('build')
    app.rebuild()
    phase('generate_code')
    app.generate_code()
    for category in system.get_message_categories():
        for message in system.get_message_objects(category):
            result['messages'].append({'severity': str(message.severity), 'text': message.text})
    if any(m['severity'] in ('Error', 'FatalError') for m in result['messages']):
        result['status'] = 'harness_compile_error'
    else:
        with online.create_online_application(app) as connection:
            phase('login')
            connection.login(OnlineChangeOption.Never, False)
            phase('start')
            connection.start()
            phase('execute')
            deadline = time.time() + request.get('runtime_timeout_seconds', 180)
            while time.time() < deadline:
                if connection.read_value('PLC_PRG.testDone').upper() == 'TRUE':
                    break
                system.delay(100)
            else:
                raise RuntimeError('Simulation did not complete within the runtime limit')
            phase('read')
            connection.stop()
            result['checks'] = []
            for index, check in enumerate(request['checks'], 1):
                values = connection.read_values([
                    'PLC_PRG.testPassed[%d]' % index,
                    'PLC_PRG.testExecuted[%d]' % index,
                    'PLC_PRG.testActual[%d]' % index])
                result['checks'].append(dict(check, passed=values[0].upper() == 'TRUE',
                    executed=values[1].upper() == 'TRUE', actual=values[2]))
            result['status'] = 'completed'
            result['application_state'] = str(connection.application_state)
            connection.logout()
    project.save()
except Exception:
    result['error'] = traceback.format_exc()
finally:
    if project is not None:
        project.close()
    result['elapsed_seconds'] = round(time.time() - started, 3)
    with io.open(os.environ['PLC_MAS_TEST_RESULT'], 'w', encoding='utf-8') as stream:
        stream.write(unicode(json.dumps(result, indent=2)))
