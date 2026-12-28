import AppKit
import Charts
import DriftGaugeKit
import SwiftUI
import UniformTypeIdentifiers

let levelTitles = [
    "not_enough_data": "Not enough data yet", "usual": "Within your usual range",
    "some_movement": "Some movement", "notable_shift": "Notable shift from your usual",
]

struct SignalRow: View {
    let signal: JSONValue
    var state: String {
        if signal["status"].string != "assessed" { return "Not enough data" }
        if signal["persistent"].bool == true {
            return signal["direction"].string == "higher" ? "Higher than usual" : "Lower than usual"
        }
        return signal["flagged"].bool == true ? "Possible change, not yet confirmed" : "Usual"
    }
    var body: some View {
        DisclosureGroup {
            VStack(alignment: .leading, spacing: 6) {
                Text("What it measures. ").bold() + Text(signal["measures"].display)
                if let confidence = signal["confidence"].string { Text("How sure. ").bold() + Text(confidence) }
                Text("Other explanations to consider first").bold()
                ForEach(signal["alternatives"].array.map(\.display), id: \.self) { Text("• " + $0) }
            }
            .frame(maxWidth: .infinity, alignment: .leading)
        } label: {
            VStack(alignment: .leading, spacing: 2) {
                HStack { Text(signal["label"].display).bold(); Spacer(); Text(state).foregroundStyle(.secondary) }
                Text(signal["summary"].display).font(.callout)
            }
        }
    }
}

struct SeriesPoint: Identifiable {
    let id: Int
    let date: String
    let value: Double
    let run: Int
}

/// Line chart that breaks at missing days, so a gap in the data stays visible.
struct GapChart: View {
    let title: String
    let dates: [String]
    let values: [JSONValue]
    var band: JSONValue = .null

    var points: [SeriesPoint] {
        var out: [SeriesPoint] = []
        var run = 0
        for (i, v) in values.enumerated() {
            if let d = v.double, i < dates.count { out.append(.init(id: i, date: dates[i], value: d, run: run)) } else { run += 1 }
        }
        return out
    }
    var missing: Int { values.filter(\.isNull).count }

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(title).font(.subheadline.bold())
            Chart {
                if let low = band["low"].double, let high = band["high"].double {
                    RectangleMark(yStart: .value("Usual low", low), yEnd: .value("Usual high", high))
                        .foregroundStyle(.gray.opacity(0.15))
                }
                ForEach(points) { p in
                    LineMark(x: .value("Day", p.id), y: .value(title, p.value), series: .value("Run", p.run))
                    PointMark(x: .value("Day", p.id), y: .value(title, p.value)).symbolSize(12)
                }
            }
            .chartXAxis(.hidden).frame(height: 120)
            .accessibilityLabel("\(title): \(points.count) days recorded, \(missing) missing")
            Text("\(points.count) days recorded, \(missing) missing. The shaded band is your own usual range.")
                .font(.caption).foregroundStyle(.secondary)
        }
    }
}

struct HeatGrid: View {
    let title: String
    let cells: [JSONValue]
    private let days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    var top: Double { max(0.01, cells.flatMap { $0.array.compactMap(\.double) }.max() ?? 0.01) }
    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title).font(.subheadline.bold())
            ForEach(Array(cells.enumerated()), id: \.offset) { d, row in
                HStack(spacing: 2) {
                    Text(d < days.count ? days[d] : "").font(.caption2).frame(width: 28, alignment: .leading)
                    ForEach(Array(row.array.enumerated()), id: \.offset) { _, cell in
                        let v = cell.double ?? 0
                        Rectangle().fill(Color.accentColor.opacity(v == 0 ? 0.06 : 0.15 + 0.85 * min(v / top, 1)))
                            .frame(width: 11, height: 11)
                    }
                }
            }
            Text("Hours 0 to 23, left to right.").font(.caption).foregroundStyle(.secondary)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("\(title): average posts by weekday and hour")
    }
}

struct DashboardView: View {
    @EnvironmentObject var model: AppModel
    @State private var data: JSONValue = .null
    @State private var summaries: [JSONValue] = []
    @State private var settings: JSONValue = .null
    @State private var offline = false
    @State private var error = ""

