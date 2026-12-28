# Symmetry-based relabeling soundness

> **Note.** This document is agent-drafted, audited across `inherit` (Hydrogen High) and `flash` tiers, and awaits human verification.

Relabeling exchanges the logical labels of two qutrits in software without executing physical SWAP gates. This document formalizes the certified symmetry state tracked by `LeaveInPlace` in `src/schur/router_dynamic.py` and checked by `src/schur/validator.py`, and proves by induction that relabeling any certified pair leaves the joint state with an external reference system and all future measurement statistics invariant.

## Certified symmetry state

Consider $n$ data qutrits $Q = \{0, \dots, n - 1\}$ with Hilbert space $\mathcal{H}_Q = (\mathbb{C}^3)^{\otimes n}$, entangled with an arbitrary external reference system $R$ with Hilbert space $\mathcal{H}_R$. Let $\rho_t$ denote the joint density matrix on $\mathcal{H}_Q \otimes \mathcal{H}_R$ after step $t$.

At step $t$, the protocol maintains a set of certified unordered pairs
$$F_t \subseteq \binom{Q}{2}.$$
Each pair $\{i, j\} \in F_t$ corresponds to the transposition $(i, j) \in S_n$. Together these transpositions form the certified transposition set $G_t = \{ (i, j) : \{i, j\} \in F_t \} \subseteq S_n$, which generates the symmetry subgroup $\langle G_t \rangle \subseteq S_n$.

For each permutation $\pi \in S_n$, let $P_\pi$ be the unitary left-action operator on $\mathcal{H}_Q$ sending tensor factor $q$ to $\pi(q)$, defined on product vectors by
$$P_\pi (|v_0\rangle \otimes \dots \otimes |v_{n-1}\rangle) = |v_{\pi^{-1}(0)}\rangle \otimes \dots \otimes |v_{\pi^{-1}(n-1)}\rangle.$$
This satisfies the group homomorphism $P_{\alpha \circ \beta} = P_\alpha P_\beta$. For a transposition $(i, j)$, $P_{(i, j)}$ is Hermitian and satisfies $P_{(i, j)}^2 = I_Q$.

At initialization ($t = 0$), no symmetries are certified:
$$F_0 = \emptyset, \qquad G_0 = \emptyset, \qquad \langle G_0 \rangle = \{e\}.$$

## Projective SWAP-test collapse

For two distinct qutrits $i, j \in Q$, the SWAP test measures the two-outcome projective measurement $\{\Pi_0^{(i, j)}, \Pi_1^{(i, j)}\}$ on $\mathcal{H}_Q$, where
$$\Pi_m^{(i, j)} = \frac{1}{2}\big(I_Q + (-1)^m P_{(i, j)}\big), \qquad m \in \{0, 1\}.$$
Outcome $m = 0$ projects onto the $+1$ (symmetric) eigenspace of $P_{(i, j)}$, and outcome $m = 1$ projects onto the $-1$ (antisymmetric) eigenspace.

When `SWAP_TEST(i, j)` runs on a pure joint state $|\psi_t\rangle \in \mathcal{H}_Q \otimes \mathcal{H}_R$ and returns outcome $m \in \{0, 1\}$ with probability $p_m > 0$, the post-measurement state is
$$|\psi_{t+1}\rangle = \frac{(\Pi_m^{(i, j)} \otimes I_R)|\psi_t\rangle}{\|(\Pi_m^{(i, j)} \otimes I_R)|\psi_t\rangle\|}.$$
Because $P_{(i, j)} \Pi_m^{(i, j)} = (-1)^m \Pi_m^{(i, j)}$, the post-measurement pure state is an exact eigenstate of $P_{(i, j)} \otimes I_R$:
$$(P_{(i, j)} \otimes I_R)|\psi_{t+1}\rangle = (-1)^m |\psi_{t+1}\rangle.$$

More generally, when `SWAP_TEST(i, j)` runs on a density matrix $\rho_t$ on $\mathcal{H}_Q \otimes \mathcal{H}_R$ and returns outcome $m$ with probability $p_m = \operatorname{Tr}\big[(\Pi_m^{(i, j)} \otimes I_R)\rho_t\big] > 0$, the post-measurement state is
$$\rho_{t+1} = \frac{(\Pi_m^{(i, j)} \otimes I_R)\,\rho_t\,(\Pi_m^{(i, j)} \otimes I_R)}{p_m}.$$
Using $P_{(i, j)}\Pi_m^{(i, j)} = \Pi_m^{(i, j)} P_{(i, j)} = (-1)^m \Pi_m^{(i, j)}$, we obtain
$$(P_{(i, j)} \otimes I_R)\rho_{t+1} = (-1)^m \rho_{t+1}, \qquad \rho_{t+1}(P_{(i, j)} \otimes I_R) = (-1)^m \rho_{t+1}.$$
Conjugating $\rho_{t+1}$ by $P_{(i, j)} \otimes I_R$ cancels the $(-1)^m$ signs:
$$(P_{(i, j)} \otimes I_R)\,\rho_{t+1}\,(P_{(i, j)} \otimes I_R) = (-1)^{2m}\rho_{t+1} = \rho_{t+1}.$$

