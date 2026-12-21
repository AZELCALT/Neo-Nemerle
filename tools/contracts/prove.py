#!/usr/bin/env python3
"""Compile a scalar contract and ask Lean to check the exported obligations."""

import argparse
from dataclasses import dataclass
from graphlib import TopologicalSorter
from hashlib import file_digest
import json
import os
import shutil
from pathlib import Path
import subprocess
import tempfile


@dataclass(frozen=True)
class Check:
    name: str
    parameters: tuple[str, ...]
    assumptions: tuple[str, ...]
    goal: str
    step: int


ARITHMETIC = {"+", "-"}
LEAN_OP = {"<=": "≤", ">=": "≥", "==": "=", "!=": "≠", "&&": "∧", "||": "∨"}


def encode(node, bindings, arithmetic, accesses=None, guards=()):
    if isinstance(node, bool):
        return "True" if node else "False"
    if isinstance(node, int):
        return str(node) if node >= 0 else f"({node})"
    if isinstance(node, str):
        return bindings[node]
    if node[0] in ("field", "old_field"):
        return bindings[(node[0], node[1])]
    if node[0] == "length":
        return bindings[("length", node[1])]
    if node[0] in ("index", "old_index", "prefix"):
        kind, array, *args = node
        data = bindings[("old_array" if kind == "old_index" else "array", array)]
        length = bindings[("length", array)]
        terms = [encode(arg, bindings, arithmetic, accesses, guards) for arg in args]
        end = terms[-1]
        if accesses is None:
            raise ValueError("array access is outside this proof expression")
        bound = "≤" if kind == "prefix" else "<"
        accesses.append((guards, f"0 ≤ {end} ∧ {end} {bound} {length}"))
        if kind != "prefix":
            return f"({data} {end})"
        return f"(NoMatchBefore {data} {terms[0]} {end})"
    if node[0] in ('call', 'if'):
        raise ValueError(f'{node[0]} requires a tail position in this proof fragment')
    op, a, b = node
    left = encode(a, bindings, arithmetic, accesses, guards)
    right_guards = guards
    if op == "&&":
        right_guards += (left,)
    elif op == "||":
        right_guards += (f"¬ ({left})",)
    right = encode(b, bindings, arithmetic, accesses, right_guards)
    term = f"({left} {LEAN_OP.get(op, op)} {right})"
    if op in ARITHMETIC:
        arithmetic.append(term)
    return term


def clauses(node):
    if isinstance(node, list) and node[0] == "&&":
        yield from clauses(node[1])
        yield from clauses(node[2])
    else:
        yield node


def field_paths(node):
    if isinstance(node, list) and node:
        if isinstance(node[0], list):
            for step in node:
                yield from field_paths(step)
            return
        if node[0] == "field_call":
            return
        if node[0] in ("field", "old_field", "store"):
            yield node[1]
        for child in node[2:] if node[0] == "store" else node[1:]:
            yield from field_paths(child)


def method_fields(method):
    return (set(field_paths(method["result"]))
            | set(field_paths(method["ensures"]))
            | {path for pre in method["requires"] for path in field_paths(pre)})


def reference_modes(method):
    modes = method.get("referenceModes")
    if modes is None:
        raise ValueError(f"{method['owner']}.{method['name']} has no exported receiver ownership modes")
    return dict(zip(method["references"], modes, strict=True))


