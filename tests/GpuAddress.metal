#include <metal_stdlib>
using namespace metal;

struct Node { uint value; device Node *next; };
struct Root { uint bias; device Node *head; };
kernel void walk(constant Root &root [[buffer(0)]], device uint *result [[buffer(1)]]) {
    result[0] = root.bias + root.head->value;
    result[1] = root.head->next->value;
    root.head->next->value += root.bias;
}
