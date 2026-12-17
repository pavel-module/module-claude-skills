// Text recognition for check_pii.py on macOS, through the Vision framework.
//
// Usage: ocr_vision <image> [<image> ...]
// Prints one JSON object per image, one per line:
//   {"file": "...", "lines": [{"text": "...", "box": [x, y, w, h],
//                              "words": [{"t": "...", "box": [x, y, w, h]}]}]}
// Boxes are fractions of the image, origin top-left. Words are the
// whitespace-separated pieces of a line, so a match inside a line can be
// boxed tightly instead of covering its label too.
//
// check_pii.py compiles this file once with swiftc and caches the binary.

import AppKit
import Foundation
import Vision

func topLeft(_ r: CGRect) -> [Double] {
    [Double(r.minX), Double(1 - r.maxY), Double(r.width), Double(r.height)]
}

for path in CommandLine.arguments.dropFirst() {
    var lines: [[String: Any]] = []
    if let image = NSImage(contentsOfFile: path),
       let cg = image.cgImage(forProposedRect: nil, context: nil, hints: nil) {
        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        // Addresses, hashes and codes are not words: correction "fixes" them
        request.usesLanguageCorrection = false
        if #available(macOS 13.0, *) { request.automaticallyDetectsLanguage = true }
        try? VNImageRequestHandler(cgImage: cg, options: [:]).perform([request])
        for observation in request.results ?? [] {
            guard let candidate = observation.topCandidates(1).first else { continue }
            let s = candidate.string
            var words: [[String: Any]] = []
            var i = s.startIndex
            while i < s.endIndex {
                while i < s.endIndex && s[i].isWhitespace { i = s.index(after: i) }
                if i >= s.endIndex { break }
                var j = i
                while j < s.endIndex && !s[j].isWhitespace { j = s.index(after: j) }
                if let r = try? candidate.boundingBox(for: i..<j) {
                    words.append(["t": String(s[i..<j]), "box": topLeft(r.boundingBox)])
                }
                i = j
            }
            lines.append(["text": s, "box": topLeft(observation.boundingBox), "words": words])
        }
    }
    let record: [String: Any] = ["file": path, "lines": lines]
    if let data = try? JSONSerialization.data(withJSONObject: record) {
        FileHandle.standardOutput.write(data)
        FileHandle.standardOutput.write("\n".data(using: .utf8)!)
    }
}