def field_summary(method, methods, step):
    _, callee_name, actuals, *identity = step
    key = (identity[0] if identity else method["owner"], callee_name)
    assembly = identity[1] if len(identity) > 1 else None
    callee = methods.get(key)
    body = callee["result"] if callee else None
    uses_library = callee is not None and callee.get("verified_assembly") is not None
    if callee is None or callee.get("returnsValue") or callee.get("scalarBits") != method.get("scalarBits"):
        raise ValueError(f"{'.'.join(key)} needs an exported state contract with the same integer width")
    if uses_library:
        if callee["verified_assembly"] != assembly:
            raise ValueError(f"verified library identity does not match the typed callee {'.'.join(key)}")
    elif assembly is not None or not isinstance(body, list) or body[0] != "steps":
        raise ValueError(f"{'.'.join(key)} needs a verified library or a source field contract")
    formal_modes = reference_modes(callee)
    caller_modes = reference_modes(method)
    arguments = dict(zip(callee["argumentOrder"], actuals, strict=True))
    receivers = {formal: arguments[formal] for formal in formal_modes}
    for formal, actual in receivers.items():
        if formal_modes[formal] == "exclusive":
            if caller_modes.get(actual) != "exclusive" or list(receivers.values()).count(actual) != 1:
                raise ValueError(f"{callee_name} requires a disjoint exclusive receiver for {formal}")
        elif caller_modes.get(actual) not in ("exclusive", "shared"):
            raise ValueError(f"{callee_name} requires a live borrow for {formal}")

    def mapped(path):
        if path in callee["arrays"]:
            return receivers[path]
        receiver, _, member = path.partition(".")
        if receiver not in receivers or not member or "." in member:
            raise ValueError(f"{callee_name} needs a direct receiver field in writes: {path}")
        return f"{receivers[receiver]}.{member}"

    writes = sorted(set(callee["writes"]))
    paths = {path: mapped(path) for path in method_fields(callee) | set(writes)}
    for path in writes:
        if formal_modes[path.partition(".")[0]] != "exclusive":
            raise ValueError(f"{callee_name} writes through a nonexclusive receiver: {path}")
        if paths[path] not in method["writes"]:
            raise ValueError(f"call to {callee_name} writes {paths[path]} outside the declared footprint")
    effects = callee["effects"]
    if not callee["arrays"] and (len(effects) != 1 or "State" not in effects[0].strip("{} ").replace(" ", "").split(",")):
        raise ValueError(f"{callee_name} needs a checked State effect annotation")
    return key, callee, paths, writes, ", ".join(effects), arguments


def array_replay(method):
    body = method["result"]
    if method["arrays"] and all(step[0] in ("array_store", "local_init", "local_set") for step in body[1:]):
        return body[1:]
    return None


def field_steps(steps):
    for step in steps:
        yield step
        if step[0] == "branch":
            yield from field_steps(step[2])
            yield from field_steps(step[3])
        elif step[0] == "loop":
            for block in step[3:]:
                yield from field_steps(block)
        elif step[0] == "steps":
            yield from field_steps(step[1:])


