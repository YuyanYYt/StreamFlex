import Foundation
import CoreGraphics
import ImageIO
import Vision

struct Reading: Encodable {
    let text: String
    let confidence: Float
    let x: Double
    let y: Double
    let width: Double
    let height: Double
}

struct Sample: Encodable {
    let ms: Int
    let path: String
    let lines: [Reading]
    let error: String?
}

@main
struct LocalSubtitles {
    static func main() throws {
        guard CommandLine.arguments.count == 3 else {
            FileHandle.standardError.write(Data("Usage: read-frames IMAGE-LIST JSONL\n".utf8))
            exit(2)
        }
        let input = try String(contentsOfFile: CommandLine.arguments[1], encoding: .utf8)
        let outputPath = CommandLine.arguments[2]
        guard !FileManager.default.fileExists(atPath: outputPath) else {
            FileHandle.standardError.write(Data("Use a fresh output path\n".utf8))
            exit(2)
        }
        FileManager.default.createFile(atPath: outputPath, contents: nil)
        let output = try FileHandle(forWritingTo: URL(fileURLWithPath: outputPath))
        defer { try? output.close() }
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.withoutEscapingSlashes]
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.recognitionLanguages = ["zh-Hans", "en-US"]
        request.usesLanguageCorrection = true
        request.minimumTextHeight = 0.010
        request.regionOfInterest = CGRect(x: 0.03, y: 0.015, width: 0.94, height: 0.30)
        for name in input.split(separator: "\n") {
            let path = String(name)
            let url = URL(fileURLWithPath: path)
            guard let index = Int(url.deletingPathExtension().lastPathComponent) else { continue }
            let ms = index * 200
            let sample: Sample = autoreleasepool {
                do {
                    let handler = VNImageRequestHandler(url: url, options: [:])
                    try handler.perform([request])
                    let lines = (request.results ?? []).compactMap { item -> Reading? in
                        guard let candidate = item.topCandidates(1).first else { return nil }
                        let box = item.boundingBox
                        return Reading(text: candidate.string, confidence: candidate.confidence,
                                       x: box.minX, y: box.minY, width: box.width, height: box.height)
                    }
                    return Sample(ms: ms, path: path, lines: lines, error: nil)
                } catch {
                    return Sample(ms: ms, path: path, lines: [], error: String(describing: error))
                }
            }
            var bytes = try encoder.encode(sample)
            bytes.append(10)
            try output.write(contentsOf: bytes)
        }
    }
}
