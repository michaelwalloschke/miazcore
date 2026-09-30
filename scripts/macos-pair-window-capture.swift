import AppKit
import Foundation
import ScreenCaptureKit
import ImageIO
import UniformTypeIdentifiers

guard CommandLine.arguments.count == 7,
      let firstPid = Int32(CommandLine.arguments[1]),
      let secondPid = Int32(CommandLine.arguments[3]) else {
    fputs("usage: macos-pair-window-capture.swift <pid-a> <title-a> <pid-b> <title-b> <png> <json>\n", stderr)
    exit(64)
}

let requests = [(firstPid, CommandLine.arguments[2], "pair-a"),
                (secondPid, CommandLine.arguments[4], "pair-b")]
let pngURL = URL(fileURLWithPath: CommandLine.arguments[5])
let jsonURL = URL(fileURLWithPath: CommandLine.arguments[6])

@available(macOS 14.0, *)
@MainActor
func capturePair() async throws {
    // A Swift command-line process has no AppKit session until this singleton
    // is touched; ScreenCaptureKit's window filter requires CGS to be ready.
    _ = NSApplication.shared
    let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false)
    var images: [(CGImage, SCWindow, String)] = []
    for (pid, title, profile) in requests {
        let matchingWindows = content.windows.filter {
            $0.owningApplication?.processID == pid && $0.title == title
        }
        guard matchingWindows.count == 1, let window = matchingWindows.first else {
            throw NSError(domain: "miazcore", code: 1, userInfo: [NSLocalizedDescriptionKey: "expected exactly one matching Pair window"])
        }
        let filter = SCContentFilter(desktopIndependentWindow: window)
        let config = SCStreamConfiguration()
        config.width = max(1, Int(window.frame.width.rounded(.up)))
        config.height = max(1, Int(window.frame.height.rounded(.up)))
        config.pixelFormat = kCVPixelFormatType_32BGRA
        let image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
        images.append((image, window, profile))
    }
    let width = images.reduce(0) { $0 + $1.0.width }
    let height = images.map { $0.0.height }.max() ?? 0
    guard width > 0 && height > 0 else { throw NSError(domain: "miazcore", code: 2, userInfo: [NSLocalizedDescriptionKey: "empty Pair window capture"]) }
    guard let colorSpace = CGColorSpace(name: CGColorSpace.sRGB),
          let composite = CGContext(
              data: nil,
              width: width,
              height: height,
              bitsPerComponent: 8,
              bytesPerRow: width * 4,
              space: colorSpace,
              bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
          ) else {
        throw NSError(domain: "miazcore", code: 3, userInfo: [NSLocalizedDescriptionKey: "Pair window bitmap allocation failed"])
    }
    var x = 0
    for (image, _, _) in images {
        composite.draw(image, in: CGRect(x: x, y: 0, width: image.width, height: image.height))
        x += image.width
    }
    guard let compositeImage = composite.makeImage(),
          let destination = CGImageDestinationCreateWithURL(
              pngURL as CFURL,
              UTType.png.identifier as CFString,
              1,
              nil
          ) else {
        throw NSError(domain: "miazcore", code: 3, userInfo: [NSLocalizedDescriptionKey: "Pair window PNG encoding failed"])
    }
    CGImageDestinationAddImage(destination, compositeImage, nil)
    guard CGImageDestinationFinalize(destination) else {
        throw NSError(domain: "miazcore", code: 3, userInfo: [NSLocalizedDescriptionKey: "Pair window PNG encoding failed"])
    }
    let records: [[String: Any]] = zip(requests, images).map { request, image in
        ["profile": request.2, "pid": Int(request.0), "window_id": image.1.windowID,
         "title": request.1, "width": image.0.width, "height": image.0.height]
    }
    let metadata: [String: Any] = ["schema": "miazcore.pair-window-capture.v1", "backend": "ScreenCaptureKit", "windows": records]
    try JSONSerialization.data(withJSONObject: metadata, options: [.prettyPrinted, .sortedKeys]).write(to: jsonURL, options: .atomic)
}

if #available(macOS 14.0, *) {
    Task { @MainActor in
        do { try await capturePair(); exit(0) }
        catch { fputs("\(error.localizedDescription)\n", stderr); exit(1) }
    }
    RunLoop.main.run()
}
fputs("ScreenCaptureKit requires macOS 14 or later\n", stderr)
exit(69)
