#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <TargetConditionals.h>

// Each invocation tests one stage. Its companion stages and observers come from Xcode.
static id<MTLDevice> gpu;
static id<MTLCommandQueue> queue;
static id<MTLLibrary> candidate, consumer;
static NSString *controlDir, *version, *kind;

static void require(BOOL ok, NSString *message) {
    if (!ok) @throw [NSException exceptionWithName:@"MetalProbe" reason:message userInfo:nil];
}
static id<MTLLibrary> load(NSString *path) {
    NSError *err = nil;
    id<MTLLibrary> lib = [gpu newLibraryWithURL:[NSURL fileURLWithPath:path] error:&err];
    require(lib != nil, [NSString stringWithFormat:@"load %@: %@", path, err]);
    return lib;
}
static id<MTLFunction> function(id<MTLLibrary> lib, NSString *name) {
    id<MTLFunction> fn = [lib newFunctionWithName:name];
    require(fn != nil, [@"missing function " stringByAppendingString:name]);
    return fn;
}
static id<MTLFunction> stage(NSString *which, NSString *name) {
    if ([kind isEqual:which]) return function(candidate, name);
    NSString *file = [NSString stringWithFormat:@"%@-%@.metallib", version, which];
    return function(load([controlDir stringByAppendingPathComponent:file]), name);
}
static id<MTLComputePipelineState> computePipeline(id<MTLFunction> main, id<MTLFunction> callback) {
    MTLComputePipelineDescriptor *desc = [MTLComputePipelineDescriptor new];
    desc.computeFunction = main;
    if (callback) {
        MTLLinkedFunctions *linked = [MTLLinkedFunctions new];
        linked.functions = @[callback];
        desc.linkedFunctions = linked;
    }
    NSError *error = nil;
    id<MTLComputePipelineState> pipeline = [gpu newComputePipelineStateWithDescriptor:desc
        options:MTLPipelineOptionNone reflection:nil error:&error];
    require(pipeline != nil, error.description);
    return pipeline;
}
static void finish(id<MTLCommandBuffer> cmd) {
    [cmd commit];
    [cmd waitUntilCompleted];
    require(cmd.status == MTLCommandBufferStatusCompleted, cmd.error.description);
}
static id<MTLBuffer> words(const uint32_t *data, NSUInteger count) {
    return [gpu newBufferWithBytes:data length:count * sizeof(uint32_t) options:MTLResourceStorageModeShared];
}
static NSArray *readWords(id<MTLBuffer> buf, NSUInteger count) {
    NSMutableArray *values = [NSMutableArray new];
    for (NSUInteger i = 0; i < count; i++) [values addObject:@(((uint32_t *)buf.contents)[i])];
    return values;
}
static id<MTLFunction> stitched(void) {
    id<MTLFunction> add = function(candidate, @"addFive");
    MTLFunctionStitchingInputNode *input = [[MTLFunctionStitchingInputNode alloc] initWithArgumentIndex:0];
    MTLFunctionStitchingFunctionNode *one = [[MTLFunctionStitchingFunctionNode alloc]
        initWithName:add.name arguments:@[input] controlDependencies:@[]];
    MTLFunctionStitchingFunctionNode *two = [[MTLFunctionStitchingFunctionNode alloc]
        initWithName:add.name arguments:@[one] controlDependencies:@[]];
    MTLFunctionStitchingGraph *graph = [[MTLFunctionStitchingGraph alloc]
        initWithFunctionName:@"twiceComposed" nodes:@[one, two] outputNode:two attributes:@[]];
    MTLStitchedLibraryDescriptor *desc = [MTLStitchedLibraryDescriptor new];
    desc.functions = @[add];
    desc.functionGraphs = @[graph];
    NSError *error = nil;
    id<MTLLibrary> lib = [gpu newLibraryWithStitchedDescriptor:desc error:&error];
    require(lib != nil, error.description);
    return function(lib, @"twiceComposed");
}
static NSArray *arithmetic(void) {
    uint32_t input[] = {0, 1, 7, 19};
    id<MTLBuffer> data = words(input, 4);
    BOOL language = [kind isEqual:@"language"];
    BOOL direct = language || [kind isEqual:@"compute"];
    id<MTLFunction> callback = direct ? nil :
        ([kind isEqual:@"visible"] ? function(candidate, @"twice") : stitched());
    id<MTLComputePipelineState> pipe = computePipeline(
        direct ? function(candidate, language ? @"language" : @"increment") : function(consumer, @"apply"), callback);
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:pipe];
    if (callback) {
        MTLVisibleFunctionTableDescriptor *desc = [MTLVisibleFunctionTableDescriptor new];
        desc.functionCount = 1;
        id<MTLVisibleFunctionTable> table = [pipe newVisibleFunctionTableWithDescriptor:desc];
        [table setFunction:[pipe functionHandleWithFunction:callback] atIndex:0];
        [enc setVisibleFunctionTable:table atBufferIndex:0];
    }
    [enc setBuffer:data offset:0 atIndex:direct ? 0 : 1];
    [enc dispatchThreads:MTLSizeMake(4, 1, 1) threadsPerThreadgroup:MTLSizeMake(4, 1, 1)];
    [enc endEncoding];
    finish(cmd);
    return readWords(data, 4);
}
static NSArray *groupNeighbors(void) {
    uint32_t initial[] = {99,99,99,99,99,99,99,99,777};
    id<MTLBuffer> data = words(initial, 9);
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, @"neighbors"), nil)];
    [enc setBuffer:data offset:0 atIndex:1];
    [enc dispatchThreadgroups:MTLSizeMake(2,1,1) threadsPerThreadgroup:MTLSizeMake(4,1,1)];
    [enc endEncoding];
    finish(cmd);
    return readWords(data, 9);
}

static void dispatchLanes(id<MTLComputePipelineState> pipeline, NSArray<id<MTLBuffer>> *buffers, unsigned count) {
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:pipeline];
    for (NSUInteger i=0; i<buffers.count; ++i) [enc setBuffer:buffers[i] offset:0 atIndex:i];
    [enc dispatchThreads:MTLSizeMake(count,1,1) threadsPerThreadgroup:MTLSizeMake(count,1,1)];
    [enc endEncoding];
    finish(cmd);
}

static NSArray *subgroupVotes(void) {
    id<MTLComputePipelineState> pipeline = computePipeline(function(candidate, @"votes"), nil);
    require(pipeline.threadExecutionWidth >= 8, @"subgroup probe needs eight active lanes");
    const uint32_t patterns[][8] = {{0}, {1,2,3,4,5,6,7,8}, {0,0,0,0,3,0,5,7}, {3,5,1,7,0,2,0,8}};
    NSMutableArray *result = [NSMutableArray new];
    for (unsigned k=0; k<4; ++k) {
        uint32_t init[49];
        for (unsigned i=0; i<49; ++i) init[i] = 777;
        id<MTLBuffer> output = words(init,49);
        const uint32_t *input = patterns[k];
        dispatchLanes(pipeline,@[words(input,8),output],8);
        unsigned mask = 0;
        for (unsigned i=0; i<8; ++i) if (input[i]) mask |= 1u << i;
        uint32_t *actual = output.contents;
        for (unsigned i=0; i<8; ++i) {
            unsigned quad = (mask >> (i & ~3u)) & 15;
            uint32_t expected[] = {(mask == 255) + 2*(mask != 0) + 4*(quad == 15) + 8*(quad != 0), mask,
                input[i ^ 1], input[0]+input[2], __builtin_popcount(input[i] & ((1u<<i)-1)),
                (uint32_t)pipeline.threadExecutionWidth};
            for (unsigned j=0; j<6; ++j)
                require(actual[6*i+j] == expected[j], [NSString stringWithFormat:@"pattern %u, lane %u, component %u: %u != %u",
                    k,i,j,actual[6*i+j],expected[j]]);
        }
        [result addObject:@(actual[1])];
        [result addObject:@(actual[48])];
    }
    return result;
}

static NSArray *khronosGroupCompute(void) {
    id<MTLComputePipelineState> pipeline = computePipeline(function(candidate,@"main0"),nil);
    if ([kind hasSuffix:@"shuffle"]) {
        uint8_t input[580];
        for (unsigned i=0; i<sizeof(input); ++i) input[i]=(i*53 + i/17 + 31) % 251;
        // Keep half payloads finite so that every component has a defined bitwise result.
        for (unsigned i=136; i<224; i+=2) ((uint8_t *)input)[i+1] = 0x38 | (i % 4);
        id<MTLBuffer> storage = [gpu newBufferWithBytes:input length:sizeof(input) options:MTLResourceStorageModeShared];
        dispatchLanes(pipeline,@[storage],4);
        const unsigned fields[][3] = {{0,1,1},{4,2,2},{12,4,3},{28,4,4},{44,2,2},{52,4,4},{72,8,6},{104,8,8},
            {136,2,2},{144,4,4},{160,8,6},{192,8,8},{224,8,8},{256,16,16},{320,32,24},{448,32,32}};
        unsigned bytes = 0;
        const uint8_t *actual = storage.contents;
        for (unsigned f=0; f<16; ++f) {
            unsigned offset=fields[f][0], stride=fields[f][1], used=fields[f][2];
            for (unsigned lane=0; lane<4; ++lane) {
                require(memcmp(actual+offset+lane*stride,input+offset+(lane^1)*stride,used)==0,
                        [NSString stringWithFormat:@"shuffle field %u, lane %u",f,lane]);
                bytes+=used;
            }
        }
        require(memcmp(actual+576,input+576,4)==0,@"shuffle wrote past the SSBO");
        return @[@(bytes),@4];
    }
    // Both original shaders declare a one-element input array.
    NSMutableArray *result = [NSMutableArray new];
    for (unsigned trial=0; trial<2; ++trial) {
        const uint32_t initial[] = {trial ? 0x40a00000u : 0xbf800000u,777};
        const uint32_t guard[] = {999,777};
        id<MTLBuffer> input = words(initial,2), output = words(guard,2);
        BOOL ballot = [kind hasSuffix:@"ballot"];
        dispatchLanes(pipeline,ballot ? @[input,output] : @[input],1);
        [result addObjectsFromArray:readWords(ballot ? output : input,2)];
    }
    return result;
}
static id<MTLBuffer> addressTable(NSArray<id<MTLBuffer>> *resources) {
    id<MTLBuffer> table = [gpu newBufferWithLength:8*resources.count options:MTLResourceStorageModeShared];
    uint64_t *addresses = table.contents;
    for (NSUInteger i=0; i<resources.count; ++i) addresses[i] = resources[i].gpuAddress;
    return table;
}

static void dispatchAddresses(NSString *name, NSArray<id<MTLBuffer>> *bound,
        NSArray<id<MTLResource>> *read, NSArray<id<MTLResource>> *write, id<MTLTexture> image, unsigned lanes) {
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate,name),nil)];
    for (NSUInteger i=0; i<bound.count; ++i) [enc setBuffer:bound[i] offset:0 atIndex:i];
    for (id<MTLResource> r in read) [enc useResource:r usage:MTLResourceUsageRead];
    for (id<MTLResource> r in write) [enc useResource:r usage:MTLResourceUsageRead|MTLResourceUsageWrite];
    if (image) [enc setTexture:image atIndex:0];
    [enc dispatchThreads:MTLSizeMake(lanes,1,1) threadsPerThreadgroup:MTLSizeMake(lanes,1,1)];
    [enc endEncoding];
    finish(cmd);
}

static NSArray *linkedAddresses(void) {
    const uint32_t fill[] = {0,777,0,0};
    id<MTLBuffer> first=words(fill,4), second=words(fill,4), root=words(fill,4), out=words(fill,4);
    ((uint32_t *)first.contents)[0]=11;
    ((uint32_t *)second.contents)[0]=31;
    ((uint32_t *)root.contents)[0]=3;
    ((uint64_t *)first.contents)[1]=second.gpuAddress;
    ((uint64_t *)root.contents)[1]=first.gpuAddress;
    dispatchAddresses(@"walk",@[root,out],@[first],@[second],nil,1);
    return @[@(((uint32_t *)out.contents)[0]),@(((uint32_t *)out.contents)[1]),
             @(((uint32_t *)second.contents)[0]),@(((uint32_t *)second.contents)[1])];
}

static NSArray *khronosAddressTable(void) {
    const uint32_t data[] = {0x40400000,0x40e00000,777}, other[] = {0x3f800000,0x40000000,777};
    const uint32_t guard[] = {0,777};
    id<MTLBuffer> target=words(data,3), alternate=words(other,3), out=words(guard,2);
    BOOL array=[kind hasSuffix:@"array"];
    id<MTLBuffer> table=addressTable(array ? @[alternate,alternate,target,alternate] : @[target]);
    dispatchAddresses(@"main0",@[addressTable(@[table,out])],@[table,target,alternate],@[out],nil,1);
    return readWords(out,2);
}

static NSArray *khronosAddressPosition(void) {
    const uint32_t init[] = {0,0,777,0};
    id<MTLBuffer> position=words(init,4), references=addressTable(@[position]), registers=words(init,4);
    ((uint64_t *)registers.contents)[0]=references.gpuAddress;
    ((float *)registers.contents)[2]=0.25f;
    dispatchAddresses(@"main0",@[registers],@[references],@[position],nil,1);
    return readWords(position,3);
}

static NSArray *khronosAddressRecursive(void) {
    NSMutableArray<id<MTLBuffer>> *nodes = [NSMutableArray new];
    for (unsigned j=0; j<4; ++j) {
        id<MTLBuffer> node=[gpu newBufferWithLength:128 options:MTLResourceStorageModeShared];
        memset(node.contents,0,128);
        const int base=j*3;
        int32_t *i=node.contents;
        i[0]=base; i[4]=base+1; i[8]=base+2;
        float *f=node.contents;
        f[24]=base+3; f[25]=base+4; f[28]=base+5; f[29]=base+6;
        [nodes addObject:node];
    }
    uint64_t *addresses=nodes[0].contents;
    addresses[6]=nodes[1].gpuAddress;
    addresses[8]=nodes[2].gpuAddress;
    addresses[10]=nodes[3].gpuAddress;
    uint32_t indices[32]={0,1};
    MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA32Uint
        width:1 height:1 mipmapped:NO];
    td.usage=MTLTextureUsageShaderWrite;
    td.storageMode=MTLStorageModeShared;
    id<MTLTexture> image=[gpu newTextureWithDescriptor:td];
    NSMutableArray *result=[NSMutableArray new];
    for (unsigned trial=0; trial<2; ++trial) {
        if (trial) ((int32_t *)nodes[3].contents)[8]++;
        dispatchAddresses(@"main0",@[nodes[0],words(indices,32)],@[nodes[1],nodes[2],nodes[3]],@[],image,1);
        uint32_t pixel[4];
        [image getBytes:pixel bytesPerRow:16 fromRegion:MTLRegionMake2D(0,0,1,1) mipmapLevel:0];
        for (unsigned i=0; i<4; ++i) [result addObject:@(pixel[i])];
    }
    return result;
}

static NSArray *khronosAddressVertex(void) {
    const uint32_t origin[]={0,0,777};
    id<MTLBuffer> position=words(origin,3), refs=addressTable(@[position]);
    id<MTLBuffer> registers=[gpu newBufferWithLength:80 options:MTLResourceStorageModeShared];
    memset(registers.contents,0,80);
    float *matrix=registers.contents;
    for (unsigned k=0; k<4; ++k) matrix[k*5]=1;
    matrix[12]=10.625f; matrix[13]=10.375f;
    ((uint64_t *)registers.contents)[8]=refs.gpuAddress;
    MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
        width:8 height:8 mipmapped:NO];
    td.usage=MTLTextureUsageRenderTarget; td.storageMode=MTLStorageModeShared;
    id<MTLTexture> target=[gpu newTextureWithDescriptor:td];
    MTLRenderPipelineDescriptor *pd=[MTLRenderPipelineDescriptor new];
    pd.vertexFunction=function(candidate,@"main0");
    pd.fragmentFunction=function(consumer,@"addressColor");
    pd.inputPrimitiveTopology=MTLPrimitiveTopologyClassPoint;
    pd.colorAttachments[0].pixelFormat=td.pixelFormat;
    NSError *error=nil;
    id<MTLRenderPipelineState> pipeline=[gpu newRenderPipelineStateWithDescriptor:pd error:&error];
    require(pipeline!=nil,error.description);
    MTLRenderPassDescriptor *pass=[MTLRenderPassDescriptor renderPassDescriptor];
    pass.colorAttachments[0].texture=target; pass.colorAttachments[0].loadAction=MTLLoadActionClear;
    pass.colorAttachments[0].clearColor=MTLClearColorMake(0,0,0,0);
    pass.colorAttachments[0].storeAction=MTLStoreActionStore;
    id<MTLCommandBuffer> cmd=[queue commandBuffer];
    id<MTLRenderCommandEncoder> enc=[cmd renderCommandEncoderWithDescriptor:pass];
    [enc setRenderPipelineState:pipeline]; [enc setVertexBuffer:registers offset:0 atIndex:0];
    [enc useResource:position usage:MTLResourceUsageRead stages:MTLRenderStageVertex];
    [enc useResource:refs usage:MTLResourceUsageRead stages:MTLRenderStageVertex];
    // The fixture declares positions[1]. Vertex zero is the entire defined range.
    [enc drawPrimitives:MTLPrimitiveTypePoint vertexStart:0 vertexCount:1];
    [enc endEncoding]; finish(cmd);
    uint8_t pixels[8*8*4];
    [target getBytes:pixels bytesPerRow:32 fromRegion:MTLRegionMake2D(0,0,8,8) mipmapLevel:0];
    NSMutableArray *result=[NSMutableArray new];
    for(unsigned i=0; i<64; ++i) if (pixels[4*i+3]) {
        [result addObject:@(i)];
        for(unsigned c=0; c<4; ++c) [result addObject:@(pixels[4*i+c])];
    }
    return result;
}

static NSArray *descriptorRecord(void) {
    float a[]={1,2,3,4}, b[]={10,20,30,40}, unused[]={90,90,90,90};
    id<MTLBuffer> left=[gpu newBufferWithBytes:a length:sizeof(a) options:MTLResourceStorageModeShared];
    id<MTLBuffer> right=[gpu newBufferWithBytes:b length:sizeof(b) options:MTLResourceStorageModeShared];
    id<MTLBuffer> other=[gpu newBufferWithBytes:unused length:sizeof(unused) options:MTLResourceStorageModeShared];
    uint32_t initial[]={0,0,0,0,777};
    id<MTLBuffer> out=words(initial,5);
    uint64_t packed[]={left.gpuAddress,other.gpuAddress,right.gpuAddress,out.gpuAddress,3};
    id<MTLBuffer> set=[gpu newBufferWithBytes:packed length:sizeof(packed) options:MTLResourceStorageModeShared];
    dispatchAddresses(@"testDescriptors",@[set],@[left,right,other],@[out],nil,1);
    const float *result=out.contents;
    return @[@(result[0]),@(result[1]),@(result[2]),@(result[3]),@(((uint32_t*)out.contents)[4])];
}

static NSArray *khronosBufferDescriptors(void) {
    const uint32_t guard[]={0,0,0,0,777};
    const float last[]={31,42,53,64};
    id<MTLBuffer> out=words(guard,5);
    id<MTLBuffer> ubo=[gpu newBufferWithLength:16384 options:MTLResourceStorageModeShared];
    id<MTLBuffer> input=[gpu newBufferWithLength:16384 options:MTLResourceStorageModeShared];
    id<MTLBuffer> vs=[gpu newBufferWithLength:16 options:MTLResourceStorageModeShared];
    id<MTLBuffer> ws=[gpu newBufferWithBytes:last length:sizeof(last) options:MTLResourceStorageModeShared];
    for (unsigned i=0; i<4; ++i) {
        ((float *)ubo.contents)[i]=i+1;
        ((float *)input.contents)[i]=i+10;
        ((float *)vs.contents)[i]=i+20;
    }
    uint64_t packed[]={input.gpuAddress,ws.gpuAddress,16};
    id<MTLBuffer> set1=[gpu newBufferWithBytes:packed length:sizeof(packed) options:MTLResourceStorageModeShared];
    dispatchAddresses(@"main0",@[addressTable(@[out,ubo,vs]),set1],@[ubo,vs,input,ws],@[out],nil,1);
    const float *result=out.contents;
    return @[@(result[0]),@(result[1]),@(result[2]),@(result[3]),@(((uint32_t*)out.contents)[4])];
}

static NSArray *inlineDescriptors(void) {
    const uint32_t barData[]={4,6}, guard[]={0,0,777};
    id<MTLBuffer> bar=words(barData,2);
    id<MTLBuffer> set=[gpu newBufferWithLength:104 options:MTLResourceStorageModeShared];
    memset(set.contents,0,104);
    ((uint64_t *)set.contents)[0]=bar.gpuAddress;
    ((uint32_t *)set.contents)[2]=3; ((uint32_t *)set.contents)[3]=5;
    NSArray *outputs=@[words(guard,3),words(guard,3),words(guard,3)];
    dispatchAddresses(@"main0",@[set,addressTable(outputs)],@[bar],outputs,nil,3);
    NSMutableArray *result=[NSMutableArray new];
    for (id<MTLBuffer> output in outputs) [result addObjectsFromArray:readWords(output,3)];
    return result;
}

static NSArray *textureDescriptors(void) {
    const uint32_t guard[]={0,0,0,0,777};
    id<MTLBuffer> output=words(guard,5);
    MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA32Float
        width:1 height:1 mipmapped:NO];
    td.storageMode=MTLStorageModeShared; td.usage=MTLTextureUsageShaderRead;
    id<MTLTexture> first=[gpu newTextureWithDescriptor:td], second=[gpu newTextureWithDescriptor:td];
    const float a[]={1,2,3,4}, b[]={7,11,13,17};
    [first replaceRegion:MTLRegionMake2D(0,0,1,1) mipmapLevel:0 withBytes:a bytesPerRow:16];
    [second replaceRegion:MTLRegionMake2D(0,0,1,1) mipmapLevel:0 withBytes:b bytesPerRow:16];
    MTLSamplerDescriptor *sd=[MTLSamplerDescriptor new]; sd.supportArgumentBuffers=YES;
    id<MTLSamplerState> sampler=[gpu newSamplerStateWithDescriptor:sd];
    id<MTLFunction> fn=function(candidate,@"main0");
    id<MTLArgumentEncoder> images=[fn newArgumentEncoderWithBufferIndex:0], samplers=[fn newArgumentEncoderWithBufferIndex:1];
    id<MTLBuffer> imageSet=[gpu newBufferWithLength:images.encodedLength options:MTLResourceStorageModeShared];
    id<MTLBuffer> samplerSet=[gpu newBufferWithLength:samplers.encodedLength options:MTLResourceStorageModeShared];
    [images setArgumentBuffer:imageSet offset:0]; [images setBuffer:output offset:0 atIndex:0];
    [images setTexture:first atIndex:1]; [images setTexture:second atIndex:2];
    [samplers setArgumentBuffer:samplerSet offset:0]; [samplers setSamplerState:sampler atIndex:0];
    [samplers setSamplerState:sampler atIndex:1];
    dispatchAddresses(@"main0",@[imageSet,samplerSet],@[first,second],@[output],nil,1);
    float *values=output.contents;
    return @[@(values[0]),@(values[1]),@(values[2]),@(values[3]),@(((uint32_t *)output.contents)[4])];
}

