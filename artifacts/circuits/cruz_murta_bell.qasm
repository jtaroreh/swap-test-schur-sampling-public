// Template: cruz_murta_bell
// Metrics: cnot_count=17, cnot_depth=9, depth=29, t_count=14, measurements=2, resets=2, conditioned=0, tile=2x3
// Qubits:
//   q[0]: role=anc0, initial=(0, 0), final=(0, 0)
//   q[1]: role=a_msb, initial=(0, 1), final=(0, 1)
//   q[2]: role=b_msb, initial=(0, 2), final=(0, 2)
//   q[3]: role=anc1, initial=(1, 0), final=(1, 0)
//   q[4]: role=a_lsb, initial=(1, 1), final=(1, 1)
//   q[5]: role=b_lsb, initial=(1, 2), final=(1, 2)
// Outcome: c[0] ^ c[1]

OPENQASM 3.0;
include "stdgates.inc";

gate sxdg _q { h _q; sdg _q; h _q; }

qubit[6] q;
bit[2] c;

// layer 0
h q[0];
sdg q[2];
sdg q[5];

// layer 1
cx q[0], q[3];
x q[2];
x q[5];

// layer 2
sxdg q[0];
sxdg q[3];

// layer 3
sdg q[0];
sdg q[3];

// layer 4
cx q[1], q[0];
cx q[4], q[3];

// layer 5
s q[1];
h q[0];
s q[4];
h q[3];

// layer 6
sxdg q[1];
tdg q[0];
sxdg q[4];
tdg q[3];

// layer 7
cx q[2], q[1];
h q[0];
cx q[5], q[4];
h q[3];

// layer 8
h q[2];
s q[1];
z q[0];
h q[5];
s q[4];
z q[3];

// layer 9
s q[2];
h q[1];
s q[5];
h q[4];

// layer 10
t q[2];
tdg q[1];
t q[5];
tdg q[4];

// layer 11
h q[2];
h q[1];
h q[5];
h q[4];

// layer 12
cx q[2], q[1];
cx q[5], q[4];

// layer 13
h q[2];
cx q[1], q[0];
h q[5];
cx q[4], q[3];

// layer 14
t q[2];
h q[1];
z q[0];
t q[5];
h q[4];
z q[3];

// layer 15
h q[2];
t q[1];
h q[5];
t q[4];

// layer 16
h q[1];
h q[4];

// layer 17
cx q[2], q[1];
cx q[5], q[4];

// layer 18
h q[2];
cx q[1], q[0];
h q[5];
cx q[4], q[3];

// layer 19
s q[2];
x q[1];
s q[0];
s q[5];
x q[4];
s q[3];

// layer 20
t q[2];
sx q[0];
t q[5];
sx q[3];

// layer 21
h q[2];
s q[0];
h q[5];
s q[3];

// layer 22
cx q[2], q[1];
cx q[5], q[4];
h q[0];
h q[3];

// layer 23
h q[2];
s q[1];
h q[5];
s q[4];
c[0] = measure q[0];
c[1] = measure q[3];

// layer 24
s q[2];
s q[5];
reset q[0];
reset q[3];

// layer 25
t q[2];
t q[5];

// layer 26
h q[2];
h q[5];

// layer 27
cx q[2], q[1];
cx q[5], q[4];

// layer 28
sxdg q[1];
sxdg q[4];
