import AppKit
import ClerkKit
import ClerkKitUI
import DriftGaugeKit
import SwiftUI
import UniformTypeIdentifiers
import UserNotifications

@main
struct DriftGaugeApp: App {
    @StateObject private var model = AppModel()

    var body: some Scene {
        WindowGroup("DriftGauge") {
            RootView().environmentObject(model).frame(minWidth: 880, minHeight: 600)
        }
    }
}

enum Section: String, CaseIterable, Identifiable {
    case dashboard = "Dashboard", checkin = "Check-in", importing = "Import", memoir = "Memoir",
         study = "Study journal", meals = "Meal planner", report = "Reports", privacy = "Privacy and deletion",
         account = "Account"
    var id: String { rawValue }
    var icon: String {
        switch self {
        case .dashboard: return "gauge.medium"
        case .checkin: return "square.and.pencil"
        case .importing: return "square.and.arrow.down"
        case .memoir: return "book"
        case .study: return "list.clipboard"
        case .meals: return "fork.knife"
        case .report: return "doc.text"
        case .privacy: return "lock.shield"
        case .account: return "person.crop.circle"
        }
    }
}

/// Epsilon ID (Clerk): the only way to sign in outside the synthetic demo. DriftGauge reads a
/// session token from it and nothing else, and never writes wellbeing data to the profile or
/// its metadata.
@MainActor
enum EpsilonID {
    private(set) static var key: String?

    /// Clerk can be set up once per launch; the public key comes from the DriftGauge server.
    static func configure(_ publishableKey: String) -> Bool {
        if let key { return key == publishableKey }
        Clerk.configure(publishableKey: publishableKey)
        key = publishableKey
        UserDefaults.standard.set(publishableKey, forKey: "epsilon-id-key")
        return true
    }

    static var isSignedIn: Bool { key != nil && Clerk.shared.user != nil }

    static func token() async throws -> String? {
        guard key != nil, Clerk.shared.session != nil else { return nil }
        return try await Clerk.shared.auth.getToken()
    }

    static func signOut() async {
        guard key != nil else { return }
        try? await Clerk.shared.auth.signOut()
    }
}

@MainActor
final class AppModel: ObservableObject {
    @Published var me: JSONValue?
    @Published var server: String
    let api: APIClient
    let vault: LocalVault?

    init() {
        let saved = UserDefaults.standard.string(forKey: "server") ?? "http://127.0.0.1:8080"
        server = saved
        api = APIClient(baseURL: URL(string: saved) ?? URL(string: "http://127.0.0.1:8080")!,
                        tokens: KeychainTokenStore())
        if let key = UserDefaults.standard.string(forKey: "epsilon-id-key") { _ = EpsilonID.configure(key) }
        api.identityToken = { try await EpsilonID.token() }
        let support = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
            .appendingPathComponent("DriftGauge/cache")
        if let key = try? LocalVault.key(in: KeychainStore(account: "local-data-key")) {
            vault = try? LocalVault(directory: support, key: key)
        } else {
            vault = nil
        }
    }

    func useServer() throws {
        guard let url = URL(string: server.trimmingCharacters(in: .whitespaces)) else {
            throw APIError(status: 0, message: "That is not a valid address.")
        }
        try api.setBaseURL(url)
        UserDefaults.standard.set(server, forKey: "server")
    }

    func restore() async {
        guard api.isSignedIn || EpsilonID.key != nil else { return }
        me = try? await api.get("/auth/me")
    }

    func signOut() async {
        await api.signOut()
        await EpsilonID.signOut()
        forgetLocal()
    }

    /// Local copies and pending reminders go when the session does.
    func forgetLocal() {
        vault?.eraseAll()
        Notifier.cancelAll()
        me = nil
    }
}

/// Reminders. Wording comes from the tested, privacy-safe list in DriftGaugeKit.
enum Notifier {
    static var available: Bool { Bundle.main.bundleIdentifier != nil }

