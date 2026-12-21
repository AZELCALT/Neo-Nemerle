"""Print proof obligations for the Bump and checked counter examples.

    subtype Percent : int [range 0 .. 100];
    Bump(x : Percent) : Percent
      [ensures value >= old(x)]
    {
      if (x < 100) x + 1 else x
    }

Run with --broken-guard to change '<' to '<='. The trace uses a hand-written
model of Bump, so you can edit the records before connecting a compiler or
solver. Checks stay pending in this demo. Use --counter for the storage example.
"""

import argparse
from dataclasses import dataclass


@dataclass(frozen=True)
class Record:
    kind: str
    expression: str
    origin: str
    check_id: str = ""

    def render(self) -> str:
        status = f" [{self.check_id}: pending]" if self.check_id else ""
        return f"{self.kind:<7} {self.expression}{status}\n        from {self.origin}"


def bump_trace(broken_guard: bool) -> tuple[list[Record], list[list[Record]]]:
    entry = [
        Record("bind", "x0 = x", "function entry; old(x) refers to x0"),
        Record("fact", "0 <= x0 && x0 <= 100", "parameter type Percent"),
    ]

    guard, else_guard = ("<=", ">") if broken_guard else ("<", ">=")
    increment = [
        Record("branch", f"x0 {guard} 100", "if condition is true"),
        Record("bind", "result = x0 + 1", "then expression"),
        Record("check", "Int32.MinValue <= x0 + 1 && x0 + 1 <= Int32.MaxValue",
               "addition stays in Int32", "then.overflow"),
    ]
    unchanged = [
        Record("branch", f"x0 {else_guard} 100", "if condition is false"),
        Record("bind", "result = x0", "else expression"),
    ]
    for name, path in [("then", increment), ("else", unchanged)]:
        path.extend([
            Record("check", "0 <= result && result <= 100",
                   "return conversion to Percent", f"{name}.range"),
            Record("check", "result >= x0",
                   "ensures value >= old(x)", f"{name}.postcondition"),
        ])
    return entry, [increment, unchanged]


def counter_trace() -> list[Record]:
    return [
        Record("bind", "count0 = counter.Count; spare0 = spare.Count",
               "function entry; old(...) refers to these entry values"),
        Record("fact", "Int32.MinValue <= count0 <= Int32.MaxValue", "field type int"),
        Record("fact", "count0 < Int32.MaxValue", "requires clause"),
        Record("fact", "counter.Count and spare.Count are distinct",
               "model assumption supplied by ownership"),
        Record("fact", "the exclusive loan permits writing counter.Count",
               "model assumption supplied by the affine checker"),
        Record("check", "Int32.MinValue <= count0 + 1 <= Int32.MaxValue",
               "increment stays in Int32", "increment.overflow"),
        Record("check", "the assignment writes only counter.Count",
               "declared writes footprint", "increment.footprint"),
        Record("bind", "count1 = count0 + 1", "assignment to counter.Count"),
        Record("fact", "spare1 = spare0",
               "the direct assignment targets a distinct storage location"),
        Record("check", "count1 == count0 + 1 && spare1 == spare0",
               "normal-return postcondition", "increment.postcondition"),
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--broken-guard", action="store_true",
                        help="include x = 100 on the increment path")
    parser.add_argument("--counter", action="store_true",
                        help="trace one storage update and a disjoint location")
    args = parser.parse_args()
    if args.counter:
        if args.broken_guard:
            parser.error("--broken-guard applies to Bump only")
        print("Increment(counter, spare)")
        for record in counter_trace():
            print(record.render())
        return
    entry, paths = bump_trace(args.broken_guard)

    print("Bump(x : Percent) : Percent")
    for section in [entry, *paths]:
        print()
        for record in section:
            print(record.render())


if __name__ == "__main__":
    main()