static NSArray *addressMatrixVertex(void) {
    float block[144]={2,0,0,0,6,5,0,0,-6,5};
    float positions[][4]={{-1,-1,0,1},{3,-1,0,1},{-1,3,0,1}};
    MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
        width:1 height:1 mipmapped:NO];
    td.usage=MTLTextureUsageRenderTarget; td.storageMode=MTLStorageModeShared;
    id<MTLTexture> target=[gpu newTextureWithDescriptor:td];
    MTLRenderPipelineDescriptor *pd=[MTLRenderPipelineDescriptor new];
    pd.vertexFunction=function(candidate,@"main0"); pd.fragmentFunction=function(consumer,@"addressScalarColor");
    pd.colorAttachments[0].pixelFormat=td.pixelFormat;
    MTLVertexDescriptor *vd=[MTLVertexDescriptor vertexDescriptor];
    vd.attributes[0].format=MTLVertexFormatFloat4; vd.attributes[0].bufferIndex=3;
    vd.layouts[3].stride=16; pd.vertexDescriptor=vd;
    NSError *error=nil;
    id<MTLRenderPipelineState> pipeline=[gpu newRenderPipelineStateWithDescriptor:pd error:&error];
    require(pipeline!=nil,error.description);
    NSMutableArray *values=[NSMutableArray new];
    for(unsigned trial=0; trial<2; ++trial) {
        MTLRenderPassDescriptor *pass=[MTLRenderPassDescriptor renderPassDescriptor];
        pass.colorAttachments[0].texture=target; pass.colorAttachments[0].loadAction=MTLLoadActionClear;
        pass.colorAttachments[0].clearColor=MTLClearColorMake(0,1,0,0); pass.colorAttachments[0].storeAction=MTLStoreActionStore;
        id<MTLCommandBuffer> cmd=[queue commandBuffer];
        id<MTLRenderCommandEncoder> enc=[cmd renderCommandEncoderWithDescriptor:pass];
        [enc setRenderPipelineState:pipeline]; [enc setVertexBytes:block length:sizeof(block) atIndex:0];
        [enc setVertexBytes:positions length:sizeof(positions) atIndex:3];
        [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3]; [enc endEncoding]; finish(cmd);
        uint8_t rgba[4];
        [target getBytes:rgba bytesPerRow:4 fromRegion:MTLRegionMake2D(0,0,1,1) mipmapLevel:0];
        for(unsigned k=0; k<4; ++k) [values addObject:@(rgba[k])];
        block[4]+=4;
    }
    return values;
}

static NSArray *khronosCompute(void) {
    uint32_t input[] = {3, 8, 15, 24, 0, 1, 2, 3};
    uint32_t initial[] = {99,99,99,99,99,99,99,99};
    id<MTLBuffer> in = words(input, 8), out = words(initial, 8);
    id<MTLComputePipelineState> pipe = computePipeline(function(candidate, @"main0"), nil);
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:pipe];
    [enc setBuffer:in offset:0 atIndex:0];
    [enc setBuffer:out offset:0 atIndex:1];
    [enc dispatchThreads:MTLSizeMake(1, 1, 1) threadsPerThreadgroup:MTLSizeMake(1, 1, 1)];
    [enc endEncoding];
    finish(cmd);
    return readWords(out, 8);
}
static NSArray *untyped(void) {
    uint32_t input[] = {1, 4, 11, 41};
    uint32_t offsets[] = {1, 2, 3, 4};
    uint32_t guard[] = {999, 0, 0, 0, 0, 777};
    id<MTLBuffer> src = words(input, 4), dst = words(guard, 6);
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, @"copy_word"), nil)];
    [enc setBuffer:src offset:0 atIndex:2];
    [enc setBuffer:dst offset:0 atIndex:4];
    [enc setBuffer:words(offsets, 4) offset:0 atIndex:7];
    [enc dispatchThreads:MTLSizeMake(4, 1, 1) threadsPerThreadgroup:MTLSizeMake(4, 1, 1)];
    [enc endEncoding];
    finish(cmd);
    return readWords(dst, 6);
}
static NSArray *inactive(void) {
    uint32_t guard[] = {999, 777};
    id<MTLBuffer> dst = words(guard, 2);
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
        width:13 height:5 mipmapped:NO];
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, @"inactive"), nil)];
    [enc setBuffer:dst offset:0 atIndex:0];
    [enc setTexture:[gpu newTextureWithDescriptor:td] atIndex:3];
    [enc dispatchThreads:MTLSizeMake(1, 1, 1) threadsPerThreadgroup:MTLSizeMake(1, 1, 1)];
    [enc endEncoding];
    finish(cmd);
    return readWords(dst, 2);
}
static NSArray *textureAtomics(void) {
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatR32Uint
        width:2 height:1 mipmapped:NO];
    d.storageMode = MTLStorageModeShared;
    d.usage = MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite | MTLTextureUsageShaderAtomic;
    id<MTLTexture> tex = [gpu newTextureWithDescriptor:d];
    d.pixelFormat = MTLPixelFormatR32Sint;
    d.textureType = MTLTextureType2DArray;
    d.arrayLength = 2;
    id<MTLTexture> layers = [gpu newTextureWithDescriptor:d];
    require(tex && layers, @"integer textures with atomic access required");
    MTLRegion region = MTLRegionMake2D(0, 0, 2, 1);
    uint32_t pixels[3][2] = {{17, 5}, {18, 21}, {19, 6}};
    for (NSUInteger i = 0; i < 3; ++i) {
        [i ? layers : tex replaceRegion:region mipmapLevel:0 slice:i ? i - 1 : 0
            withBytes:pixels[i] bytesPerRow:8 bytesPerImage:8];
    }
    uint32_t initial[] = {0, 0, 0, 0, 0, 0, 0, 777};
    id<MTLBuffer> out = words(initial, 8);
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, @"updateTexels"), nil)];
    [enc setTexture:tex atIndex:2];
    [enc setTexture:layers atIndex:3];
    [enc setBuffer:out offset:0 atIndex:4];
    [enc dispatchThreads:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];
    [enc endEncoding];
    finish(cmd);
    NSMutableArray *values = [readWords(out, 8) mutableCopy];
    for (NSUInteger i = 0; i < 3; ++i) {
        uint32_t pixel = 0;
        [i ? layers : tex getBytes:&pixel bytesPerRow:4 bytesPerImage:4 fromRegion:MTLRegionMake2D(1, 0, 1, 1)
            mipmapLevel:0 slice:i == 1 ? 1 : 0];
        [values addObject:@(pixel)];
    }
    return values;
}

static id<MTLTexture> cubeTexture(NSUInteger width, NSUInteger cubes, NSUInteger levels, MTLTextureUsage usage) {
    MTLTextureDescriptor *d = [MTLTextureDescriptor textureCubeDescriptorWithPixelFormat:MTLPixelFormatR8Unorm
        size:width mipmapped:levels > 1];
    if (cubes > 1) d.textureType = MTLTextureTypeCubeArray;
    d.arrayLength = cubes;
    d.mipmapLevelCount = levels;
    d.storageMode = MTLStorageModeShared;
    d.usage = usage;
    return [gpu newTextureWithDescriptor:d];
}

static NSArray *khronosCubeCopy(void) {
    id<MTLTexture> src = cubeTexture(16, 2, 1, MTLTextureUsageShaderRead);
    id<MTLTexture> dst = cubeTexture(16, 2, 1, MTLTextureUsageShaderWrite);
    uint8_t bytes[256];
    MTLRegion region = MTLRegionMake2D(0,0,16,16);
    for (unsigned slice=0; slice<12; ++slice) {
        for (unsigned i=0; i<256; ++i) bytes[i] = (uint8_t)(13*slice + i);
        [src replaceRegion:region mipmapLevel:0 slice:slice withBytes:bytes bytesPerRow:16 bytesPerImage:256];
        memset(bytes, 71, sizeof(bytes));
        [dst replaceRegion:region mipmapLevel:0 slice:slice withBytes:bytes bytesPerRow:16 bytesPerImage:256];
    }
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, @"main0"), nil)];
    [enc setTexture:src atIndex:0];
    [enc setTexture:dst atIndex:1];
    [enc dispatchThreads:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];
    [enc endEncoding];
    finish(cmd);
    unsigned changed = 0;
    uint8_t copied = 0;
    for (unsigned slice=0; slice<12; ++slice) {
        [dst getBytes:bytes bytesPerRow:16 bytesPerImage:256 fromRegion:region mipmapLevel:0 slice:slice];
        for (unsigned i=0; i<256; ++i) {
            if (slice == 11 && i == 7*16+9) copied = bytes[i];
            else require(bytes[i] == 71, @"cube write changed a different texel or face");
            changed += bytes[i] != 71;
        }
    }
    return @[@(changed), @(copied), @(12*256-1)];
}

static NSArray *khronosTextureBuffer(void) {
    const MTLPixelFormat format = MTLPixelFormatRGBA8Unorm;
    NSUInteger size = MAX(256u, [gpu minimumTextureBufferAlignmentForPixelFormat:format]);
    MTLTextureDescriptor *td = [MTLTextureDescriptor textureBufferDescriptorWithPixelFormat:format width:size/4
        resourceOptions:MTLResourceStorageModeShared usage:MTLTextureUsageShaderRead];
    id<MTLBuffer> src = [gpu newBufferWithLength:size options:MTLResourceStorageModeShared];
    id<MTLBuffer> dst = [gpu newBufferWithLength:size options:MTLResourceStorageModeShared];
    const uint8_t rgba[] = {11,53,129,255};
    memset(src.contents, 31, size);
    memcpy(src.contents, rgba, 4);
    memset(dst.contents, 90, size);
    id<MTLTexture> input = [src newTextureWithDescriptor:td offset:0 bytesPerRow:size];
    td.usage = MTLTextureUsageShaderWrite;
    id<MTLTexture> output = [dst newTextureWithDescriptor:td offset:0 bytesPerRow:size];
    td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format width:4 height:1 mipmapped:NO];
    td.usage = MTLTextureUsageRenderTarget;
    td.storageMode = MTLStorageModeShared;
    id<MTLTexture> image = [gpu newTextureWithDescriptor:td];
    require(input && output && image, @"texture buffer or render target allocation failed");
    MTLRenderPipelineDescriptor *rd = [MTLRenderPipelineDescriptor new];
    rd.vertexFunction = function(consumer, @"khronosVertices");
    rd.fragmentFunction = function(candidate, @"main0");
    rd.colorAttachments[0].pixelFormat = format;
    NSError *error = nil;
    id<MTLRenderPipelineState> pipeline = [gpu newRenderPipelineStateWithDescriptor:rd error:&error];
    require(pipeline != nil, error.description);
    MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor renderPassDescriptor];
    pass.colorAttachments[0].texture = image;
    pass.colorAttachments[0].loadAction = MTLLoadActionClear;
    pass.colorAttachments[0].storeAction = MTLStoreActionStore;
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLRenderCommandEncoder> enc = [cmd renderCommandEncoderWithDescriptor:pass];
    [enc setRenderPipelineState:pipeline];
    [enc setFragmentTexture:input atIndex:0];
    [enc setFragmentTexture:output atIndex:1];
    [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    [enc endEncoding];
    finish(cmd);
    uint8_t pixels[16];
    [image getBytes:pixels bytesPerRow:sizeof(pixels) fromRegion:MTLRegionMake2D(0,0,4,1) mipmapLevel:0];
    for (unsigned i=0; i<4; ++i)
        require(!memcmp(pixels+4*i, rgba, 4) && !memcmp((uint8_t *)dst.contents+4*i, rgba, 4), @"texel transfer mismatch");
    for (NSUInteger i=sizeof(pixels); i<size; ++i)
        require(((uint8_t *)dst.contents)[i]==90, @"texture write crossed the rendered region");
    return @[@4,@(rgba[0]),@(rgba[1]),@(rgba[2]),@(rgba[3]),@90];
}

static NSArray *khronosModfAttachments(void) {
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
        width:1 height:1 mipmapped:NO];
    td.usage = MTLTextureUsageRenderTarget;
    td.storageMode = MTLStorageModeShared;
    MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor renderPassDescriptor];
    MTLRenderPipelineDescriptor *pipeline = [MTLRenderPipelineDescriptor new];
    pipeline.vertexFunction = function(consumer, @"khronosVertices");
    pipeline.fragmentFunction = function(candidate, @"main0");
    for (NSUInteger i=0; i<2; ++i) {
        pipeline.colorAttachments[i].pixelFormat = td.pixelFormat;
        pass.colorAttachments[i].texture = [gpu newTextureWithDescriptor:td];
        pass.colorAttachments[i].loadAction = MTLLoadActionClear;
        pass.colorAttachments[i].clearColor = MTLClearColorMake(1,1,1,1);
        pass.colorAttachments[i].storeAction = MTLStoreActionStore;
    }
    NSError *error = nil;
    id<MTLRenderPipelineState> state = [gpu newRenderPipelineStateWithDescriptor:pipeline error:&error];
    require(state != nil, error.description);
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLRenderCommandEncoder> encoder = [cmd renderCommandEncoderWithDescriptor:pass];
    [encoder setRenderPipelineState:state];
    [encoder drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    [encoder endEncoding];
    finish(cmd);
    NSMutableArray *values = [NSMutableArray new];
    for (NSUInteger i=0; i<2; ++i) {
        uint8_t pixel[4];
        [pass.colorAttachments[i].texture getBytes:pixel bytesPerRow:4 fromRegion:MTLRegionMake2D(0,0,1,1)
            mipmapLevel:0];
        for (unsigned c=0; c<4; ++c) [values addObject:@(pixel[c])];
    }
    return values;
}

static NSArray *rasterOutputs(void) {
    BOOL reduced = [kind isEqual:@"raster-outputs"];
    BOOL dual = reduced || [kind isEqual:@"khronos-dual-source"];
    BOOL stencil = reduced || [kind isEqual:@"khronos-stencil"];
    NSUInteger colors = dual ? 1 : 2;
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA16Float
        width:2 height:1 mipmapped:NO];
    td.usage = MTLTextureUsageRenderTarget;
    td.storageMode = MTLStorageModeShared;
    MTLRenderPipelineDescriptor *pd = [MTLRenderPipelineDescriptor new];
    pd.vertexFunction = function(consumer, @"khronosVertices");
    pd.fragmentFunction = function(candidate, reduced ? @"rasterOutputs" : @"main0");
    MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor renderPassDescriptor];
    for (NSUInteger i = 0; i < colors; ++i) {
        pd.colorAttachments[i].pixelFormat = td.pixelFormat;
        pass.colorAttachments[i].texture = [gpu newTextureWithDescriptor:td];
        pass.colorAttachments[i].loadAction = MTLLoadActionClear;
        pass.colorAttachments[i].clearColor = MTLClearColorMake(0.25,0.5,0.75,1);
        pass.colorAttachments[i].storeAction = MTLStoreActionStore;
    }
    if (dual) {
        MTLRenderPipelineColorAttachmentDescriptor *attachment = pd.colorAttachments[0];
        attachment.blendingEnabled = YES;
        attachment.sourceRGBBlendFactor = MTLBlendFactorOne;
        attachment.sourceAlphaBlendFactor = MTLBlendFactorOne;
        attachment.destinationRGBBlendFactor = MTLBlendFactorSource1Color;
        attachment.destinationAlphaBlendFactor = MTLBlendFactorSource1Alpha;
    }
    MTLDepthStencilDescriptor *depth = [MTLDepthStencilDescriptor new];
    if (stencil) {
        td.pixelFormat = MTLPixelFormatStencil8;
        td.storageMode = MTLStorageModePrivate;
        pd.stencilAttachmentPixelFormat = td.pixelFormat;
        pass.stencilAttachment.texture = [gpu newTextureWithDescriptor:td];
        pass.stencilAttachment.loadAction = MTLLoadActionClear;
        pass.stencilAttachment.storeAction = MTLStoreActionStore;
        pass.stencilAttachment.clearStencil = 19;
        MTLStencilDescriptor *face = [MTLStencilDescriptor new];
        face.stencilCompareFunction = MTLCompareFunctionAlways;
        face.depthStencilPassOperation = MTLStencilOperationReplace;
        depth.frontFaceStencil = depth.backFaceStencil = face;
    }
    NSError *error = nil;
    id<MTLRenderPipelineState> pipeline = [gpu newRenderPipelineStateWithDescriptor:pd error:&error];
    require(pipeline != nil, error.description);
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLRenderCommandEncoder> enc = [cmd renderCommandEncoderWithDescriptor:pass];
    [enc setRenderPipelineState:pipeline];
    if (stencil) {
        [enc setDepthStencilState:[gpu newDepthStencilStateWithDescriptor:depth]];
        [enc setStencilReferenceValue:7];
    }
    if (reduced) {
        const float source[] = {0.5f,0.25f,1,0.5f};
        [enc setFragmentBytes:source length:sizeof(source) atIndex:3];
    }
    [enc setScissorRect:(MTLScissorRect){0,0,1,1}];
    [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    [enc endEncoding];
    id<MTLBuffer> bytes = nil;
    if (stencil) {
        bytes = [gpu newBufferWithLength:256 options:MTLResourceStorageModeShared];
        id<MTLBlitCommandEncoder> blit = [cmd blitCommandEncoder];
        [blit copyFromTexture:pass.stencilAttachment.texture sourceSlice:0 sourceLevel:0
            sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(2,1,1)
            toBuffer:bytes destinationOffset:0 destinationBytesPerRow:256 destinationBytesPerImage:256];
        [blit endEncoding];
    }
    finish(cmd);
    NSMutableArray *values = [NSMutableArray new];
    for (NSUInteger i = 0; i < colors; ++i) {
        __fp16 pixels[8];
        [pass.colorAttachments[i].texture getBytes:pixels bytesPerRow:sizeof(pixels)
            fromRegion:MTLRegionMake2D(0,0,2,1) mipmapLevel:0];
        for (unsigned j = 0; j < 8; ++j) [values addObject:@((float)pixels[j])];
    }
    if (bytes) {
        const uint8_t *values8 = bytes.contents;
        [values addObjectsFromArray:@[@(values8[0]), @(values8[1])]];
    }
    return values;
}

static NSArray *floatAtomics(void) {
    const float initial[] = {3.5f,777};
    id<MTLBuffer> state = [gpu newBufferWithBytes:initial length:sizeof(initial) options:MTLResourceStorageModeShared];
    BOOL original = [kind isEqual:@"khronos-atomic-float"];
    const uint32_t sentinel[] = {777,777,777,777,777,777,777,777,777,777,777};
    id<MTLBuffer> out = words(sentinel,11);
    id<MTLFunction> fn = function(candidate, original ? @"main0" : @"floatAtomics");
    dispatchLanes(computePipeline(fn,nil), original ? @[state] : @[state,out], original ? 16 : 1);
    if (original) {
        const float *values = state.contents;
        return @[@(values[0]), @(values[1])];
    }
    return readWords(out,11);
}

static NSArray *fragmentPixelWithFormat(NSString *vertex, id<MTLFunction> fragment, MTLPixelFormat format,
                                        void (^configure)(id<MTLRenderCommandEncoder>)) {
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format
        width:1 height:1 mipmapped:NO];
    td.usage = MTLTextureUsageRenderTarget;
    td.storageMode = MTLStorageModeShared;
    id<MTLTexture> target = [gpu newTextureWithDescriptor:td];
    MTLRenderPipelineDescriptor *pipeline = [MTLRenderPipelineDescriptor new];
    pipeline.colorAttachments[0].pixelFormat = td.pixelFormat;
    pipeline.vertexFunction = function(consumer, vertex);
    pipeline.fragmentFunction = fragment;
    NSError *error = nil;
    id<MTLRenderPipelineState> state = [gpu newRenderPipelineStateWithDescriptor:pipeline error:&error];
    require(state != nil, error.description);
    MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor renderPassDescriptor];
    pass.colorAttachments[0].texture = target;
    pass.colorAttachments[0].loadAction = MTLLoadActionClear;
    pass.colorAttachments[0].clearColor = MTLClearColorMake(-1,-1,-1,-1);
    pass.colorAttachments[0].storeAction = MTLStoreActionStore;
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLRenderCommandEncoder> enc = [cmd renderCommandEncoderWithDescriptor:pass];
    [enc setRenderPipelineState:state];
    if (configure) configure(enc);
    [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    [enc endEncoding];
    finish(cmd);
    if (format==MTLPixelFormatRG11B10Float) {
        uint32_t pixel;
        [target getBytes:&pixel bytesPerRow:4 fromRegion:MTLRegionMake2D(0,0,1,1) mipmapLevel:0];
        return @[@(pixel & 2047),@((pixel >> 11) & 2047),@(pixel >> 22)];
    }
    float pixel[4];
    [target getBytes:pixel bytesPerRow:sizeof(pixel) fromRegion:MTLRegionMake2D(0,0,1,1) mipmapLevel:0];
    return @[@(pixel[0]),@(pixel[1]),@(pixel[2]),@(pixel[3])];
}

static NSArray *fragmentPixel(NSString *vertex, id<MTLFunction> fragment,
                              void (^configure)(id<MTLRenderCommandEncoder>)) {
    return fragmentPixelWithFormat(vertex,fragment,MTLPixelFormatRGBA32Float,configure);
}

static NSArray *arrayFragmentPixel(NSString *vertex, void (^configure)(id<MTLRenderCommandEncoder>)) {
    return fragmentPixel(vertex, function(candidate, @"main0"), configure);
}

static id<MTLTexture> samplingTexture(unsigned width, unsigned layers, BOOL mipmapped, MTLTextureUsage usage) {
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA32Float
        width:width height:width mipmapped:mipmapped];
    if (layers > 1) { td.textureType = MTLTextureType2DArray; td.arrayLength = layers; }
    td.usage = usage;
    td.storageMode = MTLStorageModeShared;
    id<MTLTexture> image = [gpu newTextureWithDescriptor:td];
    require(image != nil, @"RGBA32Float test texture");
    for (unsigned level=0; level<td.mipmapLevelCount; ++level) {
        unsigned side = width >> level;
        NSMutableData *data = [NSMutableData dataWithLength:side*side*4*sizeof(float)];
        float *texels = data.mutableBytes;
        for (unsigned layer=0; layer<layers; ++layer) {
            for (unsigned p=0; p<side*side; ++p) for (unsigned c=0; c<4; ++c)
                texels[4*p+c] = 1 + p + 100*c + 2048*layer + 128*level;
            [image replaceRegion:MTLRegionMake2D(0,0,side,side) mipmapLevel:level slice:layer
                withBytes:texels bytesPerRow:side*16 bytesPerImage:side*side*16];
        }
    }
    return image;
}

