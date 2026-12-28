import Foundation

/// Wording for notifications. A notification can be seen on a lock screen or by someone
/// nearby, so it never carries a score, a pattern, a mood, a meal or any other detail.
public enum ReminderKind: String, CaseIterable, Sendable {
    case checkin, studyEntry, mealPlan, newSummary, newAlert

    public var identifier: String { "driftgauge.\(rawValue)" }
}

public struct ReminderText: Equatable, Sendable {
    public let title: String
    public let body: String
}

public enum Reminders {
    public static func text(for kind: ReminderKind) -> ReminderText {
        switch kind {
        case .checkin: return .init(title: "DriftGauge", body: "Your daily note is ready when you are.")
        case .studyEntry: return .init(title: "DriftGauge", body: "Today's journal entry is open.")
        case .mealPlan: return .init(title: "DriftGauge", body: "Your plan for today is ready to look at.")
        case .newSummary: return .init(title: "DriftGauge", body: "There is something new to read.")
        case .newAlert: return .init(title: "DriftGauge", body: "There is something new to read.")
        }
    }

    /// Words that must never appear in a notification.
    public static let forbidden = [
        "mood", "sleep", "drift", "alert", "elevated", "lower", "mania", "depress", "bipolar",
        "ketogenic", "keto", "diet", "medication", "symptom", "clinician", "score", "index",
        "memoir", "study",
    ]

    /// The title may only be the app's name, which macOS shows anyway; the body is checked.
    public static func isPrivacySafe(_ text: ReminderText) -> Bool {
        let body = text.body.lowercased()
        return text.title == "DriftGauge"
            && !forbidden.contains { body.contains($0) } && !body.contains(where: \.isNumber)
    }
}