    static func scheduleDaily(_ kind: ReminderKind, hour: Int) async -> Bool {
        guard available else { return false }
        let center = UNUserNotificationCenter.current()
        guard (try? await center.requestAuthorization(options: [.alert])) == true else { return false }
        let text = Reminders.text(for: kind)
        let content = UNMutableNotificationContent()
        content.title = text.title
        content.body = text.body
        var when = DateComponents()
        when.hour = hour
        let request = UNNotificationRequest(identifier: kind.identifier, content: content,
                                            trigger: UNCalendarNotificationTrigger(dateMatching: when, repeats: true))
        return (try? await center.add(request)) != nil
    }

    static func cancel(_ kind: ReminderKind) {
        guard available else { return }
        UNUserNotificationCenter.current().removePendingNotificationRequests(withIdentifiers: [kind.identifier])
    }

    static func cancelAll() {
        guard available else { return }
        UNUserNotificationCenter.current().removeAllPendingNotificationRequests()
        UNUserNotificationCenter.current().removeAllDeliveredNotifications()
    }
}

enum Files {
    /// Saves a file the person asked for, where they choose. Nothing is shared automatically.
    @MainActor
    static func save(_ data: Data, suggested: String) -> Bool {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = suggested
        guard panel.runModal() == .OK, let url = panel.url else { return false }
        return (try? data.write(to: url, options: [.atomic])) != nil
    }
}

struct RootView: View {
    @EnvironmentObject var model: AppModel
    @State private var section: Section? = .dashboard

    var body: some View {
        Group {
            if model.me == nil {
                SignInView()
            } else {
                NavigationSplitView {
                    List(Section.allCases, selection: $section) { item in
                        Label(item.rawValue, systemImage: item.icon).tag(item)
                    }
                    .safeAreaInset(edge: .bottom) {
                        VStack(alignment: .leading, spacing: 6) {
                            if model.me?["demo_mode"].bool == true {
                                Text("Demo: synthetic data only").font(.caption).foregroundStyle(.orange)
                            }
                            Button("Sign out") { Task { await model.signOut() } }
                        }
                        .frame(maxWidth: .infinity, alignment: .leading).padding()
                    }
                } detail: {
                    ScrollView {
                        detail.padding(24).frame(maxWidth: 860, alignment: .leading)
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }
                }
            }
        }
        .task { await model.restore() }
    }

    @ViewBuilder private var detail: some View {
        switch section ?? .dashboard {
        case .dashboard: DashboardView()
        case .checkin: CheckinView()
        case .importing: ImportView()
        case .memoir: MemoirView()
        case .study: StudyView()
        case .meals: MealsView()
        case .report: ReportView()
        case .privacy: PrivacyView()
        case .account: AccountView()
        }
    }
}

struct SignInView: View {
    @EnvironmentObject var model: AppModel
    @State private var error = ""
    @State private var busy = false
    @State private var signingIn = false

    var body: some View {
        Form {
            Text("DriftGauge").font(.largeTitle.bold())
            Text("A private journal of your own patterns. It does not diagnose and is not medical care.")
                .foregroundStyle(.secondary)
            TextField("Server", text: $model.server)
            if !error.isEmpty { Text(error).foregroundStyle(.red) }
            Button("Continue with Epsilon ID") { Task { await start() } }
                .keyboardShortcut(.defaultAction).disabled(busy)
                .accessibilityIdentifier("epsilon-id-sign-in")
            Text("You sign in with your Epsilon ID. DriftGauge keeps no password, and nothing about your wellbeing is added to your Epsilon ID profile.")
                .font(.caption).foregroundStyle(.secondary)
            Divider()
            Button("Open the synthetic demo account") { Task { await demo(fresh: false) } }.disabled(busy)
            Button("Start an empty private demo account") { Task { await demo(fresh: true) } }.disabled(busy)
        }
        .formStyle(.grouped).frame(maxWidth: 520).padding()
        .sheet(isPresented: $signingIn, onDismiss: { Task { await finish() } }) {
            EpsilonIDSheet(done: { signingIn = false })
        }
    }

    private func start() async {
        busy = true
        error = ""
        defer { busy = false }
        do {
            try model.useServer()
            let config = try await model.api.authConfig()
            guard config["configured"].bool == true, let key = config["clerk_publishable_key"].string else {
                error = "Epsilon ID sign-in is not set up on this server yet."
                return
            }
            guard EpsilonID.configure(key) else {
                error = "This server uses a different Epsilon ID setup. Quit and reopen DriftGauge to switch."
                return
            }
            if EpsilonID.isSignedIn { await finish() } else { signingIn = true }
        } catch let e { error = e.localizedDescription }
    }

