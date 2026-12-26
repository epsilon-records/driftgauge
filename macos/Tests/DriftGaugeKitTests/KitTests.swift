import CryptoKit
import XCTest
@testable import DriftGaugeKit

/// Answers requests from a table, so the tests never touch a network. Synthetic data only.
final class StubProtocol: URLProtocol {
    struct Seen { let method: String; let path: String; let query: String?; let auth: String?; let body: Data; let contentType: String? }
    static var seen: [Seen] = []
    static var answers: [String: (Int, String)] = [:]

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}

    override func startLoading() {
        var body = request.httpBody ?? Data()
        if let stream = request.httpBodyStream {
            stream.open()
            var buffer = [UInt8](repeating: 0, count: 4096)
            while stream.hasBytesAvailable {
                let n = stream.read(&buffer, maxLength: buffer.count)
                if n <= 0 { break }
                body.append(buffer, count: n)
            }
            stream.close()
        }
        let url = request.url!
        Self.seen.append(.init(method: request.httpMethod ?? "", path: url.path, query: url.query,
                               auth: request.value(forHTTPHeaderField: "Authorization"), body: body,
                               contentType: request.value(forHTTPHeaderField: "Content-Type")))
        let (status, text) = Self.answers["\(request.httpMethod ?? "") \(url.path)"] ?? (404, #"{"detail":"Not found"}"#)
        let response = HTTPURLResponse(url: url, statusCode: status, httpVersion: nil, headerFields: nil)!
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: Data(text.utf8))
        client?.urlProtocolDidFinishLoading(self)
    }
}

final class KitTests: XCTestCase {
    var tokens: MemoryTokenStore!
    var api: APIClient!

    override func setUp() {
        StubProtocol.seen = []
        StubProtocol.answers = [:]
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        tokens = MemoryTokenStore()
        api = APIClient(baseURL: URL(string: "http://127.0.0.1:8080")!, tokens: tokens,
                        session: URLSession(configuration: config))
    }

    // MARK: JSON