## State transition rules for certified pairs

Three operations can occur at step $t$. Each updates $F_t$ to $F_{t+1}$ as follows.

### SWAP test on pair $(i, j)$

After `SWAP_TEST(i, j)` yields outcome $m \in \{0, 1\}$, the certified pair set becomes
$$F_{t+1} = \{ p \in F_t : p \cap \{i, j\} = \emptyset \} \cup \{\{i, j\}\}.$$
This rule handles every existing pair $p = \{a, b\} \in F_t$ according to its overlap with $\{i, j\}$:

1. **Overlap of size one ($|p \cap \{i, j\}| = 1$).** Without loss of generality, let $a = i$ and $b \neq j$. The transpositions $(i, b)$ and $(i, j)$ do not commute in $S_n$, so $P_{(i, b)}$ does not commute with $\Pi_m^{(i, j)}$. Conjugating the post-measurement state by $P_{(i, b)} \otimes I_R$ maps the eigenspace of $P_{(i, j)}$ onto the eigenspace of $P_{(b, j)}$, which need not leave $\rho_{t+1}$ invariant. The pair $\{a, b\}$ is removed.
2. **Disjoint pairs ($p \cap \{i, j\} = \emptyset$).** The operators $P_{(a, b)}$ and $\Pi_m^{(i, j)}$ act on disjoint qutrit registers, so they commute. On pure states, $(P_{(a, b)} \otimes I_R)$ preserves its eigenvalue $(-1)^{m_{ab}}$ across projection by $\Pi_m^{(i, j)} \otimes I_R$. On density matrices, commutation with $\Pi_m^{(i, j)} \otimes I_R$ preserves conjugation invariance under $P_{(a, b)} \otimes I_R$. The pair $\{a, b\}$ stays in $F_{t+1}$.
3. **Identical pair ($p = \{i, j\}$).** The pair $\{i, j\}$ is placed in $F_{t+1}$ by the union with $\{\{i, j\}\}$, reflecting the newly measured outcome $m$.

### Non-SWAP-test gate or channel on registers $S$

Suppose an arbitrary gate or quantum channel $\mathcal{E}_S(\rho) = \sum_\alpha (K_\alpha^{(S)} \otimes I_{Q\setminus S} \otimes I_R)\,\rho\,(K_\alpha^{(S)} \otimes I_{Q\setminus S} \otimes I_R)^\dagger$ acts on a register subset $S \subseteq Q$. In particular, a single-qutrit gate on register $i$ has $S = \{i\}$, and a non-SWAP-test two-qutrit gate on $\{i, j\}$ has $S = \{i, j\}$. The update rule removes every pair touching $S$:
$$F_{t+1} = \{ p \in F_t : p \cap S = \emptyset \}.$$
If $p \cap S \neq \emptyset$, then $K_\alpha^{(S)}$ need not commute with $P_p$, so symmetry under $P_p$ can be broken. If $p \cap S = \emptyset$, every Kraus operator acts as the identity on $p$ and commutes with $P_p \otimes I_R$, preserving invariance under conjugation by $P_p \otimes I_R$.

### Classical relabeling of a certified pair

Suppose $\{a, b\} \in F_t$ is relabeled in the classical frame without applying any physical gate. Because pairs in $F_t$ are pairwise disjoint, $\{a, b\}$ is disjoint from every other $p \in F_t$. Exchanging labels $a$ and $b$ maps $\{a, b\}$ to $\{a, b\}$ and fixes every other pair in $F_t$. The certified set is unchanged:
$$F_{t+1} = F_t.$$

### Pairwise disjointness invariant

Every pair in $F_t$ is pairwise disjoint from every other pair in $F_t$. The base set $F_0 = \emptyset$ satisfies this vacuously. After `SWAP_TEST(i, j)`, every surviving pair from $F_t$ is disjoint from $\{i, j\}$ and from all other surviving pairs, so adding $\{i, j\}$ preserves pairwise disjointness. Arbitrary gate invalidation only removes elements, and certified relabeling leaves $F_t$ unchanged. Because all transpositions in $G_t$ are disjoint, they commute pairwise, and $\langle G_t \rangle \cong (\mathbb{Z}/2\mathbb{Z})^{|F_t|}$.

