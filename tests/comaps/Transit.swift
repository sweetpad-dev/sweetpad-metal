import Foundation
import Metal

let side = 64
let clearPixel: [UInt8] = [0, 0, 0, 255]
let redPixel: [UInt8] = [255, 0, 0, 255]

enum TransitScene: String, CaseIterable {
    case solid
    case interpolated
    case shiftedByUniform
}

func transitPipeline(library: MTLLibrary, device: MTLDevice) throws -> MTLRenderPipelineState {
    let desc = MTLRenderPipelineDescriptor()
    guard let vertex = library.makeFunction(name: "vsTransit"), let fragment = library.makeFunction(name: "fsTransit") else {
        throw ProbeError("Cannot create the Transit pipeline")
    }
    desc.vertexFunction = vertex
    desc.fragmentFunction = fragment
    desc.colorAttachments[0].pixelFormat = .rgba8Unorm
    let geometry = MTLVertexDescriptor()
    for (index, format, offset) in [(0, MTLVertexFormat.float3, 0), (1, .float4, 12), (2, .float4, 28)] {
        geometry.attributes[index].format = format
        geometry.attributes[index].offset = offset
        geometry.attributes[index].bufferIndex = 0
    }
    geometry.layouts[0].stride = 44
    desc.vertexDescriptor = geometry
    return try device.makeRenderPipelineState(descriptor: desc)
}

func render(_ scene: TransitScene, pipeline: MTLRenderPipelineState, device: MTLDevice, queue: MTLCommandQueue) throws -> [UInt8] {
    let rowBytes = side * 4
    let imageBytes = rowBytes * side
    let tex = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .rgba8Unorm, width: side, height: side, mipmapped: false)
    tex.storageMode = .private
    tex.usage = .renderTarget
    guard let target = device.makeTexture(descriptor: tex),
          let readback = device.makeBuffer(length: imageBytes, options: .storageModeShared),
          let commands = queue.makeCommandBuffer() else { throw ProbeError("Could not allocate render resources") }

    let positions: [[Float]] = [[-0.625, -0.625], [0.625, -0.625], [0, 0.625]]
    let colors: [[Float]] = [[1, 0, 0, 1], [0, 1, 0, 1], [0, 0, 1, 1]]
    var vertices: [Float] = []
    for (i, xy) in positions.enumerated() {
        vertices += xy + [0]
        vertices += [scene == .shiftedByUniform ? 1 : 0, 0, 0, 0]
        vertices += scene == .interpolated ? colors[i] : colors[0]
    }
    var uniforms = [Float](repeating: 0, count: 56)
    for matrix in [0, 16, 32] {
        for diagonal in [0, 5, 10, 15] { uniforms[matrix + diagonal] = 1 }
    }
    uniforms[52] = scene == .shiftedByUniform ? 0.25 : 0
    let pass = MTLRenderPassDescriptor()
    let attachment = pass.colorAttachments[0]!
    attachment.texture = target
    attachment.clearColor = MTLClearColorMake(0, 0, 0, 1)
    attachment.loadAction = .clear
    attachment.storeAction = .store
    guard let encoder = commands.makeRenderCommandEncoder(descriptor: pass) else { throw ProbeError("No render encoder") }
    encoder.setRenderPipelineState(pipeline)
    vertices.withUnsafeBytes { encoder.setVertexBytes($0.baseAddress!, length: $0.count, index: 0) }
    uniforms.withUnsafeBytes { encoder.setVertexBytes($0.baseAddress!, length: $0.count, index: 1) }
    encoder.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
    encoder.endEncoding()
    guard let blit = commands.makeBlitCommandEncoder() else { throw ProbeError("No blit encoder") }
    blit.copy(from: target, sourceSlice: 0, sourceLevel: 0, sourceOrigin: MTLOrigin(x: 0, y: 0, z: 0),
              sourceSize: MTLSize(width: side, height: side, depth: 1), to: readback, destinationOffset: 0,
              destinationBytesPerRow: rowBytes, destinationBytesPerImage: imageBytes)
    blit.endEncoding()
    commands.commit()
    commands.waitUntilCompleted()
    guard commands.status == .completed else { throw ProbeError(commands.error?.localizedDescription ?? "GPU command failed") }
    return Array(UnsafeBufferPointer(start: readback.contents().assumingMemoryBound(to: UInt8.self), count: imageBytes))
}

func pixel(_ frame: [UInt8], _ x: Int, _ y: Int) -> [UInt8] {
    let offset = (y * side + x) * 4
    return Array(frame[offset..<(offset + 4)])
}

func verifyReference(_ frames: [TransitScene: [UInt8]]) throws {
    guard let solid = frames[.solid], let gradient = frames[.interpolated], let shifted = frames[.shiftedByUniform] else {
        throw ProbeError("Missing reference frame")
    }
    let center = pixel(gradient, 32, 32)
    guard pixel(solid, 32, 32) == redPixel, pixel(solid, 0, 0) == clearPixel,
          center[0] > 0, center[1] > 0, center[2] > 0, center[3] == 255,
          pixel(gradient, 0, 0) == clearPixel else { throw ProbeError("Native reference colors or positions are unexpected") }
    for y in 0..<side {
        for x in 0..<side {
            let expected = x < 8 ? clearPixel : pixel(solid, x - 8, y)
            guard expected == pixel(shifted, x, y) else { throw ProbeError("Line-width case did not shift geometry by eight pixels") }
        }
    }
}
