import DriftGaugeKit
import SwiftUI

func lines(_ text: String) -> [String] {
    text.split(whereSeparator: { $0 == "\n" || $0 == "," }).map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
}

// MARK: Memoir

struct MemoirView: View {
    @EnvironmentObject var model: AppModel
    @State private var chapters: [JSONValue] = []
    @State private var selected: String?
    @State private var title = ""
    @State private var text = ""
    @State private var periodStart = ""
    @State private var periodEnd = ""
    @State private var linked = ""
    @State private var revisions: [JSONValue] = []
    @State private var confirmErase = false
    @State private var error = ""
    @State private var message = ""

    var body: some View {
        Page(title: "Memoir", lede: "Your own words, in chapters. Nothing is written for you, shared or used to train anything. Drafts on this Mac are encrypted.", error: $error, message: message) {
            Card(title: "Chapters and timeline") {
                if chapters.isEmpty { Text("No chapters yet.").foregroundStyle(.secondary) }
                ForEach(Array(chapters.enumerated()), id: \.offset) { _, c in
                    HStack {
                        Button(c["title"].display) { open(c["id"].display) }.buttonStyle(.link)
                        Text([c["period_start"].string, c["period_end"].string].compactMap { $0 }.joined(separator: " to "))
                            .foregroundStyle(.secondary)
                        Spacer()
                        Text("\(c["words"].display) words").foregroundStyle(.secondary)
                    }
                }
                HStack {
                    Button("New chapter") { clear() }
                    Button("Download the book (Markdown)") {
                        run($error) {
                            let book = try await model.api.download("/memoir/export")
                            if Files.save(book, suggested: "my-memoir.md") { message = "Saved to the place you chose." }
                        }
                    }.disabled(chapters.isEmpty)
                    Button("Erase the whole memoir", role: .destructive) { confirmErase = true }.disabled(chapters.isEmpty)
                }
            }
            Card(title: selected == nil ? "New chapter" : "Edit chapter") {
                TextField("Title", text: $title)
                HStack {
                    TextField("From (YYYY-MM-DD, optional)", text: $periodStart)
                    TextField("To (YYYY-MM-DD, optional)", text: $periodEnd)
                }
                TextEditor(text: $text).frame(minHeight: 220).font(.body)
                    .overlay(RoundedRectangle(cornerRadius: 4).stroke(.quaternary))
                    .accessibilityLabel("Chapter text")
                    .onChange(of: text) { _, _ in saveDraft() }
                TextField("Check-in days you choose to link (YYYY-MM-DD, comma separated)", text: $linked)
                HStack {
                    Button("Save chapter") { save() }.disabled(title.isEmpty)
                    if let id = selected {
                        Button("Delete chapter", role: .destructive) {
                            run($error) { try await model.api.send("DELETE", "/memoir/chapters/\(id)"); clear(); await load() }
                        }
                    }
                }
            }
            if !revisions.isEmpty, let id = selected {
                Card(title: "Earlier versions") {
                    ForEach(Array(revisions.enumerated()), id: \.offset) { _, r in
                        HStack {
                            Text("\(r["saved_at"].display.prefix(16)), \(r["words"].display) words")
                            Spacer()
                            Button("Restore") {
                                run($error) {
                                    try await model.api.send("POST", "/memoir/chapters/\(id)/revisions/\(r["id"].display)/restore")
                                    open(id)
                                    message = "Restored. The version you replaced is kept too."
                                }
                            }
                        }
                    }
                }
            }
        }
        .confirmationDialog("Erase every chapter and version?", isPresented: $confirmErase) {
            Button("Erase the memoir", role: .destructive) {
                run($error) { try await model.api.send("DELETE", "/memoir"); model.vault?.remove("memoir-draft"); clear(); await load(); message = "Erased." }
            }
        }
        .task {
            await load()
            if let draft = model.vault?.read("memoir-draft"), text.isEmpty {
                title = draft["title"].string ?? ""
                text = draft["body"].string ?? ""
                selected = draft["id"].string
            }
        }
    }

    private func clear() {
        selected = nil; title = ""; text = ""; periodStart = ""; periodEnd = ""; linked = ""; revisions = []
        model.vault?.remove("memoir-draft")
    }

    private func saveDraft() {
        try? model.vault?.write(["id": selected.map { .string($0) } ?? .null, "title": .string(title), "body": .string(text)], as: "memoir-draft")
    }