def collect(method, methods):
    bits = method.get("scalarBits", 32)
    lower = -(1 << (bits - 1))
    upper = (1 << (bits - 1)) - 1

    def inside(term, bounds):
        lo, hi = bounds
        return f"{lo} ≤ {term} ∧ {term} ≤ {hi}"

    def fits_value(term):
        return inside(term, (lower, upper))

    bindings = {name: f"x{i}" for i, name in enumerate(method["parameters"])}
    body = method["result"]
    steps = body[1:] if isinstance(body, list) and body[0] == "steps" else None
    summaries = {
        id(step): field_summary(method, methods, step)
        for step in field_steps(steps or [])
        if step[0] == "field_call"
    }
    imported_paths = {path for summary in summaries.values() for path in summary[2].values()
                      if path not in method["arrays"]}
    paths = sorted(method_fields(method) | imported_paths)
    for index, path in enumerate(paths):
        bindings[("field", path)] = f"field{index}"
    array_names = method.get("arrays", [])
    for index, name in enumerate(array_names):
        bindings[("array", name)] = f"array_data{index}"
        bindings[("length", name)] = f"array_length{index}"
    entry_parameters = tuple(bindings.values())
    for path in paths:
        bindings[("old_field", path)] = bindings[("field", path)]
    for name in array_names:
        bindings[("old_array", name)] = bindings[("array", name)]
    parameter_bounds = dict(zip(bindings.values(), method.get("parameterRanges", [])))
    assumptions = [
        inside(name, parameter_bounds.get(name, (lower, upper)))
        for name in entry_parameters if not name.startswith("array_data")
    ]
    assumptions.extend(f"0 ≤ {bindings[('length', name)]}" for name in array_names)
    checks = []
    dependencies = set()
    next_result = 0
    trace = [f"{method['name']} at {method['source']}"]
    for source, formal in bindings.items():
        if isinstance(source, tuple) and source[0] in ("old_field", "old_array"):
            continue
        if isinstance(source, tuple) and source[0] in ("array", "length"):
            trace.append(f"bind   {formal} = {source[0]} of {source[1]} at entry")
            continue
        description = source[1] if isinstance(source, tuple) else source
        trace.append(f"bind   {formal} = {description} at entry")
        trace.append(f"fact   {inside(formal, parameter_bounds.get(formal, (lower, upper)))} (resolved type)")
    for precondition in method["requires"]:
        arithmetic = []
        condition = encode(precondition, bindings, arithmetic)
        if arithmetic:
            raise ValueError("arithmetic inside a requires clause is outside this proof fragment")
        assumptions.append(condition)
        trace.append(f"fact   {condition} (requires clause)")

    def add_check(label, facts, goal, parameters):
        name = f"check_{len(checks) + 1}_{label}"
        checks.append(Check(name, parameters, facts, goal, len(trace)))
        trace.append(f"check  {goal} [{name}]")

    def checked_expression(node, current, facts, parameters, label):
        arithmetic = []
        accesses = []
        term = encode(node, current, arithmetic, accesses)
        for guards, bound in accesses:
            add_check("array_bounds", facts + guards, bound, parameters)
            if guards:
                trace.append(f"       evaluated only when {' ∧ '.join(guards)}")
        for arithmetic_term in arithmetic:
            add_check(label, facts, fits_value(arithmetic_term), parameters)
        return term

    def check_predicate(node, current, facts, parameters, label):
        if not array_names:
            arithmetic = []
            term = encode(node, current, arithmetic)
            for arithmetic_term in arithmetic:
                add_check(f"{label}_overflow", facts, fits_value(arithmetic_term), parameters)
            add_check(label, facts, term, parameters)
            return
        # A later conjunct is evaluated only if its preceding conjuncts hold.
        for clause in clauses(node):
            term = checked_expression(clause, current, facts, parameters, f"{label}_overflow")
            add_check(label, facts, term, parameters)
            facts += (term,)

    def visit(node, facts):
        nonlocal next_result
        parameters = entry_parameters
        if isinstance(node, list) and node[0] == "if":
            _, predicate, yes, no = node
            arithmetic = []
            condition = encode(predicate, bindings, arithmetic)
            for term in arithmetic:
                add_check("condition_overflow", facts, fits_value(term), parameters)
            for guard, branch in [(condition, yes), (f"¬ ({condition})", no)]:
                trace.append(f"branch {guard}")
                visit(branch, facts + (guard,))
            return
        arithmetic = []
        if isinstance(node, list) and node[0] == "call":
            _, callee_name, arguments = node
            key = (method["owner"], callee_name)
            callee = methods.get(key)
            if callee is None:
                raise ValueError(f"{callee_name} must have an exported contract in this proof run")
            if callee.get("scalarBits", 32) != bits:
                raise ValueError(f"{callee_name} uses a different integer width")
            dependencies.add(key)
            actuals = [encode(argument, bindings, arithmetic) for argument in arguments]
            for term in arithmetic:
                add_check("argument_overflow", facts, fits_value(term), parameters)
            actual_bindings = dict(zip(callee["parameters"], actuals, strict=True))
            for actual, bounds in zip(actuals, callee.get("parameterRanges", [])):
                if tuple(bounds) != (lower, upper):
                    condition = inside(actual, bounds)
                    add_check("call_subtype", facts, condition, parameters)
                    facts += (condition,)
            for precondition in callee["requires"]:
                pre_arithmetic = []
                condition = encode(precondition, actual_bindings, pre_arithmetic)
                if pre_arithmetic:
                    raise ValueError("arithmetic inside a requires clause is outside this proof fragment")
                add_check("call_precondition", facts, condition, parameters)
                facts += (condition,)
            next_result += 1
            value = f"call_result{next_result}"
            parameters += (value,)
            post = encode(callee["ensures"], actual_bindings | {"value": value}, [])
            facts += (inside(value, callee.get("resultRange") or (lower, upper)), post)
            trace.append(f"bind   {value} = {callee_name}({', '.join(actuals)}) on normal return")
            trace.append(f"fact   {inside(value, callee.get('resultRange') or (lower, upper))} (result type)")
            trace.append(f"fact   {post} (postcondition from {callee_name})")
        else:
            value = encode(node, bindings, arithmetic)
            for term in arithmetic:
                add_check("body_overflow", facts, fits_value(term), parameters)
        result_bounds = method.get("resultRange")
        if result_bounds and tuple(result_bounds) != (lower, upper):
            add_check("return_subtype", facts, inside(value, result_bounds), parameters)
        trace.append(f"bind   result = {value}")
        arithmetic = []
        post = encode(method["ensures"], bindings | {"value": value}, arithmetic)
        for term in arithmetic:
            add_check("post_overflow", facts, fits_value(term), parameters)
        add_check("postcondition", facts, post, parameters)

    def advance(step, current, facts, parameters):
        nonlocal next_result
        current = dict(current)
        if step[0] == "store":
            _, path, right = step
            if path not in method["writes"] or reference_modes(method).get(path.partition(".")[0]) != "exclusive":
                raise ValueError(f"field assignment needs a declared exclusive write: {path}")
            arithmetic = []
            value = encode(right, current, arithmetic)
            for term in arithmetic:
                add_check("assignment_overflow", facts, fits_value(term), parameters)
            trace.append(f"fact   {path} is inside the declared writes footprint")
            trace.append(f"bind   {path} = {value} after assignment")
            current[("field", path)] = value
            return current, facts, parameters

        if step[0] == "array_store":
            _, array, index, right = step
            if array not in method["writes"]:
                raise ValueError(f"array assignment is outside the declared writes footprint: {array}")
            offset = checked_expression(index, current, facts, parameters, "index_overflow")
            length = current[("length", array)]
            add_check("array_write_bounds", facts, f"0 ≤ {offset} ∧ {offset} < {length}", parameters)
            value = checked_expression(right, current, facts, parameters, "array_value_overflow")
            previous = current[("array", array)]
            current[("array", array)] = f"(writeArray {previous} {offset} {value})"
            trace.append(f"bind   {array}[{offset}] = {value}; other elements keep their current values")
            return current, facts, parameters

        if step[0] in ("local_init", "local_set"):
            _, name, right = step
            if (name in current) != (step[0] == "local_set"):
                raise ValueError(f"invalid lifetime for proof local {name}")
            value = checked_expression(right, current, facts, parameters, "local_overflow")
            current[name] = value
            trace.append(f"bind   {name} = {value}")
            return current, facts, parameters

        key, callee, mapped, writes, effect, arguments = summaries[id(step)]
        callee_name = key[1]
        dependencies.add(key)
        if "verified_assembly" in callee:
            trace.append(f"fact   using the verified summary from pinned DLL {callee['verified_assembly']}")
        entry = {("field", field): current[("field", actual)] for field, actual in mapped.items()
                 if field not in callee["arrays"]}
        entry.update({("old_field", field): value for (_, field), value in tuple(entry.items())})
        for array in callee["arrays"]:
            actual = arguments[array]
            entry[("array", array)] = entry[("old_array", array)] = current[("array", actual)]
            entry[("length", array)] = current[("length", actual)]
        for name, bounds in zip(callee["parameters"], callee["parameterRanges"], strict=True):
            value = checked_expression(arguments[name], current, facts, parameters, "argument_overflow")
            entry[name] = value
            if bounds is not None and tuple(bounds) != (lower, upper):
                condition = inside(value, bounds)
                add_check("call_subtype", facts, condition, parameters)
                facts += (condition,)
        for requirement in callee["requires"]:
            for clause in clauses(requirement):
                condition = checked_expression(clause, entry, facts, parameters, "call_precondition_expression")
                add_check("call_precondition", facts, condition, parameters)
                facts += (condition,)
        after = dict(entry)
        trace.append(f"fact   {'.'.join(key)} writes: {', '.join(mapped[field] for field in writes)}")
        if effect:
            trace.append(f"fact   {'.'.join(key)} declares effect {effect}")
        written = {mapped[field] for field in writes}
        written_receivers = {path.partition(".")[0] for path in written}
        for path in paths:
            if path not in written:
                reason = "outside the write footprint" if path.partition(".")[0] in written_receivers else (
                    "its receiver is disjoint from the exclusive write receivers"
                    if written_receivers else "the callee has no declared writes"
                )
                trace.append(f"fact   {path} keeps its pre-call value ({reason})")
        next_result += 1
        replay = callee["arrayReplay"] if "verified_assembly" in callee else array_replay(callee)
        if replay is not None:
            for update in replay:
                if update[0] == "array_store":
                    _, array, index, right = update
                    slot = encode(index, after, [], [])
                    value = encode(right, after, [], [])
                    data = after[("array", array)]
                    after[("array", array)] = f"(writeArray {data} {slot} {value})"
                    trace.append(f"bind   {arguments[array]}[{slot}] = {value} by verified callee update")
                    trace.append(f"fact   other indices of {arguments[array]} keep their values at this step")
                else:
                    _, local, right = update
                    after[local] = encode(right, after, [], [])
        for number, field in enumerate(writes, 1):
            path = mapped[field]
            if field in callee["arrays"]:
                if replay is None:
                    value = f"array_data_after{next_result}_{number}"
                    parameters += (value,)
                    after[("array", field)] = value
                current[("array", path)] = after[("array", field)]
                continue
            value = f"field_after{next_result}_{number}"
            parameters += (value,)
            facts += (fits_value(value),)
            after[("field", field)] = value
            current[("field", path)] = value
            trace.append(f"bind   {path} = {value} after {callee_name}")
        post = encode(callee["ensures"], after, [], [])
        facts += (post,)
        trace.append(f"fact   {post} (postcondition from {callee_name})")
        return current, facts, parameters

    def check_loop(step, current, facts, parameters, path):
        nonlocal next_result
        _, predicate, invariant, body, *updates = step
        update = updates[0] if updates else []
        check_predicate(invariant, current, facts, parameters, "invariant_entry")

        writes = set()
        for inner in field_steps(body + update):
            if inner[0] == "store":
                writes.add(("field", inner[1]))
            elif inner[0] == "array_store":
                writes.add(("array", inner[1]))
            elif inner[0] == "local_set":
                writes.add(inner[1])
            elif inner[0] == "local_init":
                raise ValueError("a loop-local declaration is outside this proof fragment")
            elif inner[0] == "field_call":
                _, callee, mapped, footprint, _, _ = summaries[id(inner)]
                writes.update(("array" if field in callee["arrays"] else "field", mapped[field])
                              for field in footprint)

        head = dict(current)
        next_result += 1
        for index, field in enumerate(sorted(writes, key=str), 1):
            array_content = isinstance(field, tuple) and field[0] == "array"
            value = f"{'array_data_loop' if array_content else 'loop_head'}{next_result}_{index}"
            if field not in current:
                raise ValueError(f"loop writes an uninitialized location: {field}")
            head[field] = value
            parameters += (value,)
            if not array_content:
                facts += (fits_value(value),)
            trace.append(f"bind   {field[1] if isinstance(field, tuple) else field} = {value} at an arbitrary loop head")
        for clause in clauses(invariant):
            # Entry and preservation prove evaluation is safe at reachable heads.
            invariant_fact = encode(clause, head, [], [])
            facts += (invariant_fact,)
            trace.append(f"fact   {invariant_fact} (loop invariant)")
        guard = checked_expression(predicate, head, facts, parameters, "loop_condition_overflow")
        trace.append(f"branch {guard} [{path} / loop body]")
        body_states = execute(body, [(head, facts + (guard,), parameters, f"{path} / loop body", "next")])
        exits = []

        def back_edge(state):
            after, extra, names, body_path, destination = state
            if destination == "break":
                exits.append((after, extra, names, body_path, "next"))
            elif destination == "return":
                exits.append(state)
            else:
                trace.append(f"  path   {body_path} / back edge")
                check_predicate(invariant, after, extra, names, "invariant_preserved")

        for state in body_states:
            after, extra, names, body_path, destination = state
            if destination in ("break", "return"):
                back_edge(state)
            else:
                for updated in execute(update, [(after, extra, names, body_path, "next")]):
                    back_edge(updated)
        exit_guard = f"¬ ({guard})"
        trace.append(f"branch {exit_guard} [{path} / loop exit]")
        exits.append((head, facts + (exit_guard,), parameters, f"{path} / loop exit", "next"))
        return exits

    def execute(block, states):
        for step in block:
            following = []
            for state in states:
                current, facts, parameters, path, destination = state
                if destination != "next":
                    following.append(state)
                    continue
                trace.append(f"  path   {path}")
                if step[0] == "branch":
                    _, predicate, yes, no = step
                    guard = checked_expression(predicate, current, facts, parameters, "condition_overflow")
                    for label, condition, arm in (("then", guard, yes), ("else", f"¬ ({guard})", no)):
                        branch_path = f"{path} / {label}"
                        trace.append(f"branch {condition} [{branch_path}]")
                        following.extend(execute(arm, [(current, facts + (condition,), parameters, branch_path, "next")]))
                elif step[0] == "steps":
                    following.extend(execute(step[1:], [(current, facts, parameters, path, "next")]))
                elif step[0] == "loop":
                    following.extend(check_loop(step, current, facts, parameters, path))
                elif step[0] == "return_value":
                    result = checked_expression(step[1], current, facts, parameters, "return_overflow")
                    trace.append(f"bind   result = {result}")
                    following.append((current | {"value": result}, facts, parameters, f"{path} / return", "return"))
                elif step[0] in ("break", "continue", "return"):
                    destination = step[0]
                    route = f"{path} / {destination}"
                    trace.append(f"branch {destination} [{route}]")
                    following.append((current, facts, parameters, route, destination))
                else:
                    following.append((*advance(step, current, facts, parameters), path, "next"))
            states = following
        return states

    def check_exit(current, facts, parameters, path):
        trace.append(f"exit   {path}")
        for path in paths:
            if current[("field", path)] == bindings[("old_field", path)]:
                trace.append(f"fact   {path} keeps its entry value")
        if method.get("returnsValue", bool(array_names)) and steps is not None and "value" not in current:
            raise ValueError("every normal array-search path needs a result")
        check_predicate(method["ensures"], current, facts, parameters, "postcondition")

    if steps is None:
        visit(body, tuple(assumptions))
    else:
        states = execute(steps, [(bindings, tuple(assumptions), entry_parameters, "entry", "next")])
        for current, facts, parameters, path, destination in states:
            if destination not in ("next", "return"):
                raise ValueError(f"{destination} has no enclosing loop")
            check_exit(current, facts, parameters, path)
    return checks, trace, dependencies


