import AppKit
import Foundation
import ScreenCaptureKit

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
func capturePair() async throws {
    let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false)
    var images: [(CGImage, SCWindow, String)] = []
    for (pid, title, profile) in requests {
        guard let window = content.windows.first(where: {
            $0.owningApplication?.processID == pid && $0.title == title
        }) else { throw NSError(domain: "miazcore", code: 1, userInfo: [NSLocalizedDescriptionKey: "exact Pair window not found"]) }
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
    let composite = NSImage(size: NSSize(width: width, height: height))
    composite.lockFocus()
    var x = 0
    for (image, _, _) in images {
        NSGraphicsContext.current?.cgContext.draw(image, in: CGRect(x: x, y: 0, width: image.width, height: image.height))
        x += image.width
    }
    composite.unlockFocus()
    guard let png = composite.tiffRepresentation.flatMap({ NSBitmapImageRep(data: $0) })?.representation(using: .png, properties: [:]) else {
        throw NSError(domain: "miazcore", code: 3, userInfo: [NSLocalizedDescriptionKey: "Pair window PNG encoding failed"])
    }
    try png.write(to: pngURL, options: .atomic)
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
