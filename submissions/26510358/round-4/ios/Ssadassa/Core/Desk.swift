import Foundation

/// What `GET /owner/dash` returns (ops/owner_desk.py, served next to the kit on the same host and access cookie):
/// the FUNNEL, EXP, WIN and LOSS lines the agent writes in notes.md, the shim's token use, the owner's limits and the
/// three alerts (funnel stuck 2 h, loss at 80%, token cap).
public struct Dash: Decodable, Sendable {
    public struct Funnel: Decodable, Sendable {
        public let at: String
        public let m, i, c, s: Int
        public let today: Int?
        /// The first stage that is 0 while the one before it is not ("i", "c" or "s").
        public let blocked: String?

        public func value(_ key: String) -> Int {
            switch key { case "m": return m; case "i": return i; case "c": return c; default: return s }
        }
    }

    public struct Experiment: Decodable, Hashable, Identifiable, Sendable {
        public let at: String
        public let stage, diff, change, judge, result: String?
        public let state: String                  // open, kept, reverted
        public let veto: String?                  // stop, revert: the owner's veto
        public var id: String { at }
        public var isOpen: Bool { state == "open" && veto == nil }
    }

    public struct Winner: Decodable, Hashable, Sendable {
        public let shop, card, units, lines, gap: String
        public var isUs: Bool { shop == "우리" }
    }

    public struct Tokens: Decodable, Sendable {
        public let today: Int
        public let cap: Int
        public let perSettle: Int?
        public let settlesToday: Int?
    }

    public struct Alert: Decodable, Hashable, Identifiable, Sendable {
        public let kind, key, text: String
        public var id: String { key }
    }

    /// The agent's own operating limits (agent_limits.json), clamped by the server to the owner's ceilings.
    public struct AgentLimits: Decodable, Sendable {
        public let reason: String
        public let setAt: String
        public let maxLossPerDay, maxPayPerCall, maxPayPerDay: Int?
        public let ageMin: Int?
        public let overCeiling: [String]?
        public func value(_ key: String) -> Int? {
            switch key { case "max_pay_per_day": return maxPayPerDay; case "max_pay_per_call": return maxPayPerCall; default: return maxLossPerDay }
        }
    }

    /// ops/harness_check.py's last result: problems found by code.
    public struct Checks: Decodable, Sendable {
        public let at: String?
        public let problems: [String]?
    }

    public struct Market: Decodable, Sendable {
        public let rank: Int?
        public let of: Int?
    }

    public let funnel: Funnel?
    public let stages: [[String]]
    public let experiments: [Experiment]
    public let winners: [Winner]
    public let tokens: Tokens
    public let lossToday: Int
    public let limits: OwnerLimits
    public let alerts: [Alert]
    public let agentLimits: AgentLimits?
    public let checks: Checks?
    public let market: Market?

    public static func decode(_ data: Data) throws -> Dash {
        let d = JSONDecoder()
        d.keyDecodingStrategy = .convertFromSnakeCase
        return try d.decode(Dash.self, from: data)
    }

    /// "판정까지 23분" from an experiment's start (KST, as the agent writes it) and its judge time HH:MM.
    public static func judgeLeft(_ e: Experiment, now: Date = Date()) -> String {
        guard let judge = e.judge, judge.count >= 5 else { return "" }
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.timeZone = TimeZone(identifier: "Asia/Seoul")
        f.dateFormat = "yyyy-MM-dd HH:mm"
        guard let start = f.date(from: e.at), var end = f.date(from: String(e.at.prefix(10)) + " " + judge.prefix(5)) else { return "" }
        if end < start { end += 86_400 }
        let min = Int((end.timeIntervalSince(now) / 60).rounded())
        return min > 0 ? "판정까지 \(min)분" : "판정 시각 \(judge.prefix(5)) 지남"
    }
}

/// GET /owner/customers: customers.jsonl grouped by buyer.
public struct Customers: Decodable, Sendable {
    public struct Summary: Decodable, Sendable {
        public let customers, returning, multiDay, bought, repeats, today: Int
    }
    public struct Row: Decodable, Hashable, Identifiable, Sendable {
        public let who: String
        public let msgs, convs, days, checkouts, repeats: Int
        public let first, last: Double
        public let lastText, lastReply: String
        public var id: String { who }
        /// The name without the "-1a2b" suffix the market adds.
        public var name: String { who.replacingOccurrences(of: #"-[0-9a-fA-F]{4}$"#, with: "", options: .regularExpression) }
        public var isRegular: Bool { (convs > 1 && days > 1) || convs >= 3 }
    }
    public struct Message: Decodable, Hashable, Sendable {
        public let ts: Double
        public let text, reply, task: String
        public let checkouts: Int
    }
    public let summary: Summary
    public let list: [Row]

    static var decoder: JSONDecoder { let d = JSONDecoder(); d.keyDecodingStrategy = .convertFromSnakeCase; return d }
    public static func decode(_ data: Data) throws -> Customers { try decoder.decode(Customers.self, from: data) }
    public static func conversation(_ data: Data) throws -> [Message] {
        struct W: Decodable { let messages: [Message] }
        return try decoder.decode(W.self, from: data).messages
    }
}
