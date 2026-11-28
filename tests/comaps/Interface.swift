import Foundation
import Metal

struct ProbeError: LocalizedError {
    let message: String
    init(_ message: String) { self.message = message }
    var errorDescription: String? { message }
}

struct Program: Decodable {
    let name: String
    let vertex: String
    let fragment: String
    let buffers: [String: Int]
}

struct VertexInput: Codable, Equatable {
    let name: String
    let type: UInt
    let active: Bool
    let index: Int
    let buffer: Int
    let offset: Int
}

struct Binding: Codable, Equatable {
    struct Member: Codable, Equatable {
        let name: String
        let type: UInt
        let offset: Int
    }

    let name: String
    let index: Int
    let kind: UInt
    let access: UInt
    let active: Bool
    var dataType: UInt?
    var size: Int?
    var alignment: Int?
    var textureType: UInt?
    var members: [Member]?

    init(_ arg: MTLArgument) {
        name = arg.name
        index = arg.index
        kind = arg.type.rawValue
        access = arg.access.rawValue
        active = arg.isActive
        switch arg.type {
        case .buffer:
            dataType = arg.bufferDataType.rawValue
            size = arg.bufferDataSize
            alignment = arg.bufferAlignment
            if arg.bufferDataType == .struct {
                members = arg.bufferStructType?.members.map {
                    Member(name: $0.name, type: $0.dataType.rawValue, offset: $0.offset)
                }
            }
        case .texture:
            dataType = arg.textureDataType.rawValue
            textureType = arg.textureType.rawValue
        default:
            break
        }
    }
}

struct Interface: Codable, Equatable {
    let vertexInputs: [VertexInput]
    let strides: [String: Int]
    let vertexBindings: [Binding]
    let fragmentBindings: [Binding]
}

func entryPoints(_ library: MTLLibrary) throws -> [String: String] {
    var stages: [String: String] = [:]
    for name in library.functionNames {
        guard let function = library.makeFunction(name: name) else { throw ProbeError("Unresolvable function \(name)") }
        switch function.functionType {
        case .vertex: stages[name] = "vertex"
        case .fragment: stages[name] = "fragment"
        case .kernel: stages[name] = "kernel"
        default: stages[name] = "stage-\(function.functionType.rawValue)"
        }
    }
    return stages
}

func makeGeometry(_ function: MTLFunction, _ buffers: [String: Int]) throws -> (MTLVertexDescriptor, [VertexInput], [String: Int]) {
    let descriptor = MTLVertexDescriptor()
    var inputs = [VertexInput]()
    var strides: [String: Int] = [:]
    for attr in function.vertexAttributes ?? [] {
        guard let slot = buffers[String(attr.attributeIndex)] else { throw ProbeError("Unmapped attribute \(attr.name)") }
        let size: Int
        let format: MTLVertexFormat
        switch attr.attributeType {
        case .float: (format, size) = (.float, 4)
        case .float2: (format, size) = (.float2, 8)
        case .float3: (format, size) = (.float3, 12)
        case .float4: (format, size) = (.float4, 16)
        default: throw ProbeError("Unknown CoMaps vertex type \(attr.attributeType.rawValue)")
        }
        let offset = strides[String(slot), default: 0]
        let field = descriptor.attributes[attr.attributeIndex]!
        field.format = format
        field.bufferIndex = slot
        field.offset = offset
        strides[String(slot)] = offset + size
        descriptor.layouts[slot].stride = offset + size
        inputs.append(VertexInput(name: attr.name, type: attr.attributeType.rawValue, active: attr.isActive,
                                  index: attr.attributeIndex, buffer: slot, offset: offset))
    }
    return (descriptor, inputs, strides)
}

func reflect(_ program: Program, library: MTLLibrary, device: MTLDevice) throws -> (Interface, MTLRenderPipelineState) {
    guard let vertex = library.makeFunction(name: program.vertex),
          let fragment = library.makeFunction(name: program.fragment) else { throw ProbeError("Missing \(program.name) function") }
    let (geometry, inputs, strides) = try makeGeometry(vertex, program.buffers)
    let desc = MTLRenderPipelineDescriptor()
    desc.vertexFunction = vertex
    desc.fragmentFunction = fragment
    desc.vertexDescriptor = geometry
    desc.colorAttachments[0].pixelFormat = .rgba8Unorm
    desc.depthAttachmentPixelFormat = .depth32Float
    var reflection: MTLAutoreleasedRenderPipelineReflection?
    let pipeline = try device.makeRenderPipelineState(descriptor: desc, options: [.argumentInfo, .bufferTypeInfo], reflection: &reflection)
    guard let info = reflection else { throw ProbeError("Missing \(program.name) pipeline reflection") }
    func bindings(_ arguments: [MTLArgument]) -> [Binding] {
        arguments.map(Binding.init).sorted { ($0.kind, $0.index, $0.name) < ($1.kind, $1.index, $1.name) }
    }
    return (Interface(vertexInputs: inputs, strides: strides, vertexBindings: bindings(info.vertexArguments ?? []),
                      fragmentBindings: bindings(info.fragmentArguments ?? [])), pipeline)
}
