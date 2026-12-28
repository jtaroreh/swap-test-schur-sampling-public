// Template: parity_square
// Metrics: cnot_count=16, cnot_depth=9, depth=25, t_count=8, measurements=6, resets=6, conditioned=7, tile=2x3
// Qubits:
//   q[0]: role=a_msb, initial=(0, 0), final=(0, 0)
//   q[1]: role=b_msb, initial=(0, 1), final=(0, 1)
//   q[2]: role=anc0, initial=(0, 2), final=(0, 2)
//   q[3]: role=a_lsb, initial=(1, 0), final=(1, 0)
//   q[4]: role=b_lsb, initial=(1, 1), final=(1, 1)
//   q[5]: role=anc1, initial=(1, 2), final=(1, 2)
// Outcome: c[2]

OPENQASM 3.0;
include "stdgates.inc";

gate ry_pi4 _q { sdg _q; h _q; t _q; h _q; s _q; }
gate ry_mpi4 _q { sdg _q; h _q; tdg _q; h _q; s _q; }

qubit[6] q;
bit[6] c;

// layer 0
cx q[0], q[1];
cx q[3], q[4];

// layer 1
h q[0];
h q[3];

// layer 2
cx q[1], q[2];
cx q[4], q[5];

// layer 3
h q[1];
h q[4];

// layer 4
c[0] = measure q[1];
c[1] = measure q[4];

// layer 5
if (c[0]) { z q[2]; }
reset q[1];
if (c[1]) { z q[5]; }
reset q[4];

// layer 6
ry_pi4 q[1];
ry_pi4 q[4];

// layer 7
cx q[2], q[1];
cx q[5], q[4];

// layer 8
ry_pi4 q[1];
ry_pi4 q[4];

// layer 9
cx q[0], q[1];
cx q[3], q[4];

// layer 10
ry_mpi4 q[1];
ry_mpi4 q[4];
h q[0];
h q[3];

// layer 11
cx q[2], q[1];
cx q[5], q[4];

// layer 12
ry_mpi4 q[1];
ry_mpi4 q[4];

// layer 13
cx q[4], q[1];

// layer 14
c[2] = measure q[1];
h q[4];

// layer 15
reset q[1];
c[3] = measure q[4];

// layer 16
reset q[4];

// layer 17
cx q[2], q[1];
cx q[5], q[4];

// layer 18
h q[2];
h q[5];

// layer 19
c[4] = measure q[2];
c[5] = measure q[5];

// layer 20
reset q[2];
reset q[5];

// layer 21
cx q[0], q[1];
if (c[3]) { cx q[4], q[3]; }

// layer 22
if (c[4]) { z q[1]; }
if (c[4]) { z q[0]; }

// layer 23
cx q[3], q[4];

// layer 24
if (c[5]) { z q[4]; }
if (c[5]) { z q[3]; }