def ascii_math(text):
    return text.translate(str.maketrans({"≤": "<=", "≥": ">=", "≠": "!=", "∧": "&&", "∨": "||", "¬": "not "}))


ARRAY_LEMMAS = """
def writeArray (data : Int → Int) (position value : Int) : Int → Int :=
  fun i => if i = position then value else data i

def NoMatchBefore (data : Int → Int) (key ending : Int) : Prop :=
  ∀ i : Int, 0 ≤ i ∧ i < ending → data i ≠ key

theorem prefix_mono {data : Int → Int} {key a b : Int}
    (h : NoMatchBefore data key b) (bound : a ≤ b) : NoMatchBefore data key a := by
  intro i hi
  exact h i (by omega)

theorem prefix_step {data : Int → Int} {key ending : Int}
    (h : NoMatchBefore data key ending) (different : data ending ≠ key) :
    NoMatchBefore data key (ending + 1) := by
  intro i hi
  by_cases earlier : i < ending
  · exact h i (by omega)
  · have equal : i = ending := by omega
    simpa [equal] using different
"""


def lean_proof(check):
    if not check.goal.startswith("(NoMatchBefore "):
        if "writeArray" in check.goal or any("writeArray" in fact for fact in check.assumptions):
            return "by first | omega | (simp [writeArray, *] <;> omega)"
        return "by omega"
    tactics = ["    | (intro i hi; omega)"]
    for index, condition in enumerate(check.assumptions):
        if condition.startswith("(NoMatchBefore "):
            name = f"h{index}"
            tactics.append(f"    | exact prefix_mono {name} (by omega)")
            tactics.append(f"    | exact prefix_mono (prefix_step {name} (by omega)) (by omega)")
    return "by\n  first\n" + "\n".join(tactics)


