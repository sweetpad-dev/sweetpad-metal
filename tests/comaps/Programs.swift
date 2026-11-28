import Foundation
import Metal

private let extent = 16

private func attribute(_ name: String, _ vertex: Int) throws -> [Float] {
    let xy: [[Float]] = [[-0.75, -0.75], [0.75, -0.75], [-0.5, 0.75]]
    let uv: [[Float]] = [[0.125, 0.25], [0.875, 0.25], [0.125, 0.875]]
    let p = xy[vertex], t = uv[vertex]
    switch name {
    case "a_position", "a_pos", "a_from": return p + [0.25, 1]
    case "a_to": return [p[0] + 0.25, p[1] + 0.125, 0.25, 1]
    case "a_normal", "a_normalAndAnimateOrZ": return [p[0] / 8, p[1] / 8, 1, 0.25]
    case "a_color": return [[1, 0.25, 0.125, 1], [0.125, 1, 0.25, 1], [0.25, 0.125, 1, 1]][vertex]
    case "a_colorTexCoord", "a_colorTexCoords", "a_maskTexCoord", "a_maskTexCoords",
         "a_outlineColorTexCoord", "a_tcoord", "a_texCoords": return t + [t[1], t[0]]
    case "a_length": return [0.5, 1, 0.25, 0.5]
    case "a_pxOffset": return [p[0] / 8, p[1] / 8, 0.25, 1]
    case "a_smallRadius": return [0.125, 0, 0, 0]
    default: throw ProbeError("Unclassified CoMaps vertex input " + name)
    }
}

private func uniforms(_ binding: Binding) throws -> [Float] {
    guard let size = binding.size, let members = binding.members else { throw ProbeError("Missing uniform layout") }
    var words = [Float](repeating: 0, count: (size + 3) / 4)
    for member in members {
        let start = member.offset / 4
        if member.type == MTLDataType.float4x4.rawValue {
            for k in [0, 5, 10, 15] { words[start + k] = 1 }
            continue
        }
        guard let type = MTLDataType(rawValue: member.type), [.float, .float2, .float3, .float4].contains(type)
        else { throw ProbeError("Unknown uniform type for " + member.name) }
        let values: [Float]
        switch member.name {
        case "u_framebufferMetrics": values = [1 / Float(extent), 1 / Float(extent), Float(extent), Float(extent)]
        case "u_color", "u_maskColor", "u_outlineColor", "u_darkArrowColor", "u_lightArrowColor",
             "u_fakeColor", "u_fakeOutlineColor": values = [0.75, 0.5, 0.25, 1]
        case "u_position", "u_texCoordFlipping", "u_invertV", "u_outline", "u_isOutlinePass",
             "u_dummy1", "u_dummy2", "u_dummy3": values = [0, 0, 0, 0]
        case "u_angleCosSin": values = [1, 0, 0, 0]
        case "u_accuracy": values = [6, 0, 0, 0]
        case "u_opacity", "u_zScale", "u_interpolation", "u_length": values = [1, 1, 1, 1]
        case "u_contrastGamma": values = [0.5, 0.25, 0, 0]
        case "u_fakeBorders": values = [-1, 1, 0, 0]
        default: values = [0.125, 0.25, 0.5, 1]
        }
        for i in 0...Int(type.rawValue - MTLDataType.float.rawValue) { words[start + i] = values[i] }
    }
    return words
}