    private func open(_ id: String) {
        run($error) {
            let c = try await model.api.get("/memoir/chapters/\(id)")
            selected = id
            title = c["title"].display
            text = c["body"].string ?? ""
            periodStart = c["period_start"].string ?? ""
            periodEnd = c["period_end"].string ?? ""
            linked = c["linked_dates"].array.compactMap(\.string).joined(separator: ", ")
            revisions = try await model.api.get("/memoir/chapters/\(id)/revisions").array
        }
    }

    private func save() {
        run($error) {
            let body: JSONValue = [
                "title": .string(title), "body": .string(text),
                "period_start": periodStart.isEmpty ? .null : .string(periodStart),
                "period_end": periodEnd.isEmpty ? .null : .string(periodEnd),
                "linked_dates": .array(lines(linked).map { .string($0) }),
            ]
            let saved: JSONValue
            if let id = selected {
                saved = try await model.api.send("PUT", "/memoir/chapters/\(id)", body: body)
            } else {
                saved = try await model.api.send("POST", "/memoir/chapters", body: body)
            }
            model.vault?.remove("memoir-draft")
            message = "Saved."
            await load()
            if let id = saved["id"].string { open(id) }
        }
    }

    private func load() async {
        do { chapters = try await model.api.get("/memoir/chapters").array }
        catch let e { error = (e as? APIError)?.status == 403 ? consentHint : e.localizedDescription }
    }
}

// MARK: Study journal

struct StudyView: View {
    @EnvironmentObject var model: AppModel
    @State private var template: JSONValue = .null
    @State private var protocolValue: JSONValue = .null
    @State private var summary: JSONValue = .null
    @State private var entries: [JSONValue] = []
    @State private var studyTitle = "My observation journal"
    @State private var clinician = ""
    @State private var baselineStart = ""
    @State private var observationStart = ""
    @State private var day = Date()
    @State private var mood = 5.0
    @State private var energy = 5.0
    @State private var sleep = ""
    @State private var meals = ""
    @State private var confounders: Set<String> = []
    @State private var adverse = ""
    @State private var answers: [String: String] = [:]
    @State private var confirmErase = false
    @State private var error = ""
    @State private var message = ""

    var questions: [JSONValue] { protocolValue["questions"].array }

