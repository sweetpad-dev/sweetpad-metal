import Foundation
import Metal

struct Observation: Encodable {
    let gpu: String
    let stages: [String: String]
    let interfaces: [String: Interface]
    let programFrames: [String: Data]
    let errors: [String: String]
    let transitFrames: [String: Data]
}

func inspect() throws -> Observation {
    let programsOnly = CommandLine.arguments.count == 4 && CommandLine.arguments[3] == "--programs-only"
    guard (CommandLine.arguments.count == 3 || programsOnly), let device = MTLCreateSystemDefaultDevice(),
          let queue = device.makeCommandQueue() else { throw ProbeError("Expected a Metal GPU, library and program table") }
    let library = try device.makeLibrary(URL: URL(fileURLWithPath: CommandLine.arguments[1]))
    let programs = try JSONDecoder().decode([Program].self, from: Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[2])))
    let stages = try entryPoints(library)
    var interfaces: [String: Interface] = [:]
    var errors: [String: String] = [:]
    var draws: [String: Data] = [:]
    for program in programs {
        do {
            let (interface, pipeline) = try reflect(program, library: library, device: device)
            interfaces[program.name] = interface
            draws[program.name] = try programFrame(interface, pipeline, device, queue)
        }
        catch { errors[program.name] = error.localizedDescription }
    }
    if programsOnly {
        return Observation(gpu: device.name, stages: stages, interfaces: interfaces, programFrames: draws,
                           errors: errors, transitFrames: [:])
    }
    let pipeline = try transitPipeline(library: library, device: device)
    var frames: [TransitScene: [UInt8]] = [:]
    for scene in TransitScene.allCases {
        frames[scene] = try render(scene, pipeline: pipeline, device: device, queue: queue)
    }
    try verifyReference(frames)
    return Observation(gpu: device.name, stages: stages, interfaces: interfaces, programFrames: draws, errors: errors,
                       transitFrames: Dictionary(uniqueKeysWithValues: frames.map { ($0.key.rawValue, Data($0.value)) }))
}

do {
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.sortedKeys]
    FileHandle.standardOutput.write(try encoder.encode(inspect()))
} catch {
    FileHandle.standardError.write(Data("\(error.localizedDescription)\n".utf8))
    exit(1)
}
