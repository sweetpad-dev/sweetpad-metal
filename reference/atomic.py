"""Relaxed 32-bit Metal atomics in device and threadgroup storage."""

import re


def declarations(source, language):
    values = "memory_order_relaxed=0"
    if language >= (3, 2):
        values += ", memory_order_acquire=2, memory_order_release=3, memory_order_acq_rel=4, memory_order_seq_cst=5"
    orders = "namespace metal {enum memory_order {" + values + "};}\n"
    if not re.search(r"\batomic_(?:u?int|float)\b", source):
        return orders
    ops = set(re.findall(r"\batomic_(\w+)_explicit\s*\(", source))
    lines = [
        orders + """namespace metal {
template<class T> struct _atomic { T __s; };
using atomic_uint = _atomic<uint>;
using atomic_int = _atomic<int>;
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
                args += [str(scope), "0"]
                lines.append(f'{ret} {name}({", ".join(parameters)}) asm("air.atomic.{loc}.{air}.i32");')
                for signature, is_volatile in ((param, "true"), (param.replace(" volatile ", " "), "false")):
                    lines.append(f"SP_INLINE {result} atomic_{op}_explicit({signature}) "
                                 f"{{return {name}({', '.join([*args, is_volatile])});}}")
    return "\n".join([*lines, "}"]) + "\n"