    var body: some View {
        Page(title: "Study journal", lede: "A personal log for a ketogenic metabolic therapy plan you follow with your clinician. It records and charts; it does not prescribe, advise or draw conclusions.", error: $error, message: message) {
            if let notice = (summary["notice"].string ?? template["notice"].string) {
                Text(notice).padding(8).background(.yellow.opacity(0.15)).accessibilityIdentifier("study-notice")
            }
            Card(title: "Plan") {
                TextField("Title", text: $studyTitle)
                TextField("Clinician guiding this (name, optional)", text: $clinician)
                HStack {
                    TextField("Baseline starts (YYYY-MM-DD)", text: $baselineStart)
                    TextField("Observation starts (YYYY-MM-DD)", text: $observationStart)
                }
                Text("Questions are fixed before you start: \(questions.isEmpty ? "the standard set will be used" : questions.map { $0["text"].display }.joined(separator: "; "))")
                    .font(.callout).foregroundStyle(.secondary)
                Button("Save plan") { savePlan() }.disabled(baselineStart.isEmpty)
            }
            Card(title: "Daily entry") {
                DatePicker("Day", selection: $day, in: ...Date(), displayedComponents: .date)
                HStack { Text("Mood: \(Int(mood))").frame(width: 100, alignment: .leading); Slider(value: $mood, in: 1...10, step: 1) }
                HStack { Text("Energy: \(Int(energy))").frame(width: 100, alignment: .leading); Slider(value: $energy, in: 1...10, step: 1) }
                TextField("Sleep (hours)", text: $sleep)
                TextField("Meals today", text: $meals, axis: .vertical).lineLimit(2...4)
                ForEach(Array(questions.enumerated()), id: \.offset) { _, q in
                    TextField(q["text"].display, text: Binding(get: { answers[q["id"].display] ?? "" }, set: { answers[q["id"].display] = $0 }))
                }
                Text("Anything else that could explain today").font(.subheadline.bold())
                ForEach(template["confounders"].array.map(\.display), id: \.self) { name in
                    Toggle(name, isOn: Binding(get: { confounders.contains(name) },
                                               set: { if $0 { confounders.insert(name) } else { confounders.remove(name) } }))
                }
                TextField("Anything unpleasant or worrying (tell your clinician too)", text: $adverse, axis: .vertical).lineLimit(2...4)
                Button("Save entry") { saveEntry() }
            }
            if !summary.isNull {
                Card(title: "Phases, with missing days and uncertainty") {
                    ForEach(Array(summary["phases"].array.enumerated()), id: \.offset) { _, p in
                        Text("\(p["name"].display): \(p["entries"].display) of \(p["days"].display) days recorded, \(p["confounder_days"].display) with other explanations noted, \(p["adverse_days"].display) with something unpleasant noted").bold()
                        ForEach(p["measures"].object.keys.sorted(), id: \.self) { key in
                            let m = p["measures"][key]
                            Text("\(key.replacingOccurrences(of: "_", with: " ")): typical \(m["median"].display) (plausible \(m["low"].display) to \(m["high"].display)), \(m["missing"].display) of \(m["days"].display) days missing")
                                .font(.callout)
                        }
                    }
                    let dates = summary["series"]["dates"].array.compactMap(\.string)
                    ForEach(summary["measures"].array.compactMap(\.string).prefix(4), id: \.self) { key in
                        GapChart(title: key.replacingOccurrences(of: "_", with: " ").capitalized, dates: dates, values: summary["series"][key].array)
                    }
                }
            }
            Card(title: "Entries and export") {
                Text("\(entries.count) entries.")
                HStack {
                    Button("Download for my clinician (CSV)") { export("csv") }
                    Button("Download as data (JSON)") { export("json") }
                    Button("Erase the journal", role: .destructive) { confirmErase = true }
                }
                ForEach(Array(entries.suffix(10).reversed().enumerated()), id: \.offset) { _, e in
                    HStack {
                        Text("\(e["date"].display): mood \(e["mood"].display), energy \(e["energy"].display), sleep \(e["sleep_hours"].display) h")
                        Spacer()
                        Button("Delete") { run($error) { try await model.api.send("DELETE", "/study/entries/\(e["date"].display)"); await load() } }
                    }
                }
            }
        }
        .confirmationDialog("Erase the plan and every entry?", isPresented: $confirmErase) {
            Button("Erase the journal", role: .destructive) {
                run($error) { try await model.api.send("DELETE", "/study"); await load(); message = "Erased." }
            }
        }
        .task { await load() }
    }

    private func export(_ format: String) {
        run($error) {
            let data = try await model.api.download("/study/export", query: ["format": format])
            if Files.save(data, suggested: "study-journal.\(format)") { message = "Saved. Sharing it is your choice." }
        }
    }

    private func savePlan() {
        run($error) {
            var phases: [JSONValue] = []
            if !observationStart.isEmpty {
                let end = Calendar.current.date(byAdding: .day, value: -1, to: ISO8601DateFormatter.day.date(from: observationStart) ?? Date())
                phases.append(["name": "Baseline", "kind": "baseline", "start": .string(baselineStart), "end": end.map { .string(Day.iso($0)) } ?? .null])
                phases.append(["name": "Observation", "kind": "observation", "start": .string(observationStart), "end": nil])
            } else {
                phases.append(["name": "Baseline", "kind": "baseline", "start": .string(baselineStart), "end": nil])
            }
            let chosen = questions.isEmpty ? template["questions"].array : questions
            try await model.api.send("PUT", "/study/protocol", body: [
                "title": .string(studyTitle), "clinician": .string(clinician), "questions": .array(chosen),
                "phases": .array(phases), "notes": .string(protocolValue["notes"].string ?? ""),
            ])
            message = "Plan saved."
            await load()
        }
    }

    private func saveEntry() {
        run($error) {
            var given: [String: JSONValue] = [:]
            for q in questions {
                let id = q["id"].display
                guard let raw = answers[id], !raw.isEmpty else { continue }
                switch q["kind"].string {
                case "yesno": given[id] = .bool(["yes", "y", "true"].contains(raw.lowercased()))
                case "text": given[id] = .string(raw)
                default: given[id] = Double(raw).map { .number($0) } ?? .null
                }
            }
            try await model.api.send("PUT", "/study/entries/\(Day.iso(day))", body: [
                "mood": .number(mood), "energy": .number(energy), "sleep_hours": Double(sleep).map { .number($0) } ?? .null,
                "meals": .string(meals), "confounders": .array(confounders.sorted().map { .string($0) }),
                "adverse": .string(adverse), "answers": .object(given),
            ])
            message = "Entry saved."
            meals = ""; adverse = ""; answers = [:]; confounders = []
            await load()
        }
    }

