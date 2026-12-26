import Foundation
import Security

/// Where the sign-in token is kept. The app uses the Keychain; tests use memory.
public protocol TokenStore: AnyObject {
    func read() -> String?
    func save(_ token: String) throws
    func clear()
}

public final class MemoryTokenStore: TokenStore {
    private var token: String?
    public init(_ token: String? = nil) { self.token = token }
    public func read() -> String? { token }
    public func save(_ token: String) throws { self.token = token }
    public func clear() { token = nil }
}

public struct KeychainError: Error, Equatable { public let status: OSStatus }

/// A generic-password item, readable only on this Mac while it is unlocked, never synced.
public final class KeychainStore {
    let service: String
    let account: String

    public init(service: String = "com.epsilonrecords.driftgauge", account: String) {
        self.service = service
        self.account = account
    }

    private var query: [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: service,
         kSecAttrAccount as String: account]
    }

    public func read() -> Data? {
        var q = query
        q[kSecReturnData as String] = true
        q[kSecMatchLimit as String] = kSecMatchLimitOne
        var out: CFTypeRef?
        return SecItemCopyMatching(q as CFDictionary, &out) == errSecSuccess ? out as? Data : nil
    }

    public func save(_ data: Data) throws {
        SecItemDelete(query as CFDictionary)
        var q = query
        q[kSecValueData as String] = data
        q[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
        q[kSecAttrSynchronizable as String] = false
        let status = SecItemAdd(q as CFDictionary, nil)
        guard status == errSecSuccess else { throw KeychainError(status: status) }
    }

    public func clear() { SecItemDelete(query as CFDictionary) }
}

public final class KeychainTokenStore: TokenStore {
    private let store: KeychainStore
    public init(service: String = "com.epsilonrecords.driftgauge") {
        store = KeychainStore(service: service, account: "session-token")
    }
    public func read() -> String? { store.read().flatMap { String(data: $0, encoding: .utf8) } }
    public func save(_ token: String) throws { try store.save(Data(token.utf8)) }
    public func clear() { store.clear() }
}
