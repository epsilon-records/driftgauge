// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "DriftGauge",
    platforms: [.macOS(.v14)],
    products: [
        .library(name: "DriftGaugeKit", targets: ["DriftGaugeKit"]),
        .executable(name: "DriftGauge", targets: ["DriftGauge"]),
    ],
    dependencies: [
        // Epsilon ID sign-in and profile screens (Clerk). Used by the app target only.
        .package(url: "https://github.com/clerk/clerk-ios", from: "1.8.2"),
    ],
    targets: [
        // Networking, Keychain, encrypted local storage and reminder wording. No UI, fully tested.
        .target(name: "DriftGaugeKit"),
        .executableTarget(name: "DriftGauge", dependencies: [
            "DriftGaugeKit",
            .product(name: "ClerkKit", package: "clerk-ios"),
            .product(name: "ClerkKitUI", package: "clerk-ios"),
        ]),
        .testTarget(name: "DriftGaugeKitTests", dependencies: ["DriftGaugeKit"]),
    ]
)