    private func load() async {
        do {
            template = try await model.api.get("/study/template")
            protocolValue = try await model.api.get("/study/protocol")
            entries = try await model.api.get("/study/entries").array
            summary = try await model.api.get("/study/summary")
            if !protocolValue.isNull {
                studyTitle = protocolValue["title"].string ?? studyTitle
                clinician = protocolValue["clinician"].string ?? ""
                for p in protocolValue["phases"].array {
                    if p["kind"].string == "baseline" { baselineStart = p["start"].string ?? "" }
                    if p["kind"].string == "observation" { observationStart = p["start"].string ?? "" }
                }
            }
        } catch let e { error = (e as? APIError)?.status == 403 ? consentHint : e.localizedDescription }
    }
}

extension ISO8601DateFormatter {
    static var day: ISO8601DateFormatter {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withFullDate]
        f.timeZone = .current
        return f
    }
}

// MARK: Meal planner

struct MealsView: View {
    @EnvironmentObject var model: AppModel
    @State private var preferences = ""
    @State private var allergies = ""
    @State private var targets: [JSONValue] = []
    @State private var profileNotes = ""
    @State private var day = Date()
    @State private var planned: [String: String] = [:]
    @State private var ingredients: [String: String] = [:]
    @State private var actual: [String: String] = [:]
    @State private var asPlanned: Set<String> = []
    @State private var studyDay = false
    @State private var comparison: JSONValue = .null
    @State private var lists: [JSONValue] = []
    @State private var confirmErase = false
    @State private var error = ""
    @State private var message = ""
    private let slots = ["breakfast", "lunch", "dinner", "snack"]

    var body: some View {
        Page(title: "Meal planner", lede: "Menus you write yourself, with shopping lists and a record of what you actually ate. It suggests nothing; any targets shown are ones your clinician gave you.", error: $error, message: message) {
            Card(title: "Preferences and allergies") {
                TextField("Preferences (comma separated)", text: $preferences)
                TextField("Allergies (comma separated)", text: $allergies)
                if !targets.isEmpty {
                    Text("Targets from your clinician").font(.subheadline.bold())
                    ForEach(Array(targets.enumerated()), id: \.offset) { _, t in
                        Text("\(t["label"].display): \(t["value"].display) (given by \(t["provided_by"].display))")
                    }
                }
                Button("Save") {
                    run($error) {
                        try await model.api.send("PUT", "/meals/profile", body: [
                            "preferences": .array(lines(preferences).map { .string($0) }),
                            "allergies": .array(lines(allergies).map { .string($0) }),
                            "clinician_targets": .array(targets), "notes": .string(profileNotes),
                        ])
                        message = "Saved."
                    }
                }
            }
            Card(title: "Menu for a day") {
                DatePicker("Day", selection: $day, displayedComponents: .date)
                    .onChange(of: day) { _, _ in Task { await loadDay() } }
                ForEach(slots, id: \.self) { slot in
                    Text(slot.capitalized).font(.subheadline.bold())
                    TextField("Planned", text: binding($planned, slot))
                    TextField("Ingredients (comma separated)", text: binding($ingredients, slot))
                    HStack {
                        TextField("What I actually had", text: binding($actual, slot))
                        Toggle("As planned", isOn: Binding(get: { asPlanned.contains(slot) },
                                                           set: { if $0 { asPlanned.insert(slot); actual[slot] = planned[slot] ?? "" } else { asPlanned.remove(slot) } }))
                    }
                }
                Toggle("Link this day to my study journal", isOn: $studyDay)
                Button("Save day") { saveDay() }
            }
            if !comparison.isNull {
                Card(title: "Planned and actual, last 14 days") {
                    Text("\(comparison["as_planned"].display) of \(comparison["planned"].display) planned meals eaten as planned. \(comparison["days_without_record"].display) planned days have no record.")
                        .accessibilityIdentifier("meals-comparison")
                    Text(comparison["note"].display).font(.caption).foregroundStyle(.secondary)
                }
            }
            Card(title: "Shopping lists") {
                HStack {
                    Button("Make a list for the next 7 days") {
                        run($error) {
                            let end = Calendar.current.date(byAdding: .day, value: 6, to: Date()) ?? Date()
                            try await model.api.send("POST", "/meals/grocery-lists", body: ["start": .string(Day.iso(Date())), "end": .string(Day.iso(end))])
                            await load()
                        }
                    }
                    Button("Erase all meal data", role: .destructive) { confirmErase = true }
                }
                ForEach(Array(lists.enumerated()), id: \.offset) { index, list in
                    Text("\(list["start"].display) to \(list["end"].display)").bold()
                    ForEach(Array(list["items"].array.enumerated()), id: \.offset) { itemIndex, item in
                        HStack {
                            Toggle("\(item["name"].display)\((item["count"].int ?? 1) > 1 ? " ×\(item["count"].display)" : "")",
                                   isOn: Binding(get: { item["checked"].bool == true }, set: { toggle(index, itemIndex, $0) }))
                            if let match = item["allergy_match"].string {
                                Text("matches an allergy you listed: \(match)").foregroundStyle(.orange)
                            }
                        }
                    }
                    if let id = list["id"].string {
                        Button("Delete this list") { run($error) { try await model.api.send("DELETE", "/meals/grocery-lists/\(id)"); await load() } }
                    }
                }
            }
        }
        .confirmationDialog("Erase menus, lists, preferences and allergies?", isPresented: $confirmErase) {
            Button("Erase meal data", role: .destructive) {
                run($error) { try await model.api.send("DELETE", "/meals"); await load(); await loadDay(); message = "Erased." }
            }
        }
        .task { await load(); await loadDay() }
    }