    var body: some View {
        Page(title: "Dashboard", lede: data["disclaimer"].string ?? "Your recent weeks next to your own usual.", error: $error) {
            if offline { Text("Showing the last copy saved on this Mac.").foregroundStyle(.orange) }
            if !data.isNull {
                let drift = data["drift"]
                Card(title: "Drift index") {
                    if let index = drift["index"].double {
                        Gauge(value: index, in: 0...100) { Text("Drift index") } currentValueLabel: { Text(String(Int(index))) }
                            .accessibilityValue("\(Int(index)) of 100, plausible range \(drift["low"].display) to \(drift["high"].display)")
                        Text("\(Int(index)) of 100. Plausible range \(drift["low"].display) to \(drift["high"].display).")
                    } else {
                        Text("Not enough data yet to give a number.")
                    }
                    Text(levelTitles[drift["level"].string ?? ""] ?? "").font(.headline)
                    if let text = drift["pattern_text"].string { Text(text) }
                    if let text = drift["self_report"].string { Text(text).foregroundStyle(.secondary) }
                }
                if !data["alert"].isNull {
                    let alert = data["alert"]
                    Card(title: alert["headline"].string ?? "Something changed") {
                        Text(alert["pattern_text"].display)
                        Text(alert["self_report"].display).foregroundStyle(.secondary)
                        ForEach(Array(alert["signals"].array.enumerated()), id: \.offset) { _, s in SignalRow(signal: s) }
                        Text(alert["disclaimer"].display).font(.caption)
                        if alert["acknowledged"].bool != true, let id = alert["id"].string {
                            Button("Mark as read") { run($error) { try await model.api.send("POST", "/alerts/\(id)/acknowledge"); await load() } }
                        }
                    }
                }
                Card(title: "Mood and sleep, against your own baseline") {
                    let t = data["timeline"]
                    let dates = t["dates"].array.compactMap(\.string)
                    ForEach(["mood", "sleep_hours", "energy", "post_count"], id: \.self) { key in
                        if !t["series"][key].array.isEmpty {
                            GapChart(title: key.replacingOccurrences(of: "_", with: " ").capitalized, dates: dates,
                                     values: t["series"][key].array, band: t["baseline"][key])
                        }
                    }
                }
                Card(title: "When you post") {
                    HStack(alignment: .top, spacing: 24) {
                        HeatGrid(title: "Last 7 days", cells: data["heatmap"]["recent"].array)
                        HeatGrid(title: "Your usual", cells: data["heatmap"]["usual"].array)
                    }
                }
                Card(title: "Sleep and activity alongside mood") {
                    Text(data["correlation_note"].display).font(.caption).foregroundStyle(.secondary)
                    ForEach(Array(data["correlations"].array.enumerated()), id: \.offset) { _, c in
                        if let rho = c["rho"].double {
                            Text("\(c["label"].display): \(String(format: "%.2f", rho)) (plausible \(c["low"].display) to \(c["high"].display), \(c["n"].display) days)")
                        } else {
                            Text("\(c["label"].display): \(c["reason"].string ?? "not enough paired days")")
                        }
                    }
                }
                Card(title: "Each signal, explained") {
                    ForEach(Array(data["signals"].array.enumerated()), id: \.offset) { _, s in SignalRow(signal: s); Divider() }
                }
                Card(title: "Weekly summaries") {
                    if summaries.isEmpty { Text("No summaries yet.").foregroundStyle(.secondary) }
                    ForEach(Array(summaries.enumerated()), id: \.offset) { _, s in
                        Text("Week of \(s["week_start"].display)").bold()
                        ForEach(s["lines"].array.map(\.display), id: \.self) { Text("• " + $0) }
                    }
                }
                if !settings.isNull { AlertSettingsCard(settings: settings, error: $error) }
            }
        }
        .task { await load() }
    }

    private func load() async {
        do {
            data = try await model.api.get("/dashboard")
            summaries = ((try? await model.api.get("/summaries")) ?? .null).array
            settings = (try? await model.api.get("/alerts/settings")) ?? .null
            offline = false
            try? model.vault?.write(data, as: "dashboard")
        } catch let e {
            if let saved = model.vault?.read("dashboard"), (e as? APIError)?.status == 0 {
                data = saved
                offline = true
            } else { error = e.localizedDescription }
        }
    }
}

struct AlertSettingsCard: View {
    @EnvironmentObject var model: AppModel
    @State var settings: JSONValue
    @Binding var error: String
    @State private var enabled = true
    @State private var weekly = true
    @State private var effect = 1.5
    @State private var signals = 2
    @State private var saved = false

    var body: some View {
        Card(title: "Alert settings") {
            Toggle("Show an alert when several signals move together", isOn: $enabled)
            Toggle("Write a weekly summary", isOn: $weekly)
            Stepper("Signals that must agree: \(signals)", value: $signals, in: 1...6)
            HStack { Text("How far from usual: \(String(format: "%.1f", effect))"); Slider(value: $effect, in: 1...4, step: 0.1) }
            HStack {
                Button("Save settings") {
                    run($error) {
                        try await model.api.send("PUT", "/alerts/settings", body: [
                            "enabled": .bool(enabled), "weekly_summary": .bool(weekly),
                            "min_effect": .number((effect * 10).rounded() / 10), "min_signals": .number(Double(signals)),
                        ])
                        saved = true
                    }
                }
                if saved { Text("Saved.").foregroundStyle(.green) }
            }
        }
        .onAppear {
            enabled = settings["enabled"].bool ?? true
            weekly = settings["weekly_summary"].bool ?? true
            effect = settings["min_effect"].double ?? 1.5
            signals = settings["min_signals"].int ?? 2
        }
    }
}