static NSArray *floatTexel(id<MTLTexture> image, unsigned x, unsigned y, unsigned layer) {
    float pixel[4];
    [image getBytes:pixel bytesPerRow:16 bytesPerImage:16 fromRegion:MTLRegionMake2D(x,y,1,1) mipmapLevel:0 slice:layer];
    return @[@(pixel[0]),@(pixel[1]),@(pixel[2]),@(pixel[3])];
}

static id<MTLSamplerState> nearestMipSampler(void) {
    MTLSamplerDescriptor *sd = [MTLSamplerDescriptor new];
    sd.minFilter = sd.magFilter = MTLSamplerMinMagFilterNearest;
    sd.mipFilter = MTLSamplerMipFilterNearest;
    return [gpu newSamplerStateWithDescriptor:sd];
}

static NSArray *textureSampling(void) {
    id<MTLTexture> src = samplingTexture(8,1,YES,MTLTextureUsageShaderRead);
    id<MTLTexture> state = samplingTexture(2,1,NO,MTLTextureUsageShaderRead|MTLTextureUsageShaderWrite);
    uint32_t initial[12];
    for (unsigned i=0; i<12; ++i) initial[i]=777;
    id<MTLBuffer> dst = words(initial,12);
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate,@"sampleChannels"),nil)];
    [enc setTexture:src atIndex:0];
    [enc setSamplerState:nearestMipSampler() atIndex:0];
    [enc setTexture:state atIndex:1];
    [enc setBuffer:dst offset:0 atIndex:0];
    [enc dispatchThreads:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];
    [enc endEncoding];
    finish(cmd);
    return [readWords(dst,12) arrayByAddingObjectsFromArray:floatTexel(state,0,0,0)];
}

static NSArray *clampedSamples(void) {
    id<MTLTexture> image=samplingTexture(16,1,YES,MTLTextureUsageShaderRead);
    NSMutableArray *values=[NSMutableArray new];
    for (uint32_t choice=0; choice<3; ++choice) {
        [values addObjectsFromArray:fragmentPixel(@"gatherVertex",function(candidate,@"sampleClamped"),
            ^(id<MTLRenderCommandEncoder> enc) {
                float ref=0;
                [enc setVertexBytes:&ref length:sizeof(ref) atIndex:0];
                [enc setFragmentBytes:&choice length:sizeof(choice) atIndex:0];
                [enc setFragmentTexture:image atIndex:0];
                [enc setFragmentSamplerState:nearestMipSampler() atIndex:0];
        })];
    }
    return values;
}

static NSArray *colorSampling(void) {
    BOOL array = [kind isEqual:@"khronos-color-gather-array"];
    id<MTLTexture> image = samplingTexture(array ? 32 : 16,array ? 2 : 1,!array,MTLTextureUsageShaderRead);
    return arrayFragmentPixel(array ? @"arrayGatherVertex" : @"gatherVertex", ^(id<MTLRenderCommandEncoder> enc) {
        if (!array) { float ref=0; [enc setVertexBytes:&ref length:sizeof(ref) atIndex:0]; }
        [enc setFragmentTexture:image atIndex:0];
        [enc setFragmentSamplerState:nearestMipSampler() atIndex:0];
    });
}

static NSArray *fencedCompute(void) {
    id<MTLTexture> image = samplingTexture(2,1,NO,MTLTextureUsageShaderRead|MTLTextureUsageShaderWrite);
    dispatchAddresses(@"main0",@[],@[],@[],image,1);
    return [floatTexel(image,1,1,0) arrayByAddingObjectsFromArray:floatTexel(image,0,0,0)];
}

static NSArray *fencedFragment(void) {
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
        width:4 height:4 mipmapped:NO];
    td.textureType=MTLTextureType2DMultisample; td.sampleCount=4; td.storageMode=MTLStorageModePrivate;
    td.usage=MTLTextureUsageShaderRead|MTLTextureUsageRenderTarget;
    id<MTLTexture> ms=[gpu newTextureWithDescriptor:td];
    MTLRenderPipelineDescriptor *pd=[MTLRenderPipelineDescriptor new];
    pd.vertexFunction=function(consumer,@"khronosVertices"); pd.fragmentFunction=function(consumer,@"sampleColor");
    pd.rasterSampleCount=4; pd.colorAttachments[0].pixelFormat=td.pixelFormat;
    NSError *error=nil;
    id<MTLRenderPipelineState> pipe=[gpu newRenderPipelineStateWithDescriptor:pd error:&error];
    require(pipe && ms,error.description ?: @"4x MSAA input");
    MTLRenderPassDescriptor *pass=[MTLRenderPassDescriptor renderPassDescriptor];
    pass.colorAttachments[0].texture=ms;
    pass.colorAttachments[0].loadAction=MTLLoadActionClear;
    pass.colorAttachments[0].storeAction=MTLStoreActionStore;
    id<MTLCommandBuffer> cmd=[queue commandBuffer];
    id<MTLRenderCommandEncoder> draw=[cmd renderCommandEncoderWithDescriptor:pass];
    [draw setRenderPipelineState:pipe];
    uint32_t base=20;
    [draw setFragmentBytes:&base length:4 atIndex:0];
    [draw drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    [draw endEncoding]; finish(cmd);

    id<MTLTexture> layers=samplingTexture(4,8,NO,MTLTextureUsageShaderRead|MTLTextureUsageShaderWrite);
    id<MTLTexture> out=samplingTexture(4,1,NO,MTLTextureUsageShaderWrite);
    arrayFragmentPixel(@"khronosVertices", ^(id<MTLRenderCommandEncoder> enc) {
        [enc setFragmentTexture:ms atIndex:0]; [enc setFragmentTexture:layers atIndex:1];
        [enc setFragmentTexture:out atIndex:2];
    });
    NSMutableArray *values=[NSMutableArray new];
    for (NSNumber *channel in floatTexel(out,2,3,0)) [values addObject:@(lround(channel.doubleValue*255))];
    [values addObjectsFromArray:floatTexel(layers,2,3,7)];
    [values addObjectsFromArray:floatTexel(layers,1,2,4)];
    [values addObjectsFromArray:floatTexel(out,0,0,0)];
    return values;
}

static NSArray *indirectTextureWrite(void) {
    const uint32_t data[]={3,777,0,0};
    id<MTLBuffer> first=words(data,4), second=words(data,4), third=words(data,4);
    ((uint64_t *)first.contents)[1]=second.gpuAddress;
    ((uint64_t *)second.contents)[1]=third.gpuAddress;
    ((uint32_t *)second.contents)[0]=7; ((uint32_t *)third.contents)[0]=19;
    MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA32Uint
        width:2 height:1 mipmapped:NO];
    td.storageMode=MTLStorageModeShared; td.usage=MTLTextureUsageShaderWrite;
    id<MTLTexture> image=[gpu newTextureWithDescriptor:td];
    const uint32_t initial[]={91,92,93,94,101,102,103,104};
    [image replaceRegion:MTLRegionMake2D(0,0,2,1) mipmapLevel:0 withBytes:initial bytesPerRow:32];
    struct { uint64_t address; MTLResourceID texture; } descriptors={first.gpuAddress,image.gpuResourceID};
    id<MTLBuffer> root=[gpu newBufferWithBytes:&descriptors length:sizeof(descriptors) options:MTLResourceStorageModeShared];
    dispatchAddresses(@"main0",@[root],@[first,second,third],@[image],nil,1);
    uint32_t result[8];
    [image getBytes:result bytesPerRow:32 fromRegion:MTLRegionMake2D(0,0,2,1) mipmapLevel:0];
    NSMutableArray *values=[NSMutableArray new];
    for (unsigned i=0; i<8; ++i) [values addObject:@(result[i])];
    return values;
}

static id<MTLTexture> storageImage(MTLPixelFormat format, unsigned width, unsigned height) {
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format
        width:width height:height mipmapped:NO];
    td.storageMode = MTLStorageModeShared;
    td.usage = MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite;
    return [gpu newTextureWithDescriptor:td];
}

static NSArray *coherentMemory(void) {
    id<MTLTexture> image = storageImage(MTLPixelFormatRGBA32Float,5,5);
    float pixels[5*5*4];
    for (unsigned i = 0; i < 100; ++i) pixels[i] = 0.25f;
    [image replaceRegion:MTLRegionMake2D(0,0,5,5) mipmapLevel:0 withBytes:pixels bytesPerRow:80];
    NSMutableArray *values = [NSMutableArray new];
    if ([kind isEqual:@"coherent-memory"]) {
        const float initial[] = {2,4,8,777,-1,-1,-1,777};
        const uint8_t flags[] = {1,91};
        id<MTLBuffer> vectors = [gpu newBufferWithBytes:initial length:sizeof(initial) options:MTLResourceStorageModeShared];
        id<MTLBuffer> flag = [gpu newBufferWithBytes:flags length:sizeof(flags) options:MTLResourceStorageModeShared];
        id<MTLBuffer> out = words((uint32_t[]){999,777},2);
        id<MTLCommandBuffer> cmd = [queue commandBuffer];
        id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
        [enc setComputePipelineState:computePipeline(function(candidate,@"coherentTransfer"),nil)];
        [enc setBuffer:out offset:0 atIndex:0];
        [enc setBuffer:vectors offset:0 atIndex:2];
        [enc setBuffer:flag offset:0 atIndex:3];
        [enc setTexture:image atIndex:1];
        [enc dispatchThreads:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];
        [enc endEncoding];
        finish(cmd);
        const float *stored = vectors.contents;
        const uint8_t *bits = flag.contents;
        [values addObjectsFromArray:readWords(out,2)];
        [values addObjectsFromArray:@[@(bits[0]), @(bits[1])]];
        for (unsigned i=0; i<8; ++i) [values addObject:@(stored[i])];
        [values addObjectsFromArray:floatTexel(image,1,0,0)];
    } else {
        BOOL indirect = [kind isEqual:@"khronos-coherent-indirect"];
        id<MTLBuffer> first = words((uint32_t[]){7,777},2), unused = words((uint32_t[]){41},1);
        const float floats[] = {1.5f,777};
        id<MTLBuffer> bda = [gpu newBufferWithBytes:floats length:sizeof(floats) options:MTLResourceStorageModeShared];
        id<MTLBuffer> registers = addressTable(@[bda]);
        struct { uint64_t pointers[4]; MTLResourceID image; } descriptor = {
            {first.gpuAddress,unused.gpuAddress,unused.gpuAddress,unused.gpuAddress},image.gpuResourceID
        };
        id<MTLBuffer> set = [gpu newBufferWithBytes:&descriptor length:sizeof(descriptor) options:MTLResourceStorageModeShared];
        dispatchAddresses(@"main0", @[indirect ? set : first,registers], @[unused], @[first,bda,image],
                          indirect ? nil : image,1);
        [values addObjectsFromArray:readWords(first,2)];
        [values addObjectsFromArray:readWords(unused,1)];
        [values addObjectsFromArray:@[@(((float *)bda.contents)[0]), @(((float *)bda.contents)[1])]];
        for (unsigned i=0; i<5; ++i) [values addObjectsFromArray:floatTexel(image,i,i,0)];
    }
    return values;
}

static NSArray *argumentAtomic(void) {
    id<MTLTexture> image = storageImage(MTLPixelFormatR32Uint,4,1);
    id<MTLBuffer> counts = words((uint32_t[]){13,777},2);
    struct { MTLResourceID texture; uint64_t address; } fields = {image.gpuResourceID, counts.gpuAddress};
    id<MTLBuffer> table = [gpu newBufferWithBytes:&fields length:sizeof(fields) options:MTLResourceStorageModeShared];
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate,@"main0"),nil)];
    [enc setBuffer:table offset:0 atIndex:1];
    [enc useResource:image usage:MTLResourceUsageRead];
    [enc useResource:counts usage:(MTLResourceUsageRead | MTLResourceUsageWrite)];
    [enc dispatchThreads:MTLSizeMake(8,1,1) threadsPerThreadgroup:MTLSizeMake(4,1,1)];
    [enc endEncoding];
    finish(cmd);
    return readWords(counts,2);
}

static NSArray *bindingViews(void) {
    id<MTLBuffer> left = words((uint32_t[]){13,17},2), right = words((uint32_t[]){31,37},2);
    NSMutableArray *values = [NSMutableArray new];
    for (unsigned view=0; view<2; ++view) {
        id<MTLTexture> image = storageImage(view ? MTLPixelFormatRGBA32Uint : MTLPixelFormatRGBA32Float,1,1);
        const float floats[] = {2.25f,3,4,5};
        const uint32_t integers[] = {43,47,53,59};
        [image replaceRegion:MTLRegionMake2D(0,0,1,1) mipmapLevel:0
            withBytes:view ? (const void *)integers : (const void *)floats bytesPerRow:16];
        struct { MTLResourceID image; uint64_t records[2]; } table = {image.gpuResourceID,{left.gpuAddress,right.gpuAddress}};
        id<MTLBuffer> set = [gpu newBufferWithBytes:&table length:sizeof(table) options:MTLResourceStorageModeShared];
        id<MTLBuffer> out = words((uint32_t[]){0,0,0,777},4);
        dispatchAddresses(@"readViews",@[set,out,words(&view,1)],@[image,left,right],@[],nil,1);
        [values addObjectsFromArray:readWords(out,4)];
    }
    return values;
}

static NSArray *aliasedRecordTypes(void) {
    const float left[] = {1,2,3,4}, right[] = {10,20,30,40}, initial[] = {0,0,0,0,777};
    id<MTLBuffer> a = [gpu newBufferWithBytes:left length:sizeof(left) options:MTLResourceStorageModeShared];
    id<MTLBuffer> b = [gpu newBufferWithBytes:right length:sizeof(right) options:MTLResourceStorageModeShared];
    id<MTLBuffer> out = [gpu newBufferWithBytes:initial length:sizeof(initial) options:MTLResourceStorageModeShared];
    dispatchLanes(computePipeline(function(candidate,@"main0"),nil),@[a,b,out],1);
    const float *v = out.contents;
    return @[@(v[0]),@(v[1]),@(v[2]),@(v[3]),@(v[4])];
}

static NSArray *overlappingPipeline(void) {
    if ([kind isEqual:@"khronos-overlap-compute"]) {
        computePipeline(function(candidate,@"main0"),nil);
    } else {
        MTLRenderPipelineDescriptor *pd = [MTLRenderPipelineDescriptor new];
        pd.vertexFunction = function(consumer,@"arrayGatherVertex");
        pd.fragmentFunction = function(candidate,@"main0");
        pd.colorAttachments[0].pixelFormat = MTLPixelFormatRGBA32Float;
        NSError *error = nil;
        id<MTLRenderPipelineState> state = [gpu newRenderPipelineStateWithDescriptor:pd error:&error];
        require(state != nil,error.description);
    }
    return @[@"pipeline-created"];
}

static NSArray *comparisonPixels(void) {
    if (![kind hasPrefix:@"khronos-rel-unordered"])
        return arrayFragmentPixel(@"comparisonVertices", nil);
    NSMutableArray *values = [NSMutableArray new];
    for (unsigned run=0; run<2; ++run) {
        MTLFunctionConstantValues *constants = [MTLFunctionConstantValues new];
        if (run) {
            float a = 7, b = -2;
            [constants setConstantValue:&a type:MTLDataTypeFloat atIndex:1];
            [constants setConstantValue:&b type:MTLDataTypeFloat atIndex:2];
        }
        NSError *error = nil;
        id<MTLFunction> f = [candidate newFunctionWithName:@"main0" constantValues:constants error:&error];
        require(f != nil, error.description);
        [values addObjectsFromArray:fragmentPixel(@"wideComparisonVertices", f, nil)];
    }
    return values;
}

static NSArray *khronosGatherOffsets(void) {
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatDepth32Float
        width:32 height:32 mipmapped:NO];
    td.storageMode = MTLStorageModePrivate;
    td.usage = MTLTextureUsageShaderRead;
    id<MTLTexture> texture = [gpu newTextureWithDescriptor:td];
    id<MTLBuffer> stripes = [gpu newBufferWithLength:32*256 options:MTLResourceStorageModeShared];
    for (unsigned y=0; y<32; ++y) {
        float *row = (float *)((char *)stripes.contents + y*256);
        for (unsigned x=0; x<32; ++x)
            row[x] = x<10 ? 0.125f : x<14 ? 0.375f : x<18 ? 0.625f : 0.875f;
    }
    id<MTLCommandBuffer> upload = [queue commandBuffer];
    id<MTLBlitCommandEncoder> blit = [upload blitCommandEncoder];
    [blit copyFromBuffer:stripes sourceOffset:0 sourceBytesPerRow:256 sourceBytesPerImage:32*256
        sourceSize:MTLSizeMake(32,32,1) toTexture:texture destinationSlice:0 destinationLevel:0
        destinationOrigin:MTLOriginMake(0,0,0)];
    [blit endEncoding];
    finish(upload);
    MTLSamplerDescriptor *sd = [MTLSamplerDescriptor new];
    sd.compareFunction = MTLCompareFunctionLess;
    id<MTLSamplerState> sampler = [gpu newSamplerStateWithDescriptor:sd];
    NSMutableArray *result = [NSMutableArray new];
    for (unsigned threshold=1; threshold<=3; ++threshold) {
        const float reference = threshold * 0.25f;
        [result addObjectsFromArray:arrayFragmentPixel(@"gatherVertex", ^(id<MTLRenderCommandEncoder> enc) {
            [enc setVertexBytes:&reference length:sizeof(reference) atIndex:0];
            [enc setFragmentTexture:texture atIndex:0];
            [enc setFragmentSamplerState:sampler atIndex:0];
        })];
    }
    return result;
}

static NSArray *khronosGroupFragment(void) {
    BOOL quad = [kind hasSuffix:@"quad"];
    NSUInteger width = 4, height = quad ? 12 : 4;
    MTLPixelFormat format = quad ? MTLPixelFormatRGBA8Unorm : MTLPixelFormatRG32Uint;
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format
        width:width height:height mipmapped:NO];
    td.storageMode = MTLStorageModeShared;
    td.usage = MTLTextureUsageRenderTarget;
    id<MTLTexture> output = [gpu newTextureWithDescriptor:td];
    MTLRenderPipelineDescriptor *pd = [MTLRenderPipelineDescriptor new];
    pd.vertexFunction = function(consumer, @"gatherVertex");
    pd.fragmentFunction = function(candidate, @"main0");
    pd.colorAttachments[0].pixelFormat = format;
    NSError *error = nil;
    id<MTLRenderPipelineState> pipeline = [gpu newRenderPipelineStateWithDescriptor:pd error:&error];
    require(pipeline != nil,error.description);
    MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor renderPassDescriptor];
    pass.colorAttachments[0].texture = output;
    pass.colorAttachments[0].loadAction = MTLLoadActionClear;
    pass.colorAttachments[0].storeAction = MTLStoreActionStore;
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLRenderCommandEncoder> enc = [cmd renderCommandEncoderWithDescriptor:pass];
    [enc setRenderPipelineState:pipeline];
    float reference = 0.5f;
    [enc setVertexBytes:&reference length:sizeof(reference) atIndex:0];
    if (quad) {
        MTLTextureDescriptor *sample = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format
            width:1 height:1 mipmapped:NO];
        sample.storageMode = MTLStorageModeShared;
        sample.usage = MTLTextureUsageShaderRead;
        id<MTLSamplerState> sampler = [gpu newSamplerStateWithDescriptor:[MTLSamplerDescriptor new]];
        for (unsigned i=0; i<2; ++i) {
            id<MTLTexture> tex = [gpu newTextureWithDescriptor:sample];
            const uint8_t pixel[] = {i ? 0 : 255,i ? 255 : 0,0,255};
            [tex replaceRegion:MTLRegionMake2D(0,0,1,1) mipmapLevel:0 withBytes:pixel bytesPerRow:4];
            [enc setFragmentTexture:tex atIndex:i];
            [enc setFragmentSamplerState:sampler atIndex:i];
        }
    }
    [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    [enc endEncoding];
    finish(cmd);
    MTLRegion region = MTLRegionMake2D(0,0,width,height);
    if (quad) {
        uint8_t pixels[4 * 12 * 4];
        [output getBytes:pixels bytesPerRow:width*4 fromRegion:region mipmapLevel:0];
        unsigned red = 0, black = 0;
        for (unsigned y=0; y<height; ++y) for (unsigned x=0; x<width; ++x) {
            const uint8_t *pixel = pixels+4*(y*width+x);
            const uint8_t expected[] = {y<10 ? 255 : 0,0,0,255};
            require(memcmp(pixel,expected,4)==0, [NSString stringWithFormat:@"unexpected quad pixel at %u,%u",x,y]);
            if (y<10) ++red; else ++black;
        }
        return @[@(red),@(black)];
    }
    uint32_t pixels[4*4*2];
    [output getBytes:pixels bytesPerRow:width*8 fromRegion:region mipmapLevel:0];
    NSMutableArray *result = [NSMutableArray new];
    for (unsigned i=0; i<width*height; ++i) {
        [result addObject:@(pixels[2*i])];
        if ([kind hasSuffix:@"lanes"]) [result addObject:@(pixels[2*i+1])];
    }
    return result;
}

