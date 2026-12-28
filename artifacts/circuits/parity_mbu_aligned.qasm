// Template: parity_mbu_aligned
// Metrics: cnot_count=16, cnot_depth=11, depth=30, t_count=8, measurements=5, resets=5, conditioned=4, tile=2x3
// Qubits:
//   q[0]: role=a_msb, initial=(0, 0), final=(0, 0)
//   q[1]: role=anc0, initial=(0, 1), final=(0, 1)
//   q[2]: role=b_msb, initial=(0, 2), final=(0, 2)
//   q[3]: role=a_lsb, initial=(1, 0), final=(1, 0)
//   q[4]: role=anc1, initial=(1, 1), final=(1, 1)
//   q[5]: role=b_lsb, initial=(1, 2), final=(1, 2)
// Outcome: c[1]

OPENQASM 3.0;
include "stdgates.inc";

gate ry_pi4 _q { sdg _q; h _q; t _q; h _q; s _q; }
gate ry_mpi4 _q { sdg _q; h _q; tdg _q; h _q; s _q; }

qubit[6] q;
bit[5] c;

// layer 0
ry_pi4 q[1];
h q[0];
h q[2];

// layer 1
cx q[0], q[1];
cx q[3], q[4];

// layer 2
h q[0];

// layer 3
cx q[2], q[1];
cx q[4], q[5];

// layer 4
h q[2];
ry_pi4 q[1];
h q[4];

// layer 5
c[0] = measure q[4];

// layer 6
if (c[0]) { z q[3]; }
reset q[4];

// layer 7
h q[3];
ry_pi4 q[4];

// layer 8
cx q[0], q[1];
cx q[5], q[4];

// layer 9
h q[0];
ry_pi4 q[4];

// layer 10
cx q[2], q[1];
cx q[3], q[4];

// layer 11
ry_mpi4 q[1];
h q[2];
ry_mpi4 q[4];

// layer 12
cx q[0], q[1];
cx q[5], q[4];

// layer 13
h q[0];
ry_mpi4 q[4];

// layer 14
cx q[2], q[1];

// layer 15
h q[2];
ry_mpi4 q[1];

// layer 16
cx q[4], q[1];

// layer 17
c[1] = measure q[1];
h q[4];

// layer 18
reset q[1];
c[2] = measure q[4];

// layer 19
reset q[4];

// layer 20
cx q[5], q[4];

// layer 21
h q[4];

// layer 22
if (c[2]) { cx q[3], q[4]; }

// layer 23
c[3] = measure q[4];
h q[3];

// layer 24
if (c[3]) { z q[5]; }
reset q[4];

// layer 25
cx q[3], q[4];

// layer 26
cx q[4], q[5];

// layer 27
h q[4];

// layer 28
c[4] = measure q[4];

// layer 29
if (c[4]) { z q[3]; }
reset q[4];
