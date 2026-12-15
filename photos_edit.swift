// photos_edit.swift: fix the light stripes on faces in a photo that lives in Apple Photos,
// and save the result as an edit of that photo, not as a new one. Photos shows it as edited,
// "Image > Revert to Original" brings back the untouched photo, and the edit syncs through
// iCloud Photos. The image work is done by face_stripes.py (next to this file); this tool only
// fetches the full-size image from Photos and hands the result back.
//
// Build (macOS 14 or later, with the Xcode command-line tools), from this file's folder:
//
//   swiftc -O photos_edit.swift -o ~/bin/photos-edit \
//     -Xlinker -sectcreate -Xlinker __TEXT -Xlinker __info_plist \
//     -Xlinker photos_edit-Info.plist
//
// The first run asks whether Terminal may use your photos. face_stripes.py runs through uv
// (https://docs.astral.sh/uv/), which installs its dependencies on first use. To use your own
// Python instead, pass one that has them with --python.
//
// Examples:
//   photos-edit IMG_9539 --preview ~/Desktop/test.heic   try it; the library is not changed
//   photos-edit IMG_9539                                 save the fix as an edit
//   photos-edit IMG_9539 --set smooth=0.4                rerun with other settings (replaces
//                                                        the earlier fix, starts from the original)
//   photos-edit IMG_9539 --revert                        back to the original

import CoreImage
import Foundation
import ImageIO
import Photos
import UniformTypeIdentifiers

let formatID = "local.face-stripes"
let formatVersion = "1"

let usage = """
    usage: photos-edit [NAME] [--date WHEN] [--id ID] [options]

    Which photo:
      NAME            file name, with or without extension (IMG_9539 or IMG_9539.HEIC)
      --date WHEN     when it was taken: 2026-12-12, 2026-12-12 11:12 or 2026-12-12 11:12:36
                      (narrows the search and makes it much faster)
      --id ID         the Photos id this tool prints when several photos match

    What to do:
      --preview FILE  write the result to FILE (.heic or .jpg) and leave the library alone
      --revert        revert the photo to its original
      --set KEY=VALUE tuning value for face_stripes.py, e.g. --set smooth=0.4 (repeatable)

    Other:
      --jpeg          save the edit as JPEG instead of HEIC
      --no-hdr        don't carry over the original's HDR gain map
      --python PATH   Python to run face_stripes.py with (default: uv run --script)
      --script PATH   face_stripes.py (default: the one next to this tool's source)
      --keep DIR      keep the intermediate files in DIR
    """

struct Fail: Error, CustomStringConvertible {
    let description: String
    init(_ s: String) { description = s }
}

func say(_ s: String) {
    FileHandle.standardError.write((s + "\n").data(using: .utf8)!)
}

struct Options {
    var name: String?
    var id: String?
    var date: String?
    var sets: [String] = []
    var preview: String?
    var revert = false
    var hdr = true
    var heic = true
    var python: String?  // nil: run through uv
    var script = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
        .appendingPathComponent("face_stripes.py").path
    var keep: String?
}

func parse(_ args: [String]) throws -> Options {
    var o = Options()
    var it = args.makeIterator()
    func value(_ flag: String) throws -> String {
        guard let v = it.next() else { throw Fail("\(flag) needs a value") }
        return v
    }
    while let a = it.next() {
        switch a {
        case "-h", "--help": print(usage); exit(0)
        case "--id": o.id = try value(a)
        case "--date": o.date = try value(a)
        case "--set": o.sets.append(try value(a))
        case "--preview": o.preview = try value(a)
        case "--revert": o.revert = true
        case "--no-hdr": o.hdr = false
        case "--jpeg": o.heic = false
        case "--python": o.python = try value(a)
        case "--script": o.script = try value(a)
        case "--keep": o.keep = try value(a)
        default:
            if a.hasPrefix("-") || o.name != nil { throw Fail("unexpected argument: \(a)\n\n\(usage)") }
            o.name = a
        }
    }
    if o.name == nil && o.id == nil && o.date == nil {
        throw Fail("say which photo: a file name, --date or --id\n\n\(usage)")
    }
    return o
}

/// The time span a --date value stands for, in local time. Accepts EXIF-style colons too.
func dateWindow(_ text: String) throws -> (Date, Date) {
    var s = text.replacingOccurrences(of: "T", with: " ")
    if s.count >= 10 {
        let day = s.prefix(10).replacingOccurrences(of: ":", with: "-")
        s = day + s.dropFirst(10)
    }
    let f = DateFormatter()
    f.locale = Locale(identifier: "en_US_POSIX")
    f.timeZone = .current
    let forms: [(String, TimeInterval, TimeInterval)] = [
        ("yyyy-MM-dd HH:mm:ss", -2, 3),
        ("yyyy-MM-dd HH:mm", 0, 60),
        ("yyyy-MM-dd", 0, 86400),
    ]
    for (form, before, after) in forms {
        f.dateFormat = form
        if let d = f.date(from: s) {
            return (d.addingTimeInterval(before), d.addingTimeInterval(after))
        }
    }
    throw Fail("can't read the date \"\(text)\"; use e.g. 2026-12-12 11:12")
}

