# iOS — future milestone (design only, not implemented)

POORIA Mobile MVP is Android-only. **No iOS support is claimed in this
release.** This document records the intended design so the milestone is
small when it happens; nothing here should be read as shipped.

## Why Android first

Android is buildable/verifiable in open CI (Linux runners with the SDK/NDK),
targets the widest device range including arm64, and matches the priority in
the project brief. iOS requires macOS builders and a paid Apple Developer
account for distribution.

## Planned iOS design (mirrors Android 1:1)

1. **Same `.pbc`, same protocol.** The verified bytecode and the
   event/state/result JSON protocol are platform-neutral. `lib/Mobile.pooria`
   and every template's `main.pooria` would run unchanged.
2. **Swift host shell** (`POORIAMobileHost`): window + view hierarchy built
   from the same UI-tree JSON; `CLLocationManager`, `AVCaptureSession` /
   `UIImagePickerController`, `AVAudioRecorder`, `Sensor` via `CMMotionManager`,
   `UNUserNotificationCenter`, `URLSession` (the `http.request` effect),
   SQLite via the C API / `sqlite3` (already in the OS), Keychain for
   `secure.*` (the iOS analogue of Android Keystore AES-GCM).
3. **Darwin VM build**: compile the same pinned VM core sources
   (`common/bc/format/verify/value/gc/vm/natives/net/binio/json/fs` plus the
   `mobile_http_stub`) with Xcode clang for `arm64` (device) and
   `arm64/x86_64` simulator slices, linked as a static framework the Swift
   shell calls from a background queue — the JNI bridge becomes a C/Swift
   module map instead.
4. **CLI**: `pooria-mobile build --ios` producing a simulator build first,
   then a signed `.ipa` via Xcode tooling + provisioning profiles (never
   committed; CI with proper secrets on macOS runners).

## Known iOS-specific work items

- App Store background-execution limits are stricter (no JobScheduler
  analogue): `background.schedule` would map to `BGTaskScheduler` with
  best-effort windows, documented as such.
- 16 KB page alignment and privacy manifests (`PrivacyInfo.xcprivacy`) for
  store submission; App Tracking Transparency only if tracking is added
  (it is not planned).
- Swift/Kotlin host parity: keep the effect catalog identical so POORIA
  code stays portable; add a conformance test that runs the simulator
  suite (already platform-neutral) against both hosts' protocol fixtures.

## Gate for starting this milestone

Android MVP stable (CI green, at least the example apps published
end-to-end) + upstream embed API stability (pinned commit policy already
in place). Until then: Android only, honestly labelled.