static NSArray *textureShapes(void) {
    MTLTextureDescriptor *d = [MTLTextureDescriptor new];
    d.textureType = MTLTextureType1D;
    d.pixelFormat = MTLPixelFormatR8Unorm;
    d.width = 4;
    d.storageMode = MTLStorageModeShared;
    d.usage = MTLTextureUsageShaderRead;
    id<MTLTexture> line = [gpu newTextureWithDescriptor:d];
    const uint8_t samples[] = {11,33,55,77};
    [line replaceRegion:MTLRegionMake1D(0,4) mipmapLevel:0 withBytes:samples bytesPerRow:4];
    d.textureType = MTLTextureType3D;
    d.height = d.depth = 4;
    d.mipmapLevelCount = 2;
    id<MTLTexture> volume = [gpu newTextureWithDescriptor:d];
    id<MTLTexture> cube = cubeTexture(4, 1, 2, MTLTextureUsageShaderRead);
    id<MTLTexture> cubes = cubeTexture(4, 2, 2, MTLTextureUsageShaderRead);
    uint8_t bytes[64];
    for (unsigned level=0; level<2; ++level) {
        unsigned n = 4 >> level;
        for (unsigned i=0; i<n*n*n; ++i) bytes[i] = (level ? 101 : 1) + i;
        [volume replaceRegion:MTLRegionMake3D(0,0,0,n,n,n) mipmapLevel:level slice:0
            withBytes:bytes bytesPerRow:n bytesPerImage:n*n];
        for (unsigned slice=0; slice<12; ++slice) {
            MTLRegion face = MTLRegionMake2D(0,0,n,n);
            if (slice < 6) {
                memset(bytes, 15+11*slice+3*level, n*n);
                [cube replaceRegion:face mipmapLevel:level slice:slice withBytes:bytes bytesPerRow:n bytesPerImage:n*n];
            }
            memset(bytes, 30+10*slice+2*level, n*n);
            [cubes replaceRegion:face mipmapLevel:level slice:slice withBytes:bytes bytesPerRow:n bytesPerImage:n*n];
        }
    }
    MTLSamplerDescriptor *sd = [MTLSamplerDescriptor new];
    sd.mipFilter = MTLSamplerMipFilterNearest;
    uint32_t initial[14] = {0};
    initial[13] = 777;
    id<MTLBuffer> out = words(initial, 14);
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, @"textureShapes"), nil)];
    [enc setBuffer:out offset:0 atIndex:0];
    [enc setTexture:line atIndex:0];
    [enc setTexture:volume atIndex:1];
    [enc setTexture:cube atIndex:2];
    [enc setTexture:cubes atIndex:3];
    [enc setSamplerState:[gpu newSamplerStateWithDescriptor:sd] atIndex:0];
    [enc dispatchThreads:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];
    [enc endEncoding];
    finish(cmd);
    return readWords(out, 14);
}

static NSArray *booleanLanes(void) {
    uint8_t storage[16];
    memset(storage, 0x55, sizeof(storage));
    id<MTLBuffer> flags = [gpu newBufferWithBytes:storage length:sizeof(storage) options:MTLResourceStorageModeShared];
    uint32_t initial[] = {99,99,99,99,99,99,99,99,777};
    id<MTLBuffer> out = words(initial, 9);
    const int32_t input[] = {-2,0,2,3};
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, @"booleanLanes"), nil)];
    [enc setBuffer:flags offset:0 atIndex:0];
    [enc setBuffer:out offset:0 atIndex:1];
    [enc setBytes:input length:sizeof(input) atIndex:2];
    [enc dispatchThreads:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];
    [enc endEncoding];
    finish(cmd);
    NSMutableArray *values = [readWords(out, 9) mutableCopy];
    const unsigned live[] = {0,1,4,5,6,8,9,10,11,12};
    for (unsigned i=0; i<sizeof(live)/sizeof(live[0]); ++i)
        [values addObject:@(((uint8_t *)flags.contents)[live[i]])];
    return values;
}

static NSArray *khronosSharedStorage(void) {
    const uint32_t initial[] = {17, 777};
    id<MTLBuffer> values = words(initial, 2);
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, @"main0"), nil)];
    [enc setBuffer:values offset:0 atIndex:0];
    [enc dispatchThreads:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];
    [enc endEncoding];
    finish(cmd);
    return readWords(values, 2);
}

static NSArray *khronosBooleanNeighbors(void) {
    float input[17];
    for (unsigned i=0; i<16; ++i) input[i] = (i / 4) == (i % 4) ? 10 : 20;
    input[16] = 777;
    id<MTLBuffer> grid = [gpu newBufferWithBytes:input length:sizeof(input) options:MTLResourceStorageModeShared];
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, @"main0"), nil)];
    [enc setBuffer:grid offset:0 atIndex:0];
    [enc dispatchThreadgroups:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(4,1,1)];
    [enc endEncoding];
    finish(cmd);
    NSMutableArray *results = [NSMutableArray new];
    for (unsigned i=0; i<17; ++i) [results addObject:@(((float *)grid.contents)[i])];
    return results;
}

static NSArray *packedVectors(void) {
    float first[] = {2, 3, 5, 71, 7, 11, 13, 73};
    float second[] = {17, 19, 23, 79, 29, 31, 37, 83};
    uint32_t initial[] = {0, 0, 0, 0, 0, 0, 0, 0, 777};
    id<MTLBuffer> result = words(initial, 9);
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, @"readPackedRows"), nil)];
    [enc setBytes:first length:sizeof(first) atIndex:0];
    [enc setBytes:second length:sizeof(second) atIndex:1];
    [enc setBuffer:result offset:0 atIndex:2];
    [enc dispatchThreads:MTLSizeMake(2, 1, 1) threadsPerThreadgroup:MTLSizeMake(2, 1, 1)];
    [enc endEncoding];
    finish(cmd);
    return readWords(result, 9);
}

static NSArray *wordProbe(NSString *name, const void *input, NSUInteger size, NSUInteger outputs) {
    NSMutableData *initial = [NSMutableData dataWithLength:(outputs + 1) * sizeof(uint32_t)];
    ((uint32_t *)initial.mutableBytes)[outputs] = 777;
    id<MTLBuffer> result = words(initial.bytes, outputs + 1);
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, name), nil)];
    [enc setBytes:input length:size atIndex:0];
    [enc setBuffer:result offset:0 atIndex:1];
    [enc dispatchThreads:MTLSizeMake(1, 1, 1) threadsPerThreadgroup:MTLSizeMake(1, 1, 1)];
    [enc endEncoding];
    finish(cmd);
    return readWords(result, outputs + 1);
}

static NSArray *matrixScale(void) {
    struct { float f[8]; uint16_t h[6]; float factor; } input = {
        {1,2,3,71,4,5,6,73}, {0x3c00,0x4000,0x4200,0x4400,0x4500,0x4600}, 2
    };
    return wordProbe(@"scaleMatrices", &input, sizeof(input), 12);
}

static NSArray *inverseMatrices(void) {
    const unsigned offsets[] = {0,4,16}, strides[] = {2,4,4};
    const float diagonal[] = {2,4,8,2};
    id<MTLComputePipelineState> state = computePipeline(function(candidate, @"main0"), nil);
    NSMutableArray *values = [NSMutableArray new];
    for (unsigned singular=0; singular<2; ++singular) {
        float mats[32] = {0};
        for (unsigned k=0; k<3; ++k) {
            unsigned n=k+2, stride=strides[k];
            for (unsigned c=0; c<n; ++c)
                for (unsigned r=0; r<n; ++r)
                    mats[offsets[k]+stride*c+r] = c==r ? (singular && c==0 ? 0 : diagonal[c]) : c==r+1 ? 1 : 0;
        }
        uint32_t initial[33];
        for (unsigned i=0; i<33; ++i) initial[i]=777;
        id<MTLBuffer> out=words(initial,33);
        id<MTLBuffer> input=[gpu newBufferWithBytes:mats length:sizeof(mats) options:MTLResourceStorageModeShared];
        dispatchLanes(state, @[out,input], 1);
        const float *actual=out.contents;
        for (unsigned k=0; k<3; ++k) {
            unsigned n=k+2, stride=strides[k], base=offsets[k];
            for (unsigned c=0; c<n; ++c) for (unsigned r=0; r<n; ++r) {
                float x=actual[base+stride*c+r];
                if (singular) require(x==mats[base+stride*c+r], @"singular matrix was changed");
                else {
                    float product=0;
                    for (unsigned j=0; j<n; ++j) product+=mats[base+stride*j+r]*actual[base+stride*c+j];
                    require(fabsf(product-(c==r))<1.0e-5f, @"matrix times its inverse differed from identity");
                }
                [values addObject:@(x)];
            }
        }
        [values addObject:@(((uint32_t *)out.contents)[32])];
    }
    return values;
}

// The original vertex reads its uniform buffer at slot zero and both attributes at slot four.
static NSArray *numericVertexPixels(NSString *fragment, const void *uniforms, NSUInteger size) {
    const float xy[][2] = {{-1,-2},{1,-2},{-1,2},{-1,2},{1,-2},{1,2}};
    float vertices[6][8] = {0};
    for (unsigned i=0; i<6; ++i) {
        vertices[i][0]=xy[i][0]; vertices[i][1]=xy[i][1]; vertices[i][3]=1;
        vertices[i][4]=0.25f; vertices[i][5]=0.5f; vertices[i][6]=0.75f;
    }
    MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA32Uint
        width:4 height:1 mipmapped:NO];
    td.usage=MTLTextureUsageRenderTarget; td.storageMode=MTLStorageModeShared;
    id<MTLTexture> target=[gpu newTextureWithDescriptor:td];
    MTLRenderPipelineDescriptor *pd=[MTLRenderPipelineDescriptor new];
    pd.vertexFunction=function(candidate,@"main0"); pd.fragmentFunction=function(consumer,fragment);
    pd.colorAttachments[0].pixelFormat=td.pixelFormat;
    MTLVertexDescriptor *vd=[MTLVertexDescriptor vertexDescriptor];
    vd.attributes[0].format=MTLVertexFormatFloat4; vd.attributes[0].bufferIndex=4;
    vd.attributes[1].format=MTLVertexFormatFloat3; vd.attributes[1].bufferIndex=4; vd.attributes[1].offset=16;
    vd.layouts[4].stride=32; pd.vertexDescriptor=vd;
    NSError *error=nil;
    id<MTLRenderPipelineState> state=[gpu newRenderPipelineStateWithDescriptor:pd error:&error];
    require(state!=nil,error.description);
    MTLRenderPassDescriptor *pass=[MTLRenderPassDescriptor renderPassDescriptor];
    pass.colorAttachments[0].texture=target; pass.colorAttachments[0].loadAction=MTLLoadActionClear;
    pass.colorAttachments[0].clearColor=MTLClearColorMake(0,0,0,0);
    pass.colorAttachments[0].storeAction=MTLStoreActionStore;
    id<MTLCommandBuffer> cmd=[queue commandBuffer];
    id<MTLRenderCommandEncoder> enc=[cmd renderCommandEncoderWithDescriptor:pass];
    [enc setRenderPipelineState:state]; [enc setVertexBytes:uniforms length:size atIndex:0];
    [enc setVertexBytes:vertices length:sizeof(vertices) atIndex:4];
    [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:6]; [enc endEncoding]; finish(cmd);
    uint32_t pixels[16];
    [target getBytes:pixels bytesPerRow:sizeof(pixels) fromRegion:MTLRegionMake2D(0,0,4,1) mipmapLevel:0];
    NSMutableArray *values=[NSMutableArray new];
    for (unsigned i=0; i<16; ++i) [values addObject:@(pixels[i])];
    return values;
}

static NSArray *inverseVertex(void) {
    float uniforms[28]={0};
    uniforms[0]=2; uniforms[5]=2; uniforms[10]=1; uniforms[15]=1;
    uniforms[17]=90; uniforms[20]=1.57079632679f;
    const int32_t bits[]={8,-4};
    memcpy(uniforms+24,bits,sizeof(bits));
    return numericVertexPixels(@"inverseVaryings",uniforms,sizeof(uniforms));
}

static NSArray *signVertex(void) {
    float uniforms[40]={0};
    uniforms[0]=uniforms[5]=uniforms[10]=uniforms[15]=1;
    const float floats[]={3,-2,0,-5, -4,0,9,0, 8,-3,-2};
    const int32_t ints[]={-7,3,0,4, 2,-6,0,0, -9,11,0};
    memcpy(uniforms+16,floats,sizeof(floats));
    memcpy(uniforms+28,ints,sizeof(ints));
    return numericVertexPixels(@"signVaryings",uniforms,sizeof(uniforms));
}

static NSArray *integerOperations(void) {
    if ([kind isEqual:@"numeric-integers"]) {
        const int32_t extremes[]={INT32_MIN,INT32_MAX,7};
        const int32_t mixed[]={3,-5,-2};
        return [wordProbe(@"integerOps",extremes,sizeof(extremes),14)
            arrayByAddingObjectsFromArray:wordProbe(@"integerOps",mixed,sizeof(mixed),14)];
    }
    id<MTLComputePipelineState> state=computePipeline(function(candidate,@"main0"),nil);
    if ([kind isEqual:@"khronos-trinary"]) {
        // Xcode eliminates the three unused results. The companion kernel
        // above tests the same overloads with observable, nonconstant operands.
        dispatchLanes(state,@[],1);
        return @[];
    }
    const uint32_t trials[][5]={{19,17,0x80000000,0x7fffffff,777},
                                 {91,0xffffffff,0xfffffff1,7,777},{3,11,0x7fffffff,53,777}};
    NSMutableArray *result=[NSMutableArray new];
    for (unsigned i=0; i<3; ++i) {
        id<MTLBuffer> values=words(trials[i],5);
        dispatchLanes(state,@[values],1);
        [result addObjectsFromArray:readWords(values,5)];
    }
    return result;
}

static NSArray *scalarSigns(void) {
    const float trials[][2]={{-3,5},{4,-2},{0,2},{-0.0f,-3}};
    id<MTLComputePipelineState> state=computePipeline(function(candidate,@"main0"),nil);
    NSMutableArray *result=[NSMutableArray new];
    for (unsigned i=0; i<4; ++i) {
        uint32_t data[]={0,0,0,0,0,0,777};
        memcpy(data,trials[i],sizeof(trials[i]));
        id<MTLBuffer> buffer=words(data,7);
        dispatchLanes(state,@[buffer],1);
        [result addObjectsFromArray:[readWords(buffer,7) subarrayWithRange:NSMakeRange(2,5)]];
    }
    return result;
}

static NSArray *crossProductPixel(void) {
    // The three-channel render format is unsigned. Reversing the second
    // operand gives every signed cross-product component a positive witness.
    NSMutableArray *values=[NSMutableArray new];
    for (int sign=-1; sign<=1; sign+=2) {
        const struct { float rgb[3], guard; } block={{sign*2,sign*3,sign*5},777};
        [values addObjectsFromArray:fragmentPixelWithFormat(@"arrayGatherVertex",function(candidate,@"main0"),
            MTLPixelFormatRG11B10Float, ^(id<MTLRenderCommandEncoder> enc) {
                [enc setFragmentBytes:&block length:sizeof(block) atIndex:0];
        })];
    }
    return values;
}

static NSArray *derivativePixels(void) {
    id<MTLTexture> image=samplingTexture(1,1,NO,MTLTextureUsageShaderRead);
    NSMutableArray *result=[NSMutableArray new];
    for (unsigned i=0; i<2; ++i) {
        float base=i ? 12 : 1;
        [result addObjectsFromArray:arrayFragmentPixel(@"derivativeVertex", ^(id<MTLRenderCommandEncoder> enc) {
            [enc setVertexBytes:&base length:sizeof(base) atIndex:0];
            [enc setFragmentTexture:image atIndex:0];
            [enc setFragmentSamplerState:nearestMipSampler() atIndex:0];
        })];
    }
    return result;
}

static NSArray *descriptorPower(void) {
    id<MTLTexture> first=samplingTexture(2,1,NO,MTLTextureUsageShaderRead);
    id<MTLTexture> selected=samplingTexture(2,1,NO,MTLTextureUsageShaderRead);
    const float pixel[]={4,9,16,19};
    [selected replaceRegion:MTLRegionMake2D(0,0,1,1) mipmapLevel:0 withBytes:pixel bytesPerRow:16];
    MTLResourceID ids[]={first.gpuResourceID,selected.gpuResourceID};
    id<MTLBuffer> textures=[gpu newBufferWithBytes:ids length:sizeof(ids) options:MTLResourceStorageModeShared];
    struct { float exponent[3]; uint32_t texture; int32_t origin[2],size[2]; } params={{0.5f,2,0.5f},1,{0,0},{2,2}};
    NSMutableArray *result=[NSMutableArray new];
    for (unsigned trial=0; trial<2; ++trial) {
        if (trial) params.origin[0]=4;
        id<MTLBuffer> info=[gpu newBufferWithBytes:&params length:sizeof(params) options:MTLResourceStorageModeShared];
        const struct { uint64_t vertex,fragment,shared; } addresses={0,0,info.gpuAddress};
        [result addObjectsFromArray:arrayFragmentPixel(@"khronosVertices", ^(id<MTLRenderCommandEncoder> enc) {
            [enc setFragmentBytes:&addresses length:sizeof(addresses) atIndex:0];
            [enc setFragmentBuffer:textures offset:0 atIndex:1];
            for (id<MTLResource> r in @[info,first,selected])
                [enc useResource:r usage:MTLResourceUsageRead stages:MTLRenderStageFragment];
        })];
    }
    return result;
}

static NSArray *halfTranscendentals(void) {
    const MTLPixelFormat formats[]={MTLPixelFormatR16Float,MTLPixelFormatR16Float,MTLPixelFormatRG11B10Float};
    MTLRenderPipelineDescriptor *pd=[MTLRenderPipelineDescriptor new];
    pd.vertexFunction=function(consumer,@"halfMathVertex"); pd.fragmentFunction=function(candidate,@"main0");
    MTLRenderPassDescriptor *pass=[MTLRenderPassDescriptor renderPassDescriptor];
    for (unsigned i=0; i<3; ++i) {
        pd.colorAttachments[i].pixelFormat=formats[i];
        MTLTextureDescriptor *td=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:formats[i] width:1 height:1 mipmapped:NO];
        td.usage=MTLTextureUsageRenderTarget; td.storageMode=MTLStorageModeShared;
        pass.colorAttachments[i].texture=[gpu newTextureWithDescriptor:td];
        pass.colorAttachments[i].loadAction=MTLLoadActionClear;
        pass.colorAttachments[i].storeAction=MTLStoreActionStore;
    }
    NSError *error=nil;
    id<MTLRenderPipelineState> pipeline=[gpu newRenderPipelineStateWithDescriptor:pd error:&error];
    require(pipeline!=nil,error.description);
    id<MTLCommandBuffer> cmd=[queue commandBuffer];
    id<MTLRenderCommandEncoder> enc=[cmd renderCommandEncoderWithDescriptor:pass];
    [enc setRenderPipelineState:pipeline];
    [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    [enc endEncoding]; finish(cmd);
    NSMutableArray *values=[NSMutableArray new];
    for (unsigned i=0; i<3; ++i) {
        uint32_t pixel=0;
        [pass.colorAttachments[i].texture getBytes:&pixel bytesPerRow:i==2 ? 4 : 2
            fromRegion:MTLRegionMake2D(0,0,1,1) mipmapLevel:0];
        if (i==2) [values addObjectsFromArray:@[@(pixel & 2047),@((pixel >> 11) & 2047),@(pixel >> 22)]];
        else [values addObject:@(pixel)];
    }
    return values;
}

static NSArray *fastMath(void) {
    float input[] = {3, 4, 0, 0.5f};
    return wordProbe(@"fastFunctions", input, sizeof(input), 8);
}

static NSArray *highMultiply(void) {
    uint32_t input[] = {0xfffffffdu, 3};
    return wordProbe(@"highMultiply", input, sizeof(input), 6);
}

static NSArray *floatClassification(void) {
    uint32_t input[] = {0x3f800000, 0x80000000, 0x7f800000, 0x7fc12345, 0x3c00, 0x8000, 0x7c00, 0x7e01};
    return wordProbe(@"classify", input, sizeof(input), 9);
}

static NSArray *vectorConstruct(void) {
    float input[] = {1.0006f, -2.25f, 65504.0f};
    return wordProbe(@"convertVectors", input, sizeof(input), 16);
}

static NSArray *maskedVertexOutputs(void) {
    BOOL point = [kind isEqual:@"khronos-mask-point"];
    BOOL clips = [kind isEqual:@"khronos-mask-clip"];
    NSUInteger stride = point || clips ? 16 : 12;
    NSUInteger used = clips ? 16 : point ? 14 : 11;
    id<MTLBuffer> out = [gpu newBufferWithLength:5 * stride * sizeof(float) options:MTLResourceStorageModeShared];
    float *data = out.contents;
    for (NSUInteger i=0; i<5*stride; ++i) data[i] = 777;
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, @"main0"), nil)];
    [enc setBuffer:out offset:0 atIndex:28];
    [enc setStageInRegion:MTLRegionMake2D(0,0,2,2)];
    [enc dispatchThreads:MTLSizeMake(3,2,1) threadsPerThreadgroup:MTLSizeMake(3,1,1)];
    [enc endEncoding];
    finish(cmd);
    NSMutableArray *values = [NSMutableArray new];
    // Ignore record padding. The last record must be untouched by the two out-of-grid lanes.
    for (NSUInteger record=0; record<4; ++record)
        for (NSUInteger j=0; j<used; ++j) [values addObject:@(data[record*stride+j])];
    [values addObject:@(data[4*stride])];
    return values;
}

static NSArray *fixedBuffer(void) {
    uint32_t initial[19];
    for (NSUInteger i=0; i<19; ++i) initial[i] = 91;
    initial[0] = 3; initial[9] = 7; initial[18] = 777;
    id<MTLBuffer> data = words(initial, 19);
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, @"fixed"), nil)];
    [enc setBuffer:data offset:0 atIndex:28];
    [enc dispatchThreads:MTLSizeMake(2,1,1) threadsPerThreadgroup:MTLSizeMake(2,1,1)];
    [enc endEncoding];
    finish(cmd);
    return readWords(data, 19);
}

static NSArray *computeStageAttributes(void) {
    BOOL copy = [kind isEqual:@"khronos-stage-copy"];
    BOOL components = [kind isEqual:@"khronos-stage-components"];
    NSUInteger count = copy ? 1 : components ? 4 : 2;
    const NSUInteger locations[] = {0,1,2,4};
    MTLStageInputOutputDescriptor *input = [MTLStageInputOutputDescriptor stageInputOutputDescriptor];
    uint32_t vertices[2][16];
    for (NSUInteger j=0; j<count; ++j) {
        NSUInteger slot = locations[j];
        input.attributes[slot].format = copy ? MTLAttributeFormatUInt4 : MTLAttributeFormatFloat4;
        input.attributes[slot].bufferIndex = 1;
        input.attributes[slot].offset = j*16;
        for (NSUInteger i=0; i<2; ++i) for (NSUInteger lane=0; lane<4; ++lane) {
            uint32_t v = (uint32_t)(100*i + 10*slot + lane + 1);
            float f = v;
            if (copy) vertices[i][j*4+lane] = v;
            else memcpy(&vertices[i][j*4+lane], &f, sizeof(f));
        }
    }
    input.layouts[1].stride = sizeof(vertices[0]);
    input.layouts[1].stepFunction = MTLStepFunctionThreadPositionInGridX;
    MTLComputePipelineDescriptor *d = [MTLComputePipelineDescriptor new];
    d.computeFunction = function(candidate, @"main0");
    d.stageInputDescriptor = input;
    NSError *error = nil;
    id<MTLComputePipelineState> ps = [gpu newComputePipelineStateWithDescriptor:d options:0 reflection:nil error:&error];
    require(ps != nil, error.description);
    NSUInteger stride = copy ? 4 : components ? 16 : 12;
    id<MTLBuffer> out = [gpu newBufferWithLength:copy ? 16384 : 3*stride*4 options:MTLResourceStorageModeShared];
    memset(out.contents, 0, out.length);
    uint32_t *raw = out.contents;
    raw[2*stride] = 777;
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:ps];
    [enc setBytes:vertices length:sizeof(vertices) atIndex:1];
    [enc setBuffer:out offset:0 atIndex:copy ? 0 : 28];
    [enc setStageInRegion:MTLRegionMake2D(0,0,2,1)];
    [enc dispatchThreads:MTLSizeMake(2,1,1) threadsPerThreadgroup:MTLSizeMake(2,1,1)];
    [enc endEncoding];
    finish(cmd);
    NSMutableArray *values = [NSMutableArray new];
    for (NSUInteger i=0; i<2; ++i) for (NSUInteger j=0; j<stride; ++j) {
        if (components && (j == 0 || j == 2)) continue;
        [values addObject:copy ? @(raw[i*stride+j]) : @(((float *)out.contents)[i*stride+j])];
    }
    [values addObject:@(raw[2*stride])];
    return values;
}

