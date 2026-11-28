"""Relaxed 32-bit Metal atomics in device and threadgroup storage."""

import re


def declarations(source):
    if not re.search(r"\batomic_(?:u?int|float)\b", source):
        return ""
    ops = set(re.findall(r"\batomic_(\w+)_explicit\s*\(", source))
    lines = [
        """namespace metal {
template<class T> struct _atomic { T __s; };
using atomic_uint = _atomic<uint>;
using atomic_int = _atomic<int>;
enum memory_order { memory_order_relaxed = 0 };
"""
    ]
    for scalar, sign in (("uint", "u"), ("int", "s")):
        for space, loc, scope in (("device", "global", 2), ("threadgroup", "local", 1)):
            for op in sorted(ops):
                name = "sp_" + "_".join([loc, op, scalar])
                param = f"{space} volatile atomic_{scalar} *p"
                raw = f"{space} volatile {scalar}*"
                ret, result = scalar, scalar
                if op.startswith("fetch_") and op[6:] in (
                    "add",
                    "sub",
                    "min",
                    "max",
                    "and",
                    "or",
                    "xor",
                ):
                    air = op[6:] + "." + sign
                elif op in {"load", "store", "exchange", "compare_exchange_weak"}:
                    air = {"exchange": "xchg", "compare_exchange_weak": "cmpxchg.weak"}.get(op, op)
                else:
                    continue
                args = ["&p->__s"]
                parameters = [raw]
                if op == "compare_exchange_weak":
                    param += f", thread {scalar}* expected"
                    args.append("expected")
                    parameters.append(f"thread {scalar}*")
                    ret, result = "int", "bool"
                if op != "load":
                    param += f", {scalar} value"
                    args.append("value")
                    parameters.append(scalar)
                for order in ("success", "failure") if op == "compare_exchange_weak" else ("order",):
                    param += f", memory_order {order}"
                    args.append(order)
                    parameters.append("uint")
                if op == "store":
                    ret = result = "void"
                parameters += ["uint", "uint", "bool"]
                args += [str(scope), "0", "true"]
                lines.append(f'{ret} {name}({", ".join(parameters)}) asm("air.atomic.{loc}.{air}.i32");')
                lines.append(
                    f"SP_INLINE {result} atomic_{op}_explicit({param}) {{return {name}({', '.join(args)});}}"
                )
    return "\n".join([*lines, "}"]) + "\n"