struct CheckinView: View {
    @EnvironmentObject var model: AppModel
    @State private var day = Date()
    @State private var mood = 5.0
    @State private var energy = 5.0
    @State private var sleep = ""
    @State private var activity = ""
    @State private var note = ""
    @State private var rows: [JSONValue] = []
    @State private var remind = false
    @State private var error = ""
    @State private var message = ""

    var body: some View {
        Page(title: "Daily check-in", lede: "Optional. Mood, energy, sleep and activity, in your own words and numbers.", error: $error, message: message) {
            Card(title: "Today") {
                DatePicker("Day", selection: $day, in: ...Date(), displayedComponents: .date)
                HStack { Text("Mood: \(Int(mood)) of 10").frame(width: 130, alignment: .leading); Slider(value: $mood, in: 1...10, step: 1) }
                HStack { Text("Energy: \(Int(energy)) of 10").frame(width: 130, alignment: .leading); Slider(value: $energy, in: 1...10, step: 1) }
                TextField("Sleep (hours)", text: $sleep)
                TextField("Activity (minutes)", text: $activity)
                TextField("Private note (optional, encrypted)", text: $note, axis: .vertical).lineLimit(3...6)
                Button("Save check-in") {
                    run($error) {
                        try await model.api.send("PUT", "/checkins/\(Day.iso(day))", body: [
                            "mood": .number(mood), "energy": .number(energy),
                            "sleep_hours": Double(sleep).map { .number($0) } ?? .null,
                            "activity_minutes": Int(activity).map { .number(Double($0)) } ?? .null,
                            "note": note.isEmpty ? .null : .string(note),
                        ])
                        message = "Saved."
                        note = ""
                        await load()
                    }
                }
                Toggle("Remind me each evening (the reminder shows no details)", isOn: $remind)
                    .onChange(of: remind) { _, on in
                        Task {
                            if on { if !(await Notifier.scheduleDaily(.checkin, hour: 20)) { remind = false; error = "Reminders are not allowed for this app. You can change that in System Settings." } }
                            else { Notifier.cancel(.checkin) }
                        }
                    }
            }
            Card(title: "Recent check-ins") {
                if rows.isEmpty { Text("Nothing yet.").foregroundStyle(.secondary) }
                ForEach(Array(rows.prefix(30).enumerated()), id: \.offset) { _, r in
                    HStack {
                        Text(r["date"].display).frame(width: 100, alignment: .leading)
                        Text("mood \(r["mood"].display), energy \(r["energy"].display), sleep \(r["sleep_hours"].display) h, activity \(r["activity_minutes"].display) min")
                        Spacer()
                        Button("Delete") { run($error) { try await model.api.send("DELETE", "/checkins/\(r["date"].display)"); await load() } }
                            .accessibilityLabel("Delete check-in for \(r["date"].display)")
                    }
                }
            }
        }
        .task { await load() }
    }

    private func load() async {
        do { rows = try await model.api.get("/checkins").array.reversed() }
        catch let e { error = (e as? APIError)?.status == 403 ? consentHint : e.localizedDescription }
    }
}

struct ImportView: View {
    @EnvironmentObject var model: AppModel
    @State private var picking = false
    @State private var batches: [JSONValue] = []
    @State private var error = ""
    @State private var message = ""

    var body: some View {
        Page(title: "Import your own activity",
             lede: "Only your own posts, from an export you downloaded yourself. Reposts and other people's words are left out, and the text is not kept: only measurements are.",
             error: $error, message: message) {
            Card(title: "Export file") {
                Text("Accepted: an X/Twitter archive tweets.js, a Mastodon outbox.json, or a DriftGauge JSON or CSV file.")
                    .font(.callout).foregroundStyle(.secondary)
                HStack {
                    Button("Choose a file…") { picking = true }
                    if model.me?["demo_mode"].bool == true {
                        Button("Import the synthetic sample") {
                            run($error) {
                                let sample = try await model.api.download("/demo/sample-export")
                                try await upload(sample, name: "synthetic-export.json")
                            }
                        }
                    }
                }
            }
            Card(title: "Imports") {
                if batches.isEmpty { Text("Nothing imported.").foregroundStyle(.secondary) }
                ForEach(Array(batches.enumerated()), id: \.offset) { _, b in
                    HStack {
                        Text("\(b["source"].display), \(b["range_start"].display) to \(b["range_end"].display): \(b["imported"].display) posts")
                        Spacer()
                        if let id = b["id"].string {
                            Button("Delete") { run($error) { try await model.api.send("DELETE", "/imports/\(id)"); await load() } }
                        }
                    }
                }
            }
        }
        .fileImporter(isPresented: $picking, allowedContentTypes: [.json, .commaSeparatedText, .javaScript, .data]) { result in
            guard case .success(let url) = result else { return }
            run($error) {
                let scoped = url.startAccessingSecurityScopedResource()
                defer { if scoped { url.stopAccessingSecurityScopedResource() } }
                try await upload(try Data(contentsOf: url), name: url.lastPathComponent)
            }
        }
        .task { await load() }
    }