static NSArray *packedLights(void) {
    NSMutableArray *pixels = [NSMutableArray new];
    for (NSNumber *number in @[@0,@3,@5]) {
        int n = number.intValue;
        float ubo[73] = {0};
        for (unsigned i=0; i<4; ++i) {
            ubo[16*i + 10] = i+1;
            ubo[16*i + 11] = i+2;
            ubo[16*i + 12] = 0.5f;
        }
        memcpy(ubo+64, &n, sizeof(n));
        ubo[68] = 3; ubo[71] = 7; ubo[72] = 0.5f;
        id<MTLBuffer> buffer = [gpu newBufferWithBytes:ubo length:sizeof(ubo) options:MTLResourceStorageModeShared];
        [pixels addObjectsFromArray:arrayFragmentPixel(@"khronosVertices", ^(id<MTLRenderCommandEncoder> enc) {
            [enc setFragmentBuffer:buffer offset:0 atIndex:0];
        })];
    }
    return pixels;
}

static NSArray *capturedVertexOutputs(void) {
    const float vertices[][8] = {{1,2,3,1,4,5,6,0}, {7,8,9,1,-1,-2,-3,0}, {-2,3,5,1,11,12,13,0}};
    const float transform[] = {2,0,0,0, 0,3,0,0, 0,0,4,0, 1,-2,3,1};
    id<MTLBuffer> out = [gpu newBufferWithLength:7 * 32 options:MTLResourceStorageModeShared];
    float *data = out.contents;
    for (NSUInteger i=0; i<7*8; ++i) data[i] = 777;
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    NSError *error = nil;
    if ([kind hasSuffix:@"-compute"]) {
        MTLStageInputOutputDescriptor *inputs = [MTLStageInputOutputDescriptor stageInputOutputDescriptor];
        inputs.attributes[0].format = MTLAttributeFormatFloat4;
        inputs.attributes[1].format = MTLAttributeFormatFloat3;
        inputs.attributes[1].offset = 16;
        inputs.attributes[0].bufferIndex = inputs.attributes[1].bufferIndex = 1;
        inputs.layouts[1].stride = 32;
        inputs.layouts[1].stepFunction = MTLStepFunctionThreadPositionInGridX;
        MTLComputePipelineDescriptor *desc = [MTLComputePipelineDescriptor new];
        desc.computeFunction = function(candidate, @"main0");
        desc.stageInputDescriptor = inputs;
        id<MTLComputePipelineState> pipe = [gpu newComputePipelineStateWithDescriptor:desc
            options:MTLPipelineOptionNone reflection:nil error:&error];
        require(pipe != nil, error.description);
        id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
        [enc setComputePipelineState:pipe];
        [enc setBytes:transform length:sizeof(transform) atIndex:0];
        [enc setBytes:vertices length:sizeof(vertices) atIndex:1];
        [enc setBuffer:out offset:0 atIndex:28];
        [enc setStageInRegion:MTLRegionMake2D(0,0,3,2)];
        [enc dispatchThreads:MTLSizeMake(3,2,1) threadsPerThreadgroup:MTLSizeMake(3,1,1)];
        [enc endEncoding];
    } else {
        MTLVertexDescriptor *inputs = [MTLVertexDescriptor vertexDescriptor];
        inputs.attributes[0].format = MTLVertexFormatFloat4;
        inputs.attributes[1].format = MTLVertexFormatFloat3;
        inputs.attributes[1].offset = 16;
        inputs.attributes[0].bufferIndex = inputs.attributes[1].bufferIndex = 1;
        inputs.layouts[1].stride = 32;
        MTLRenderPipelineDescriptor *desc = [MTLRenderPipelineDescriptor new];
        desc.vertexFunction = function(candidate, @"main0");
        desc.vertexDescriptor = inputs;
        desc.rasterizationEnabled = NO;
        desc.colorAttachments[0].pixelFormat = MTLPixelFormatRGBA8Unorm;
        id<MTLRenderPipelineState> pipe = [gpu newRenderPipelineStateWithDescriptor:desc error:&error];
        require(pipe != nil, error.description);
        MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor renderPassDescriptor];
        MTLTextureDescriptor *target = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
            width:1 height:1 mipmapped:NO];
        target.usage = MTLTextureUsageRenderTarget;
        pass.colorAttachments[0].texture = [gpu newTextureWithDescriptor:target];
        pass.colorAttachments[0].loadAction = MTLLoadActionDontCare;
        pass.colorAttachments[0].storeAction = MTLStoreActionDontCare;
        id<MTLRenderCommandEncoder> enc = [cmd renderCommandEncoderWithDescriptor:pass];
        [enc setRenderPipelineState:pipe];
        [enc setVertexBytes:transform length:sizeof(transform) atIndex:0];
        [enc setVertexBytes:vertices length:sizeof(vertices) atIndex:1];
        [enc setVertexBuffer:out offset:0 atIndex:28];
        const uint32_t count = 3;
        [enc setVertexBytes:&count length:sizeof(count) atIndex:29];
        [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3 instanceCount:2 baseInstance:5];
        [enc endEncoding];
    }
    finish(cmd);
    NSMutableArray *values = [NSMutableArray new];
    for (NSUInteger i=0; i<6; ++i)
        for (NSUInteger j=0; j<8; ++j) if (j != 3) [values addObject:@(data[8*i+j])];
    [values addObject:@(data[48])];
    return values;
}

static NSArray *dispatchRegion(void) {
    uint32_t initial[] = {0, 0, 0, 0, 0, 0, 777};
    id<MTLBuffer> out = words(initial, 7);
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, @"dispatchRegion"), nil)];
    [enc setBuffer:out offset:0 atIndex:0];
    [enc setStageInRegion:MTLRegionMake3D(2,3,4,5,6,7)];
    [enc dispatchThreadgroups:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];
    [enc endEncoding];
    finish(cmd);
    return readWords(out, 7);
}

static NSArray *khronosSwizzle(void) {
    MTLTextureDescriptor *d = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
        width:1 height:1 mipmapped:NO];
    d.storageMode = MTLStorageModeShared;
    d.usage = MTLTextureUsageShaderRead;
    id<MTLTexture> input = [gpu newTextureWithDescriptor:d];
    uint8_t rgba[] = {13,47,89,175};
    [input replaceRegion:MTLRegionMake2D(0,0,1,1) mipmapLevel:0 withBytes:rgba bytesPerRow:4];
    d.width = 2;
    d.usage = MTLTextureUsageShaderWrite;
    id<MTLTexture> output = [gpu newTextureWithDescriptor:d];
    id<MTLSamplerState> sampler = [gpu newSamplerStateWithDescriptor:[MTLSamplerDescriptor new]];
    id<MTLComputePipelineState> pipe = computePipeline(function(candidate, @"main0"), nil);
    const uint32_t masks[] = {0, 0x03040506u, 0x00020100u};
    NSMutableArray *result = [NSMutableArray new];
    for (unsigned i = 0; i < 3; ++i) {
        uint8_t pixels[8] = {0,0,0,0, 7,11,17,23};
        [output replaceRegion:MTLRegionMake2D(0,0,2,1) mipmapLevel:0 withBytes:pixels bytesPerRow:8];
        id<MTLCommandBuffer> cmd = [queue commandBuffer];
        id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
        [enc setComputePipelineState:pipe];
        [enc setBytes:&masks[i] length:4 atIndex:30];
        [enc setTexture:input atIndex:0];
        [enc setTexture:output atIndex:1];
        [enc setSamplerState:sampler atIndex:0];
        [enc dispatchThreads:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];
        [enc endEncoding];
        finish(cmd);
        [output getBytes:pixels bytesPerRow:8 fromRegion:MTLRegionMake2D(0,0,2,1) mipmapLevel:0];
        require(memcmp(pixels+4, (uint8_t[]){7,11,17,23}, 4) == 0, @"swizzle wrote outside the destination");
        for (unsigned c = 0; c < 4; ++c) [result addObject:@(pixels[c])];
    }
    return result;
}

static NSArray *khronosInterpolation(void) {
    BOOL pull = [kind isEqual:@"khronos-pull"];
    BOOL multisample = pull || [kind isEqual:@"khronos-interpolation"];
    MTLPixelFormat format = multisample ? MTLPixelFormatRGBA8Unorm : MTLPixelFormatRG8Unorm;
    MTLRenderPipelineDescriptor *rd = [MTLRenderPipelineDescriptor new];
    rd.vertexFunction = function(consumer, pull ? @"pullVertices" : @"interpolationVertices");
    rd.fragmentFunction = function(candidate, @"main0");
    rd.rasterSampleCount = multisample ? 4 : 1;
    rd.colorAttachments[0].pixelFormat = format;
    NSError *error = nil;
    id<MTLRenderPipelineState> pipe = [gpu newRenderPipelineStateWithDescriptor:rd error:&error];
    require(pipe != nil, error.description);
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:format
        width:4 height:4 mipmapped:NO];
    td.storageMode = MTLStorageModeShared;
    td.usage = MTLTextureUsageRenderTarget;
    id<MTLTexture> result = [gpu newTextureWithDescriptor:td];
    MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor renderPassDescriptor];
    MTLRenderPassColorAttachmentDescriptor *attachment = pass.colorAttachments[0];
    attachment.loadAction = MTLLoadActionClear;
    attachment.clearColor = MTLClearColorMake(0,0,0,0);
    if (multisample) {
        td.textureType = MTLTextureType2DMultisample;
        td.sampleCount = 4;
        td.storageMode = MTLStorageModePrivate;
        attachment.texture = [gpu newTextureWithDescriptor:td];
        attachment.resolveTexture = result;
        attachment.storeAction = MTLStoreActionMultisampleResolve;
    } else {
        attachment.texture = result;
        attachment.storeAction = MTLStoreActionStore;
    }
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLRenderCommandEncoder> enc = [cmd renderCommandEncoderWithDescriptor:pass];
    [enc setRenderPipelineState:pipe];
    if (!multisample) {
        const float uv[][2] = {{0,0},{1,0},{0,1}};
        [enc setFragmentBytes:uv length:sizeof(uv) atIndex:0];
    }
    [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    [enc endEncoding];
    finish(cmd);
    unsigned channels = multisample ? 4 : 2;
    uint8_t pixels[64];
    [result getBytes:pixels bytesPerRow:4*channels fromRegion:MTLRegionMake2D(0,0,4,4) mipmapLevel:0];
    NSMutableArray *values = [NSMutableArray new];
    for (unsigned i=0; i<16; ++i) {
        uint32_t color = 0;
        for (unsigned c = 0; c < channels; ++c) color = (color << 8) | pixels[i * channels + c];
        [values addObject:@(color)];
    }
    return values;
}

static NSArray *multisample(void) {
    BOOL addressed = [kind isEqual:@"multisample-sampler"];
    MTLRenderPipelineDescriptor *rd = [MTLRenderPipelineDescriptor new];
    rd.vertexFunction = function(consumer, @"khronosVertices");
    rd.fragmentFunction = function(consumer, @"sampleColor");
    rd.rasterSampleCount = 4;
    rd.colorAttachments[0].pixelFormat = MTLPixelFormatRGBA8Unorm;
    NSError *error = nil;
    id<MTLRenderPipelineState> fill = [gpu newRenderPipelineStateWithDescriptor:rd error:&error];
    require(fill != nil, error.description);
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
        width:3 height:2 mipmapped:NO];
    td.textureType = MTLTextureType2DMultisample;
    td.sampleCount = 4;
    td.storageMode = MTLStorageModePrivate;
    td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
    id<MTLTexture> single = [gpu newTextureWithDescriptor:td];
    td.textureType = MTLTextureType2DMultisampleArray;
    td.arrayLength = 2;
    id<MTLTexture> layers = [gpu newTextureWithDescriptor:td];
    require(single && layers, @"four-sample 2D and array textures required");
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    for (uint32_t i = 0; i < 3; i++) {
        uint32_t base = 10 * i;
        MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor renderPassDescriptor];
        pass.colorAttachments[0].texture = i ? layers : single;
        pass.colorAttachments[0].slice = i ? i - 1 : 0;
        pass.colorAttachments[0].loadAction = MTLLoadActionClear;
        pass.colorAttachments[0].storeAction = MTLStoreActionStore;
        id<MTLRenderCommandEncoder> enc = [cmd renderCommandEncoderWithDescriptor:pass];
        [enc setRenderPipelineState:fill];
        [enc setFragmentBytes:&base length:sizeof(base) atIndex:0];
        [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
        [enc endEncoding];
    }
    uint32_t guards[13];
    memset(guards, 0xff, sizeof(guards));
    id<MTLBuffer> dst = words(guards, addressed ? 13 : 12);
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, addressed ? @"readAddressedSamples" : @"samples"), nil)];
    if (addressed) {
        MTLSamplerDescriptor *sd = [MTLSamplerDescriptor new];
        sd.normalizedCoordinates = NO;
        sd.sAddressMode = sd.tAddressMode = MTLSamplerAddressModeClampToEdge;
        [enc setSamplerState:[gpu newSamplerStateWithDescriptor:sd] atIndex:0];
        sd.sAddressMode = sd.tAddressMode = MTLSamplerAddressModeClampToZero;
        [enc setSamplerState:[gpu newSamplerStateWithDescriptor:sd] atIndex:1];
    }
    [enc setTexture:single atIndex:1];
    [enc setTexture:layers atIndex:3];
    [enc setBuffer:dst offset:0 atIndex:2];
    [enc dispatchThreads:MTLSizeMake(4, 1, 1) threadsPerThreadgroup:MTLSizeMake(4, 1, 1)];
    [enc endEncoding];
    finish(cmd);
    return readWords(dst, addressed ? 13 : 12);
}
static id<MTLAccelerationStructure> buildAcceleration(MTLAccelerationStructureDescriptor *desc) {
    MTLAccelerationStructureSizes sizes = [gpu accelerationStructureSizesWithDescriptor:desc];
    id<MTLAccelerationStructure> scene = [gpu newAccelerationStructureWithSize:sizes.accelerationStructureSize];
    id<MTLBuffer> scratch = [gpu newBufferWithLength:sizes.buildScratchBufferSize options:MTLResourceStorageModePrivate];
    id<MTLCommandBuffer> build = [queue commandBuffer];
    id<MTLAccelerationStructureCommandEncoder> builder = [build accelerationStructureCommandEncoder];
    [builder buildAccelerationStructure:scene descriptor:desc scratchBuffer:scratch scratchBufferOffset:0];
    [builder endEncoding];
    finish(build);
    return scene;
}

static id<MTLAccelerationStructure> primitiveScene(BOOL forBox, BOOL opaqueTriangle) {
    const float triangle[] = {0,0,0, 1,0,0, 0,1,0};
    MTLAccelerationStructureTriangleGeometryDescriptor *geom = [MTLAccelerationStructureTriangleGeometryDescriptor descriptor];
    geom.vertexBuffer = [gpu newBufferWithBytes:triangle length:sizeof(triangle) options:MTLResourceStorageModeShared];
    geom.vertexFormat = MTLAttributeFormatFloat3;
    geom.vertexStride = 12;
    geom.triangleCount = 1;
    geom.opaque = opaqueTriangle;
    MTLPrimitiveAccelerationStructureDescriptor *desc = [MTLPrimitiveAccelerationStructureDescriptor descriptor];
    if (forBox) {
        const float bounds[] = {1,0,0,2,1,0.25f};
        MTLAccelerationStructureBoundingBoxGeometryDescriptor *box = [MTLAccelerationStructureBoundingBoxGeometryDescriptor descriptor];
        box.boundingBoxBuffer = [gpu newBufferWithBytes:bounds length:sizeof(bounds) options:MTLResourceStorageModeShared];
        box.boundingBoxCount = 1;
        box.boundingBoxStride = sizeof(bounds);
        box.opaque = NO;
        desc.geometryDescriptors = @[box];
    } else desc.geometryDescriptors = @[geom];
    return buildAcceleration(desc);
}

static id<MTLAccelerationStructure> instanceScene(NSArray<id<MTLAccelerationStructure>> *primitives) {
    MTLAccelerationStructureUserIDInstanceDescriptor instances[2] = {0};
    require(primitives.count <= 2, @"too many ray probe instances");
    for (NSUInteger n=0; n<primitives.count; ++n) {
        for (unsigned i=0; i<3; ++i) instances[n].transformationMatrix.columns[i].elements[i] = 1;
        instances[n].transformationMatrix.columns[3].x = 2;
        instances[n].mask = 255;
        instances[n].userID = n ? 53 : 37;
        instances[n].accelerationStructureIndex = (uint32_t)n;
        instances[n].options = MTLAccelerationStructureInstanceOptionTriangleFrontFacingWindingCounterClockwise;
    }
    MTLInstanceAccelerationStructureDescriptor *desc = [MTLInstanceAccelerationStructureDescriptor descriptor];
    desc.instanceDescriptorType = MTLAccelerationStructureInstanceDescriptorTypeUserID;
    desc.instanceDescriptorBuffer = [gpu newBufferWithBytes:instances length:primitives.count*sizeof(instances[0])
        options:MTLResourceStorageModeShared];
    desc.instanceCount = primitives.count;
    desc.instancedAccelerationStructures = primitives;
    return buildAcceleration(desc);
}

static NSArray *rayQueryValues(void) {
    NSArray *primitives = @[primitiveScene(NO, NO),primitiveScene(YES, NO)];
    id<MTLAccelerationStructure> scene = instanceScene(primitives);
    float initial[5*22];
    for (unsigned i=0; i<5*22; ++i) initial[i] = -7;
    id<MTLBuffer> out = [gpu newBufferWithBytes:initial length:sizeof(initial) options:MTLResourceStorageModeShared];
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, @"traceInstances"),nil)];
    [enc setAccelerationStructure:scene atBufferIndex:0];
    for (id<MTLAccelerationStructure> primitive in primitives) [enc useResource:primitive usage:MTLResourceUsageRead];
    [enc setBuffer:out offset:0 atIndex:1];
    [enc dispatchThreads:MTLSizeMake(5,1,1) threadsPerThreadgroup:MTLSizeMake(5,1,1)];
    [enc endEncoding];
    finish(cmd);
    NSMutableArray *values = [NSMutableArray new];
    const float *p = out.contents;
    for (unsigned i=0; i<5*22; ++i) [values addObject:@(p[i])];
    return values;
}

static NSArray *rayQueryPixels(void) {
    id<MTLAccelerationStructure> primitive = primitiveScene(NO, YES), scene = instanceScene(@[primitive]);
    NSMutableArray *values = [NSMutableArray new];
    for (NSNumber *u in @[@1.0625,@1.375]) {
        float sample[] = {u.floatValue,0.5625f,0.25f,1};
        id<MTLBuffer> input = [gpu newBufferWithBytes:sample length:sizeof(sample) options:MTLResourceStorageModeShared];
        [values addObjectsFromArray:arrayFragmentPixel(@"rayVertex", ^(id<MTLRenderCommandEncoder> enc) {
            [enc setVertexBuffer:input offset:0 atIndex:0];
            [enc setFragmentAccelerationStructure:scene atBufferIndex:0];
            [enc useResource:primitive usage:MTLResourceUsageRead stages:MTLRenderStageFragment];
        })];
    }
    return values;
}

static NSArray *rayDescriptorVisibility(void) {
    id<MTLAccelerationStructure> primitive = primitiveScene(NO, YES), scene = instanceScene(@[primitive]);
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
        width:1 height:1 mipmapped:NO];
    td.usage = MTLTextureUsageShaderRead; td.storageMode = MTLStorageModeShared;
    id<MTLTexture> texture = [gpu newTextureWithDescriptor:td];
    uint32_t zero = 0;
    [texture replaceRegion:MTLRegionMake2D(0,0,1,1) mipmapLevel:0 withBytes:&zero bytesPerRow:4];
    MTLSamplerDescriptor *sd = [MTLSamplerDescriptor new];
    sd.supportArgumentBuffers = YES;
    id<MTLSamplerState> sampler = [gpu newSamplerStateWithDescriptor:sd];
    uint64_t imageID = texture.gpuResourceID._impl, sceneID = scene.gpuResourceID._impl;
    uint64_t samplerIDs[9];
    for (unsigned i=0; i<9; ++i) samplerIDs[i] = sampler.gpuResourceID._impl;
    id<MTLBuffer> textures = [gpu newBufferWithBytes:&imageID length:8 options:MTLResourceStorageModeShared];
    id<MTLBuffer> samplers = [gpu newBufferWithBytes:samplerIDs length:sizeof(samplerIDs) options:MTLResourceStorageModeShared];
    id<MTLBuffer> scenes = [gpu newBufferWithBytes:&sceneID length:8 options:MTLResourceStorageModeShared];
    const uint32_t ssboWords[] = {0,0};
    id<MTLBuffer> ssbo = words(ssboWords,2), ubo = words(&zero,1);
    uint64_t descriptors[124][2] = {0};
    descriptors[0][0] = ssbo.gpuAddress;
    descriptors[0][1] = descriptors[123][1] = sizeof(ssboWords);
    id<MTLBuffer> storage = [gpu newBufferWithBytes:descriptors length:sizeof(descriptors) options:MTLResourceStorageModeShared];
    NSArray *tables = @[textures,samplers,textures,samplers,storage,addressTable(@[ubo]),textures,scenes];
    td.usage = MTLTextureUsageRenderTarget;
    MTLRenderPipelineDescriptor *pd = [MTLRenderPipelineDescriptor new];
    pd.vertexFunction = function(consumer,@"rayDescriptorVertex");
    pd.fragmentFunction = function(candidate,@"main0");
    pd.colorAttachments[0].pixelFormat = td.pixelFormat;
    pd.colorAttachments[0].writeMask = MTLColorWriteMaskNone;
    NSError *error = nil;
    id<MTLRenderPipelineState> pipe = [gpu newRenderPipelineStateWithDescriptor:pd error:&error];
    require(pipe != nil,error.description);
    NSMutableArray *values = [NSMutableArray new];
    for (unsigned discard=0; discard<2; ++discard) {
        *(uint32_t *)ssbo.contents = discard ? 2 : 0;
        uint64_t initial = 0;
        id<MTLBuffer> count = [gpu newBufferWithBytes:&initial length:8 options:MTLResourceStorageModeShared];
        MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor renderPassDescriptor];
        pass.visibilityResultBuffer = count;
        pass.colorAttachments[0].texture = [gpu newTextureWithDescriptor:td];
        id<MTLCommandBuffer> cmd = [queue commandBuffer];
        id<MTLRenderCommandEncoder> enc = [cmd renderCommandEncoderWithDescriptor:pass];
        [enc setRenderPipelineState:pipe];
        [enc setVisibilityResultMode:MTLVisibilityResultModeCounting offset:0];
        for (NSUInteger i=0; i<tables.count; ++i) [enc setFragmentBuffer:tables[i] offset:0 atIndex:i];
        for (id<MTLResource> resource in @[ssbo,ubo,texture,scene,primitive])
            [enc useResource:resource usage:MTLResourceUsageRead stages:MTLRenderStageFragment];
        [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
        [enc endEncoding];
        finish(cmd);
        [values addObject:@(*(uint64_t *)count.contents)];
    }
    return values;
}

