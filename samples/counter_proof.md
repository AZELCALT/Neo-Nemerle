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


## Prove a program

With `-prove:DIR` the compiler proves every method that has an `ensures`,
and every `fact` and `property`, and writes what it did to DIR. It
follows the typed code statement by statement, so names, calls, fields,
operators and literal widths are the ones the program has.

```sh
ncc -target:library -prove:out/scalar-proof samples/scalar_proof.n
```

A method with a contract has to show that

- every `ensures` holds when it returns;
- nothing in it stops the program with an exception: a number that does
  not fit, an index outside its array, a division by zero, a null. An
  exception it throws itself is its own choice, and the report says where;
- what each method it calls `requires` holds at the call;
- each loop `invariant` holds before the loop and after every round.

What is not proved is a compile error at its place, with values that
break it when there are some. Change the sample's guard from `x < 100`
to `x <= 100`:

```text
error: cannot prove that `Bump' ensures `0 <= value && value <= 100 && value >= old(x)': it is false for x = 100
```

Open `out/scalar-proof/proof.txt` first. For each method it says whether
the method ends and what the proof takes as given, and then lists each
thing shown: the facts it needs (`h0`, `h1`, ...), the statement after
`so`, and the proof in words. A proof assumes the opposite of the goal
and combines the facts, naming each one, until it reaches something
false. `Values:` gives the names the source has for `x1`, `x2` and the
rest.

`proof.md` and `proof.lean` have the same statements under the same
names. Lean is not needed. To check the statements with it
independently, run `lean out/scalar-proof/proof.lean` with Lean 4.

## Calls

Prove `samples/call_proof.n`. At the call of `Tick` the caller shows
what `Tick` requires, and then knows what `Tick` ensures. Changing
`Bump`'s guard to `x <= 100` breaks the first. Changing `Tick`'s body to
return `x` breaks `Tick` itself.

`samples/counter_call_proof.n` and `samples/counter_sequence_proof.n` do
the same with fields. A call changes what the called method may write
and nothing else, so other fields keep their values. `old(...)` in a
contract is the value when that method started.

A method without a contract may be called too. The compiler follows what
it may change, through every method it calls in turn. A helper that only
prints changes nothing the caller knows.

Contracts may be in other files. Pass both files of
`samples/proof_modules` to one compile, or see "Reuse a proof from a
DLL" below.

## Branches and loops

`samples/counter_branch_proof.n` calls `Tick` in one branch and again
after the `if`. Both ways are followed.

A loop may state an `invariant` (`samples/counter_loop_proof.n`,
`samples/counter_exit_proof.n`), which must hold before the loop and
after every round, with `break`, `continue` and `return` each followed to
where they go. Without one, the prover looks for what every round keeps:
how far a counter gets, what holds for the part of an array already done.

`samples/array_search_proof.n` uses
`Nemerle.Assertions.NoMatchBefore(values, key, index)`, which says that
none of the first `index` elements is `key`.

## Arrays

`samples/array_write_proof.n` proves a replacement and a swap. A write
changes one element. An element at another index keeps its value, and
`old(values[i])` is the element when the method started.

An array declared `exclusive` is no other argument's array: the
ownership checker refuses a call that passes the same one twice.

## Parameters without a mode

Two objects a method is given may be one and the same. When a contract
holds only if they are not, the prover looks at every call of the method:

- two places that make objects never give the same one;
- an object made after another value was bound is not that value;
- two of the caller's own parameters are owed by the caller's calls in
  turn.

If every call gives different ones, the contract is proved, and the
report lists the calls. If one does not, or cannot be followed, the error
names it. A method that may also be called from outside the assembly, or
that is used as a function value, keeps its checks in the code. A method
that may be called with null where it cannot go on reports the call that
does so.

## Whole arrays and lists

A function that takes a function already states something about every
element, so a contract needs no quantifier. The prover knows what
`ForAll`, `Exists`, `Map` and `Fold` mean:

```nemerle
CountBig(a : array[int]) : int
  [ensures value >= 0 && value <= a.Length]
{
  def n = a.:Fold(0, (x, acc) => if (x > 10) acc + 1 else acc);
  n
}
```

`Fold` is proved by induction. What the sum keeps is found from the
goal. Here it is `acc <= k` after `k` elements, which also keeps
`acc + 1` from overflowing.

## Whether a method ends

`Terminates: yes` says why: each loop goes strictly toward its end, a
method that calls itself does so with something smaller, and the methods
it calls end too. `Terminates: not shown` says what is missing. It is
not an error.

## Proved checks leave the code

When a method is fully proved, the checks of its `ensures` and its loop
invariants cannot fail, so they are left out of the code. The final hint
counts them. The check of `requires` stays, because a caller compiled
without the proof may still break it.

The effect check follows the code. A fully proved method may declare the
effects without those checks, and a call to one counts as that method's
effects when what it requires holds. A proved `Bump` that calls `Tick`
only when it may can declare `\ {}`, although `Tick`'s checks are
`{IO, Throw}`. Without `-prove` nothing changes.

## Contracts in ordinary builds

A plain `ncc` build checks contracts when the program runs, and records
them in the DLL. `-prove:DIR` adds the proofs and the reports.

## Reuse a proof from a DLL

Add `-prove-library`. When everything is proved, the DLL says so for each
method, and the compiler prints the SHA-256 pin of the DLL:

```sh
ncc -target:library -out:proof_tick.dll -prove:out/tick -prove-library samples/proof_modules/proof_tick.n
```

Then prove only `samples/proof_modules/proof_bump.n` with
`-verified-library:DLL=SHA256`, using the pin from the producer you
trust. The compiler checks the DLL's bytes against the pin, and that the
libraries the DLL was proved with are pinned the same. The caller must
show what each method requires, and may use what it ensures, what it
leaves unchanged, that it ends, and its effects. The report names each
contract it took from a pinned library.
