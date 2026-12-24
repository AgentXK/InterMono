// Shape the generated files directly, even when another release is installed.
import CoreText
import Foundation

let args = CommandLine.arguments
let em = CGFloat(Int(args[1])!)
let cell = CGRect(x: 0, y: Int(args[3])!, width: Int(args[2])!, height: Int(args[4])!)
let cases = String(decoding: FileHandle.standardInput.readDataToEndOfFile(), as: UTF8.self)
    .components(separatedBy: "\n").map { record -> (String, CGRect) in
        let fields = record.split(separator: "\t", maxSplits: 2)
        let left = CGFloat(Int(fields[0])!), right = CGFloat(Int(fields[1])!)
        var bounds = cell
        bounds.origin.x += left
        bounds.size.width -= left + right
        return (String(fields[2]), bounds)
    }
let key = NSAttributedString.Key(kCTFontAttributeName as String)

for path in args.dropFirst(5) {
    let url = URL(fileURLWithPath: path)
    guard let provider = CGDataProvider(url: url as CFURL), let source = CGFont(provider) else {
        print("Could not load \(path)")
        exit(1)
    }
    let font = CTFontCreateWithGraphicsFont(source, em, nil, nil)
    for (pair, bounds) in cases {
        let text = NSAttributedString(string: pair, attributes: [key: font])
        let line = CTLineCreateWithAttributedString(text)
        let width = CTLineGetTypographicBounds(line, nil, nil, nil)
        let ink = CTLineGetBoundsWithOptions(line, .useGlyphPathBounds)
        let space = pair == "\u{2001}" || pair == "\u{2003}"
        let runs = CTLineGetGlyphRuns(line) as! [CTRun]
        let fallback = runs.contains { run in
            let actual = (CTRunGetAttributes(run) as NSDictionary)[key] as! CTFont
            return CTFontCopyPostScriptName(actual) != CTFontCopyPostScriptName(font)
        }
        if fallback || width != cell.width || (space ? !ink.isEmpty : ink.isEmpty || !bounds.contains(ink)) {
            let codes = pair.unicodeScalars.map { String(format: "U+%04X", $0.value) }
            print("\(url.lastPathComponent) \(codes) width \(width) bounds \(ink) fallback \(fallback)")
            exit(1)
        }
    }
}
