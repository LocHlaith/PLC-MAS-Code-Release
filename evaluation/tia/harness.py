"""Build native TIA test hosts from the shared deterministic invocation cases."""
from __future__ import annotations

import copy
import math
import re
import struct

from functional import build_program, literal, numeric_assertion
from functional_cases import cases_for


# Keep quoted data, comments and based integers outside numeric rewriting.
_SCL_NUMBERS = re.compile(
    r"(?P<verbatim>'(?:\$[^\n]|''|[^'])*'|\"(?:\"\"|[^\"])*\"|"
    r"//[^\n]*|\(\*.*?\*\)|(?:[A-Za-z_]\w*#)?(?:2|8|16)#[0-9A-Fa-f_]+)"
    r"|(?P<real>(?<![\w.])REAL#[+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?(?![\w.]))"
    r"|(?P<scientific>(?<![\w.])[+-]?(?:\d+\.\d*|\.\d+|\d+)[eE][+-]?\d+(?![\w.]))",
    re.I | re.S,
)


def _scientific(text):
    mantissa, exponent = re.split('[eE]', text)
    if '.' not in mantissa:
        mantissa += '.0'
    return mantissa + 'E' + exponent


class _SclLiterals:
    """Render test data without changing the shared invocation cases or oracle."""
    def __init__(self):
        self.real_words = {}

    def code(self, text):
        def replace(match):
            if match['verbatim']:
                return match[0]
            if match['real']:
                number = match['real'].split('#', 1)[1]
                # Ordinary typed decimal constants retain their source form.
                # The failing boundary inputs use exponential REAL literals.
                if 'e' not in number.lower():
                    return match[0]
                value = float(number)
                if not math.isfinite(value):
                    raise ValueError('A test input REAL literal must be finite')
                # Decimal REAL_MAX strings can be rejected by TIA's constant
                # range check despite rounding to the correct binary32 value.
                # AT gives the input its exact binary32 representation, without
                # replacing the boundary by a smaller accepted decimal value.
                word = struct.unpack('>I', struct.pack('>f', value))[0]
                name = self.real_words.setdefault(word, f'literalReal{len(self.real_words) + 1:04d}')
                return '#' + name + '_value'
            return _scientific(match['scientific'])
        return _SCL_NUMBERS.sub(replace, text)

    def declarations(self):
        # Siemens requires each overlay immediately after its underlying tag.
        return [line for name in self.real_words.values() for line in (
            f'{name}_word : DWORD;', f'{name}_value AT {name}_word : REAL;')]

    def initialize(self):
        return ''.join(f'#{name}_word := DWORD#16#{word:08X};\n'
                       for word, name in self.real_words.items())


def clean(text):
    return re.sub(r"\(\*.*?\*\)|//[^\n]*|\{.*?\}", "", text, flags=re.S)


def fields(text):
    result = {}
    for statement in clean(text).split(";"):
        match = re.fullmatch(r'\s*([\w",\s]+)\s*:\s*(.*?)\s*', statement, re.S)
        if match:
            datatype = match[2].split(":=", 1)[0].strip()
            for name in match[1].split(","):
                result[name.strip().strip('"').lower()] = datatype
    return result


def variables(declaration):
    result = {}
    for body in re.findall(r"\bVAR(?:_(?:INPUT|OUTPUT|IN_OUT|TEMP))?\b(.*?)\bEND_VAR\b", clean(declaration), re.I | re.S):
        result.update(fields(body))
    return result


def bind_cases(task_id, solution, *, include_errata=True):
    cases = copy.deepcopy(cases_for(task_id, solution, include_errata=include_errata))
    if task_id == "CP-018":
        for case in cases:
            case.declarations = re.sub(r"@(?:item|buffer)\s*:\s*VARIANT\s*;", "", case.declarations, flags=re.I)
            case.bindings = "item := @value, buffer := @storage"
            if "@item.pValue := ADR(@value)" not in case.steps[0]["before"]:
                raise ValueError("Unexpected CP-018 descriptor setup")
            # Native Siemens VARIANT binds caller storage directly. Keep the
            # first invocation, all values, later steps and expected outcomes.
            case.steps[0]["before"] = ""
    return cases


def expression_type(expression, symbols, records):
    if expression.startswith("ABS(") and " < " in expression:
        return "Bool"
    tokens = re.findall(r"[A-Za-z_]\w*|\[[^\]]+\]", expression.lstrip("#"))
    if not tokens or tokens[0].lower() not in symbols:
        raise ValueError("Unknown assertion expression: " + expression)
    datatype = symbols[tokens[0].lower()]
    for token in tokens[1:]:
        if token.startswith("["):
            match = re.fullmatch(r"ARRAY\s*\[[^\]]+\]\s*OF\s*(.+)", datatype, re.I)
            if not match:
                raise ValueError("Index on nonarray: " + expression)
            datatype = match[1].strip()
        else:
            datatype = records[datatype.strip('"').lower()][token.lower()]
    if not re.fullmatch(r"BOOL|U?S?INT|U?DINT|U?LINT|BYTE|WORD|DWORD|LWORD|REAL|LREAL|TIME|LTIME|CHAR", datatype, re.I):
        raise ValueError("Unsupported observation type: " + datatype)
    return datatype