    private func finish() async {
        guard EpsilonID.isSignedIn else { return }
        do { model.me = try await model.api.get("/auth/me") } catch let e { error = e.localizedDescription }
    }

    private func demo(fresh: Bool) async {
        busy = true
        error = ""
        defer { busy = false }
        do {
            try model.useServer()
            await EpsilonID.signOut()
            model.me = try await model.api.openDemo(fresh: fresh)
        } catch let e {
            error = (e as? APIError)?.status == 404 ? "This server is not a demo." : e.localizedDescription
        }
    }
}

/// Epsilon ID's own sign-in and sign-up screens.
struct EpsilonIDSheet: View {
    let done: () -> Void
    var body: some View {
        AuthView()
            .environment(Clerk.shared)
            .frame(minWidth: 420, minHeight: 560)
            .onChange(of: Clerk.shared.user?.id) { _, id in if id != nil { done() } }
    }
}

/// View and edit the identity profile (held by Epsilon ID), plus the one setting kept here.
struct AccountView: View {
    @EnvironmentObject var model: AppModel
    @State private var error = ""
    @State private var message = ""
    @State private var zone = TimeZone.current.identifier

    var body: some View {
        Page(title: "Account", lede: "Your name, email and sign-in security belong to your Epsilon ID. Nothing from your check-ins, mood, memoir, study journal or meals is stored in that profile.", error: $error, message: message) {
            Card(title: "Time zone") {
                TextField("Time zone", text: $zone)
                Button("Save") {
                    run($error) {
                        model.me = try await model.api.saveTimeZone(zone)
                        message = "Saved."
                    }
                }
            }
            Card(title: "Epsilon ID profile") {
                if EpsilonID.isSignedIn {
                    UserProfileView(isDismissible: false)
                        .environment(Clerk.shared)
                        .frame(minHeight: 520)
                        .accessibilityIdentifier("epsilon-id-profile")
                } else {
                    Text("This is a synthetic demo account. It has no Epsilon ID profile.").foregroundStyle(.secondary)
                }
            }
        }
        .onAppear { zone = model.me?["timezone"].string ?? zone }
    }
}

// MARK: Shared pieces

struct Card<Content: View>: View {
    let title: String
    @ViewBuilder var content: Content
    var body: some View {
        GroupBox {
            VStack(alignment: .leading, spacing: 10) { content }
                .frame(maxWidth: .infinity, alignment: .leading).padding(6)
        } label: { Text(title).font(.headline) }
    }
}

struct Page<Content: View>: View {
    let title: String
    let lede: String
    @Binding var error: String
    var message: String = ""
    @ViewBuilder var content: Content
    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text(title).font(.largeTitle.bold())
            Text(lede).foregroundStyle(.secondary)
            if !error.isEmpty { Text(error).foregroundStyle(.red).accessibilityIdentifier("error") }
            if !message.isEmpty { Text(message).foregroundStyle(.green).accessibilityIdentifier("message") }
            content
        }
    }
}

/// Shows any JSON object as labelled rows: used for summaries whose fields the server decides.
struct JSONRows: View {
    let value: JSONValue
    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            ForEach(value.object.keys.sorted(), id: \.self) { key in
                let item = value[key]
                if case .object = item {
                    Text(key.replacingOccurrences(of: "_", with: " ")).font(.subheadline.bold())
                    JSONRows(value: item).padding(.leading, 12)
                } else {
                    HStack(alignment: .top) {
                        Text(key.replacingOccurrences(of: "_", with: " ")).foregroundStyle(.secondary)
                            .frame(width: 180, alignment: .leading)
                        Text(item.display).textSelection(.enabled)
                    }
                }
            }
        }
    }
}

extension View {
    /// Runs an action and puts the server's wording into the page's error line.
    func run(_ error: Binding<String>, _ action: @escaping () async throws -> Void) {
        Task { @MainActor in
            do { error.wrappedValue = ""; try await action() }
            catch let e { error.wrappedValue = e.localizedDescription }
        }
    }
}

let consentHint = "This is off. Switch it on under Privacy and deletion; nothing is collected until you do."