static NSArray *traceRays(void) {
    id<MTLAccelerationStructure> scene = primitiveScene(NO, NO);
    id<MTLFunction> callback = function(candidate, @"acceptTriangle");
    id<MTLComputePipelineState> pipe = computePipeline(function(consumer, @"trace"), callback);
    MTLIntersectionFunctionTableDescriptor *td = [MTLIntersectionFunctionTableDescriptor new];
    td.functionCount = 1;
    id<MTLIntersectionFunctionTable> table = [pipe newIntersectionFunctionTableWithDescriptor:td];
    [table setFunction:[pipe functionHandleWithFunction:callback] atIndex:0];
    uint32_t initial[] = {99, 99};
    id<MTLBuffer> hits = words(initial, 2);
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:pipe];
    [enc setAccelerationStructure:scene atBufferIndex:0];
    [enc setIntersectionFunctionTable:table atBufferIndex:1];
    [enc setBuffer:hits offset:0 atIndex:2];
    [enc dispatchThreads:MTLSizeMake(2, 1, 1) threadsPerThreadgroup:MTLSizeMake(2, 1, 1)];
    [enc endEncoding];
    finish(cmd);
    return readWords(hits, 2);
}
static id<MTLRenderPipelineState> rasterPipeline(BOOL mesh) {
    NSError *error = nil;
    id<MTLRenderPipelineState> pipe;
    if (mesh) {
        MTLMeshRenderPipelineDescriptor *d = [MTLMeshRenderPipelineDescriptor new];
        d.colorAttachments[0].pixelFormat = MTLPixelFormatRGBA8Unorm;
        d.objectFunction = stage(@"object", @"makePayload");
        d.meshFunction = stage(@"mesh", @"emitTriangle");
        d.fragmentFunction = stage(@"fragment", @"shade");
        pipe = [gpu newRenderPipelineStateWithMeshDescriptor:d options:0 reflection:nil error:&error];
    } else {
        MTLRenderPipelineDescriptor *d = [MTLRenderPipelineDescriptor new];
        d.colorAttachments[0].pixelFormat = MTLPixelFormatRGBA8Unorm;
        if ([kind isEqual:@"comaps-rect"] || [kind hasPrefix:@"comaps-depth"]) {
            BOOL depth = [kind hasPrefix:@"comaps-depth"];
            d.vertexFunction = function(candidate, depth ? @"vsCleaner" : @"vsDebugRect");
            NSString *fragment = [kind isEqual:@"comaps-depth-only"] ? @"fsClearDepth" : @"fsClearColorAndDepth";
            d.fragmentFunction = function(candidate, depth ? fragment : @"fsDebugRect");
            if (depth) d.depthAttachmentPixelFormat = MTLPixelFormatDepth32Float;
            MTLVertexDescriptor *vd = [MTLVertexDescriptor vertexDescriptor];
            vd.attributes[0].format = MTLVertexFormatFloat2;
            vd.attributes[0].bufferIndex = 0;
            vd.layouts[0].stride = 8;
            d.vertexDescriptor = vd;
        } else if ([kind isEqual:@"khronos-clip"]) {
            d.vertexFunction = function(candidate, @"main0");
            d.fragmentFunction = function(consumer, @"clipColor");
            MTLVertexDescriptor *vd = [MTLVertexDescriptor vertexDescriptor];
            vd.attributes[0].format = MTLVertexFormatFloat4;
            vd.attributes[0].bufferIndex = 0;
            vd.layouts[0].stride = 16;
            d.vertexDescriptor = vd;
        } else if ([kind isEqual:@"khronos-vertex"] || [kind hasSuffix:@"return-array"]) {
            d.vertexFunction = function(candidate, @"main0");
            d.fragmentFunction = function(consumer, [kind hasSuffix:@"return-array"] ? @"clipColor" : @"copiedColor");
            MTLVertexDescriptor *vd = [MTLVertexDescriptor vertexDescriptor];
            for (unsigned i = 0; i < 2; i++) {
                vd.attributes[i].format = MTLVertexFormatFloat4;
                vd.attributes[i].offset = 16 * i;
                vd.attributes[i].bufferIndex = 0;
            }
            vd.layouts[0].stride = 32;
            d.vertexDescriptor = vd;
        } else if ([kind isEqual:@"khronos-fragment"] || [kind isEqual:@"helper"]) {
            d.vertexFunction = function(consumer, @"khronosVertices");
            d.fragmentFunction = function(candidate, [kind isEqual:@"helper"] ? @"helper" : @"main0");
        } else {
            d.vertexFunction = stage(@"vertex", @"origin");
            d.fragmentFunction = stage(@"fragment", @"shade");
        }
        pipe = [gpu newRenderPipelineStateWithDescriptor:d error:&error];
    }
    require(pipe != nil, error.description);
    return pipe;
}
static id<MTLRenderPipelineState> tilePipeline(id<MTLFunction> fn) {
    MTLTileRenderPipelineDescriptor *d = [MTLTileRenderPipelineDescriptor new];
    d.colorAttachments[0].pixelFormat = MTLPixelFormatRGBA8Unorm;
    d.tileFunction = fn;
    d.rasterSampleCount = 1;
    d.threadgroupSizeMatchesTileSize = YES;
    NSError *error = nil;
    id<MTLRenderPipelineState> p = [gpu newRenderPipelineStateWithTileDescriptor:d options:0 reflection:nil error:&error];
    require(p != nil, error.description);
    return p;
}
static NSArray *draw(void) {
    BOOL tile = [kind isEqual:@"tile"];
    BOOL mesh = [kind isEqual:@"mesh"] || [kind isEqual:@"object"];
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
        width:16 height:16 mipmapped:NO];
    td.usage = MTLTextureUsageRenderTarget;
    td.storageMode = MTLStorageModeShared;
    id<MTLTexture> target = [gpu newTextureWithDescriptor:td];
    MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor renderPassDescriptor];
    pass.colorAttachments[0].texture = target;
    pass.colorAttachments[0].loadAction = MTLLoadActionClear;
    pass.colorAttachments[0].storeAction = MTLStoreActionStore;
    pass.colorAttachments[0].clearColor = MTLClearColorMake(0, 1, 0, 1);
    BOOL writeDepth = [kind hasPrefix:@"comaps-depth"];
    id<MTLBuffer> depthValues = nil;
    if (writeDepth) {
        td.pixelFormat = MTLPixelFormatDepth32Float;
        td.storageMode = MTLStorageModePrivate;
        pass.depthAttachment.texture = [gpu newTextureWithDescriptor:td];
        pass.depthAttachment.loadAction = MTLLoadActionClear;
        pass.depthAttachment.storeAction = MTLStoreActionStore;
        pass.depthAttachment.clearDepth = 0.25;
        depthValues = [gpu newBufferWithLength:16 * 256 options:MTLResourceStorageModeShared];
    }
    id<MTLRenderPipelineState> pipe = tile ? tilePipeline(function(candidate, @"fillTile")) : rasterPipeline(mesh);
    id<MTLRenderPipelineState> reader = nil;
    id<MTLBuffer> buffer = nil;
    if (tile) {
        reader = tilePipeline(function(consumer, @"readTile"));
        pass.imageblockSampleLength = MAX(pipe.imageblockSampleLength, reader.imageblockSampleLength);
        pass.tileWidth = pass.tileHeight = 16;
        buffer = [gpu newBufferWithLength:256*sizeof(float) options:MTLResourceStorageModeShared];
        memset(buffer.contents, 0xff, buffer.length);
    }
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLRenderCommandEncoder> enc = [cmd renderCommandEncoderWithDescriptor:pass];
    [enc setRenderPipelineState:pipe];
    if (tile) {
        [enc dispatchThreadsPerTile:MTLSizeMake(16, 16, 1)];
#if TARGET_OS_OSX
        [enc memoryBarrierWithScope:MTLBarrierScopeRenderTargets afterStages:MTLRenderStageTile beforeStages:MTLRenderStageTile];
#endif
        [enc setRenderPipelineState:reader];
        [enc setTileBuffer:buffer offset:0 atIndex:0];
        [enc dispatchThreadsPerTile:MTLSizeMake(16, 16, 1)];
    } else if (mesh) {
        [enc drawMeshThreadgroups:MTLSizeMake(1, 1, 1) threadsPerObjectThreadgroup:MTLSizeMake(1, 1, 1)
            threadsPerMeshThreadgroup:MTLSizeMake(1, 1, 1)];
    } else if ([kind isEqual:@"comaps-rect"] || writeDepth) {
        const float xy[][2] = {{-1,-1}, {3,-1}, {-1,3}};
        const float color[] = {0.75f,0.25f,0,1};
        [enc setVertexBytes:xy length:sizeof(xy) atIndex:0];
        [enc setFragmentBytes:color length:sizeof(color) atIndex:0];
        if (writeDepth) {
            MTLDepthStencilDescriptor *state = [MTLDepthStencilDescriptor new];
            state.depthWriteEnabled = YES;
            state.depthCompareFunction = MTLCompareFunctionAlways;
            [enc setDepthStencilState:[gpu newDepthStencilStateWithDescriptor:state]];
        }
        [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    } else if ([kind isEqual:@"khronos-clip"]) {
        const float positions[][4] = {{-1,-1,0,1}, {3,-1,0,1}, {-1,3,0,1}};
        [enc setVertexBytes:positions length:sizeof(positions) atIndex:0];
        [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    } else if ([kind isEqual:@"khronos-vertex"]) {
        const float data[][8] = {{-1,-1,0,1, 0,1,1,1}, {3,-1,0,1, 0,1,1,1}, {-1,3,0,1, 0,1,1,1}};
        [enc setVertexBytes:data length:sizeof(data) atIndex:0];
        [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    } else if ([kind hasSuffix:@"return-array"]) {
        const float data[][8] = {{97,97,97,97,-11,-11,-10,-9}, {97,97,97,97,-7,-11,-10,-9},
                                 {97,97,97,97,-11,-7,-10,-9}};
        [enc setVertexBytes:data length:sizeof(data) atIndex:0];
        [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    } else {
        [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
    }
    [enc endEncoding];
    if (writeDepth) {
        id<MTLBlitCommandEncoder> blit = [cmd blitCommandEncoder];
        [blit copyFromTexture:pass.depthAttachment.texture sourceSlice:0 sourceLevel:0
                 sourceOrigin:MTLOriginMake(0,0,0) sourceSize:MTLSizeMake(16,16,1)
                     toBuffer:depthValues destinationOffset:0 destinationBytesPerRow:256 destinationBytesPerImage:4096];
        [blit endEncoding];
    }
    finish(cmd);
    if (writeDepth) for (unsigned y = 0; y < 16; ++y) {
        const float *row = (const float *)((const char *)depthValues.contents + 256*y);
        for (unsigned x = 0; x < 16; ++x) require(row[x] == 1.0f, @"incorrect fragment depth");
    }
    if (tile) {
        const float *p = buffer.contents;
        for (unsigned i = 0; i < 256; i++) require(isfinite(p[i]) && p[i] == p[0], @"inconsistent tile");
        return @[@(p[0]), @256];
    }
    uint8_t pixels[256][4];
    [target getBytes:pixels bytesPerRow:64 fromRegion:MTLRegionMake2D(0,0,16,16) mipmapLevel:0];
    if ([kind isEqual:@"khronos-clip"] || [kind isEqual:@"helper"]) {
        unsigned red = 0;
        for (unsigned i = 0; i < 256; i++) {
            BOOL inside = i % 16 >= 8 && ([kind isEqual:@"helper"] || i / 16 < 8);
            const uint8_t expected[] = {inside ? 255 : 0, inside ? 0 : 255, 0, 255};
            require(memcmp(pixels[i], expected, 4) == 0, @"clip planes changed pixel coverage");
            red += inside;
        }
        return @[@(red), @(256-red)];
    }
    for (unsigned i = 1; i < 256; i++) require(memcmp(pixels[0], pixels[i], 4) == 0, @"nonuniform framebuffer");
    return @[@(pixels[0][0]), @(pixels[0][1]), @(pixels[0][2]), @(pixels[0][3]), @256];
}

static NSDictionary *functionConstants(id<MTLFunction> fn) {
    NSMutableDictionary *info = [NSMutableDictionary new];
    for (MTLFunctionConstant *c in fn.functionConstantsDictionary.allValues) {
        info[c.name] = @[@(c.index), @(c.type), @(c.required)];
    }
    return info;
}

static id<MTLComputePipelineState> specializeWith(NSString *name, NSDictionary *expected,
                                                   MTLFunctionConstantValues *constants) {
    NSDictionary *actual = functionConstants(function(candidate, name));
    require([expected isEqual:actual], [NSString stringWithFormat:@"function constants for %@: %@",name,actual]);
    NSError *error = nil;
    id<MTLFunction> fn = [candidate newFunctionWithName:name constantValues:constants error:&error];
    require(fn != nil, error.description);
    return computePipeline(fn, nil);
}

static NSArray *constantDimensions(void) {
    const uint32_t grid[] = {2,3,7,11,13,15,11}, initial[] = {0,0,777};
    id<MTLBuffer> out = words(initial, 3);
    dispatchLanes(computePipeline(function(candidate, @"gridAt"), nil), @[words(grid,7),out], 2);
    return readWords(out, 3);
}

static NSArray *constantBlockPixels(void) {
    NSMutableArray *values = [NSMutableArray new];
    const float colors[] = {2,3,5,7,11,13,17,19};
    id<MTLBuffer> data = [gpu newBufferWithBytes:colors length:sizeof(colors) options:MTLResourceStorageModeShared];
    for (int index = 0; index < 2; ++index) {
        [values addObjectsFromArray:arrayFragmentPixel(@"bufferIndexVertex", ^(id<MTLRenderCommandEncoder> enc) {
            [enc setVertexBytes:&index length:sizeof(index) atIndex:0];
            [enc setFragmentBuffer:data offset:0 atIndex:0];
        })];
    }
    return values;
}

static NSArray *specializedStorage(void) {
    NSDictionary *reflection = @{@"offset":@[@9,@(MTLDataTypeLong),@NO], @"mask":@[@23,@(MTLDataTypeULong),@NO],
                                 @"lanes":@[@31,@(MTLDataTypeUInt2),@NO]};
    NSMutableArray *values = [NSMutableArray new];
    for (unsigned option = 0; option < 2; ++option) {
        MTLFunctionConstantValues *constants = [MTLFunctionConstantValues new];
        if (option) {
            int64_t offset = 0x100000006ll;
            uint64_t mask = 0x200000009ull;
            const uint32_t lanes[] = {19,37};
            [constants setConstantValue:&offset type:MTLDataTypeLong atIndex:9];
            [constants setConstantValue:&mask type:MTLDataTypeULong withName:@"mask"];
            [constants setConstantValue:lanes type:MTLDataTypeUInt2 atIndex:31];
        }
        uint64_t initial[] = {0,0,0,0,777};
        id<MTLBuffer> out = [gpu newBufferWithBytes:initial length:sizeof(initial) options:MTLResourceStorageModeShared];
        dispatchLanes(specializeWith(@"readSettings",reflection,constants), @[out],1);
        const uint64_t *p = out.contents;
        [values addObjectsFromArray:@[@(p[0]),@(p[1]),@(p[2]),@(p[3]),@(p[4])]];
    }
    return values;
}

static NSArray *specializedMemberArray(void) {
    NSMutableArray *values = [NSMutableArray new];
    for (unsigned option = 0; option < 2; ++option) {
        MTLFunctionConstantValues *constants = [MTLFunctionConstantValues new];
        int32_t e = 17;
        if (option) [constants setConstantValue:&e type:MTLDataTypeInt atIndex:3];
        uint32_t data[1051];
        for (unsigned i = 0; i < 1051; ++i) data[i] = 777;
        const uint32_t v[] = {3,5,7}, w[] = {11,13,17};
        memcpy(data+600, v, sizeof(v));
        memcpy(data+700, w, sizeof(w));
        id<MTLBuffer> storage = words(data,1051);
        dispatchLanes(specializeWith(@"main0",@{@"e_tmp":@[@3,@(MTLDataTypeInt),@NO]},constants),@[storage],3);
        uint32_t *p = storage.contents;
        [values addObjectsFromArray:@[@(p[700]),@(p[701]),@(p[702]),@(p[699]),@(p[703])]];
        require(!memcmp(p,data,700*sizeof(*p)) && !memcmp(p+703,data+703,348*sizeof(*p)), @"write escaped member w");
    }
    return values;
}

static NSArray *specializedComposite(void) {
    NSMutableArray *values = [NSMutableArray new];
    for (unsigned option = 0; option < 2; ++option) {
        MTLFunctionConstantValues *constants = [MTLFunctionConstantValues new];
        int32_t number = 17;
        if (option) [constants setConstantValue:&number type:MTLDataTypeInt atIndex:0];
        const uint32_t input[10] = {3,(uint32_t)-5,11}, initial[10] = {0,0,0,777};
        id<MTLBuffer> out = words(initial,10);
        dispatchLanes(specializeWith(@"main0",@{@"_9_tmp":@[@0,@(MTLDataTypeInt),@NO]},constants),@[out,words(input,10)],3);
        [values addObjectsFromArray:readWords(out,4)];
    }
    return values;
}

static NSArray *longCasts(void) {
    NSMutableArray *values = [NSMutableArray new];
    NSDictionary *reflection = @{@"base_val_tmp":@[@0,@(MTLDataTypeInt),@NO], @"shift_val_tmp":@[@1,@(MTLDataTypeLong),@NO]};
    for (unsigned option = 0; option < 3; ++option) {
        MTLFunctionConstantValues *constants = [MTLFunctionConstantValues new];
        int32_t base = 84;
        int64_t shift = 0x100000002ll;
        if (option) [constants setConstantValue:&base type:MTLDataTypeInt atIndex:0];
        if (option == 2) [constants setConstantValue:&shift type:MTLDataTypeLong atIndex:1];
        const uint32_t initial[] = {0,777}, input[] = {11};
        id<MTLBuffer> out = words(initial,2);
        dispatchLanes(specializeWith(@"main0",reflection,constants),@[out,words(input,1)],1);
        [values addObjectsFromArray:readWords(out,2)];
    }
    return values;
}

static NSArray *compositeArray(void) {
    NSMutableArray *values = [NSMutableArray new];
    for (unsigned option = 0; option < 2; ++option) {
        MTLFunctionConstantValues *constants = [MTLFunctionConstantValues new];
        float x = 8.5f;
        if (option) [constants setConstantValue:&x type:MTLDataTypeFloat atIndex:0];
        const uint32_t initial[] = {0,0,777};
        id<MTLBuffer> out = words(initial,3);
        // Both local lanes write the same output. Dispatch lane zero alone.
        dispatchLanes(specializeWith(@"main0",@{@"X_tmp":@[@0,@(MTLDataTypeFloat),@NO]},constants),@[out],1);
        const float *p = out.contents;
        [values addObjectsFromArray:@[@(p[0]),@(p[1]),@(((uint32_t *)out.contents)[2])]];
    }
    return values;
}

static NSArray *specialization(BOOL khronos) {
    NSMutableArray *values = [NSMutableArray new];
    for (NSString *name in (khronos ? @[@"main0"] : @[@"required", @"optional"])) {
        BOOL required = [name isEqual:@"required"];
        NSMutableDictionary *expected = [NSMutableDictionary new];
        expected[khronos ? @"foo_tmp" : @"delta"] = @[@(khronos ? 0 : 301), @(MTLDataTypeInt), @NO];
        if (required) expected[@"enable"] = @[@7, @(MTLDataTypeBool), @YES];
        require([expected isEqual:functionConstants(function(candidate, name))], @"function-constant reflection differs");
        for (int i=0; i<(required ? 3 : 2); ++i) {
            MTLFunctionConstantValues *constants = [MTLFunctionConstantValues new];
            bool enabled = i != 2;
            int32_t delta = khronos ? 5 : 7;
            if (required) [constants setConstantValue:&enabled type:MTLDataTypeBool atIndex:7];
            if (i) [constants setConstantValue:&delta type:MTLDataTypeInt withName:khronos ? @"foo_tmp" : @"delta"];
            NSError *error = nil;
            id<MTLFunction> fn = [candidate newFunctionWithName:name constantValues:constants error:&error];
            require(fn != nil, error.description);
            uint32_t initial = 10;
            id<MTLBuffer> data = words(&initial, 1);
            id<MTLCommandBuffer> cmd = [queue commandBuffer];
            id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
            [enc setComputePipelineState:computePipeline(fn, nil)];
            [enc setBuffer:data offset:0 atIndex:0];
            [enc dispatchThreads:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];
            [enc endEncoding];
            finish(cmd);
            [values addObject:khronos ? @(*(float *)data.contents) : @(*(int32_t *)data.contents)];
        }
    }
    return values;
}

static NSArray *khronosArguments(BOOL textures) {
    id<MTLFunction> fn = function(candidate, @"main0");
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(fn, nil)];
    id<MTLBuffer> output = nil;
    id<MTLTexture> target = nil;
    if (textures) {
        const uint8_t pixels[] = {3,11,19,47, 71,89,101,127};
        MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
            width:2 height:1 mipmapped:NO];
        td.storageMode = MTLStorageModeShared;
        td.usage = MTLTextureUsageShaderRead;
        id<MTLTexture> src = [gpu newTextureWithDescriptor:td];
        [src replaceRegion:MTLRegionMake2D(0,0,2,1) mipmapLevel:0 withBytes:pixels bytesPerRow:8];
        td.usage = MTLTextureUsageShaderWrite;
        target = [gpu newTextureWithDescriptor:td];
        id<MTLArgumentEncoder> ae = [fn newArgumentEncoderWithBufferIndex:0];
        require(ae != nil && ae.encodedLength > 0, @"missing texture argument encoder");
        id<MTLBuffer> args = [gpu newBufferWithLength:ae.encodedLength options:MTLResourceStorageModeShared];
        [ae setArgumentBuffer:args offset:0];
        [ae setTexture:target atIndex:0];
        [ae setTexture:src atIndex:1];
        [enc setBuffer:args offset:0 atIndex:0];
        [enc useResource:src usage:MTLResourceUsageRead];
        [enc useResource:target usage:MTLResourceUsageWrite];
    } else {
        const float vectors[][4] = {{1,2,3,4}, {10,20,30,40}};
        for (NSUInteger i=0; i<2; ++i) {
            id<MTLArgumentEncoder> ae = [fn newArgumentEncoderWithBufferIndex:i];
            require(ae != nil && ae.encodedLength > 0, @"missing pointer argument encoder");
            id<MTLBuffer> args = [gpu newBufferWithLength:ae.encodedLength options:MTLResourceStorageModeShared];
            id<MTLBuffer> data = [gpu newBufferWithBytes:vectors[i] length:16 options:MTLResourceStorageModeShared];
            [ae setArgumentBuffer:args offset:0];
            [ae setBuffer:data offset:0 atIndex:0];
            [enc setBuffer:args offset:0 atIndex:i];
            [enc useResource:data usage:MTLResourceUsageRead];
        }
        output = [gpu newBufferWithLength:16 options:MTLResourceStorageModeShared];
        [enc setBuffer:output offset:0 atIndex:2];
        [enc setBytes:vectors[0] length:16 atIndex:3];
    }
    [enc dispatchThreads:MTLSizeMake(textures ? 2 : 1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];
    [enc endEncoding];
    finish(cmd);
    if (textures) {
        uint8_t actual[8];
        [target getBytes:actual bytesPerRow:8 fromRegion:MTLRegionMake2D(0,0,2,1) mipmapLevel:0];
        NSMutableArray *result = [NSMutableArray new];
        for (unsigned i=0; i<8; ++i) [result addObject:@(actual[i])];
        return result;
    }
    const float *v = output.contents;
    return @[@(v[0]), @(v[1]), @(v[2]), @(v[3])];
}

static NSArray *resourceArrays(void) {
    id<MTLFunction> fn = function(candidate, @"readArrays");
    id<MTLArgumentEncoder> table = [fn newArgumentEncoderWithBufferIndex:3];
    require(table != nil, @"missing array argument encoder");
    id<MTLBuffer> arguments = [gpu newBufferWithLength:table.encodedLength options:MTLResourceStorageModeShared];
    [table setArgumentBuffer:arguments offset:0];
    MTLSamplerDescriptor *sd = [MTLSamplerDescriptor new];
    sd.supportArgumentBuffers = YES;
    id<MTLSamplerState> sampler = [gpu newSamplerStateWithDescriptor:sd];
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(fn, nil)];
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatR8Unorm
        width:1 height:1 mipmapped:NO];
    td.storageMode = MTLStorageModeShared;
    td.usage = MTLTextureUsageShaderRead;
    const uint8_t colors[] = {3, 11, 19, 47};
    for (unsigned i = 0; i < 4; ++i) {
        id<MTLTexture> texture = [gpu newTextureWithDescriptor:td];
        [texture replaceRegion:MTLRegionMake2D(0,0,1,1) mipmapLevel:0 withBytes:&colors[i] bytesPerRow:1];
        if (i < 2) {
            [enc setTexture:texture atIndex:2+i];
        } else {
            [table setTexture:texture atIndex:i-1];
            [enc useResource:texture usage:MTLResourceUsageRead];
        }
    }
    for (unsigned i = 0; i < 2; ++i) {
        uint32_t offset = i ? 100 : 7;
        id<MTLBuffer> data = words(&offset, 1);
        [table setBuffer:data offset:0 atIndex:6+i];
        [table setSamplerState:sampler atIndex:3+i];
        [enc useResource:data usage:MTLResourceUsageRead];
    }
    uint32_t guards[] = {999, 999, 777};
    id<MTLBuffer> out = words(guards, 3);
    [enc setBuffer:arguments offset:0 atIndex:3];
    [enc setBuffer:out offset:0 atIndex:1];
    [enc dispatchThreads:MTLSizeMake(2,1,1) threadsPerThreadgroup:MTLSizeMake(2,1,1)];
    [enc endEncoding];
    finish(cmd);
    return readWords(out, 3);
}

static NSArray *khronosAtomic(void) {
    uint32_t data[8] = {99,99,99,99,99,99,99,99}, initial = 2;
    id<MTLBuffer> counter = words(&initial, 1);
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatR32Uint
        width:8 height:1 mipmapped:NO];
    td.storageMode = MTLStorageModeShared;
    td.usage = MTLTextureUsageShaderWrite;
    id<MTLTexture> target = [gpu newTextureWithDescriptor:td];
    [target replaceRegion:MTLRegionMake2D(0,0,8,1) mipmapLevel:0 withBytes:data bytesPerRow:32];
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, @"main0"), nil)];
    [enc setBuffer:counter offset:0 atIndex:0];
    [enc setTexture:target atIndex:0];
    [enc dispatchThreads:MTLSizeMake(4,1,1) threadsPerThreadgroup:MTLSizeMake(4,1,1)];
    [enc endEncoding];
    finish(cmd);
    [target getBytes:data bytesPerRow:32 fromRegion:MTLRegionMake2D(0,0,8,1) mipmapLevel:0];
    // Atomic reservation gives each invocation a distinct slot. Order is unspecified.
    NSArray *assigned = [@[@(data[2]), @(data[3]), @(data[4]), @(data[5])] sortedArrayUsingSelector:@selector(compare:)];
    return @[@(*(uint32_t *)counter.contents), @(data[0]), @(data[1]), assigned[0], assigned[1],
             assigned[2], assigned[3], @(data[6]), @(data[7])];
}