def build_host(task_id, solution, *, include_errata=True):
    literals = _SclLiterals()
    entry = solution["entry_point"]
    records = {p["name"].lower(): variables(p["declaration"]) for p in solution["pous"]}
    for dut in solution["duts"]:
        body = re.search(r"\bSTRUCT\b(.*?)\bEND_STRUCT\b", clean(dut["declaration"]), re.I | re.S)
        if not body:
            raise ValueError("Unsupported DUT: " + dut["name"])
        records[dut["name"].lower()] = fields(body[1])
    declarations, bodies, checks = [], [], []
    max_tick = 0
    for number, case in enumerate(bind_cases(task_id, solution, include_errata=include_errata), 1):
        subject, local = f"subject{number}", f"local{number}_"

        def expand(value):
            return str(value).replace("$", "#" + subject).replace("@", "#" + local)

        storage = case.declarations.replace("@", local)
        for dut in solution["duts"]:
            storage = re.sub(r"\b" + re.escape(dut["name"]) + r"\b", '"' + dut["name"] + '"', storage)
        declarations += [f'{subject} : "{entry}";', literals.code(storage)]
        symbols = {subject.lower(): entry, **fields(storage)}
        tick, parts = 1, ["CASE #testTick OF"]
        for step in case.steps:
            end = tick + step["repeat"] - 1
            parts.append((str(tick) if tick == end else f"{tick}..{end}") + ":")
            parts.append(literals.code(expand(step["before"])))
            parts.extend(f"#{subject}.{name} := {literals.code(expand(literal(value)))};" for name, value in step["inputs"].items())
            parts.append(f"#{subject}({literals.code(expand(case.bindings))});")
            assertions = [(f"$.{name}", value) for name, value in step["expected"].items()]
            assertions += step["checks"]
            if assertions:
                parts.append(f"IF #testTick = {end} THEN")
            for expression, expected in assertions:
                expression = expand(expression)
                index = len(checks) + 1
                datatype = expression_type(expression, symbols, records)
                actual = f"actual{index:04}"
                if isinstance(expected, dict):
                    if datatype.upper() != expected.get("kind"):
                        raise ValueError("Numeric assertion type differs from the public interface")
                    numeric = numeric_assertion(expression, expected, index, tia=True)
                    declarations += numeric["declarations"] + [f"{actual} : {numeric['actual_type']};"]
                    checks.append(dict(case_id=case.id, tick=end, expression=expression, expected=expected,
                                       tolerance=numeric["tolerance"], numeric_erratum=expected["erratum"],
                                       actual_encoding=numeric["actual_type"],
                                       actual_tag=f'"PLC_MAS_TestDB".{actual}', actual_type=numeric["actual_type"],
                                       passed_tag=f'"PLC_MAS_TestDB".testPassed[{index}]',
                                       executed_tag=f'"PLC_MAS_TestDB".testExecuted[{index}]'))
                    parts += [literals.code(statement) for statement in numeric["statements"]] + [f"#{actual} := {numeric['bits']};",
                                                       f"#testExecuted[{index}] := TRUE;"]
                    continue
                expected = expand(literal(expected))
                tolerance = 1e-6 if re.fullmatch(r"-?\d+\.\d+(e[+-]?\d+)?", expected, re.I) else None
                observed, reference = literals.code(expression), literals.code(expected)
                comparison = f"ABS(({observed}) - ({reference})) <= 1.0E-6" if tolerance else f"({observed}) = ({reference})"
                declarations.append(f"{actual} : {datatype};")
                checks.append(dict(case_id=case.id, tick=end, expression=expression, expected=expected, tolerance=tolerance,
                                   actual_tag=f'"PLC_MAS_TestDB".{actual}', actual_type=datatype,
                                   passed_tag=f'"PLC_MAS_TestDB".testPassed[{index}]',
                                   executed_tag=f'"PLC_MAS_TestDB".testExecuted[{index}]'))
                parts += [f"#{actual} := {observed};", f"#testPassed[{index}] := {comparison};", f"#testExecuted[{index}] := TRUE;"]
            if assertions:
                parts.append("END_IF;")
            tick = end + 1
        parts.append("END_CASE;")
        max_tick = max(max_tick, tick - 1)
        bodies.append("\n".join(parts))
    original = build_program(entry, cases_for(task_id, solution, include_errata=include_errata))
    contract = lambda rows: [(r["case_id"], r["tick"], r["expected"], r["tolerance"]) for r in rows]
    if contract(checks) != contract(original["checks"]) or max_tick != original["max_tick"]:
        raise ValueError("Acceptance checkpoints changed")
    # AT overlays require standard block access, as in the existing erratum
    # observer. Candidate blocks and their source remain unchanged.
    optimized = 'FALSE' if literals.real_words or any('numeric_erratum' in check for check in checks) else 'TRUE'
    source = ('FUNCTION_BLOCK "PLC_MAS_TestHost"\n{ S7_Optimized_Access := \'' + optimized + '\' }\nVERSION : 0.1\nVAR\n'
              + "\n".join(declarations + literals.declarations()) + f"\ntestTick : DInt;\ntestDone : Bool;\ntestPassed : Array[1..{len(checks)}] of Bool;\n"
              + f"testExecuted : Array[1..{len(checks)}] of Bool;\nEND_VAR\nBEGIN\nIF NOT #testDone THEN\n#testTick := #testTick + 1;\n"
              + literals.initialize() + "\n".join(bodies) + f"\nIF #testTick >= {max_tick} THEN #testDone := TRUE; END_IF;\nEND_IF;\nEND_FUNCTION_BLOCK\n\n"
              + 'DATA_BLOCK "PLC_MAS_TestDB"\n{ S7_Optimized_Access := \'' + optimized + '\' }\nVERSION : 0.1\n"PLC_MAS_TestHost"\nBEGIN\nEND_DATA_BLOCK\n')
    errata = sorted({c['numeric_erratum'] for c in checks if 'numeric_erratum' in c})
    return dict(source=source, checks=checks, max_tick=max_tick,
                case_ids=[c.id for c in cases_for(task_id, solution, include_errata=include_errata)],
                contract_profile='current' if include_errata else 'frozen-2.0',
                specification_version='2.0.1' if errata else '2.0', numeric_errata=errata)
