# A proof of one counter update

The example changes one counter and preserves a second, disjoint counter. The
trace and Lean file model the same assignment. They take the affine checker's
exclusive-write permission and distinct storage locations as assumptions.

## Read the trace

Run `python3 samples/proof_trace.py --counter` from the repository root.

1. Save the two values at entry. These are the values that `old(...)` would
   read in a contract.
2. The caller guarantees that the counter is below the largest `int`.
   Adding one therefore fits. Save that sum as the counter's new value.
3. The assignment targets only the first counter. The other counter has a
   different storage location, so its value is the one saved at entry.
4. The new value and the preserved value give the two parts of the
   postcondition.

The trace shows each check and its source. Its checks are pending. It is an
editable model of the records a compiler proof pass would need to produce.

## Nemerle source

```nemerle
rule OwnCounter { owned; }
rule WriteCounter { exclusive; }
rule ReadCounter { shared; }

sealed class Counter
{
  public mutable Count : int;
}

Increment(counter[WriteCounter] : Counter, spare[ReadCounter] : Counter) : void \ {IO, State, Throw}
  [requires counter.Count < int.MaxValue, writes counter.Count,
   ensures counter.Count == old(counter.Count) + 1 && spare.Count == old(spare.Count)]
{
  counter.Count = counter.Count + 1;
}

Run() : void {
  let counter[OwnCounter] : Counter = Counter();
  let spare[OwnCounter] : Counter = Counter();
  Increment(counter, spare);
  System.Console.WriteLine(counter.Count);
  System.Console.WriteLine(spare.Count);
}
Run();
```

This program prints `1` for the counter and `0` for the spare. The
source checks the affine rules and exercises the runtime contract. The
Lean file checks the store model below.

## Mathematical proof

Let $S$ be the initial store, a function from locations to integers. Assume the entry
counter fits in signed 32 bits. Let $c$ be the counter location and $p$ the spare location, with
$p \ne c$. Assume an exclusive write capability for $c$, and assume
$S(c) < 2^{31}-1$.

Write $S' = S[c \mapsto S(c)+1]$. The notation in brackets means “use the
same store, with the value at $c$ replaced.”

Since $S(c)$ is an integer, the strict upper bound gives
$S(c) \le 2^{31}-2$. The type gives $-2^{31} \le S(c)$.
Thus $-2^{31} \le S(c)+1 \le 2^{31}-1$, so the addition fits in
`int`. By definition of the update, $S'(c)=S(c)+1$. For any
$i \ne c$, $S'(i)=S(i)$, giving both the write footprint and
$S'(p)=S(p)$.

## Check the model in Lean

Run `lean samples/counter_proof.lean` with Lean 4. The file uses the standard
Lean distribution. The theorem `increment_footprint` proves that every
other location is preserved. The theorem `increment_contract` adds the
integer range and the result at the updated location.

The Lean store contains mathematical integers. The theorem assumes the
entry counter fits in 32 bits and proves the increment still fits. The file
models the storage update and its contract. Ownership checking and CLR
code generation are outside that model.


## Generate and prove a trace from Nemerle

With `-prove:DIR` the compiler reads each contract method's preconditions,
body, and postcondition from the typed program, so names, calls, fields,
operators, and literal widths are the ones the typer resolved. It proves
those obligations after its ownership and effect checks pass, and writes a
plain trace, mathematical obligations, and a Lean file to DIR. Constant
arithmetic that the typer folds, such as `0 - 1`, appears as its value.

```sh
ncc -target:library -prove:out/scalar-proof samples/scalar_proof.n
```

Open `out/scalar-proof/proof.txt` first. Under each obligation the
compiler writes its proof in words: it assumes the opposite of the goal and
combines the facts, naming each one it uses, until it reaches something
false. An obligation it cannot prove is a compile error, and the report
then shows values for which every fact holds and the goal does not. Change
the sample's guard from `x < 100` to `x <= 100` to see the failing
postcondition, with `x0 = 100` as the counterexample.

The same check IDs appear in `proof.md` and `proof.lean`. Lean is not
needed; to check the compiler's proofs with it independently, run
`lean out/scalar-proof/proof.lean` with Lean 4.

