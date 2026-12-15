// tool.swift: one line on what this tool does.
//
// Build (macOS 14 or later, with the Xcode command-line tools), from this file's folder:
//
//   swiftc -O tool.swift -o ~/bin/tool
//
// If it uses a protected resource (Photos, Contacts, Calendars...), embed Info.plist so
// macOS can ask for permission:
//
//   swiftc -O tool.swift -o ~/bin/tool \
//     -Xlinker -sectcreate -Xlinker __TEXT -Xlinker __info_plist -Xlinker Info.plist
//
// Examples:
//   tool INPUT

import Foundation

let usage = """
    usage: tool INPUT [options]

      INPUT           what to work on
      -h, --help      show this help
    """

struct Fail: Error, CustomStringConvertible {
    let description: String
    init(_ s: String) { description = s }
}

struct Options {
    var input: String?
}

func parse(_ args: [String]) throws -> Options {
    var o = Options()
    var it = args.makeIterator()
    while let a = it.next() {
        switch a {
        case "-h", "--help":
            print(usage)
            exit(0)
        default:
            if a.hasPrefix("-") { throw Fail("unknown option \(a)") }
            guard o.input == nil else { throw Fail("only one INPUT, please") }
            o.input = a
        }
    }
    guard o.input != nil else { throw Fail("missing INPUT") }
    return o
}

func run(_ o: Options) throws {
    print("working on \(o.input!)")  // the actual work goes here
}

do {
    try run(try parse(Array(CommandLine.arguments.dropFirst())))
} catch {
    FileHandle.standardError.write("tool: \(error)\n\n\(usage)\n".data(using: .utf8)!)
    exit(1)
}
