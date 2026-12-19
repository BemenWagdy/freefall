import Foundation

/// Scheduled tasks (public issue #140). The brain keeps them (its `schedule`
/// command, src/freefall/schedules.py); Settings lists, adds, approves,
/// pauses and removes them through that command with `--json`.
public enum Schedules {
    public struct Item: Decodable, Equatable, Sendable, Identifiable {
        public var id: Int
        public var text: String
        public var at: String
        public var days: String
        public var paused: Bool
        public var approved: Bool
        public var next: String?
        public var last: String?
    }

    public struct Answer: Decodable, Equatable, Sendable {
        public var ok: Bool
        public var error: String?
        public var enabled: Bool
        public var schedules: [Item]

        public init(ok: Bool = true, error: String? = nil, enabled: Bool = true, schedules: [Item] = []) {
            self.ok = ok
            self.error = error
            self.enabled = enabled
            self.schedules = schedules
        }
    }

    /// The last JSON line of the output, or nil.
    public static func parse(_ output: Data) -> Answer? {
        let lines = String(decoding: output, as: UTF8.self).split(separator: "\n")
        guard let last = lines.last(where: { $0.hasPrefix("{") }) else { return nil }
        return try? JSONDecoder().decode(Answer.self, from: Data(last.utf8))
    }

    public static let module = ["-m", "freefall.cli", "schedule", "--json"]
    public static var listArguments: [String] { module + ["list"] }
    /// "--" ends the options, so a task that starts with "-" stays the task.
    public static func addArguments(at: String, days: String, text: String) -> [String] {
        module + ["add", "--at", at, "--days", days, "--", text]
    }
    public static func actionArguments(_ action: String, id: Int) -> [String] {
        precondition(["approve", "pause", "resume", "remove"].contains(action))
        return module + [action, String(id)]
    }

    /// Day choices Settings offers, as the brain spells them.
    public static let dayChoices: [(value: String, label: String)] = [
        ("daily", "Every day"), ("weekdays", "Weekdays"), ("weekends", "Weekends"),
        ("mon", "Mondays"), ("tue", "Tuesdays"), ("wed", "Wednesdays"), ("thu", "Thursdays"),
        ("fri", "Fridays"), ("sat", "Saturdays"), ("sun", "Sundays"),
    ]
}
