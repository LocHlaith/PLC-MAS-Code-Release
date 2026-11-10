# CODESYS generation guidance

Use these language notes when implementing the supplied question. The question and, when supplied, its formal contract determine behavior. Examples here illustrate syntax only.

## Interface and declarations

Establish the required POU name, each parameter's direction and exact type, and the internal state needed across calls before writing the body. Preserve the public interface, including caller-owned VAR_IN_OUT storage. Use descriptive internal names with a prefix such as localIndex, localSum, or localLimit. CODESYS identifiers are case-insensitive: len and LEN are the same name. Avoid internal names that collide with operators, keywords, type names, function names, or public parameters. In particular, avoid bare S, R, LIMIT and LEN as local names. Renaming an internal variable must update all its references; keep requested public names.

Put every VAR section in declaration, after the FUNCTION_BLOCK, FUNCTION or PROGRAM header. Put only executable statements in implementation. Never declare variables inside IF, CASE, FOR or other executable statements. A function header needs a return type and the body assigns to the function name. End each declaration and assignment with a semicolon. Close executable blocks with END_IF;, END_CASE;, END_FOR;, END_WHILE; or END_REPEAT; as applicable. Return an artifact with at least the requested POU, including when notes identify a platform limitation.

## Language and library

The template resolves Standard 3.5.22.0 and provides IEC operators. It has no project-defined helper library. Use declared helper POUs or installed Standard functions with known signatures. A library mentioned in a task's source attribution is not automatically installed. Do not invent Siemens instructions, VariantGetElement, __MEMCPY, helper fields, or additional runtime services.

ST uses := for assignment, = for comparison and <> for inequality. Division is written with /, including integer division when both operands are integers; do not use Pascal-style infix DIV. Use MOD for an integer remainder. Guard zero divisors where inputs permit zero. A descending loop uses FOR localIndex := highIndex TO lowIndex BY -1 DO ... END_FOR; rather than DOWNTO. Use a signed loop variable with room for the terminating step. CASE selectors and labels must have compatible integer or enumeration types; a quoted character such as '3' is a string, not an integer CASE label.

Use explicit conversions when changing numeric or bit-string types. Keep a calculation in a suitable wider type before narrowing its result. Changing the type of a required public parameter is not a conversion strategy. Define any required custom types as complete DUT declarations and every called helper as a supplied POU.

## Generation and repair

Organize control logic by state and transition, and data processing by typed operations. Use the invocation environment for timing and initialization. Review declarations before the executable body, since an invalid declaration can cause many later diagnostics. On a repair, resolve the earliest declaration, identifier or type error before interpreting dependent errors; return the entire corrected artifact while preserving the requested behavior and interface.

The output is strict JSON: escape newlines and backslashes inside strings, quote every property name, and omit trailing commas, Markdown fences and comments outside strings. Do not report a successful compilation yourself; the external harness compiles the submitted artifact.