The automatic fragment covers static \`int\` methods with one postcondition,
tail expressions, branches, and integer addition and subtraction. It keeps
runtime checks in the compiled program.

## Prove a call from its contract

Prove \`samples/call_proof.n\` the same way. The compiler proves \`Tick\` first.
The \`Bump\` trace then shows a check for \`Tick\`'s precondition, followed by
a fact from \`Tick\`'s postcondition for its returned value. Changing
\`Bump\`'s guard to \`x <= 100\` breaks the precondition check. Changing
\`Tick\`'s body to return \`x\` breaks the proof of its own postcondition,
which fails the entire run.

This first version accepts nonrecursive tail calls to a uniquely named
static method in the same type. Both contracts must be exported in the
same proof run.

## Generate the counter proof

Prove `samples/field_proof.n`. The exporter accepts
assignments to direct, nonvolatile `int` fields through an
exclusive parameter. It resolves the receiver's policy and the field in
the compiler and checks that the assignment target occurs in `writes`.
The remaining reference parameters must have shared loans. Checked calls
must supply a disjoint object for the exclusive loan.

The trace shows each entry field value, the write, and the fields that
retain their entry values. The generated Lean obligations check the
addition and the postcondition using that update. The usual effect
checker still checks the method's effect formula during compilation.

## Prove a stateful call

Prove \`samples/counter_call_proof.n\`. The compiler proves
\`Tick\`'s postcondition for its direct field update. The caller proof checks
\`Tick\`'s precondition, maps the callee's write to the caller's field,
and checks that it is also in the caller's \`writes\`. The call's checked
\`State\` effect and concrete write footprint replace the symbolic value
of \`counter.Count\`. \`Tick\`'s postcondition describes that new value, and
the spare counter retains its entry value.

The typed call targets must match the exported edges. Field writes and
predicates are still collected from the restricted contract macro model.

## Follow a sequence

Prove \`samples/counter_sequence_proof.n\`. \`Tick\` updates
two fields, \`Twice\` calls it twice, and \`Bump\` calls \`Twice\` before updating
one field again. Each call checks its precondition against the current
values, and \`old(...)\` in a callee's postcondition refers to that call's
entry. The caller's own entry values remain available until its final
postcondition.

The compiler proves each dependency in the same run and rejects cycles.
The field verifier also supports \`if\`/\`else\` and \`when\`. Try
\`samples/counter_branch_proof.n\`. That example calls \`Tick\` in one arm and
again after the join. The joined call is checked separately against the
values from each arm. Both exit checks retain the same entry value for
\`old(spare.Count)\`.

## Prove a loop invariant

Prove \`samples/counter_loop_proof.n\`. It checks that an
invariant holds before the first guard test and after one arbitrary
iteration. At the loop head it gives each possibly written field a fresh
value and assumes the invariant. The exit proof combines that invariant
with the false guard. Fields outside the loop's footprint keep their
values. In the \`for\` example, initialization runs before the entry check,
and the update runs before the preservation check.

The loop fragment supports direct fields, checked field calls, and
invariants using comparisons and Boolean connectives. The proof covers
normal exits. Local loop variables, termination proofs, indirect locations,
and cross-assembly array summaries remain open.

\`samples/counter_exit_proof.n\` also exercises \`break\`, \`continue\`, and
early \`return\` from void methods. A break joins the loop's exit states.
A continue goes to the next invariant check, after the update in a \`for\`.
A return goes directly to the method postcondition. Code after the transfer
does not run on that path.

## Prove an array search

Prove \`samples/array_search_proof.n\`. The search starts
a local index at zero and returns the first matching index, or the array
length if the key is absent. Both loop invariants and normal-return
contracts can use \`Nemerle.Assertions.NoMatchBefore(values, key, index)\`
to describe the searched prefix. The runtime macro scans that prefix.
The Lean file represents the same property as a quantified statement.

The proof checks each indexed read against the array length, including
the result access in the postcondition when a match was found. To extend
the prefix, the proof joins the prefix already known to contain no match with
the current index, whose mismatch is known on the path back to the loop.

This fragment supports one shared, one-dimensional \`array[int]\`, \`int\`
locals (declared anywhere in the body, with or without a type annotation,
and renamed in the reports when two share a name), and integer return
values. It assumes a valid array
reference and keeps array contents fixed throughout the proof. General quantified contracts and termination proofs remain open.


## Prove an array update

Prove \`samples/array_write_proof.n\`. An exclusive array loan and
\`writes values\` authorize writes to \`values\`. The proof checks the bounds
of each write and read, and a write replaces only the selected element in
the symbolic array. \`old(values[i])\` reads the entry array. The examples
prove a replacement and a swap, and both prove that a disjoint index keeps
its entry value.

## Prove a method over several arrays

A method may take several arrays when each has an ownership mode. An
exclusive array is no other argument's array: the ownership checker
refuses a call that passes the same array for it and for another
argument, and it refuses a write through a shared one. So a write to
`dst[i]` keeps every element of `src`, and the trace says why. A
`CopyFirst(dst[Writer], src[Reader], count)` loop that copies
`dst[i] = src[i]` proves `count == 0 || dst[0] == src[0]`.

## Parameters without a mode

A reference parameter may have no ownership mode at all. Under `-prove`
it is a placeholder: exclusive if the method writes it, shared if it
does not. That it is no other argument's object then comes from what the
compiler records about every call, without enforcing anything:

- two places that make objects never give the same one;
- an object made after another value was bound is not that value, so an
  array made inside a method is none of its parameters;
- a pair of the caller's own parameters is owed by the caller's calls in
  turn.

A call's result is followed through what the compiler records of the
callee: each method's result may be a new object it makes, one of its
parameters, or another call's result. So `def b = Backup(a)` is a new
object made inside that call, `Same(c)` is `c` itself, and a result that
may be either is checked both ways. A virtual method's result is not
followed, since an override may return something else.

The report lists the evidence call by call, under the method's "argument
separation". If a call passes the same object twice, or a value the
evidence does not follow, that obligation is not proved. A method that
may also be called from outside the assembly, or that is used as a
function value, keeps its checks in the code, since those callers owe
the separation like a precondition. Such a method is not exported in a
verified library. `-prove` types every file, so that no call is missed.

## Laws of the combinators

A higher-order function already states something about every element,
so a contract needs no quantifier syntax. The proof knows the laws of
the library's array combinators (`Nemerle.Collections`), applied with
the extension dot and a lambda:

- `a.:ForAll(x => p)` holds when `p` holds for every element: "for
  every k from 0 below the length, p(a[k])";
- `a.:Exists(x => p)` holds when it holds for some element;
- `def b = a.:Map(x => e)` makes a new array of the same length whose
  every element is `e` of the matching one, and `e` must fit the
  integer type for every element.

They may appear in `requires`, `ensures`, conditions and bindings. The
lambda must stay inside the fragment (comparisons and sums), so it has
no effect and writes nothing, and a combinator never writes its array.
The proof uses a fact about every element at each element the
obligation reads ("from h5 at index i"). To prove one, it takes any
index ("suppose some_index1 breaks it") and shows it cannot. Lean checks
the same obligations with `grind`.

`Map`'s result is also a new object for the evidence of the calls.

`def s = a.:Fold(init, (x, acc) => e)` is proved by induction. After
the first k elements the accumulator is some acc: at the start it is
`init`, and one more element turns it into `e`. So a property that holds
at the start and that each step keeps holds at the end. You don't write
the property. The proof takes it from the goal: each postcondition with
the accumulator for `value`, once as written and once for the first k
elements in place of the whole array (`value <= a.Length` becomes
`acc <= k`). It drops the ones that fail at the start or that a step
breaks, until the rest hold together. Those become the obligations: the
start, and every step for any k below the length and any accumulator,
branch by branch when `e` is an `if`. Then comes what they say about the
result:

```nemerle
CountBig(a : array[int]) : int
  [ensures value >= 0 && value <= a.Length]
{
  def n = a.:Fold(0, (x, acc) => if (x > 10) acc + 1 else acc);
  n
}
```

The invariant chosen is `acc >= 0 ∧ acc <= a.Length ∧ acc <= k`, and
the last part is what keeps `acc + 1` from overflowing.

Borrows declared `shared` or `exclusive` may be lent to `ForAll`,
`Exists`, `Map`, `Fold`, `FoldI`, `Iter` and `IterI` over arrays of
plain values. This is a law of the library: they read the array and
keep none of it. A lambda that keeps the borrow is still refused.

## Carry a contract across a module boundary

Pass both \`samples/proof_modules/proof_tick.n\` and
\`samples/proof_modules/proof_bump.n\` to the compiler in the same invocation.
The exported call records the declaring type and member. Normal typing
checks that the call binds to that method. The proof checks the callee's
precondition and the callee's body before accepting the call summary for
that run. A callee with no exported proof contract cannot supply facts.

## Calls that change nothing

A statement may call a method without a contract when the ownership
checker knows that the method changes neither its object nor anything it
is given, through its own assignments or any method it calls: a helper
that only reads a shared borrow and prints, or `System.Console.WriteLine`.
Every field and element keeps its value across the call, and the trace
says why. The call's integer arguments are still checked for overflow and
bounds. A callee that writes needs a contract of its own.

## Proved checks leave the code

When every obligation of a method is proved, its postcondition and loop
invariant checks cannot fail, so `-prove` leaves them out of the code it
emits. The final hint counts them. The precondition check stays, because
a caller compiled without the proof may still break it.

The effect check follows the code. A method that is fully proved may
declare the effects without the checks that were left out, and a call to
another fully proved method counts as that method's effects when its
precondition holds, because the caller's own proof establishes the
precondition. A proved `Bump` that calls `Tick` only under Tick's
precondition may declare `\ {}`, although Tick's checks are `{IO, Throw}`.
If the guard is wrong, the obligation fails and the effects come back.
Without `-prove`, nothing changes, and a declaration that lists the
checks' effects stays valid with `-prove` as well.

## Contracts in ordinary builds

A plain `ncc` build records method and parameter requirements and method
guarantees in CLR metadata. Runtime checks and direct write-footprint
checking are part of ordinary compilation. `-prove:DIR` adds the proof and
its three reports.

Each trace step has a reference such as `Demo.Counter.Tick/S3`. The
plain-text and mathematical reports show that reference next to the
corresponding Lean theorem, and the Lean file repeats it in a comment.
An assumption reference such as `Contract1.check_2_postcondition/h0`
points to the theorem's `h0` hypothesis. Step numbers reflect the
generated trace and may change when the method changes.

## Reuse a proof from a DLL

Add `-prove-library` when proving `samples/proof_modules/proof_tick.n`.
Once every obligation is proved, the compiler embeds the method summaries
in the output as a CLR resource and prints a SHA-256 pin for the complete
DLL:

```sh
ncc -target:library -out:proof_tick.dll -prove:out/tick -prove-library samples/proof_modules/proof_tick.n
```

For the next run, pass only `samples/proof_modules/proof_bump.n` and supply
`-verified-library:DLL=SHA256` using the pin from the trusted producer.
The compiler checks the DLL bytes and any required dependency pins, and
references the DLL. It then validates the typed callee against the
identified assembly and uses the summary. The caller still owes the
callee's precondition.

`ResetPairAndKeepMarker` demonstrates a call with two exclusive receivers.
The prover uses the parameter ownership modes and the callee's declared
write footprint together. It replaces the symbolic values of the two
`Count` fields written by the call, preserves `left.Marker` because it is
outside the footprint, and preserves `spare.Count` because its receiver
is disjoint from the exclusive receivers. The trace records each reason.
Passing the same receiver for both exclusive arguments is rejected.
Regenerate older proof resources to include the parameter ownership modes.

The resource carries direct field contracts and supported one-dimensional
`array[int]` contracts, including scalar parameters. To see indexed writes
across a DLL boundary, emit a verified library from
`samples/proof_modules/proof_array.n` and import it while checking
`samples/proof_modules/proof_array_caller.n`. The library stores the
verified sequence of array updates. The caller applies it to its own
array origin and proves that a different index keeps its pre-call value,
even though the callee's postcondition only describes the updated index.
For array methods without a straight-line update sequence, the caller
uses the certified postcondition and treats the written array as changed.
General typed control-flow export and nested object origins remain open.

The resource also lists the library's methods that change nothing, as
the ownership checker found them, and each proved method's effects when
its precondition holds. A caller in another assembly then keeps its
fields across a call to such a helper (see "Calls that change nothing"),
and counts a guarded call to a proved library method without its checks'
effects.


## Prove a checked subtype boundary

Prove \`samples/subtype_proof.n\`. It reads parameter
ranges from resolved compiler types and introduces their bounds as entry
facts. It emits a separate obligation when a result narrows back to a
range subtype. Integer arithmetic obligations use the base width of the
supported scalar signature.

Runtime subtype declarations also support Boolean invariants. The proof
export covers numeric range metadata. General subtype predicate proofs
and broader typed-body export remain open.