def write_reports(destination, methods, imported=()):
    lean = ["import Lean", ""]
    if any(method.get("arrays") for method in methods):
        lean.append(ARRAY_LEMMAS)
    plain = []
    math = ["# Scalar contract proof obligations"]
    by_name = {}
    for method in [*methods, *imported]:
        key = (method["owner"], method["name"])
        if key in by_name:
            raise ValueError(f"duplicate or overloaded contract {'.'.join(key)}")
        by_name[key] = method
    collected = {
        key: collect(method, by_name) for key, method in by_name.items()
        if "verified_assembly" not in method
    }
    dependencies = TopologicalSorter({
        key: sorted(dependency for dependency in details[2] if dependency in collected)
        for key, details in collected.items()
    })
    for index, key in enumerate(dependencies.static_order(), 1):
        method = by_name[key]
        checks, trace, callees = collected[key]
        namespace = f"Contract{index}"
        member = ".".join(key)
        plain.extend([ascii_math(trace[0]), f"Lean namespace: {namespace}"])
        math.extend(["", f"## {method['name']}", "", f"Source: {method['source']}"])
        lean.append(f"namespace {namespace}")
        if callees:
            references = ", ".join(".".join(callee) for callee in sorted(callees))
            plain.append(f"Callee contracts: {references}")
            math.extend(["", f"Callee contracts: {references}"])
        math.extend(["", "### Steps", ""])
        for number, line in enumerate(trace[1:], 1):
            step = f"{member}/S{number}"
            plain.append(f"[{step}] {ascii_math(line)}")
            math.append(f"- **{step}** {line}")
            lean.extend(f"-- [{step}] {part}" for part in line.splitlines())
        math.extend(["", "### Obligations"])
        for check in checks:
            reference = f"{namespace}.{check.name}"
            step = f"{member}/S{check.step}"
            plain.append(f"  {reference} at {step}")
            parameters = check.parameters
            quantified = "".join(
                f"∀ {p} : {'ℤ → ℤ' if p.startswith('array_data') else 'ℤ'}, " for p in parameters
            )
            hypotheses = " ∧ ".join(f"({fact})" for fact in check.assumptions)
            statement = f"({hypotheses}) → ({check.goal})" if hypotheses else check.goal
            math.extend(["", f"**{reference}** at **{step}**", "", f"`{quantified}{statement}`"])
            lean.append(f"-- {reference} at {step}")
            lean.append(f"theorem {check.name}")
            for parameter in parameters:
                kind = "Int → Int" if parameter.startswith("array_data") else "Int"
                lean.append(f"    ({parameter} : {kind})")
            for i, condition in enumerate(check.assumptions):
                hypothesis = f"h{i}"
                plain.append(f"    {reference}/{hypothesis}   {ascii_math(condition)}")
                math.append(f"\n- `{reference}/{hypothesis}` `{condition}`")
                lean.append(f"    ({hypothesis} : {condition})")
            lean.append(f"    : {check.goal} := {lean_proof(check)}")
            lean.append("")
        plain.append("")
        lean.extend([f"end {namespace}", ""])
    for name, lines in [("proof.txt", plain), ("proof.md", math), ("proof.lean", lean)]:
        (destination / name).write_text("\n".join(lines) + "\n", encoding="utf-8")


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def build_resource_tool(toolchain, scratch):
    sdks = subprocess.check_output(["dotnet", "--list-sdks"], text=True).splitlines()
    if not sdks:
        raise ValueError("the .NET SDK is required to read or emit proof resources")
    version, directory = sdks[-1].split(" [", 1)
    compiler = Path(directory[:-1]) / version / "Roslyn/bincore/csc.dll"
    target = scratch / "ProofResource.dll"
    references = sorted((toolchain / "references").glob("*.dll"))
    subprocess.run(
        ["dotnet", str(compiler), "-nologo", "-noconfig", "-nostdlib",
         *[f"-r:{path}" for path in references],
         f"-r:{toolchain / 'Mono.Cecil.dll'}", f"-out:{target}",
         str(Path(__file__).with_name("ProofResource.cs"))],
        check=True,
    )
    shutil.copyfile(toolchain / "ncc.runtimeconfig.json", target.with_suffix(".runtimeconfig.json"))
    shutil.copyfile(toolchain / "Mono.Cecil.dll", scratch / "Mono.Cecil.dll")
    return target