func programFrame(_ interface: Interface, _ pipeline: MTLRenderPipelineState, _ gpu: MTLDevice,
                  _ queue: MTLCommandQueue) throws -> Data {
    let td = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .rgba8Unorm, width: extent, height: extent, mipmapped: false)
    td.storageMode = .shared
    td.usage = .renderTarget
    guard let target = gpu.makeTexture(descriptor: td) else { throw ProbeError("Missing color target") }
    td.pixelFormat = .depth32Float
    td.storageMode = .private
    guard let depth = gpu.makeTexture(descriptor: td), let cmd = queue.makeCommandBuffer() else { throw ProbeError("Missing render resources") }
    let pass = MTLRenderPassDescriptor()
    pass.colorAttachments[0].texture = target
    pass.colorAttachments[0].loadAction = .clear
    pass.colorAttachments[0].storeAction = .store
    pass.colorAttachments[0].clearColor = MTLClearColorMake(0, 1, 1, 0)
    pass.depthAttachment.texture = depth
    pass.depthAttachment.clearDepth = 0.75
    pass.depthAttachment.loadAction = .clear
    pass.depthAttachment.storeAction = .dontCare
    guard let encoder = cmd.makeRenderCommandEncoder(descriptor: pass) else { throw ProbeError("Missing render encoder") }
    encoder.setRenderPipelineState(pipeline)
    for (key, stride) in interface.strides {
        guard let slot = Int(key) else { throw ProbeError("Invalid vertex binding") }
        var vertices = [Float](repeating: 0, count: 3 * stride / 4)
        for a in interface.vertexInputs where a.buffer == slot {
            for vertex in 0..<3 {
                let values = try attribute(a.name, vertex), start = (vertex * stride + a.offset) / 4
                for i in 0...Int(a.type - MTLDataType.float.rawValue) { vertices[start + i] = values[i] }
            }
        }
        vertices.withUnsafeBytes { encoder.setVertexBytes($0.baseAddress!, length: $0.count, index: slot) }
    }
    for (isVertex, bindings) in [(true, interface.vertexBindings), (false, interface.fragmentBindings)] {
        for binding in bindings where binding.active && !binding.name.hasPrefix("vertexBuffer.") {
            switch Int(binding.kind) {
            case MTLBindingType.buffer.rawValue:
                let values = try uniforms(binding)
                values.withUnsafeBytes {
                    if isVertex { encoder.setVertexBytes($0.baseAddress!, length: $0.count, index: binding.index) }
                    else { encoder.setFragmentBytes($0.baseAddress!, length: $0.count, index: binding.index) }
                }
            case MTLBindingType.texture.rawValue:
                let tex = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .rgba8Unorm, width: 2, height: 2, mipmapped: false)
                tex.storageMode = .shared
                tex.usage = .shaderRead
                guard let input = gpu.makeTexture(descriptor: tex) else { throw ProbeError("Missing input texture") }
                var bytes: [UInt8] = [204, 33, 96, 255, 28, 177, 80, 221, 64, 95, 235, 143, 188, 167, 52, 252]
                bytes[0] &+= UInt8(binding.index)
                input.replace(region: MTLRegionMake2D(0, 0, 2, 2), mipmapLevel: 0, withBytes: bytes, bytesPerRow: 8)
                if isVertex { encoder.setVertexTexture(input, index: binding.index) }
                else { encoder.setFragmentTexture(input, index: binding.index) }
            case MTLBindingType.sampler.rawValue:
                let sd = MTLSamplerDescriptor()
                sd.minFilter = .nearest
                sd.magFilter = .nearest
                guard let sampler = gpu.makeSamplerState(descriptor: sd) else { throw ProbeError("Missing sampler") }
                if isVertex { encoder.setVertexSamplerState(sampler, index: binding.index) }
                else { encoder.setFragmentSamplerState(sampler, index: binding.index) }
            default: throw ProbeError("Unclassified CoMaps binding " + binding.name)
            }
        }
    }
    encoder.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
    encoder.endEncoding()
    cmd.commit()
    cmd.waitUntilCompleted()
    guard cmd.status == .completed else { throw ProbeError(cmd.error?.localizedDescription ?? "Draw failed") }
    var pixels = [UInt8](repeating: 0, count: extent * extent * 4)
    target.getBytes(&pixels, bytesPerRow: extent * 4, from: MTLRegionMake2D(0, 0, extent, extent), mipmapLevel: 0)
    return Data(pixels)
}
