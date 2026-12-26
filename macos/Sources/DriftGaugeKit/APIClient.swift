import Foundation

public struct APIError: Error, Equatable, LocalizedError {
    public let status: Int
    public let message: String
    public init(status: Int, message: String) {
        self.status = status
        self.message = message
    }
    public var errorDescription: String? { message }
}

/// Client for the same versioned API the web app uses (`/api/v1`).
/// People sign in with Epsilon ID: each request carries the short-lived session token the
/// identity provider hands out, and DriftGauge keeps no password. The keyless synthetic demo
/// uses an opaque token kept in the Keychain instead. No cookies are stored.
public final class APIClient {
    public private(set) var baseURL: URL
    private let session: URLSession
    private let tokens: TokenStore
    /// Supplies the current Epsilon ID session token, or nil when nobody is signed in with it.
    public var identityToken: (@Sendable () async throws -> String?)?

    public init(baseURL: URL, tokens: TokenStore, session: URLSession? = nil) {
        self.baseURL = baseURL
        self.tokens = tokens
        if let session {
            self.session = session
        } else {
            let config = URLSessionConfiguration.ephemeral
            config.httpCookieStorage = nil
            config.urlCache = nil
            config.httpShouldSetCookies = false
            self.session = URLSession(configuration: config)
        }
    }

    public var isSignedIn: Bool { tokens.read() != nil }

    /// Only https, or plain http to this Mac for the local demo.
    public static func isAllowed(_ url: URL) -> Bool {
        if url.scheme == "https" { return url.host != nil }
        return url.scheme == "http" && ["localhost", "127.0.0.1", "::1"].contains(url.host ?? "")
    }

    public func setBaseURL(_ url: URL) throws {
        guard Self.isAllowed(url) else {
            throw APIError(status: 0, message: "Use an https address. Plain http is only allowed for a demo on this Mac.")
        }
        baseURL = url
    }

    func request(_ method: String, _ path: String, query: [String: String] = [:]) -> URLRequest {
        var parts = URLComponents(url: baseURL.appendingPathComponent("api/v1" + path), resolvingAgainstBaseURL: false)!
        if !query.isEmpty {
            parts.queryItems = query.sorted { $0.key < $1.key }.map { URLQueryItem(name: $0.key, value: $0.value) }
        }
        var request = URLRequest(url: parts.url!)
        request.httpMethod = method
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        if let token = tokens.read() {
            request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }
        return request
    }

    private func run(_ original: URLRequest) async throws -> Data {
        var request = original
        // An Epsilon ID session wins over a leftover demo token.
        if let identityToken, let token = try? await identityToken() {
            request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }
        let (data, response): (Data, URLResponse)
        do {
            (data, response) = try await session.data(for: request)
        } catch {
            throw APIError(status: 0, message: "Could not reach the server. Check the address and your connection.")
        }
        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        guard (200..<300).contains(status) else {
            if status == 401 { tokens.clear() }
            throw APIError(status: status, message: Self.message(from: data, status: status))
        }
        return data
    }

    /// The server's own wording where it gives one; never the raw body.
    static func message(from data: Data, status: Int) -> String {
        let detail = (try? JSONValue.from(data))?["detail"] ?? .null
        if let text = detail.string { return text }
        if let first = detail.array.first?["msg"].string { return first }
        return "The request did not succeed (\(status))."
    }

    @discardableResult
    public func send(_ method: String, _ path: String, query: [String: String] = [:],
                     body: JSONValue? = nil) async throws -> JSONValue {
        var request = self.request(method, path, query: query)
        if let body {
            request.httpBody = try body.data()
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        }
        let data = try await run(request)
        return data.isEmpty ? .null : ((try? JSONValue.from(data)) ?? .null)
    }

    public func get(_ path: String, query: [String: String] = [:]) async throws -> JSONValue {
        try await send("GET", path, query: query)
    }

    /// A file the person asked for (report, export). Returned to the caller, never cached.
    public func download(_ path: String, query: [String: String] = [:]) async throws -> Data {
        try await run(request("GET", path, query: query))
    }

    public func upload(_ path: String, filename: String, data: Data,
                       mime: String = "application/octet-stream") async throws -> JSONValue {
        let boundary = "dg-" + UUID().uuidString
        var request = self.request("POST", path)
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        let safeName = filename.replacingOccurrences(of: "\"", with: "").replacingOccurrences(of: "\r", with: "")
            .replacingOccurrences(of: "\n", with: "")
        var body = Data()
        body.append(Data("--\(boundary)\r\nContent-Disposition: form-data; name=\"file\"; filename=\"\(safeName)\"\r\nContent-Type: \(mime)\r\n\r\n".utf8))
        body.append(data)
        body.append(Data("\r\n--\(boundary)--\r\n".utf8))
        request.httpBody = body
        return try JSONValue.from(try await run(request))
    }

    // MARK: Account

    private func authenticate(_ path: String, _ body: JSONValue) async throws -> JSONValue {
        tokens.clear()
        let me = try await send("POST", path, body: body)
        guard let token = me["token"].string else {
            throw APIError(status: 0, message: "The server did not return a sign-in token.")
        }
        try tokens.save(token)
        var profile = me.object
        profile["token"] = nil
        return .object(profile)
    }

    /// What the server expects for sign-in: the public Epsilon ID key, and whether it is a demo.
    public func authConfig() async throws -> JSONValue {
        try await get("/auth/config")
    }

    /// A synthetic account on a demo server, with no sign-in. `fresh` starts an empty private
    /// one for trying import through deletion. Real servers answer "not found".
    public func openDemo(fresh: Bool = false) async throws -> JSONValue {
        try await authenticate("/auth/demo", ["token_response": true, "fresh": .bool(fresh)])
    }

    public func saveTimeZone(_ identifier: String) async throws -> JSONValue {
        try await send("PUT", "/account/settings", body: ["timezone": .string(identifier)])
    }

    public func signOut() async {
        _ = try? await send("POST", "/auth/logout")
        tokens.clear()
    }

    /// Erases everything DriftGauge holds for the person. Their Epsilon ID is not touched.
    public func deleteAccount() async throws -> JSONValue {
        let receipt = try await send("POST", "/privacy/delete-account", body: ["confirm": "DELETE"])
        tokens.clear()
        return receipt
    }
}

public enum Day {
    /// Calendar day in the person's own time zone, as the API expects it.
    public static func iso(_ date: Date, calendar: Calendar = .current) -> String {
        let c = calendar.dateComponents([.year, .month, .day], from: date)
        return String(format: "%04d-%02d-%02d", c.year ?? 0, c.month ?? 0, c.day ?? 0)
    }
}
