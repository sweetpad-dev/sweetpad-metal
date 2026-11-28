"""Lower stage-local threadgroup storage and synchronization into Metal AIR."""
import re


def storage(stage, name, body):
    # A stage-local declaration denotes one allocation for all invocations in
    # the group. Keep actual types and array extents under Clang's type system.
    declarations = []
    pattern = r"(?<=[;{}])\s*threadgroup\s+([\w:]+(?:\s*<[^;{}]*>)?)\s+(\w+)\s*((?:\[[^;{}\]]+\]\s*)*);"
    def replace(m):
        if stage not in {"kernel", "object", "mesh", "tile"}:
            raise ValueError(f"{stage} cannot declare threadgroup storage")
        prefix = f"__sp_workgroup_{name}_{len(declarations)}"
        declarations.append(f"using {prefix}_type = {m[1]}{m[3]};\n"
                            f'extern "C" threadgroup {prefix}_type *{prefix}() __attribute__((const));')
        return f"\n auto &{m[2]} = *{prefix}();"
    source = re.sub(pattern, replace, body)
    return "\n".join(declarations) + "\n", source


def allocations(ir):
    def lower(m):
        typ, name = m.groups()
        address = typ + " addrspace(3)*"
        return (f"@{name}.storage = internal addrspace(3) global {typ} undef\n"
                f"define internal {address} @{name}() alwaysinline {{\n"
                f"  ret {address} @{name}.storage\n}}")
    return re.sub(r"^declare (?:[^@\n]*? )?(\[[^\n]*?\]|%[\w.]+|%\"[^\"]+\"|<[^>]+>|[\w]+)"
                  r" addrspace\(3\)\* @(__sp_workgroup_\w+)\(\)[^\n]*$", lower, ir, flags=re.M)


def barriers(language):
    lines = ["""
namespace metal {
enum class mem_flags : uint { mem_none=0, mem_device=1, mem_threadgroup=2, mem_texture=4 };
SP_INLINE constexpr mem_flags operator|(mem_flags a, mem_flags b) { return mem_flags(uint(a) | uint(b)); }
void sp_wg_barrier(uint,uint,uint) asm("air.wg.barrier") __attribute__((convergent));
void sp_simd_barrier(uint,uint,uint) asm("air.simdgroup.barrier") __attribute__((convergent));
SP_INLINE __attribute__((convergent)) void threadgroup_barrier(mem_flags flags) {
    sp_wg_barrier(uint(flags), 5, 1);
}
SP_INLINE __attribute__((convergent)) void simdgroup_barrier(mem_flags flags) {
    sp_simd_barrier(uint(flags), 5, 4);
}
"""]
    if language >= (3, 2):
        lines.append("""
enum thread_scope { thread_scope_threadgroup=1, thread_scope_device=2, thread_scope_simdgroup=4 };
void sp_atomic_fence(uint,uint,uint) asm("air.atomic.fence") __attribute__((convergent));
SP_INLINE void atomic_thread_fence(mem_flags flags, memory_order order, thread_scope scope) {
    sp_atomic_fence(uint(flags), uint(order), uint(scope));
}
""")
    return "\n".join(lines) + "}\n"
