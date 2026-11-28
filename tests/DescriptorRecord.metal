#include <metal_stdlib>
using namespace metal;
template<class T> struct Descriptor { T item; };
template<class T> struct Sized;
template<class T> struct Sized<device T*> { device T* data; int length; int padding; };
struct Value { float4 value; };
struct Set { constant Value* in [[id(0)]]; Descriptor<device Value*> pointers [[id(2)]][2]; Sized<device Value*> result [[id(6)]]; };
kernel void testDescriptors(constant Set& set [[buffer(0)]]) {
    set.result.data[0].value = set.in->value + set.pointers[1].item->value + float(set.result.length);
}
