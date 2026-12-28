// Template: fredkin_naive
// Metrics: cnot_count=34, cnot_depth=30, depth=36, t_count=14, measurements=1, resets=1, conditioned=0, tile=2x3
// Qubits:
//   q[0]: role=a_lsb, initial=(0, 1), final=(0, 1)
//   q[1]: role=a_msb, initial=(0, 2), final=(0, 2)
//   q[2]: role=anc0, initial=(1, 0), final=(1, 0)
//   q[3]: role=b_lsb, initial=(1, 1), final=(1, 1)
//   q[4]: role=b_msb, initial=(1, 2), final=(1, 2)
// Outcome: c[0]

OPENQASM 3.0;
include "stdgates.inc";

qubit[5] q;
bit[1] c;

// layer 0
h q[2];
cx q[4], q[1];

// layer 1
h q[4];
cx q[2], q[3];

// layer 2
cx q[1], q[4];
cx q[3], q[2];

// layer 3
tdg q[4];
cx q[2], q[3];

// layer 4
cx q[3], q[4];

// layer 5
t q[4];

// layer 6
cx q[1], q[4];

// layer 7
tdg q[4];
t q[1];

// layer 8
cx q[3], q[4];

// layer 9
t q[4];
cx q[3], q[0];

// layer 10
h q[4];
cx q[0], q[3];

// layer 11
cx q[3], q[0];

// layer 12
cx q[0], q[1];
cx q[2], q[3];

// layer 13
t q[0];
tdg q[1];
h q[2];

// layer 14
cx q[0], q[1];
cx q[3], q[2];

// layer 15
cx q[4], q[1];
tdg q[2];
cx q[0], q[3];

// layer 16
cx q[3], q[0];

// layer 17
cx q[0], q[3];

// layer 18
cx q[3], q[2];

// layer 19
t q[2];
cx q[0], q[3];

// layer 20
cx q[3], q[0];

// layer 21
cx q[0], q[3];

// layer 22
cx q[3], q[2];

// layer 23
tdg q[2];
cx q[0], q[3];

// layer 24
cx q[3], q[0];

// layer 25
cx q[0], q[3];

// layer 26
cx q[3], q[2];
t q[0];

// layer 27
t q[2];
cx q[3], q[0];

// layer 28
h q[2];
t q[3];
tdg q[0];

// layer 29
cx q[3], q[0];

// layer 30
cx q[2], q[3];

// layer 31
cx q[3], q[2];

// layer 32
cx q[2], q[3];

// layer 33
cx q[3], q[0];
h q[2];

// layer 34
c[0] = measure q[2];

// layer 35
reset q[2];