    private func upload(_ data: Data, name: String) async throws {
        let r = try await model.api.upload("/imports", filename: name, data: data)
        message = "Imported \(r["imported"].display) posts. Skipped \(r["duplicates"].display) already imported and \(r["excluded_third_party"].display) written by other people."
        await load()
    }

    private func load() async {
        do { batches = try await model.api.get("/imports").array }
        catch let e { error = (e as? APIError)?.status == 403 ? consentHint : e.localizedDescription }
    }
}

struct ReportView: View {
    @EnvironmentObject var model: AppModel
    @State private var error = ""
    @State private var message = ""

    var body: some View {
        Page(title: "Reports", lede: "A report you download yourself. Whether you show it to a clinician, and to whom, is up to you. Nothing is sent to anyone.", error: $error, message: message) {
            Card(title: "Your current report") {
                Button("Download report (HTML, printable)") { get("html") }
                Button("Download as data (JSON)") { get("json") }
            }
        }
    }

    private func get(_ format: String) {
        run($error) {
            let data = try await model.api.download("/reports/current", query: ["format": format])
            message = Files.save(data, suggested: "driftgauge-report.\(format)") ? "Saved. It is only on this Mac until you share it." : ""
        }
    }
}

struct PrivacyView: View {
    @EnvironmentObject var model: AppModel
    @State private var consents: [JSONValue] = []
    @State private var audit: [JSONValue] = []
    @State private var confirming = false
    @State private var error = ""
    @State private var message = ""

    var body: some View {
        Page(title: "Privacy and deletion", lede: "Each kind of data is separate and off until you switch it on. Switching one off erases what was stored for it.", error: $error, message: message) {
            Card(title: "What you allow") {
                ForEach(Array(consents.enumerated()), id: \.offset) { _, c in
                    let granted = c["granted"].bool == true
                    HStack(alignment: .top) {
                        VStack(alignment: .leading) {
                            Text(c["title"].display).bold()
                            Text(c["description"].display).font(.callout).foregroundStyle(.secondary)
                        }
                        Spacer()
                        Button(granted ? "Switch off and erase" : "Switch on") {
                            run($error) {
                                try await model.api.send("POST", "/consents/\(c["purpose"].display)/\(granted ? "withdraw" : "grant")")
                                message = granted ? "Switched off. The data stored for it has been erased." : "Switched on."
                                await load()
                            }
                        }
                        .accessibilityIdentifier("consent-\(c["purpose"].display)")
                    }
                    Divider()
                }
            }
            Card(title: "Your data") {
                Button("Download everything stored for me") {
                    run($error) {
                        let data = try await model.api.download("/privacy/export")
                        if Files.save(data, suggested: "driftgauge-my-data.json") { message = "Saved." }
                    }
                }
                Text("Copies kept on this Mac are encrypted and are erased when you sign out.").font(.caption).foregroundStyle(.secondary)
            }
            Card(title: "Activity on your account") {
                ForEach(Array(audit.prefix(25).enumerated()), id: \.offset) { _, a in
                    Text("\(a["at"].display.prefix(16))  \(a["action"].display.replacingOccurrences(of: "_", with: " "))").font(.callout)
                }
            }
            Card(title: "Delete your account") {
                Text("Removes everything DriftGauge stores for you, now. This cannot be undone. Your Epsilon ID itself is separate and stays as it is.")
                Button("Delete my account and data", role: .destructive) { confirming = true }
            }
        }
        .confirmationDialog("Delete your account and everything stored for it?", isPresented: $confirming) {
            Button("Delete everything", role: .destructive) {
                run($error) {
                    _ = try await model.api.deleteAccount()
                    await EpsilonID.signOut()
                    model.forgetLocal()
                }
            }
        }
        .task { await load() }
    }

    private func load() async {
        do {
            consents = try await model.api.get("/consents").array
            audit = ((try? await model.api.get("/privacy/audit")) ?? .null).array
        } catch let e { error = e.localizedDescription }
    }
}