    func testJSONRoundTripAndMissingValues() throws {
        let value = try JSONValue.from(Data(#"{"drift":{"index":62,"low":48.5,"level":"notable_shift"},"signals":[{"flagged":true}],"none":null}"#.utf8))
        XCTAssertEqual(value["drift"]["index"].int, 62)
        XCTAssertEqual(value["drift"]["low"].double, 48.5)
        XCTAssertEqual(value["signals"][0]["flagged"].bool, true)
        XCTAssertTrue(value["none"].isNull)
        XCTAssertTrue(value["absent"]["deeper"][3].isNull)
        XCTAssertEqual(value["none"].display, "–", "a missing value is shown as a dash, not a zero")
        XCTAssertEqual(try JSONValue.from(try value.data()), value)
        let body: JSONValue = ["mood": 7, "note": "synthetic", "tags": ["a", "b"], "sleep_hours": 6.5, "skip": nil]
        let text = String(data: try body.data(), encoding: .utf8)!
        XCTAssertTrue(text.contains(#""mood":7"#) && text.contains(#""sleep_hours":6.5"#) && text.contains(#""skip":null"#))
    }

    // MARK: Sign-in and the shared API

    func testEpsilonIDSessionTokenIsSentAsBearerAndNeverStored() async throws {
        StubProtocol.answers["GET /api/v1/auth/me"] = (200, #"{"timezone":"UTC","demo":false,"today":"2026-03-10"}"#)
        StubProtocol.answers["GET /api/v1/dashboard"] = (200, #"{"drift":{"index":null,"level":"not_enough_data"}}"#)
        let first = "synthetic." + UUID().uuidString, second = "synthetic." + UUID().uuidString
        api.identityToken = { first }
        let me = try await api.get("/auth/me")
        XCTAssertEqual(me["demo"].bool, false)
        XCTAssertTrue(me["email"].isNull, "identity fields come from Epsilon ID, not from DriftGauge")
        XCTAssertEqual(StubProtocol.seen[0].auth, ["Bearer", first].joined(separator: " "))
        XCTAssertNil(tokens.read(), "the Epsilon ID token is not copied into DriftGauge's Keychain item")

        // It wins over a leftover demo token, and a fresh one is asked for on each request.
        try tokens.save("old-demo-token")
        api.identityToken = { second }
        let dashboard = try await api.get("/dashboard")
        XCTAssertEqual(StubProtocol.seen[1].auth, ["Bearer", second].joined(separator: " "))
        XCTAssertTrue(dashboard["drift"]["index"].isNull)

        // Signed out of Epsilon ID: nothing of it is sent.
        api.identityToken = { nil }
        tokens.clear()
        StubProtocol.answers["GET /api/v1/auth/me"] = (401, #"{"detail":"Sign in to continue."}"#)
        do { _ = try await api.get("/auth/me"); XCTFail("expected a refusal") } catch {}
        XCTAssertNil(StubProtocol.seen[2].auth)
    }

    func testThereIsNoPasswordSignIn() async throws {
        StubProtocol.answers["GET /api/v1/auth/config"] = (200, #"{"provider":"epsilon-id","clerk_publishable_key":null,"configured":false,"demo":true}"#)
        let config = try await api.authConfig()
        XCTAssertEqual(config["provider"].string, "epsilon-id")
        XCTAssertEqual(config["configured"].bool, false)
        XCTAssertNil(StubProtocol.seen[0].auth)
    }

    func testTheDemoIsOpenedWithoutAnAccount() async throws {
        StubProtocol.answers["POST /api/v1/auth/demo"] = (200, #"{"demo":true,"token":"synthetic-token"}"#)
        let me = try await api.openDemo()
        XCTAssertEqual(me["demo"].bool, true)
        XCTAssertTrue(me["token"].isNull)
        XCTAssertEqual(tokens.read(), "synthetic-token")
        let sent = try JSONValue.from(StubProtocol.seen[0].body)
        XCTAssertNil(sent["password"].string)
        XCTAssertEqual(sent["fresh"].bool, false)
        _ = try await api.openDemo(fresh: true)
        XCTAssertEqual(try JSONValue.from(StubProtocol.seen[1].body)["fresh"].bool, true)
    }

    func testEveryCallUsesTheVersionedAPI() async throws {
        StubProtocol.answers["GET /api/v1/checkins"] = (200, "[]")
        _ = try await api.get("/checkins", query: ["start": "2026-03-01"])
        XCTAssertEqual(StubProtocol.seen[0].path, "/api/v1/checkins")
        XCTAssertEqual(StubProtocol.seen[0].query, "start=2026-03-01")
    }

    func testServerWordingIsShownAndAnExpiredSessionSignsOut() async throws {
        try tokens.save("old")
        StubProtocol.answers["PUT /api/v1/checkins/2026-03-10"] = (403, #"{"detail":"Switch on check-ins in Privacy first."}"#)
        StubProtocol.answers["GET /api/v1/auth/me"] = (401, #"{"detail":"Sign in again."}"#)
        StubProtocol.answers["POST /api/v1/study/entries"] = (422, #"{"detail":[{"msg":"Input should be less than or equal to 10","loc":["body","mood"]}]}"#)
        do { _ = try await api.send("PUT", "/checkins/2026-03-10", body: ["mood": 5]); XCTFail("expected an error") }
        catch let error as APIError { XCTAssertEqual(error, APIError(status: 403, message: "Switch on check-ins in Privacy first.")) }
        XCTAssertEqual(tokens.read(), "old", "a refused request does not sign the person out")
        do { _ = try await api.send("POST", "/study/entries", body: [:]); XCTFail("expected an error") }
        catch let error as APIError { XCTAssertEqual(error.message, "Input should be less than or equal to 10") }
        do { _ = try await api.get("/auth/me"); XCTFail("expected an error") }
        catch let error as APIError { XCTAssertEqual(error.status, 401) }
        XCTAssertNil(tokens.read())
    }

    func testImportUploadsTheChosenFileAsMultipart() async throws {
        try tokens.save("t")
        StubProtocol.answers["POST /api/v1/imports"] = (201, #"{"imported":412,"duplicates":0,"excluded_third_party":9}"#)
        let result = try await api.upload("/imports", filename: "synthetic\"export.json", data: Data(#"[{"created_at":"2026-03-01T10:00:00Z","text":"synthetic post"}]"#.utf8), mime: "application/json")
        XCTAssertEqual(result["imported"].int, 412)
        let seen = StubProtocol.seen[0]
        XCTAssertTrue(seen.contentType?.hasPrefix("multipart/form-data; boundary=dg-") == true)
        let body = String(data: seen.body, encoding: .utf8)!
        XCTAssertTrue(body.contains(#"name="file"; filename="syntheticexport.json""#))
        XCTAssertTrue(body.contains("synthetic post"))
    }

    func testMemoirStudyAndMealRequestsMatchTheAPI() async throws {
        try tokens.save("t")
        StubProtocol.answers["POST /api/v1/memoir/chapters"] = (201, #"{"id":"c1","title":"Beginnings","words":2}"#)
        StubProtocol.answers["PUT /api/v1/study/entries/2026-03-10"] = (200, #"{"date":"2026-03-10","mood":6}"#)
        StubProtocol.answers["PUT /api/v1/meals/days/2026-03-10"] = (200, #"{"date":"2026-03-10"}"#)
        StubProtocol.answers["GET /api/v1/memoir/export"] = (200, "# My memoir\n\n## Beginnings\n\nFirst draft.\n")
        let chapter = try await api.send("POST", "/memoir/chapters", body: ["title": "Beginnings", "body": "First draft.", "linked_dates": []])
        XCTAssertEqual(chapter["id"].string, "c1")
        try await api.send("PUT", "/study/entries/2026-03-10", body: ["mood": 6, "energy": 5, "sleep_hours": 7.5, "meals": "synthetic", "confounders": ["travel"], "adverse": "", "answers": [:]])
        try await api.send("PUT", "/meals/days/2026-03-10", body: ["planned": [["slot": "lunch", "name": "Synthetic salad", "ingredients": ["lettuce"]]], "actual": [], "study_day": true, "note": ""])
        let book = try await api.download("/memoir/export")
        XCTAssertTrue(String(data: book, encoding: .utf8)!.hasPrefix("# My memoir"))
        let entry = try JSONValue.from(StubProtocol.seen[1].body)
        XCTAssertEqual(entry["sleep_hours"].double, 7.5)
        XCTAssertEqual(entry["confounders"][0].string, "travel")
        let day = try JSONValue.from(StubProtocol.seen[2].body)
        XCTAssertEqual(day["planned"][0]["slot"].string, "lunch")
        XCTAssertEqual(day["study_day"].bool, true)
    }

    func testDeletingTheAccountClearsTheToken() async throws {
        try tokens.save("t")
        StubProtocol.answers["POST /api/v1/privacy/delete-account"] = (200, #"{"deleted":true,"receipt":"r-1"}"#)
        let receipt = try await api.deleteAccount()
        XCTAssertEqual(try JSONValue.from(StubProtocol.seen[0].body)["confirm"].string, "DELETE")
        XCTAssertEqual(receipt["deleted"].bool, true)
        XCTAssertNil(tokens.read())
        XCTAssertFalse(api.isSignedIn)
    }

    func testOnlyHTTPSOrThisMacIsAccepted() {
        XCTAssertTrue(APIClient.isAllowed(URL(string: "https://driftgauge.example")!))
        XCTAssertTrue(APIClient.isAllowed(URL(string: "http://127.0.0.1:8080")!))
        XCTAssertTrue(APIClient.isAllowed(URL(string: "http://localhost:8080")!))
        XCTAssertFalse(APIClient.isAllowed(URL(string: "http://driftgauge.example")!))
        XCTAssertFalse(APIClient.isAllowed(URL(string: "ftp://127.0.0.1")!))
        XCTAssertThrowsError(try api.setBaseURL(URL(string: "http://192.168.1.20:8080")!))
    }

    // MARK: Encrypted local data

    func testLocalCopiesAreEncryptedAndErasable() throws {
        let directory = FileManager.default.temporaryDirectory.appendingPathComponent("dg-vault-" + UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: directory) }
        let vault = try LocalVault(directory: directory, key: SymmetricKey(size: .bits256))
        let draft: JSONValue = ["title": "Beginnings", "body": "SYNTHETIC-MARKER private draft"]
        try vault.write(draft, as: "memoir-draft")
        XCTAssertEqual(vault.read("memoir-draft"), draft)
        XCTAssertEqual(vault.storedFiles.count, 1)
        let raw = try Data(contentsOf: vault.storedFiles[0])
        XCTAssertNil(raw.range(of: Data("SYNTHETIC-MARKER".utf8)), "the draft must not be readable on disk")
        XCTAssertFalse(vault.storedFiles[0].lastPathComponent.contains("memoir"), "file names say nothing about the content")
        let mode = try FileManager.default.attributesOfItem(atPath: vault.storedFiles[0].path)[.posixPermissions] as? Int
        XCTAssertEqual(mode, 0o600)

        // Another key cannot open it.
        let other = try LocalVault(directory: directory, key: SymmetricKey(size: .bits256))
        XCTAssertNil(other.read("memoir-draft"))

        vault.eraseAll()
        XCTAssertTrue(vault.storedFiles.isEmpty)
        XCTAssertNil(vault.read("memoir-draft"))
    }

    func testKeychainKeepsTheTokenWhenAKeychainIsAvailable() throws {
        let store = KeychainTokenStore(service: "com.epsilonrecords.driftgauge.tests." + UUID().uuidString)
        defer { store.clear() }
        do { try store.save("synthetic-token") } catch {
            throw XCTSkip("No unlocked keychain in this session: \(error)")
        }
        XCTAssertEqual(store.read(), "synthetic-token")
        store.clear()
        XCTAssertNil(store.read())
    }

    // MARK: Notifications

    func testNotificationsCarryNoHealthDetail() {
        for kind in ReminderKind.allCases {
            let text = Reminders.text(for: kind)
            XCTAssertTrue(Reminders.isPrivacySafe(text), "\(kind): \(text.body)")
        }
        XCTAssertFalse(Reminders.isPrivacySafe(.init(title: "DriftGauge", body: "Your mood looks elevated")))
        XCTAssertFalse(Reminders.isPrivacySafe(.init(title: "DriftGauge", body: "Drift index 62")))
        XCTAssertFalse(Reminders.isPrivacySafe(.init(title: "Your mood changed", body: "Open the app.")))
        XCTAssertEqual(Reminders.text(for: .newAlert), Reminders.text(for: .newSummary),
                       "an alert and a summary look the same from outside")
    }

    func testDaysAreSentInThePersonsOwnTimeZone() {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "Pacific/Auckland")!
        // 2026-03-09 23:30 UTC is already the 10th in Auckland.
        let date = Date(timeIntervalSince1970: 1_773_099_000)
        XCTAssertEqual(Day.iso(date, calendar: calendar), "2026-03-10")
    }
}
