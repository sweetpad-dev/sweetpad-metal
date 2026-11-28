#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import "AAPLShaderTypes.h"

static void check(BOOL condition, NSString *message) {
    if (!condition) @throw [NSException exceptionWithName:@"MetalAdoption" reason:message userInfo:nil];
}

int main(int argc, const char **argv) {
    @autoreleasepool { @try {
        check(argc == 3, @"usage: Adoption file.metallib frame.rgba");
        id<MTLDevice> gpu = MTLCreateSystemDefaultDevice();
        NSError *error = nil;
        id<MTLLibrary> lib = [gpu newLibraryWithURL:[NSURL fileURLWithPath:@(argv[1])] error:&error];
        check(lib != nil, error.description);
        MTLRenderPipelineDescriptor *desc = [MTLRenderPipelineDescriptor new];
        desc.vertexFunction = [lib newFunctionWithName:@"vertexShader"];
        desc.fragmentFunction = [lib newFunctionWithName:@"fragmentShader"];
        desc.colorAttachments[0].pixelFormat = MTLPixelFormatRGBA8Unorm;
        MTLRenderPipelineReflection *reflection = nil;
        id<MTLRenderPipelineState> state = [gpu newRenderPipelineStateWithDescriptor:desc
            options:MTLPipelineOptionBindingInfo | MTLPipelineOptionBufferTypeInfo reflection:&reflection error:&error];
        check(state != nil, error.description);
        NSMutableDictionary *bindings = [NSMutableDictionary new];
        for (id<MTLBinding> binding in reflection.vertexBindings) {
            if (binding.type == MTLBindingTypeBuffer) {
                id<MTLBufferBinding> b = (id<MTLBufferBinding>)binding;
                bindings[b.name] = @[@(b.index), @(b.bufferDataSize), @(b.bufferAlignment), @(b.access)];
            }
        }

        MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
            width:32 height:32 mipmapped:NO];
        td.storageMode = MTLStorageModeShared;
        td.usage = MTLTextureUsageRenderTarget;
        id<MTLTexture> target = [gpu newTextureWithDescriptor:td];
        MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor renderPassDescriptor];
        pass.colorAttachments[0].texture = target;
        pass.colorAttachments[0].loadAction = MTLLoadActionClear;
        pass.colorAttachments[0].storeAction = MTLStoreActionStore;
        pass.colorAttachments[0].clearColor = MTLClearColorMake(0,0,0,1);
        const AAPLVertex vertices[] = {{{-12,-12},{1,0,0,1}}, {{12,-12},{0,1,0,1}}, {{-12,12},{0,0,1,1}}};
        const vector_uint2 viewport = {32,32};
        id<MTLCommandQueue> queue = [gpu newCommandQueue];
        id<MTLCommandBuffer> cmd = [queue commandBuffer];
        id<MTLRenderCommandEncoder> enc = [cmd renderCommandEncoderWithDescriptor:pass];
        [enc setRenderPipelineState:state];
        [enc setVertexBytes:vertices length:sizeof(vertices) atIndex:AAPLVertexInputIndexVertices];
        [enc setVertexBytes:&viewport length:sizeof(viewport) atIndex:AAPLVertexInputIndexViewportSize];
        [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
        [enc endEncoding];
        [cmd commit];
        [cmd waitUntilCompleted];
        check(cmd.status == MTLCommandBufferStatusCompleted, cmd.error.description);
        uint8_t bytes[32][32][4];
        [target getBytes:bytes bytesPerRow:128 fromRegion:MTLRegionMake2D(0,0,32,32) mipmapLevel:0];
        check(bytes[0][0][0] == 0 && bytes[0][0][3] == 255, @"incorrect clear");
        const uint8_t *sample = bytes[20][8];
        check(abs(sample[0]-128) <= 1 && abs(sample[1]-48) <= 1 && abs(sample[2]-80) <= 1 && sample[3] == 255,
              @"triangle did not produce the expected interpolated interior color");
        check([[NSData dataWithBytes:bytes length:sizeof(bytes)] writeToFile:@(argv[2]) atomically:YES], @"write framebuffer");
        NSDictionary *report = @{@"gpu":gpu.name, @"functions":[lib.functionNames sortedArrayUsingSelector:@selector(compare:)],
            @"vertexBuffers":bindings};
        NSData *json = [NSJSONSerialization dataWithJSONObject:report options:0 error:&error];
        check(json != nil, error.description);
        fwrite(json.bytes, 1, json.length, stdout);
        return 0;
    } @catch (NSException *exception) { fprintf(stderr, "%s\n", exception.reason.UTF8String); return 1; } }
}
