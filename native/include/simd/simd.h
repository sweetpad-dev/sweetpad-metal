#ifndef SWEETPAD_NATIVE_SIMD_H
#define SWEETPAD_NATIVE_SIMD_H

#define SP_SIMD_VECTORS(T, N) \
    using vector_##N##2 = T __attribute__((ext_vector_type(2))); \
    using vector_##N##3 = T __attribute__((ext_vector_type(3))); \
    using vector_##N##4 = T __attribute__((ext_vector_type(4)));
SP_SIMD_VECTORS(signed char, char)
SP_SIMD_VECTORS(unsigned char, uchar)
SP_SIMD_VECTORS(short, short)
SP_SIMD_VECTORS(unsigned short, ushort)
SP_SIMD_VECTORS(int, int)
SP_SIMD_VECTORS(unsigned int, uint)
SP_SIMD_VECTORS(long, long)
SP_SIMD_VECTORS(unsigned long, ulong)
SP_SIMD_VECTORS(_Float16, half)
SP_SIMD_VECTORS(float, float)
#undef SP_SIMD_VECTORS

#endif
