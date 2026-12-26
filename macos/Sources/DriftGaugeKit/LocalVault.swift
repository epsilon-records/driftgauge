import CryptoKit
import Foundation

/// Encrypted local copies (drafts, the last dashboard) so the app opens offline.
/// AES-256-GCM, one file per name; the key lives in the Keychain, not on disk.
public final class LocalVault {
    public enum VaultError: Error { case badKey }

    private let directory: URL
    private let key: SymmetricKey

    public init(directory: URL, key: SymmetricKey) throws {
        self.directory = directory
        self.key = key
        try FileManager.default.createDirectory(
            at: directory, withIntermediateDirectories: true,
            attributes: [.posixPermissions: 0o700])
    }

    /// Loads the key from the Keychain, creating it on first use.
    public static func key(in store: KeychainStore) throws -> SymmetricKey {
        if let data = store.read() {
            guard data.count == 32 else { throw VaultError.badKey }
            return SymmetricKey(data: data)
        }
        let key = SymmetricKey(size: .bits256)
        try store.save(key.withUnsafeBytes { Data($0) })
        return key
    }

    private func url(_ name: String) -> URL {
        // File names are hashed so they say nothing about what is inside.
        let digest = SHA256.hash(data: Data(name.utf8)).map { String(format: "%02x", $0) }.joined()
        return directory.appendingPathComponent(String(digest.prefix(32)) + ".bin")
    }

    public func write(_ value: JSONValue, as name: String) throws {
        let sealed = try AES.GCM.seal(try value.data(), using: key, authenticating: Data(name.utf8))
        guard let combined = sealed.combined else { throw VaultError.badKey }
        try combined.write(to: url(name), options: [.atomic, .completeFileProtection])
        try FileManager.default.setAttributes([.posixPermissions: 0o600], ofItemAtPath: url(name).path)
    }

    /// Nil when nothing is stored or the file cannot be opened with this key.
    public func read(_ name: String) -> JSONValue? {
        guard let data = try? Data(contentsOf: url(name)),
              let box = try? AES.GCM.SealedBox(combined: data),
              let plain = try? AES.GCM.open(box, using: key, authenticating: Data(name.utf8))
        else { return nil }
        return try? JSONValue.from(plain)
    }

    public func remove(_ name: String) { try? FileManager.default.removeItem(at: url(name)) }

    /// Erases every local copy. Called on sign-out and after account deletion.
    public func eraseAll() {
        let files = (try? FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)) ?? []
        for file in files where file.pathExtension == "bin" { try? FileManager.default.removeItem(at: file) }
    }

    public var storedFiles: [URL] {
        ((try? FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)) ?? [])
            .filter { $0.pathExtension == "bin" }
    }
}
