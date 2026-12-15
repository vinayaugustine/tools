# Swift tool: notes for the agent

Delete this file from the new tool's folder once you have read it.

- Use Swift for macOS-only jobs that need Apple frameworks (Photos, Contacts,
  EventKit, Vision, CoreImage, AppKit). For anything else, Python is simpler to
  change.
- One `.swift` file compiled with `swiftc`, no Xcode project and no Swift
  package unless a dependency truly requires it. Rename `tool.swift` to
  snake_case (`photos_edit.swift`) and the binary to kebab-case (`photos-edit`).
- Keep the build command in the header comment and in the README, and make it
  work from the file's own folder.
- Protected resources need an Info.plist with the usage-description key (see
  `face-stripes/photos_edit-Info.plist`) linked into the binary as shown in the
  header. The first run then asks for permission; say so in the README.
- To find files next to the source at run time, use
  `URL(fileURLWithPath: #filePath).deletingLastPathComponent()`.
- Check it compiles: `swiftc -typecheck tool.swift`.