    private func binding(_ store: Binding<[String: String]>, _ key: String) -> Binding<String> {
        Binding(get: { store.wrappedValue[key] ?? "" }, set: { store.wrappedValue[key] = $0 })
    }

    private func toggle(_ listIndex: Int, _ itemIndex: Int, _ on: Bool) {
        guard lists.indices.contains(listIndex), let id = lists[listIndex]["id"].string else { return }
        var items = lists[listIndex]["items"].array
        guard items.indices.contains(itemIndex) else { return }
        var item = items[itemIndex].object
        item["checked"] = .bool(on)
        items[itemIndex] = .object(item)
        run($error) {
            try await model.api.send("PUT", "/meals/grocery-lists/\(id)", body: ["items": .array(items)])
            await load()
        }
    }

    private func saveDay() {
        run($error) {
            let plannedRows: [JSONValue] = slots.compactMap { slot in
                guard let name = planned[slot], !name.isEmpty else { return nil }
                return ["slot": .string(slot), "name": .string(name), "ingredients": .array(lines(ingredients[slot] ?? "").map { .string($0) })]
            }
            let actualRows: [JSONValue] = slots.compactMap { slot in
                guard let name = actual[slot], !name.isEmpty else { return nil }
                return ["slot": .string(slot), "name": .string(name), "as_planned": .bool(asPlanned.contains(slot))]
            }
            try await model.api.send("PUT", "/meals/days/\(Day.iso(day))", body: [
                "planned": .array(plannedRows), "actual": .array(actualRows), "study_day": .bool(studyDay), "note": "",
            ])
            message = "Day saved."
            await load()
        }
    }

    private func loadDay() async {
        planned = [:]; ingredients = [:]; actual = [:]; asPlanned = []; studyDay = false
        let iso = Day.iso(day)
        guard let found = ((try? await model.api.get("/meals/days", query: ["start": iso, "end": iso])) ?? .null).array.first else { return }
        for p in found["planned"].array {
            planned[p["slot"].display] = p["name"].display
            ingredients[p["slot"].display] = p["ingredients"].array.map(\.display).joined(separator: ", ")
        }
        for a in found["actual"].array {
            actual[a["slot"].display] = a["name"].display
            if a["as_planned"].bool == true { asPlanned.insert(a["slot"].display) }
        }
        studyDay = found["study_day"].bool == true
    }

    private func load() async {
        do {
            let profile = try await model.api.get("/meals/profile")
            preferences = profile["preferences"].array.map(\.display).joined(separator: ", ")
            allergies = profile["allergies"].array.map(\.display).joined(separator: ", ")
            targets = profile["clinician_targets"].array
            profileNotes = profile["notes"].string ?? ""
            let start = Calendar.current.date(byAdding: .day, value: -13, to: Date()) ?? Date()
            comparison = (try? await model.api.get("/meals/comparison", query: ["start": Day.iso(start), "end": Day.iso(Date())])) ?? .null
            lists = try await model.api.get("/meals/grocery-lists").array
        } catch let e { error = (e as? APIError)?.status == 403 ? consentHint : e.localizedDescription }
    }
}
