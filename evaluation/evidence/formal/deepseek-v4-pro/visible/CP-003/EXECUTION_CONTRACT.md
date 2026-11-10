# Invocation environment

Implement the supplied interface in Structured Text for the selected PLC platform. The platform instruction identifies the compiler and artifact format. Keep the supplied signal names, polarities, data types and caller-owned storage.

The function block is invoked once every 10 ms. Inputs are sampled once per call and outputs are observed after that call. A fresh instance has no retained history; unless the question states otherwise, Boolean storage begins FALSE and numeric storage begins zero. Caller-owned IN_OUT values retain the caller's initial contents. Numeric inputs are finite. A rising edge is a FALSE-to-TRUE change, with input history initially FALSE.

Use the supplied CycleTime when a question exposes that interval. Otherwise elapsed intervals are exact 10 ms ticks. For qualification described as consecutive input samples, each qualifying sample contributes one interval. A duration measured from an output transition starts at zero on that transition; subsequent calls advance its clock. The first call of a power-up inhibition is at elapsed time zero. No wall-clock measurement is required.

Array bounds are inclusive. Status values written as 8001 denote hexadecimal 16#8001. The question supplies the behavior and interface; no reference implementation or test cases accompany the generation input.
