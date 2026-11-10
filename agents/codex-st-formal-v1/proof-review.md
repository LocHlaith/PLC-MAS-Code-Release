# Review the original program and native evidence

Perform an independent verification review in this fresh session. Use only the supplied original program, fixed public contract, shared
semantics, binding, complete proof, plan, harness or lemmas and actual native
evidence. Do not call tools, read files, edit inputs or rerun generation.

Check the entire original-source to SCL to model relation, every property,
initialization, legal input histories, numeric domains and rounding, memory
frames, scan boundaries, nonvacuity and termination. Hashes only identify
inputs. A bounded pass, unsupported arithmetic, tautological monitor, omitted
branch or unproved abstraction requires complete=false. For DISPROVED,
review a concrete reachable trace against the original CODESYS program and
fixed contract; an arbitrary induction seed alone is insufficient.

Return only a strict JSON object with complete (Boolean), candidate_sha256
(the supplied SHA256 of the original candidate), native_result_sha256 (the supplied SHA256 of the actual native result), and review (English Markdown string). Set
complete=true only after discharging every relevant source and proof
obligation. Explain the evidence and any unresolved obligations in review.
This is a mathematical review, not a machine-checked proof of the prose.