## Inductive soundness with an external reference

**Theorem.** At every step $t \ge 0$, for every $\{i, j\} \in F_t$, the joint state $\rho_t$ on $\mathcal{H}_Q \otimes \mathcal{H}_R$ satisfies
$$(P_{(i, j)} \otimes I_R)\,\rho_t\,(P_{(i, j)} \otimes I_R) = \rho_t.$$
Consequently, for every $\pi \in \langle G_t \rangle$, $(P_\pi \otimes I_R)\,\rho_t\,(P_\pi^\dagger \otimes I_R) = \rho_t$.

**Proof.** We proceed by induction on $t$.

At $t = 0$, $F_0 = \emptyset$, so the claim holds vacuously.

Assume the invariant holds at step $t$. We check the three possible transitions to step $t+1$.

1. **After `SWAP_TEST(i, j)` with outcome $m \in \{0, 1\}$.** As shown in the projective collapse section, $\rho_{t+1}$ satisfies $(P_{(i, j)} \otimes I_R)\,\rho_{t+1}\,(P_{(i, j)} \otimes I_R) = \rho_{t+1}$. For any $p = \{a, b\} \in F_{t+1} \setminus \{\{i, j\}\}$, we have $p \in F_t$ and $p \cap \{i, j\} = \emptyset$. Therefore $P_{(a, b)} \otimes I_R$ commutes with $\Pi_m^{(i, j)} \otimes I_R$, so
   $$(P_{(a, b)} \otimes I_R)\,\rho_{t+1}\,(P_{(a, b)} \otimes I_R) = \frac{(\Pi_m^{(i, j)} \otimes I_R)\big[(P_{(a, b)} \otimes I_R)\,\rho_t\,(P_{(a, b)} \otimes I_R)\big](\Pi_m^{(i, j)} \otimes I_R)}{p_m} = \rho_{t+1}.$$
   The final equality uses the induction hypothesis for $\{a, b\} \in F_t$.

2. **After a channel $\mathcal{E}_S$ on registers $S \subseteq Q$.** For any $p = \{a, b\} \in F_{t+1}$, we have $p \in F_t$ and $p \cap S = \emptyset$. Each Kraus operator $K_\alpha = K_\alpha^{(S)} \otimes I_{Q\setminus S} \otimes I_R$ acts as the identity on $\{a, b\}$ and commutes with $P_{(a, b)} \otimes I_R$. Hence
   $$(P_{(a, b)} \otimes I_R)\,\rho_{t+1}\,(P_{(a, b)} \otimes I_R) = \sum_\alpha K_\alpha \big[(P_{(a, b)} \otimes I_R)\,\rho_t\,(P_{(a, b)} \otimes I_R)\big] K_\alpha^\dagger = \sum_\alpha K_\alpha \rho_t K_\alpha^\dagger = \rho_{t+1}.$$

3. **After relabeling $\{i, j\} \in F_t$.** Let $\sigma_t \in S_n$ be the classical frame mapping logical qutrit labels to physical registers, with frame unitary $U_{\sigma_t} = P_{\sigma_t}$, so that the logical joint state is $\rho_t = (P_{\sigma_t}^\dagger \otimes I_R)\,\rho_{\text{phys}}\,(P_{\sigma_t} \otimes I_R)$. Relabeling $\{i, j\}$ leaves $\rho_{\text{phys}}$ unchanged and updates the classical frame by right composition to $\sigma_{t+1} = \sigma_t \circ (i, j)$. Since $P_{\sigma_{t+1}} = P_{\sigma_t} P_{(i, j)}$ gives $P_{\sigma_{t+1}}^\dagger = P_{(i, j)} P_{\sigma_t}^\dagger$, the logical state transforms to
   $$\rho_{t+1} = (P_{(i, j)} \otimes I_R)\,\rho_t\,(P_{(i, j)} \otimes I_R).$$
   By the induction hypothesis for $\{i, j\} \in F_t$, $\rho_{t+1} = \rho_t$. Since $F_{t+1} = F_t$, the invariant holds at step $t+1$.

Finally, every $\pi \in \langle G_t \rangle$ is a product of transpositions from $G_t$, so applying the transposition identity factor by factor gives $(P_\pi \otimes I_R)\,\rho_t\,(P_\pi^\dagger \otimes I_R) = \rho_t$. $\square$

### Consequence for downstream operations and reference $R$

Because relabeling $\{i, j\} \in F_t$ maps $\rho_t$ to $(P_{(i, j)} \otimes I_R)\,\rho_t\,(P_{(i, j)} \otimes I_R) = \rho_t$ identically, every subsequent logical operation acts on the exact same joint density matrix as if the relabel had been replaced by the identity:

- For pure states $|\psi_t\rangle$, $(P_{(i, j)} \otimes I_R)|\psi_t\rangle = (-1)^m|\psi_t\rangle$. The scalar phase $(-1)^m$ cancels in $\rho_t = |\psi_t\rangle\langle\psi_t|$ and in every subsequent Kraus conjugation $(K \otimes I_R)|\psi_t\rangle\langle\psi_t|(K^\dagger \otimes I_R)$.
- The reduced state $\rho_R = \operatorname{Tr}_Q(\rho_t)$ on the external reference $R$ is unchanged.
- Every future measurement on $Q \otimes R$, including later SWAP tests with conjugated target labels, has the exact same outcome probabilities $\operatorname{Tr}(E_k \rho_t)$ and post-measurement joint density matrices.

## Mapping to code

The formal rules above match both the dynamic router and the independent translation validator.

### `LeaveInPlace` in `src/schur/router_dynamic.py`

1. **Initialization (`LeaveInPlace.__init__`, line 66).** `self.fresh: set[Pair] = set()` initializes $F_0 = \emptyset$ as a set of sorted pairs `(a, b)` with `a < b`.
2. **Candidate selection (`LeaveInPlace._relabel_if_cheaper`, lines 104 to 114).** Before executing `swap_test(i, j)`, the router inspects `p for p in self.fresh if len({i, j} & set(p)) == 1`. If relabeling a pair `best` lowers the routing cost of the upcoming test, the router calls `self.occ.relabel(*best)` and emits `Macro("relabel", Tag.ROUTING, self.t, (), best)`. In `src/schur/grid.py` (lines 98 to 104), `Occupancy.relabel` swaps the physical site assignments of `(a, "msb")` with `(b, "msb")` and `(a, "lsb")` with `(b, "lsb")`, which realizes $\sigma_{t+1} = \sigma_t \circ (a, b)$ with zero physical gates.
3. **Update rule (`LeaveInPlace.swap_test`, line 101).** After running the gather, template, and optional restore, the router executes:
   ```python
   self.fresh = {p for p in self.fresh if i not in p and j not in p} | {tuple(sorted((i, j)))}
   ```
   This is the set equation $F_{t+1} = \{p \in F_t : p \cap \{i, j\} = \emptyset\} \cup \{\{i, j\}\}$. Physical `swap` and `move` macros during gather and restore (and corridor `teleport` macros under `Teleported`) only move tokens or teleport states across sites, preserving the logical state on $Q$ while updating the logical-token-to-physical-site bijection `self.occ`. `LeaveInPlace` issues no non-SWAP-test logical gates on data qutrits, so no other invalidation branch is needed there.
4. **State key (`LeaveInPlace.state_key`, lines 70 to 72).** `state_key()` includes `tuple(sorted(self.fresh))` because `self.fresh` controls which relabels are legal.

### Freshness check in `src/schur/validator.py`

The independent validator represents $F_t$ using a per-qutrit dictionary rather than a set of pairs:

1. **Representation (`_Run.__init__`, line 140).** `self.last_test: dict[Qutrit, tuple[frozenset, int]] = {}` starts empty ($F_0 = \emptyset$). For schedule fragments, `validate(..., fresh=...)` (lines 588 to 604) seeds `run.last_test[q] = (frozenset(pair), 0)` for each `pair` in `fresh` and each `q in pair`.
2. **SWAP-test update (`_apply_swap_test`, lines 399 to 400).** Each `swap_test` macro sets `run.last_test[q] = (frozenset(m.test), m.start + len(m.layers))` for both `q in m.test`. A pair `{a, b}` belongs to $F_t$ if and only if both `run.last_test.get(a)` and `run.last_test.get(b)` have first component `frozenset({a, b})`. Overwriting `last_test[i]` and `last_test[j]` automatically invalidates any prior pair sharing `i` or `j` because its other endpoint still points to the old `frozenset`, while disjoint pairs stay untouched.
3. **Relabel check (`_apply_relabel`, lines 417 to 454).** The validator checks that `m.layers` and `m.outcome_cbits` are empty, that `run.last_test[q][0] == frozenset({a, b})` for both `q in (a, b)`, that `m.start >= last[1]` so the projective SWAP test has finished, and that `run.busy_until.get(site, 0) <= m.start` for all four qubit sites holding `a` and `b` so no concurrent macro is running on those sites. It then swaps the token-to-site assignments via `run.move` while keeping `run.last_test` unchanged, matching $F_{t+1} = F_t$.

Section `A07. Relabel a just-tested pair for free` of `docs/HILLCLIMB.md` (lines 73 to 84) summarizes this mechanism and documents the timing requirement for parallel schedules (`src/schur/router_parallel.py`).