static MTLComputePipelineReflection *runRecordKernel(NSArray<id<MTLBuffer>> *buffers) {
    MTLComputePipelineReflection *reflection = nil;
    NSError *error = nil;
    id<MTLComputePipelineState> ps = [gpu newComputePipelineStateWithFunction:function(candidate, @"main0")
        options:MTLPipelineOptionArgumentInfo | MTLPipelineOptionBufferTypeInfo reflection:&reflection error:&error];
    require(ps != nil, error.description);
    require(reflection.arguments.count == buffers.count, @"unexpected record buffer bindings");
    id<MTLCommandBuffer> command = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [command computeCommandEncoder];
    [enc setComputePipelineState:ps];
    for (NSUInteger i = 0; i < buffers.count; ++i) [enc setBuffer:buffers[i] offset:0 atIndex:i];
    [enc dispatchThreads:MTLSizeMake(1, 1, 1) threadsPerThreadgroup:MTLSizeMake(1, 1, 1)];
    [enc endEncoding];
    finish(command);
    return reflection;
}

static NSArray *paddedAliasBuffers(void) {
    const uint32_t initial[] = {99,99,777};
    id<MTLBuffer> a = words(initial,3), b = words(initial,3);
    id<MTLBuffer> srcA = [gpu newBufferWithLength:16384 options:MTLResourceStorageModeShared];
    id<MTLBuffer> srcB = [gpu newBufferWithLength:16384 options:MTLResourceStorageModeShared];
    const uint32_t first[] = {12,54}, second[] = {39,91};
    memcpy(srcA.contents, first, sizeof(first));
    memcpy(srcB.contents, second, sizeof(second));
    runRecordKernel(@[a,srcA,b,srcB]);
    return [readWords(a,3) arrayByAddingObjectsFromArray:readWords(b,3)];
}

static NSArray *paddedStructCopies(void) {
    id<MTLBuffer> src = [gpu newBufferWithLength:1296 options:MTLResourceStorageModeShared];
    id<MTLBuffer> dst = [gpu newBufferWithLength:1492 options:MTLResourceStorageModeShared];
    float *in = src.contents, *out = dst.contents;
    for (NSUInteger i=0; i<src.length/4; ++i) in[i] = (float)(i+1);
    for (NSUInteger i=0; i<dst.length/4; ++i) out[i] = -1;
    for (unsigned i=0; i<6; ++i) out[1312/4+i] = i+1;
    out[1488/4] = 777;
    runRecordKernel(@[dst,src]);
    // Named members of the compact output, followed by an untouched record and guard word.
    const NSUInteger offsets[] = {0,4,8,16,20,24,28,32,36,40,48,64,68,72,80,84,88,92,96,100,104,112,
                                  128,132,136,144,152,156,208,212,224,1488};
    NSMutableArray *values = [NSMutableArray new];
    for (NSUInteger i=0; i<sizeof(offsets)/sizeof(offsets[0]); ++i) [values addObject:@(out[offsets[i]/4])];
    return values;
}

static NSArray *khronosCopy(BOOL uniform) {
    const NSUInteger size = uniform ? 56 : 20;
    uint8_t initial[80], sentinel[80];
    for (NSUInteger i = 0; i < sizeof(initial); ++i) initial[i] = 13 + i * 3;
    memset(sentinel, 0xff, sizeof(sentinel));
    id<MTLBuffer> src = [gpu newBufferWithBytes:initial length:sizeof(initial) options:MTLResourceStorageModeShared];
    id<MTLBuffer> dst = [gpu newBufferWithBytes:sentinel length:sizeof(sentinel) options:MTLResourceStorageModeShared];
    for (MTLArgument *arg in runRecordKernel(@[src, dst]).arguments) {
        require(arg.bufferDataSize == size, @"incorrect nested struct size");
        MTLStructMember *last = [arg.bufferStructType memberByName:@"_m3"];
        require(last && last.offset == size - 4, @"incorrect member offset after the empty records");
    }
    require(memcmp(src.contents, initial, sizeof(initial)) == 0, @"the copy changed its source");
    require(memcmp(dst.contents, initial, size) == 0, @"the copy changed struct bytes");
    require(memcmp((uint8_t *)dst.contents + size, sentinel + size, sizeof(sentinel) - size) == 0,
            @"the copy wrote past the struct");
    return @[@(size), @(size - 4)];
}

static NSArray *khronosStores(BOOL matrix) {
    const NSUInteger size = matrix ? 48 : 28;
    uint8_t initial[80];
    memset(initial, 0xd3, sizeof(initial));
    const uint8_t packed[] = {71, 13, 17, 19, 29};
    const uint16_t halves[] = {0x3e00, 0xc000};
    memcpy(initial + 16, packed, sizeof(packed));
    memcpy(initial + 22, halves, sizeof(halves));
    id<MTLBuffer> buf = [gpu newBufferWithBytes:initial length:sizeof(initial) options:MTLResourceStorageModeShared];
    MTLArgument *arg = runRecordKernel(@[buf]).arguments.firstObject;
    require(arg.bufferDataSize == size, @"wrong storage buffer size");
    const uint8_t *bytes = buf.contents;
    require(memcmp(bytes + size, initial + size, sizeof(initial) - size) == 0, @"write past storage buffer");
    NSMutableArray *values = [NSMutableArray arrayWithObject:@(size)];
    if (matrix) {
        const float columns[] = {10, 20, 40};
        const float *actual = buf.contents;
        for (NSUInteger c = 0; c < 3; ++c) {
            for (NSUInteger r = 0; r < 3; ++r) require(actual[4*c+r] == columns[c], @"incorrect matrix element");
            [values addObject:@(actual[4*c])];
        }
    } else {
        uint8_t expected[sizeof(initial)];
        memcpy(expected, initial, sizeof(initial));
        memset(expected, 0, 16); // thread ID and three packed position components
        expected[20] = 0;       // the shader replaces the fourth byte in blah
        require(memcmp(bytes, expected, sizeof(expected)) == 0, @"incorrect packed vector write or padding");
        for (NSString *name in @[@"baz", @"quux", @"blah", @"wibble"]) {
            MTLStructMember *member = [arg.bufferStructType memberByName:name];
            require(member != nil, @"missing packed member");
            [values addObject:@(member.offset)];
        }
    }
    return values;
}

static NSArray *khronosMatrixProduct(void) {
    const float a[] = {1,0,2,0, 3,1,0,0, 0,4,1,0, 0,0,0,1};
    const float b[] = {2,1,0,0, 0,3,1,0, 1,0,4,0, 0,0,0,1};
    float data[52], expected[52];
    for (NSUInteger i = 0; i < 52; ++i) data[i] = -19;
    data[0] = 2; data[24] = 3;
    for (NSUInteger i = 0; i < 4; ++i) { data[4+i] = i+1; data[28+i] = i+5; }
    memcpy(data + 8, a, sizeof(a));
    memcpy(data + 32, b, sizeof(b));
    memcpy(expected, data, sizeof(data));
    expected[0] *= expected[24];
    for (NSUInteger i = 0; i < 4; ++i) expected[4+i] *= expected[28+i];
    for (NSUInteger c = 0; c < 4; ++c) for (NSUInteger r = 0; r < 4; ++r) {
        float sum = 0;
        for (NSUInteger k = 0; k < 4; ++k) sum += a[4*k+r] * b[4*c+k];
        expected[8+4*c+r] = sum;
    }
    id<MTLBuffer> buf = [gpu newBufferWithBytes:data length:sizeof(data) options:MTLResourceStorageModeShared];
    NSUInteger size = runRecordKernel(@[buf]).arguments.firstObject.bufferDataSize;
    require(size == 192, @"incorrect matrix operand buffer size");
    const float *actual = buf.contents;
    require(memcmp(actual, expected, sizeof(expected)) == 0, @"incorrect column-major product or overwritten bytes");
    return @[@(size), @(actual[0]), @(actual[6]), @(actual[8]), @(actual[9]), @(actual[10])];
}

static NSArray *khronosArray(void) {
    float initial[64];
    for (int i=0; i<64; ++i) initial[i] = i;
    id<MTLBuffer> data = [gpu newBufferWithBytes:initial length:sizeof(initial) options:MTLResourceStorageModeShared];
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, @"main0"), nil)];
    [enc setBuffer:data offset:0 atIndex:0];
    [enc dispatchThreads:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];
    [enc endEncoding];
    finish(cmd);
    // Read declared components only. The fourth lane of float3 is padding.
    const unsigned indices[] = {0,4,8,9,12,13,16,17,18,20,24,25,26,27,28,63};
    const float *values = data.contents;
    NSMutableArray *result = [NSMutableArray new];
    for (NSUInteger i=0; i<sizeof(indices)/sizeof(indices[0]); ++i) [result addObject:@(values[indices[i]])];
    return result;
}

static NSArray *textureIO(void) {
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Uint
        width:4 height:2 mipmapped:YES];
    td.storageMode = MTLStorageModeShared;
    td.usage = MTLTextureUsageShaderRead;
    id<MTLTexture> src = [gpu newTextureWithDescriptor:td];
    uint8_t mip[] = {10,20,30,40, 50,60,70,80};
    [src replaceRegion:MTLRegionMake2D(0,0,2,1) mipmapLevel:1 withBytes:mip bytesPerRow:8];
    td.width = 2;
    td.height = td.mipmapLevelCount = 1;
    td.usage = MTLTextureUsageShaderWrite;
    id<MTLTexture> dst = [gpu newTextureWithDescriptor:td];
    td.pixelFormat = MTLPixelFormatR32Uint;
    td.usage = MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite;
    id<MTLTexture> counter = [gpu newTextureWithDescriptor:td];
    uint32_t counters[2] = {5,9};
    [counter replaceRegion:MTLRegionMake2D(0,0,2,1) mipmapLevel:0 withBytes:counters bytesPerRow:8];
    MTLTextureDescriptor *arrayDesc = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatR32Float
        width:2 height:1 mipmapped:YES];
    arrayDesc.textureType = MTLTextureType2DArray;
    arrayDesc.arrayLength = 2;
    arrayDesc.storageMode = MTLStorageModeShared;
    arrayDesc.usage = MTLTextureUsageShaderRead;
    id<MTLTexture> layers = [gpu newTextureWithDescriptor:arrayDesc];
    const float base[][2] = {{7,7},{19,19}}, lod[] = {23,41};
    for (NSUInteger i=0; i<2; ++i) {
        [layers replaceRegion:MTLRegionMake2D(0,0,2,1) mipmapLevel:0 slice:i withBytes:base[i] bytesPerRow:8 bytesPerImage:8];
        [layers replaceRegion:MTLRegionMake2D(0,0,1,1) mipmapLevel:1 slice:i withBytes:&lod[i] bytesPerRow:4 bytesPerImage:4];
    }
    arrayDesc.width = arrayDesc.mipmapLevelCount = 1;
    arrayDesc.usage = MTLTextureUsageShaderWrite;
    arrayDesc.pixelFormat = MTLPixelFormatR32Uint;
    id<MTLTexture> sliced = [gpu newTextureWithDescriptor:arrayDesc];
    MTLSamplerDescriptor *filter = [MTLSamplerDescriptor new];
    filter.mipFilter = MTLSamplerMipFilterNearest;
    id<MTLSamplerState> nearest = [gpu newSamplerStateWithDescriptor:filter];
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, @"transfer"), nil)];
    [enc setTexture:counter atIndex:1];
    [enc setTexture:src atIndex:2];
    [enc setTexture:dst atIndex:4];
    [enc setTexture:layers atIndex:5];
    [enc setTexture:sliced atIndex:6];
    [enc setSamplerState:nearest atIndex:3];
    [enc dispatchThreads:MTLSizeMake(2,1,1) threadsPerThreadgroup:MTLSizeMake(2,1,1)];
    [enc endEncoding];
    finish(cmd);
    uint8_t colors[8];
    [dst getBytes:colors bytesPerRow:8 fromRegion:MTLRegionMake2D(0,0,2,1) mipmapLevel:0];
    [counter getBytes:counters bytesPerRow:8 fromRegion:MTLRegionMake2D(0,0,2,1) mipmapLevel:0];
    NSMutableArray *result = [NSMutableArray new];
    for (unsigned i = 0; i < 8; i++) [result addObject:@(colors[i])];
    [result addObjectsFromArray:@[@(counters[0]), @(counters[1])]];
    for (NSUInteger i=0; i<2; ++i) {
        uint32_t value;
        [sliced getBytes:&value bytesPerRow:4 bytesPerImage:4 fromRegion:MTLRegionMake2D(0,0,1,1) mipmapLevel:0 slice:i];
        [result addObject:@(value)];
    }
    return result;
}

static void clearDepth(id<MTLCommandBuffer> cmd, id<MTLTexture> texture, NSUInteger slice, double value) {
    MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor new];
    pass.depthAttachment.texture = texture;
    pass.depthAttachment.slice = slice;
    pass.depthAttachment.loadAction = MTLLoadActionClear;
    pass.depthAttachment.storeAction = MTLStoreActionStore;
    pass.depthAttachment.clearDepth = value;
    [[cmd renderCommandEncoderWithDescriptor:pass] endEncoding];
}

static NSArray *depthFaces(void) {
    MTLTextureDescriptor *td = [MTLTextureDescriptor textureCubeDescriptorWithPixelFormat:MTLPixelFormatDepth32Float
        size:4 mipmapped:NO];
    td.storageMode = MTLStorageModePrivate;
    td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
    id<MTLTexture> cube = [gpu newTextureWithDescriptor:td];
    td.textureType = MTLTextureTypeCubeArray;
    td.arrayLength = 2;
    id<MTLTexture> cubes = [gpu newTextureWithDescriptor:td];
    require(cube && cubes, @"depth cube allocation failed");
    id<MTLCommandBuffer> cmd = [queue commandBuffer];
    for (unsigned s=0; s<12; ++s) {
        if (s<6) clearDepth(cmd, cube, s, (s+1)/16.0);
        clearDepth(cmd, cubes, s, (s+1)/16.0);
    }
    uint32_t initial[] = {0xff,0xff,0xff,0xff,0xff,777};
    id<MTLBuffer> out = words(initial, 6);
    id<MTLComputeCommandEncoder> enc = [cmd computeCommandEncoder];
    [enc setComputePipelineState:computePipeline(function(candidate, @"depthFaces"), nil)];
    [enc setBuffer:out offset:0 atIndex:0];
    [enc setTexture:cube atIndex:0];
    [enc setTexture:cubes atIndex:1];
    MTLSamplerDescriptor *sd = [MTLSamplerDescriptor new];
    [enc setSamplerState:[gpu newSamplerStateWithDescriptor:sd] atIndex:0];
    sd.compareFunction = MTLCompareFunctionLess;
    [enc setSamplerState:[gpu newSamplerStateWithDescriptor:sd] atIndex:1];
    [enc dispatchThreads:MTLSizeMake(1,1,1) threadsPerThreadgroup:MTLSizeMake(1,1,1)];
    [enc endEncoding];
    finish(cmd);
    return readWords(out, 6);
}

