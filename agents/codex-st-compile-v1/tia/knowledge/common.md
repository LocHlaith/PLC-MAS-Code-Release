# Siemens SCL generation guidance

Use these notes with the supplied question and invocation environment. The target is TIA Portal V21 and the configured S7-1500 CPU 1511-1 PN V2.9. The question and any supplied formal contract determine behavior. These notes contain general language guidance.

## Interface and source layout

Preserve the requested entry-point name, parameter directions, types, array bounds and string capacities. A caller-owned InOut parameter remains caller-owned. Choose descriptive internal names that avoid public parameters, block names and instruction names. Declare each helper block and PLC data type in the artifact.

Use SCL external-source block headers, quoted block and type names, and a VERSION declaration. The declaration field contains the header and all VAR sections. The implementation field contains only executable statements. The host adds BEGIN and the matching block terminator. A DUT declaration contains the complete TYPE ... END_TYPE definition. A program artifact denotes an ORGANIZATION_BLOCK. Keep FB state across invocations in VAR; use VAR_TEMP for values initialized before use within one invocation. Do not put declarations inside IF, CASE or loop statements. Refer to local variables as #localName and use the appropriate quoted name for a global block or type.

## Expressions and calls

Use := for assignment, = for comparison and <> for inequality. Terminate assignments and completed control statements with semicolons. Use / for division and MOD for an integer remainder. Check divisors where the input domain permits zero. Use FOR #localIndex := highIndex TO lowIndex BY -1 DO ... END_FOR; for descending integer iteration. Choose a signed counter with room for the terminating step, and keep the counter, limits and increment type-compatible. Use CASE with a compatible selector and label type. Compare string values with IF/ELSIF when appropriate.

Use the Siemens instruction name and its documented parameter directions. Named input arguments use := and output arguments use =>. A function call with a return value can appear on the right side of an assignment. The template contains no CODESYS Standard namespace, OSCAT library or LGF library. A library named in a question's attribution is not automatically installed. Supply helper POUs when needed and record an unsupported requirement without narrowing the public interface.

## Generation and repair

Use the invocation environment for initialization, state updates and elapsed-time semantics. During repair, address an invalid declaration or mismatched instruction signature before interpreting dependent compiler messages. Preserve behavior and return the entire artifact. The external harness imports and compiles every supplied block; the model does not claim a compiler or functional pass.

Return strict JSON with quoted keys and escaped newlines and backslashes inside strings. Omit Markdown fences, trailing commas and comments outside JSON strings.

## Sources

- The existing TIA adapter defines the artifact layout, configured CPU and template assumptions in `evaluation/tia/adapter.py`.
- [Siemens SCL expressions and operations](https://docs.tia.siemens.cloud/r/simatic_s7_1200_manual_collection_enus_20/programming-concepts/programming-language/scl/scl-expressions-and-operations) describes symbolic references and expressions.
- [Siemens FOR statement](https://docs.tia.siemens.cloud/r/simatic_s7_1200_manual_collection_dede_20/anweisungen/programmsteuerungsoperationen/programmsteuerungsanweisungen-in-scl/for) describes the loop counter, bounds and increment.

The instruction references describe STEP 7 V20. The configured V21 compiler and the independent dialect controls determine acceptance on this host.