func filename(_ a: PHAsset) -> String {
    let rs = PHAssetResource.assetResources(for: a)
    return (rs.first { $0.type == .photo } ?? rs.first)?.originalFilename ?? "?"
}

func describe(_ a: PHAsset) -> String {
    let f = DateFormatter()
    f.dateFormat = "yyyy-MM-dd HH:mm:ss"
    let when = a.creationDate.map { f.string(from: $0) } ?? "no date"
    let edited = a.hasAdjustments ? "  (edited)" : ""
    return "\(filename(a))  \(when)  \(a.pixelWidth)×\(a.pixelHeight)\(edited)\n    --id \(a.localIdentifier)"
}

func findAssets(_ o: Options) throws -> [PHAsset] {
    if let id = o.id {
        guard let a = PHAsset.fetchAssets(withLocalIdentifiers: [id], options: nil).firstObject else {
            throw Fail("no photo with id \(id)")
        }
        return [a]
    }
    let fo = PHFetchOptions()
    fo.sortDescriptors = [NSSortDescriptor(key: "creationDate", ascending: true)]
    if let d = o.date {
        let (from, to) = try dateWindow(d)
        fo.predicate = NSPredicate(format: "creationDate >= %@ AND creationDate < %@", from as NSDate, to as NSDate)
    }
    let all = PHAsset.fetchAssets(with: .image, options: fo)
    if o.date == nil {
        say("Looking through \(all.count) photos by file name (--date makes this faster)…")
    }
    let want = o.name?.lowercased()
    var found: [PHAsset] = []
    all.enumerateObjects { a, _, _ in
        guard let want else { found.append(a); return }
        for r in PHAssetResource.assetResources(for: a) {
            let n = r.originalFilename.lowercased()
            if n == want || (n as NSString).deletingPathExtension == want {
                found.append(a)
                return
            }
        }
    }
    return found
}

/// The image Photos hands out for editing: the original if the photo is unedited or was last
/// edited by this tool, otherwise the photo as it currently looks.
func editingInput(_ asset: PHAsset) async throws -> PHContentEditingInput {
    let opts = PHContentEditingInputRequestOptions()
    opts.isNetworkAccessAllowed = true  // fetch the full-size original from iCloud if needed
    opts.canHandleAdjustmentData = { $0.formatIdentifier == formatID }
    return try await withCheckedThrowingContinuation { cont in
        var done = false
        asset.requestContentEditingInput(with: opts) { input, info in
            if done { return }
            done = true
            if let input {
                cont.resume(returning: input)
            } else if (info[PHContentEditingInputCancelledKey] as? Bool) == true {
                cont.resume(throwing: Fail("Photos cancelled the request"))
            } else {
                cont.resume(throwing: (info[PHContentEditingInputErrorKey] as? Error)
                    ?? Fail("Photos did not hand over the image"))
            }
        }
    }
}

func runFix(_ o: Options, input: URL, output: URL) throws {
    guard FileManager.default.fileExists(atPath: o.script) else {
        throw Fail("can't find face_stripes.py at \(o.script); pass --script")
    }
    let p = Process()
    p.executableURL = URL(fileURLWithPath: "/usr/bin/env")
    let runner = o.python.map { [$0] } ?? ["uv", "run", "--script"]
    p.arguments = runner + [o.script, input.path, output.path] + o.sets.flatMap { ["--set", $0] }
    try p.run()
    p.waitUntilExit()
    guard p.terminationStatus == 0 else {
        throw Fail("face_stripes.py failed (exit \(p.terminationStatus))")
    }
}

func pixelSize(_ url: URL) -> (Int, Int)? {
    guard let src = CGImageSourceCreateWithURL(url as CFURL, nil),
          let p = CGImageSourceCopyPropertiesAtIndex(src, 0, nil) as? [CFString: Any],
          let w = p[kCGImagePropertyPixelWidth] as? Int,
          let h = p[kCGImagePropertyPixelHeight] as? Int
    else { return nil }
    return (w, h)
}

/// The original's HDR gain map, turned upright like the fixed image, if it has one that fits.
func gainMap(_ url: URL, like extent: CGRect) -> CIImage? {
    guard let gm = CIImage(contentsOf: url, options: [.auxiliaryHDRGainMap: true,
                                                      .applyOrientationProperty: true])
    else { return nil }
    let a = gm.extent.width / gm.extent.height
    let b = extent.width / extent.height
    return abs(a - b) < 0.02 * b ? gm : nil
}