static NSArray *depthSampling(BOOL khronos) {
    MTLTextureDescriptor *desc = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatDepth32Float
        width:2 height:2 mipmapped:NO];
    desc.storageMode = MTLStorageModePrivate;
    desc.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead;
    id<MTLTexture> depth = [gpu newTextureWithDescriptor:desc];
    desc.textureType = MTLTextureType2DArray;
    desc.arrayLength = 2;
    id<MTLTexture> layers = [gpu newTextureWithDescriptor:desc];
    desc = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatR32Float width:2 height:2 mipmapped:NO];
    desc.storageMode = MTLStorageModeShared;
    desc.usage = MTLTextureUsageShaderRead;
    id<MTLTexture> color = [gpu newTextureWithDescriptor:desc];
    const float quarter[] = {0.25f, 0.25f, 0.25f, 0.25f};
    MTLRegion region = MTLRegionMake2D(0, 0, 2, 2);
    [color replaceRegion:region mipmapLevel:0 withBytes:quarter bytesPerRow:2 * sizeof(float)];
    NSUInteger channels = khronos ? 1 : 4;
    desc.pixelFormat = khronos ? MTLPixelFormatR32Float : MTLPixelFormatRGBA32Float;
    desc.usage = MTLTextureUsageRenderTarget;
    id<MTLTexture> target = [gpu newTextureWithDescriptor:desc];
    require(depth && layers && color && target, @"depth probe texture allocation failed");
    MTLSamplerDescriptor *sd = [MTLSamplerDescriptor new];
    id<MTLSamplerState> nearest = [gpu newSamplerStateWithDescriptor:sd];
    sd.compareFunction = MTLCompareFunctionLess;
    id<MTLSamplerState> comparison = [gpu newSamplerStateWithDescriptor:sd];
    MTLRenderPipelineDescriptor *pipeline = [MTLRenderPipelineDescriptor new];
    pipeline.colorAttachments[0].pixelFormat = target.pixelFormat;
    pipeline.vertexFunction = function(consumer, @"khronosVertices");
    pipeline.fragmentFunction = function(candidate, khronos ? @"main0" : @"shadow");
    NSError *error = nil;
    id<MTLRenderPipelineState> ps = [gpu newRenderPipelineStateWithDescriptor:pipeline error:&error];
    require(ps != nil, error.description);
    NSMutableArray *result = [NSMutableArray new];
    for (NSUInteger i = 0; i < 2; ++i) {
        id<MTLCommandBuffer> cmd = [queue commandBuffer];
        clearDepth(cmd, depth, 0, i ? 0.75 : 0.25);
        clearDepth(cmd, layers, 0, 0.25);
        clearDepth(cmd, layers, 1, 0.75);
        MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor new];
        pass.colorAttachments[0].texture = target;
        pass.colorAttachments[0].loadAction = MTLLoadActionClear;
        pass.colorAttachments[0].clearColor = MTLClearColorMake(-1, -1, -1, -1);
        pass.colorAttachments[0].storeAction = MTLStoreActionStore;
        id<MTLRenderCommandEncoder> enc = [cmd renderCommandEncoderWithDescriptor:pass];
        [enc setRenderPipelineState:ps];
        [enc setFragmentTexture:depth atIndex:0];
        [enc setFragmentTexture:(khronos ? color : layers) atIndex:1];
        [enc setFragmentSamplerState:comparison atIndex:0];
        [enc setFragmentSamplerState:nearest atIndex:1];
        [enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
        [enc endEncoding];
        finish(cmd);
        float pixels[16];
        [target getBytes:pixels bytesPerRow:sizeof(float) * channels * 2 fromRegion:region mipmapLevel:0];
        for (NSUInteger channel = 0; channel < channels; ++channel) {
            float v = pixels[channel];
            require(isfinite(v) && v * 4 == roundf(v * 4), @"expected exact quarter steps");
            for (NSUInteger p = 1; p < 4; ++p) require(pixels[p * channels + channel] == v, @"inconsistent shadow pixels");
            [result addObject:@((int)(v * 4))];
        }
    }
    return result;
}

static NSArray *screenQuad(void) {
    BOOL smaa = [kind isEqual:@"comaps-smaa"];
    const uint8_t texels[2][2][4] = {{{255, 0, 0, 255}, {0, 255, 0, 128}},
                                       {{0, 0, 255, 64}, {255, 255, 0, 192}}};
    MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
        width:2 height:2 mipmapped:NO];
    td.usage = MTLTextureUsageShaderRead;
    td.storageMode = MTLStorageModeShared;
    id<MTLTexture> input = [gpu newTextureWithDescriptor:td];
    [input replaceRegion:MTLRegionMake2D(0,0,2,2) mipmapLevel:0 withBytes:texels bytesPerRow:8];
    id<MTLTexture> weights = nil;
    if (smaa) {
        td.width = td.height = 1;
        weights = [gpu newTextureWithDescriptor:td];
    }
    td.width = td.height = 8;
    td.usage = MTLTextureUsageRenderTarget;
    id<MTLTexture> output = [gpu newTextureWithDescriptor:td];
    MTLRenderPipelineDescriptor *pd = [MTLRenderPipelineDescriptor new];
    pd.vertexFunction = function(candidate, smaa ? @"vsSmaaFinal" : @"vsScreenQuad");
    pd.fragmentFunction = function(candidate, smaa ? @"fsSmaaFinal" : @"fsScreenQuad");
    pd.colorAttachments[0].pixelFormat = td.pixelFormat;
    MTLVertexDescriptor *vd = [MTLVertexDescriptor vertexDescriptor];
    for (NSUInteger i=0; i<2; ++i) {
        vd.attributes[i].format = MTLVertexFormatFloat2;
        vd.attributes[i].bufferIndex = 0;
        vd.attributes[i].offset = 8*i;
    }
    vd.layouts[0].stride = 16;
    pd.vertexDescriptor = vd;
    NSError *error = nil;
    id<MTLRenderPipelineState> pipe = [gpu newRenderPipelineStateWithDescriptor:pd error:&error];
    require(pipe != nil, error.description);
    NSMutableArray *frames = [NSMutableArray new];
    for (unsigned mode=0; mode<(smaa ? 2u : 4u); ++mode) {
        BOOL linear = mode == 2, repeat = mode == 3;
        float u = repeat ? 0.5f : 0.0f;
        const float vertices[][4] = {{-1,1,u,0}, {1,1,u+1,0}, {-1,-1,u,1}, {1,-1,u+1,1}};
        const float uniforms[] = {mode == 1 ? 0.5f : 1.0f, mode == 1 ? 1.0f : 0.0f};
        const float metrics[] = {0.5f, 0.5f, 2.f, 2.f};
        if (smaa) {
            const uint8_t weight[] = {0,0, mode ? 255 : 0, mode ? 255 : 0};
            [weights replaceRegion:MTLRegionMake2D(0,0,1,1) mipmapLevel:0 withBytes:weight bytesPerRow:4];
        }
        MTLSamplerDescriptor *sd = [MTLSamplerDescriptor new];
        sd.minFilter = sd.magFilter = linear ? MTLSamplerMinMagFilterLinear : MTLSamplerMinMagFilterNearest;
        sd.sAddressMode = repeat ? MTLSamplerAddressModeRepeat : MTLSamplerAddressModeClampToEdge;
        sd.tAddressMode = MTLSamplerAddressModeClampToEdge;
        id<MTLSamplerState> sampler = [gpu newSamplerStateWithDescriptor:sd];
        MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor renderPassDescriptor];
        pass.colorAttachments[0].texture = output;
        pass.colorAttachments[0].loadAction = MTLLoadActionClear;
        pass.colorAttachments[0].storeAction = MTLStoreActionStore;
        id<MTLCommandBuffer> cmd = [queue commandBuffer];
        id<MTLRenderCommandEncoder> enc = [cmd renderCommandEncoderWithDescriptor:pass];
        [enc setRenderPipelineState:pipe];
        [enc setVertexBytes:vertices length:sizeof(vertices) atIndex:0];
        const float *values = smaa ? metrics : uniforms;
        NSUInteger size = smaa ? sizeof(metrics) : sizeof(uniforms);
        [enc setVertexBytes:values length:size atIndex:1];
        [enc setFragmentBytes:values length:size atIndex:0];
        [enc setFragmentTexture:input atIndex:0];
        [enc setFragmentSamplerState:sampler atIndex:0];
        if (smaa) {
            [enc setFragmentTexture:weights atIndex:1];
            [enc setFragmentSamplerState:sampler atIndex:1];
        }
        [enc drawPrimitives:MTLPrimitiveTypeTriangleStrip vertexStart:0 vertexCount:4];
        [enc endEncoding];
        finish(cmd);
        uint8_t pixels[8][8][4];
        [output getBytes:pixels bytesPerRow:32 fromRegion:MTLRegionMake2D(0,0,8,8) mipmapLevel:0];
        for (unsigned y=0; y<8; ++y) for (unsigned x=0; x<8; ++x) for (unsigned c=0; c<4; ++c) {
            float sx = (x + 0.5f) / 4.0f + 2*u;
            float sy = (y + 0.5f) / 4.0f;
            if (smaa || uniforms[1]) sy = 2.0f - sy;
            float expected;
            if (smaa && mode == 1) {
                expected = (texels[(unsigned)sy][0][c] + texels[(unsigned)sy][1][c]) * 0.5f;
            } else if (linear) {
                float a = fminf(1, fmaxf(0, sx-0.5f)), b = fminf(1, fmaxf(0, sy-0.5f));
                expected = (1-b)*((1-a)*texels[0][0][c] + a*texels[0][1][c])
                         + b*((1-a)*texels[1][0][c] + a*texels[1][1][c]);
            } else {
                expected = texels[(unsigned)sy][(unsigned)sx % 2][c];
            }
            if (!smaa && c == 3) expected *= uniforms[0];
            require(fabsf(pixels[y][x][c] - expected) <= 1.0f,
                    [NSString stringWithFormat:@"screen quad mode %u pixel (%u,%u) channel %u: %u vs %.2f",
                                               mode,x,y,c,pixels[y][x][c],expected]);
        }
        [frames addObject:[[NSData dataWithBytes:pixels length:sizeof(pixels)] base64EncodedStringWithOptions:0]];
    }
    return frames;
}

static NSDictionary *reflect(int count, const char **paths) {
    NSMutableDictionary *cases = [NSMutableDictionary new];
    for (int i = 0; i < count; i++) { @autoreleasepool {
        NSString *path = @(paths[i]);
        NSString *key = path.lastPathComponent.stringByDeletingPathExtension;
        @try {
            id<MTLLibrary> lib = load(path);
            NSMutableDictionary *functions = [NSMutableDictionary new];
            for (NSString *name in lib.functionNames) {
                id<MTLFunction> fn = function(lib, name);
                NSMutableDictionary *attributes = [NSMutableDictionary new];
                if (fn.functionType == MTLFunctionTypeVertex) {
                    for (MTLVertexAttribute *attr in fn.vertexAttributes) {
                        attributes[attr.name] = @[@(attr.attributeIndex), @(attr.attributeType), @(attr.active)];
                    }
                }
                NSMutableDictionary *info = [@{@"type":@(fn.functionType), @"attributes":attributes} mutableCopy];
                NSDictionary *constants = functionConstants(fn);
                if (constants.count) info[@"constants"] = constants;
                functions[name] = info;
            }
            cases[key] = functions;
        } @catch (NSException *e) {
            cases[key] = @{@"error":e.reason};
        }
    } }
    return cases;
}

static void printJSON(NSDictionary *result) {
    NSData *json = [NSJSONSerialization dataWithJSONObject:result options:NSJSONWritingSortedKeys error:nil];
    fwrite(json.bytes, 1, json.length, stdout);
    puts("");
}

static NSDictionary *observe(NSArray<NSString *> *arguments) {
    require(arguments.count == 5, @"expected kind, library, control directory, mode and companion library");
    kind = arguments[0];
    controlDir = arguments[2];
    version = arguments[3];
    candidate = load(arguments[1]);
    consumer = nil;
    if (![@[@"compute", @"language", @"texture-io"] containsObject:kind] && ![kind hasPrefix:@"comaps-"]) consumer = load(arguments[4]);
    NSArray *values;
    if ([@[@"compute", @"language", @"visible", @"stitchable"] containsObject:kind]) values = arithmetic();
    else if ([kind isEqual:@"comaps-screen"] || [kind isEqual:@"comaps-smaa"]) values = screenQuad();
    else if ([kind isEqual:@"texture-io"]) values = textureIO();
    else if ([kind isEqual:@"untyped"]) values = untyped();
    else if ([kind isEqual:@"inactive"]) values = inactive();
    else if ([kind isEqual:@"multisample"] || [kind isEqual:@"multisample-sampler"]) values = multisample();
    else if ([kind isEqual:@"depth-cube"]) values = depthFaces();
    else if ([kind isEqual:@"texture-atomics"]) values = textureAtomics();
    else if ([kind isEqual:@"texture-shapes"]) values = textureShapes();
    else if ([kind isEqual:@"bool-vectors"]) values = booleanLanes();
    else if ([kind isEqual:@"initializer-list"]) {
        const uint32_t lanes[] = {2,3,5,7};
        values = wordProbe(@"listValues", lanes, sizeof(lanes), 3);
    }
    else if ([kind hasPrefix:@"khronos-shared-"]) values = khronosSharedStorage();
    else if ([kind isEqual:@"khronos-boolean-neighbors"]) values = khronosBooleanNeighbors();
    else if ([kind isEqual:@"khronos-cube-copy"]) values = khronosCubeCopy();
    else if ([kind isEqual:@"khronos-texture-buffer"]) values = khronosTextureBuffer();
    else if ([kind isEqual:@"khronos-modf-attachments"]) values = khronosModfAttachments();
    else if ([kind isEqual:@"khronos-constant-array"]) values = arrayFragmentPixel(@"arrayIndexVertex", nil);
    else if ([kind isEqual:@"constant-dimensions"]) values = constantDimensions();
    else if ([kind isEqual:@"specialized-storage"]) values = specializedStorage();
    else if ([kind isEqual:@"khronos-block-size"]) values = constantBlockPixels();
    else if ([kind isEqual:@"khronos-member-array"]) values = specializedMemberArray();
    else if ([kind isEqual:@"khronos-spec-composite"]) values = specializedComposite();
    else if ([kind isEqual:@"khronos-long-casts"]) values = longCasts();
    else if ([kind isEqual:@"khronos-composite-array"]) values = compositeArray();
    else if ([kind isEqual:@"ray-query"]) values = rayQueryValues();
    else if ([kind isEqual:@"float-atomics"] || [kind isEqual:@"khronos-atomic-float"]) values = floatAtomics();
    else if ([kind isEqual:@"coherent-memory"] || [kind hasPrefix:@"khronos-coherent-"]) values = coherentMemory();
    else if ([kind isEqual:@"binding-views"]) values = bindingViews();
    else if ([kind isEqual:@"khronos-argument-atomic"]) values = argumentAtomic();
    else if ([kind isEqual:@"khronos-type-alias"]) values = aliasedRecordTypes();
    else if ([kind hasPrefix:@"khronos-overlap-"]) values = overlappingPipeline();
    else if ([kind isEqual:@"raster-outputs"] || [kind isEqual:@"khronos-dual-source"] ||
             [kind isEqual:@"khronos-stencil"]) values = rasterOutputs();
    else if ([kind isEqual:@"khronos-ray-fragment"]) values = rayQueryPixels();
    else if ([kind isEqual:@"khronos-ray-descriptors"]) values = rayDescriptorVisibility();
    else if ([kind isEqual:@"khronos-ray-pipeline"]) {
        // This upstream shader uses an uninitialized query and commits without a valid candidate.
        computePipeline(function(candidate,@"main0"),nil);
        values = @[@"pipeline-created"];
    }
    else if ([kind isEqual:@"khronos-gather-offsets"]) values = khronosGatherOffsets();
    else if ([kind isEqual:@"khronos-copy-array"]) {
        const uint32_t initial[] = {99,0x40500000,0x40f00000,777};
        id<MTLBuffer> valuesBuffer = words(initial, 4);
        runRecordKernel(@[valuesBuffer]);
        values = readWords(valuesBuffer, 4);
    }
    else if ([kind isEqual:@"packed-vectors"]) values = packedVectors();
    else if ([kind isEqual:@"fast-math"]) values = fastMath();
    else if ([kind isEqual:@"matrix-scale"]) values = matrixScale();
    else if ([kind isEqual:@"texture-sampling"]) values = textureSampling();
    else if ([kind isEqual:@"texture-mip-clamp"]) values = clampedSamples();
    else if ([kind hasPrefix:@"khronos-color-"]) values = colorSampling();
    else if ([kind isEqual:@"khronos-fence-compute"]) values = fencedCompute();
    else if ([kind isEqual:@"khronos-fence-fragment"]) values = fencedFragment();
    else if ([kind isEqual:@"khronos-indirect-write"]) values = indirectTextureWrite();
    else if ([kind isEqual:@"khronos-inverse-compute"]) values = inverseMatrices();
    else if ([kind isEqual:@"khronos-inverse-vertex"]) values = inverseVertex();
    else if ([kind isEqual:@"numeric-integers"] || [kind isEqual:@"khronos-integer-ops"] ||
             [kind isEqual:@"khronos-trinary"]) values = integerOperations();
    else if ([kind isEqual:@"numeric-float"]) {
        const uint16_t input[]={0x3800,0x4000};
        values=wordProbe(@"finiteMath",input,sizeof(input),14);
    }
    else if ([kind isEqual:@"khronos-sign-vertex"]) values = signVertex();
    else if ([kind isEqual:@"khronos-scalar-sign"]) values = scalarSigns();
    else if ([kind isEqual:@"khronos-cross"]) values = crossProductPixel();
    else if ([kind isEqual:@"khronos-derivatives"]) values = derivativePixels();
    else if ([kind isEqual:@"khronos-powr"]) values = descriptorPower();
    else if ([kind isEqual:@"khronos-half-math"]) values = halfTranscendentals();
    else if ([kind isEqual:@"high-multiply"]) values = highMultiply();
    else if ([kind isEqual:@"relations"]) {
        const uint32_t input[] = {0x3f800000,0x7fc12345,0x7f800000,0x80000000,0x40000000,0x3f800000,0x7fc00001,0,
                                  0x7e01,0x3c00,0x7c00,0x8000,0,0x4000,0x7e02,0x7c00,1,1};
        values = wordProbe(@"relations", input, sizeof(input), 10);
    }
    else if ([kind hasPrefix:@"khronos-rel-"]) values = comparisonPixels();
    else if ([kind isEqual:@"float-classification"]) values = floatClassification();
    else if ([kind isEqual:@"fractional-parts"] || [kind isEqual:@"khronos-modf"]) {
        const uint32_t bits[] = {0xbfe00000,0x80000000,0x7f800000,0xc0400000};
        BOOL original = [kind isEqual:@"khronos-modf"];
        values = wordProbe(original ? @"main0" : @"parts", bits, sizeof(bits), original ? 4 : 12);
    }
    else if ([kind isEqual:@"vector-construct"]) values = vectorConstruct();
    else if ([kind isEqual:@"dispatch-region"]) values = dispatchRegion();
    else if ([kind hasPrefix:@"khronos-mask-"]) values = maskedVertexOutputs();
    else if ([kind hasPrefix:@"khronos-stage-"]) values = computeStageAttributes();
    else if ([kind isEqual:@"khronos-padded-lights"]) values = packedLights();
    else if ([kind isEqual:@"khronos-padded-aliases"]) values = paddedAliasBuffers();
    else if ([kind isEqual:@"khronos-padded-structs"]) values = paddedStructCopies();
    else if ([kind isEqual:@"fixed-buffer"]) values = fixedBuffer();
    else if ([kind isEqual:@"subgroup"]) values = subgroupVotes();
    else if ([kind isEqual:@"gpu-address"]) values = linkedAddresses();
    else if ([kind isEqual:@"descriptor-record"]) values = descriptorRecord();
    else if ([kind hasPrefix:@"khronos-address-table"]) values = khronosAddressTable();
    else if ([kind isEqual:@"khronos-address-position"]) values = khronosAddressPosition();
    else if ([kind isEqual:@"khronos-address-vertex"]) values = khronosAddressVertex();
    else if ([kind isEqual:@"khronos-address-recursive"]) values = khronosAddressRecursive();
    else if ([kind hasPrefix:@"khronos-descriptor-"]) values = khronosBufferDescriptors();
    else if ([kind isEqual:@"khronos-inline-descriptors"]) values = inlineDescriptors();
    else if ([kind isEqual:@"khronos-texture-descriptors"]) values = textureDescriptors();
    else if ([kind isEqual:@"khronos-matrix-address-vertex"]) values = addressMatrixVertex();
    else if ([kind isEqual:@"khronos-matrix-address-fragment"]) {
        values = arrayFragmentPixel(@"khronosVertices", ^(id<MTLRenderCommandEncoder> enc) {
            float a[16]={10,0,0,0,20,0,0,0,30,0,0,0,40}, b[16]={1,2,3,4};
            [enc setFragmentBytes:a length:sizeof(a) atIndex:0];
            [enc setFragmentBytes:b length:sizeof(b) atIndex:1];
        });
    }
    else if ([kind isEqual:@"khronos-simd-shuffle"] || [kind isEqual:@"khronos-simd-vote"] ||
             [kind isEqual:@"khronos-simd-ballot"]) values = khronosGroupCompute();
    else if ([kind hasPrefix:@"khronos-simd-"]) values = khronosGroupFragment();
    else if ([kind hasPrefix:@"khronos-capture-"]) values = capturedVertexOutputs();
    else if ([kind isEqual:@"khronos-swizzle"]) values = khronosSwizzle();
    else if ([kind isEqual:@"khronos-interpolation"] || [kind isEqual:@"khronos-pull"] ||
             [kind hasPrefix:@"khronos-barycentric"]) values = khronosInterpolation();
    else if ([kind isEqual:@"resource-arrays"]) values = resourceArrays();
    else if ([kind isEqual:@"threadgroup"]) values = groupNeighbors();
    else if ([kind isEqual:@"depth-sampling"] || [kind isEqual:@"khronos-depth"]) values = depthSampling([kind hasPrefix:@"khronos-"]);
    else if ([kind isEqual:@"khronos-compute"]) values = khronosCompute();
    else if ([kind isEqual:@"khronos-array"]) values = khronosArray();
    else if ([kind hasPrefix:@"khronos-copy-"]) values = khronosCopy([kind hasSuffix:@"constant"]);
    else if ([kind hasSuffix:@"-store"]) values = khronosStores([kind isEqual:@"khronos-matrix-store"]);
    else if ([kind isEqual:@"khronos-matrix-product"]) values = khronosMatrixProduct();
    else if ([kind isEqual:@"khronos-atomic"]) values = khronosAtomic();
    else if ([kind hasSuffix:@"specialization"]) values = specialization([kind hasPrefix:@"khronos-"]);
    else if ([kind hasPrefix:@"khronos-arguments-"]) values = khronosArguments([kind hasSuffix:@"textures"]);
    else if ([kind isEqual:@"intersection"]) values = traceRays();
    else values = draw();
    return @{@"gpu":gpu.name, @"kind":kind, @"values":values};
}

int main(int argc, const char **argv) {
    @autoreleasepool { @try {
        gpu = MTLCreateSystemDefaultDevice();
        require(gpu != nil, @"no Metal GPU available");
        if (argc >= 2 && strcmp(argv[1], "reflect") == 0) {
            printJSON(reflect(argc - 2, argv + 2));
            return 0;
        }
        queue = [gpu newCommandQueue];
        if (argc == 2 && strcmp(argv[1], "batch") == 0) {
            NSData *input = [[NSFileHandle fileHandleWithStandardInput] readDataToEndOfFile];
            NSDictionary *cases = [NSJSONSerialization JSONObjectWithData:input options:0 error:nil];
            require([cases isKindOfClass:NSDictionary.class], @"batch input must map case IDs to arguments");
            NSMutableDictionary *results = [NSMutableDictionary new];
            for (NSString *key in [[cases allKeys] sortedArrayUsingSelector:@selector(compare:)]) {
                @autoreleasepool { @try {
                    results[key] = observe(cases[key]);
                } @catch (NSException *e) {
                    results[key] = @{@"error":e.reason ?: @"Metal probe failed"};
                } }
            }
            printJSON(results);
        } else {
            require(argc == 6, @"usage: Runtime kind library control-dir version Consumer.metallib");
            printJSON(observe(@[@(argv[1]), @(argv[2]), @(argv[3]), @(argv[4]), @(argv[5])]));
        }
        return 0;
    } @catch (NSException *e) {
        fprintf(stderr, "%s\n", e.reason.UTF8String);
        return 1;
    } }
}
