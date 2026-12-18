# Logic in Nemerle and Neo-Nemerle

Classic Nemerle expresses decisions with Boolean functions and pattern matching.
Neo-Nemerle keeps those tools and can also track the possible types of a value
through a decision. This chapter starts with logic you can write today and
ends with a proposal for Hoare-style verification built on macros, ownership
and effects.

## Classic Nemerle predicates and guards

A predicate is a function that returns `bool`. Use `!` for negation, `&&` when
both conditions must hold, and `||` when either condition can hold.
With `&&`, a false left operand skips the right operand. With `||`, a true
left operand skips it. Operand order matters when the right operand has side
effects or requires a condition that the left operand checks.

```nemerle
using System.Console;

class Access
{
  public static Label(active : bool, member : bool, admin : bool) : string
  {
    match ((active, member, admin))
    {
      | (false, _, _) => "inactive"
      | (_, m, a) when m || a => "allowed"
      | _ => "denied"
    }
  }
}

WriteLine(Access.Label(false, false, true));
WriteLine(Access.Label(true, false, true));
WriteLine(Access.Label(true, false, false))
```

```text
inactive
allowed
denied
```

A match selects the first arm whose pattern fits and whose guard succeeds.
Here an inactive account reaches the first arm even if it belongs to an
administrator. The final wildcard covers the remaining cases. The predicate
for allowing access alone is `active && (member || admin)`. The match also
gives a reason when access is denied. Classic programs put the class in a
namespace if needed and call it from a `Main` method. The book uses
Neo-Nemerle's [top-level entry point](07-files-and-modules.md#top-level-code)
to call it.

## Neo-Nemerle tracks types through branches

An access check can produce either a numeric account ID or a denial reason.
An unannotated `mutable` can hold values of different types on different paths.
At the join after the conditional, the compiler tracks both possibilities.
Each type pattern then makes its own value available to the matching arm.

```nemerle
using System.Console;

def report(active : bool) : string
{
  mutable result = 42;
  when (!active) result = "inactive";
  match (result)
  {
    | id is int => $"account $id"
    | reason is string => reason
  }
}

WriteLine(report(true));
WriteLine(report(false))
```

```text
account 42
inactive
```

In classic Nemerle, a [variant](04-variants-and-matching.md) can represent
these outcomes explicitly by giving each case a name and a payload.
Variants still fit public APIs where the named cases explain the contract.
For the rules governing flow-sensitive locals and return types, see
[Common concepts](02-common-concepts.md#a-mutable-whose-type-changes).
For policy checks that need to call external services, see
[Effects and handlers](15-effects.md).

## Contract macros in Neo-Nemerle

Neo-Nemerle ships the classic `Nemerle.Assertions` macros. A method's
`requires` condition is checked at entry. An `ensures` condition can refer
to the returned value as `value`. The standard library chapter shows the
[contract macros in use](16-standard-library.md#contracts-requires-ensures-invariant-notnull).

Neo-Nemerle also adds [macro zones](09-macros.md#macro-zones). A provider can
read the grouped tokens inside `<{ provider ... }>`, parse Nemerle expressions
in the caller's environment and generate an AST. This gives a contract
prototype a place to try local notation. An ordinary declaration macro is
enough for method contracts written as attributes. Both forms can generate
runtime checks. Expanded code goes through ordinary type, ownership and effect
checking.

## Proposal for the next feature: Hoare logic

A Hoare triple `{P} body {Q}` says that if precondition `P` holds before the
body and the body terminates normally, postcondition `Q` holds afterward.
This is partial correctness. Termination and exceptional exits need separate
obligations. At a call, the caller proves the precondition and can then use the
callee's postcondition on the normal return path.

For a method that increments a counter through an exclusive borrow, the
contract could read as follows. This is proposed notation.

```text
requires counter.Count < Int32.MaxValue
ensures  counter.Count == old(counter.Count) + 1
writes   counter.Count
```

Here `old(counter.Count)` is the integer read at method entry. The bound
keeps the increment within the range of `int`. The `writes` clause describes
the location that may change. Ownership establishes whether the method has
exclusive access, the effect contract describes which effects it may perform,
and the Hoare contract establishes the relationship between the entry and
exit states.

### Implementation path

1. **Prototype contracts with macros.** Extend the existing assertion
   pattern to capture each supported `old` expression once at entry and
   check the postcondition on normal returns. Start with scalar snapshots
   taken through a valid read. Capturing an object reference alone would
   still observe later mutations. Generate hygienic locals and retain source
   locations for diagnostics. Account for any assertion failure in the
   generated code's effect checking.
2. **Generate proof obligations from typed code.** Begin with synchronous
   functions over integers and Booleans, including assignments, branches,
   explicit returns and calls to verified functions. Generate obligations
   backward from each normal exit. For assignments, substitute the right-hand
   expression into the required condition. For branches, prove each path
   under its guard. For loops, add explicit invariants and check initiation,
   preservation and the exit condition. Use integer semantics that model
   overflow consistently with the compiler. Report an unproved obligation at
   its source even when a runtime check is available.
3. **Use ownership to establish which facts survive mutation.** Start with
   an exclusive borrow of a counter or a fresh local region. Check that each
   write is permitted by a live capability and falls within the declared
   footprint. Preserve facts about disjoint locations across the call.
   Invalidate facts about locations that may alias a write unless the contract
   reestablishes them. Reuse the [ownership and lifetime
   contracts](14-language-facilities.md) to prevent a postcondition from
   reading a moved value or an expired borrow.
4. **Use effects to determine which exits and calls need specifications.**
   Admit pure helpers and supported state updates first. Use the existing
   [region and callable effect contracts](15-effects.md) to locate potentially
   affected state. An opaque call requires a trusted summary before a caller
   can rely on a postcondition across it. Later, specify exceptional exits
   separately and require explicit rules for suspension and handlers, since
   a continuation can resume more than once.

Test the increment contract with a valid implementation, a write outside its
footprint, and a missing overflow precondition. Add a caller that can retain
a fact about a disjoint counter and a case where aliasing prevents that proof.
For the runtime prototype, test entry snapshots and early normal returns.