/// Re-encode face_stripes.py's JPEG as HEIC (with the original's gain map) or JPEG,
/// keeping its colour profile and metadata.
func render(fixed: URL, original: URL, to out: URL, heic: Bool, hdr: Bool) throws {
    guard let img = CIImage(contentsOf: fixed) else { throw Fail("can't read \(fixed.path)") }
    let cs = img.colorSpace ?? CGColorSpace(name: CGColorSpace.displayP3)!
    let quality = CIImageRepresentationOption(rawValue: kCGImageDestinationLossyCompressionQuality as String)
    var opts: [CIImageRepresentationOption: Any] = [quality: 0.9]
    let ctx = CIContext()
    if heic {
        if hdr {
            if #available(macOS 15.0, *) {
                if let gm = gainMap(original, like: img.extent) {
                    opts[.hdrGainMapImage] = gm
                    say("Keeping the original's HDR gain map.")
                } else {
                    say("The original has no usable HDR gain map; saving without one.")
                }
            } else {
                say("Keeping the HDR gain map needs macOS 15; saving without one.")
            }
        }
        try ctx.writeHEIFRepresentation(of: img, to: out, format: .RGBA8, colorSpace: cs, options: opts)
    } else {
        try ctx.writeJPEGRepresentation(of: img, to: out, colorSpace: cs, options: opts)
    }
}

do {
    let o = try parse(Array(CommandLine.arguments.dropFirst()))

    let status = await PHPhotoLibrary.requestAuthorization(for: .readWrite)
    guard status == .authorized || status == .limited else {
        throw Fail("no access to Photos. Allow it in System Settings > Privacy & Security > Photos, then run again.")
    }

    let found = try findAssets(o)
    guard !found.isEmpty else { throw Fail("no matching photo") }
    guard found.count == 1 else {
        say("\(found.count) photos match; pick one with --id:")
        for a in found.prefix(20) { say("  " + describe(a)) }
        exit(2)
    }
    let asset = found[0]
    say("Photo: " + describe(asset))

    if o.revert {
        guard asset.hasAdjustments else { say("It has no edits; nothing to revert."); exit(0) }
        try await PHPhotoLibrary.shared().performChanges {
            PHAssetChangeRequest(for: asset).revertAssetContentToOriginal()
        }
        say("Reverted to the original.")
        exit(0)
    }

    say("Fetching the full-size image…")
    let input = try await editingInput(asset)
    guard let src = input.fullSizeImageURL else { throw Fail("Photos gave no image file") }
    if input.adjustmentData?.formatIdentifier == formatID {
        say("Replacing the earlier face-stripes edit, starting from the original.")
    } else if asset.hasAdjustments {
        say("The photo already has other edits; this fix goes on top of them.")
    }

    let fm = FileManager.default
    let work = o.keep.map { URL(fileURLWithPath: ($0 as NSString).expandingTildeInPath) }
        ?? fm.temporaryDirectory.appendingPathComponent("face-stripes-\(UUID().uuidString)")
    try fm.createDirectory(at: work, withIntermediateDirectories: true)
    defer { if o.keep == nil { try? fm.removeItem(at: work) } }

    let fixed = work.appendingPathComponent("fixed.jpg")
    say("Running face_stripes.py…")
    try runFix(o, input: src, output: fixed)

    // face_stripes.py turns the image upright; Photos wants it upright too. Make sure the two
    // agree before handing anything back.
    if let s = pixelSize(src), let f = pixelSize(fixed) {
        let upright = input.fullSizeImageOrientation >= 5 ? (s.1, s.0) : (s.0, s.1)
        guard f == upright else {
            throw Fail("the fixed image is \(f.0)×\(f.1) but should be \(upright.0)×\(upright.1); not saving")
        }
    }

    if let p = o.preview {
        let url = URL(fileURLWithPath: (p as NSString).expandingTildeInPath)
        let heic = ["heic", "heif"].contains(url.pathExtension.lowercased())
        try render(fixed: fixed, original: src, to: url, heic: heic, hdr: o.hdr && heic)
        say("Preview written to \(url.path). The library was not changed.")
        if o.keep == nil { try? fm.removeItem(at: work) }
        exit(0)
    }

    let output = PHContentEditingOutput(contentEditingInput: input)
    let target: URL
    var heic = false
    if #available(macOS 14.0, *), o.heic, output.supportedRenderedContentTypes.contains(.heic) {
        target = try output.renderedContentURL(for: .heic)
        heic = true
    } else {
        target = output.renderedContentURL
    }
    try render(fixed: fixed, original: src, to: target, heic: heic, hdr: o.hdr && heic)

    let note: [String: Any] = [
        "tool": "face_stripes.py",
        "settings": o.sets,
        "date": ISO8601DateFormatter().string(from: Date()),
    ]
    output.adjustmentData = PHAdjustmentData(
        formatIdentifier: formatID, formatVersion: formatVersion,
        data: try JSONSerialization.data(withJSONObject: note))

    say("Saving the edit to Photos…")
    try await PHPhotoLibrary.shared().performChanges {
        PHAssetChangeRequest(for: asset).contentEditingOutput = output
    }
    say("Done. In Photos, Image > Revert to Original undoes it (or run again with --revert).")
} catch {
    say("photos-edit: \(error)")
    exit(1)
}