def copy_verified_library(spec, scratch, index):
    path_text, separator, expected = spec.rpartition("=")
    if not separator or len(expected) != 64:
        raise ValueError("a verified library requires DLL=SHA256 from its trusted producer")
    source = Path(path_text)
    directory = scratch / f"library{index}"
    directory.mkdir()
    target = directory / source.name
    shutil.copyfile(source, target)
    if digest(target) != expected.lower():
        raise ValueError(f"verified library digest mismatch: {source}")
    return target, expected.lower()


def read_libraries(specs, resource_tool, scratch):
    libraries = []
    summaries = []
    pins = {}
    requirements = []
    for index, spec in enumerate(specs):
        path, pin = copy_verified_library(spec, scratch, index)
        manifest = scratch / f"library{index}.proof"
        assembly = subprocess.check_output(
            ["dotnet", str(resource_tool), "read", str(path), str(manifest)], text=True,
        ).strip()
        if assembly in pins:
            raise ValueError(f"duplicate verified assembly identity: {assembly}")
        pins[assembly] = pin
        libraries.append(path)
        payload = json.loads(manifest.read_text(encoding="utf-8"))
        if payload.get("version") != 3:
            raise ValueError(f"unsupported proof summary version: {assembly}")
        requirements.append((assembly, payload["dependencies"]))
        for summary in payload["methods"]:
            summaries.append(summary | {"verified_assembly": assembly})
    for assembly, dependencies in requirements:
        for name, pin in dependencies.items():
            if pins.get(name) != pin:
                raise ValueError(f"verified library {assembly} requires {name}={pin}")
    return libraries, summaries, pins


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", required=True, type=Path)
    parser.add_argument("--lean", default="lean")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--report-only", action="store_true",
                        help="compile and generate obligations without running Lean")
    parser.add_argument("--emit-library", type=Path, help="write the verified DLL with an embedded summary")
    parser.add_argument("--verified-library", action="append", default=[], metavar="DLL=SHA256",
                        help="reference a verified DLL pinned by its trusted producer")
    parser.add_argument("sources", nargs="+", type=Path)
    args = parser.parse_args()
    if args.report_only and args.emit_library:
        parser.error("--emit-library requires Lean to check the obligations")
    toolchain = args.toolchain.resolve()
    try:
        with tempfile.TemporaryDirectory(prefix="nemerle-proof-") as work:
            scratch = Path(work)
            uses_resources = args.emit_library or args.verified_library
            resource_tool = build_resource_tool(toolchain, scratch) if uses_resources else None
            libraries, imported, pins = read_libraries(args.verified_library, resource_tool, scratch)
            compile_records = scratch / "contracts"
            compile_records.mkdir()
            compiled = scratch / (args.emit_library.name if args.emit_library else "model.dll")
            subprocess.run(
                ["dotnet", str(toolchain / "ncc.exe"),
                 f"-target-references:{toolchain / 'references'}",
                 "-target:library", "-launcher-", f"-out:{compiled}",
                 *[f"-r:{path}" for path in libraries],
                 *(str(source.resolve()) for source in args.sources)],
                env=os.environ | {"NEMERLE_PROOF_EXPORT": str(compile_records)}, check=True,
            )
            methods = [json.loads(path.read_text(encoding="utf-8")) for path in compile_records.glob("*.json")]
            if not methods:
                raise ValueError("no postconditions were exported; use a toolchain with scalar proof export")
            methods.sort(key=lambda method: (method["source"], method["name"]))
            args.out.mkdir(parents=True, exist_ok=True)
            write_reports(args.out, methods, imported)
            if args.report_only:
                with (args.out / "proof.txt").open("a", encoding="utf-8") as trace:
                    trace.write("The compiler checked the sources. Lean obligations are pending.\n")
                print(f"Generated proof obligations in {args.out}")
                return
            result = subprocess.run([args.lean, str(args.out / "proof.lean")])
            with (args.out / "proof.txt").open("a", encoding="utf-8") as trace:
                status = "Lean checked all listed obligations." if result.returncode == 0 else "Lean did not establish all obligations."
                trace.write(status + "\n")
            result.check_returncode()
            if args.emit_library:
                manifest = scratch / "verified.proof"
                summaries = [
                    method | {"result": ["steps"], "arrayReplay": array_replay(method)}
                    for method in methods
                    if isinstance(method["result"], list) and method["result"][0] == "steps"
                    and not method["returnsValue"]
                ]
                if not summaries:
                    raise ValueError("this run has no reusable field-contract summaries")
                manifest.write_text(json.dumps({
                    "version": 3, "dependencies": pins, "methods": summaries,
                }), encoding="utf-8")
                args.emit_library.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory(dir=args.emit_library.parent) as staged:
                    packaged = Path(staged) / args.emit_library.name
                    subprocess.run(
                        ["dotnet", str(resource_tool), "write", str(compiled), str(manifest), str(packaged)],
                        check=True,
                    )
                    pin = digest(packaged)
                    packaged.replace(args.emit_library)
                print(f"Verified library pin {args.emit_library}={pin}")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Proof did not complete: {error}\n")
    print(f"Lean checked the generated obligations in {args.out / 'proof.lean'}")


if __name__ == "__main__":
    main()
