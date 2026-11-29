import Foundation

/// What `GET /api/state` of the kit's mini app returns (scripts/round4/miniapp.py, `get_state`).
public struct MiniAppState: Decodable, Sendable {
    public var agent: String
    public var chat: [ChatMessage]
    public var calls: [PendingCall]
    public var moves: [Move]
    public var appTools: [String: String]
    public var forged: [String: String]

    enum CodingKeys: String, CodingKey {
        case agent, chat, calls, moves, forged
        case appTools = "app_tools"
    }

    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self)
        agent = (try? c.decode(String.self, forKey: .agent)) ?? "agent"
        chat = (try? c.decode([ChatMessage].self, forKey: .chat)) ?? []
        calls = (try? c.decode([PendingCall].self, forKey: .calls)) ?? []
        moves = (try? c.decode([Move].self, forKey: .moves)) ?? []
        appTools = (try? c.decode([String: String].self, forKey: .appTools)) ?? [:]
        forged = (try? c.decode([String: String].self, forKey: .forged)) ?? [:]
    }

    public init(agent: String = "agent") {
        self.agent = agent; chat = []; calls = []; moves = []; appTools = [:]; forged = [:]
    }

    /// MeshKit calls waiting for a person to allow or refuse them.
    public var consents: [PendingCall] { calls.filter { $0.kind == "consent" } }
}

public struct ChatMessage: Decodable, Hashable, Identifiable, Sendable {
    public let who: String
    public let text: String
    public let ts: Double
    public var id: String { "\(ts)|\(who)|\(text.count)|\(text.prefix(24))" }
}

/// A call from the agent that the page (here: this app) must answer: a page tool, or a MeshKit consent.
public struct PendingCall: Decodable, Hashable, Identifiable, Sendable {
    public let id: String
    public let kind: String          // "tool" or "consent"
    public let name: String
    public let args: JSONValue
    public let at: Double

    public var argPairs: [(String, String)] {
        if case .object(let o) = args { return o.keys.sorted().map { ($0, o[$0]!.display) } }
        return []
    }
}

public struct Move: Decodable, Hashable, Sendable {
    public let action: String
    public let thought: String
}

extension Move {
    /// The same Korean names the web app uses for the agent's moves.
    public static let labels = ["market_call": "시장 조회", "a2a_handler": "손님 응대", "reply": "답장", "card_writer": "카드 게시",
        "stock_and_price": "진열·가격", "pay_guard": "송금 검사", "memory": "메모 정리", "write_note": "메모", "recall": "기록 검색",
        "read_tool": "도구 읽기", "forge_tool": "도구 제작", "sleep": "대기", "wholesale_card": "도매 카드", "app_say": "먼저 말하기",
        "app_show_card": "카드 보내기", "app_owner_limits": "한도 확인", "app_ask_owner": "주인에게 질문"]
    public var label: String { Move.labels[action] ?? action }
}

/// Numbered choices at the end of the agent's question ("1. ...", "2. ..."), shown as quick-reply buttons.
public enum QuickReplies {
    public static func from(_ text: String) -> [String] {
        guard text.contains("?") || text.contains("까요") else { return [] }
        let re = try! NSRegularExpression(pattern: #"^\s*(?:\d+[.)]|[A-C][.)])\s+(.{1,40})$"#)
        let lines = text.components(separatedBy: "\n").compactMap { l -> String? in
            let ns = l as NSString
            guard let m = re.firstMatch(in: l, range: NSRange(location: 0, length: ns.length)) else { return nil }
            return ns.substring(with: m.range(at: 1)).replacingOccurrences(of: "**", with: "").trimmingCharacters(in: .whitespaces)
        }
        if (2...5).contains(lines.count) { return lines }
        let yes = ["할까요", "될까요", "괜찮을까요", "좋을까요", "진행할까요", "바꿀까요", "살까요", "올릴까요", "내릴까요"]
        let t = text.trimmingCharacters(in: .whitespacesAndNewlines).replacingOccurrences(of: "?", with: "")
        return yes.contains(where: t.hasSuffix) ? ["네, 그렇게 해 주세요", "아니요, 하지 마세요"] : []
    }
}

public struct ChatReply: Decodable, Sendable {
    public let reply: String?
    public let state: String?
}

/// A card the agent asked to show (app_show_card).
public struct OwnerCard: Hashable, Identifiable, Sendable {
    public let id = UUID()
    public let title: String
    public let body: String
    public let ts: Double
    /// The short id the agent gets back from app_show_card and sees in thread replies.
    public var tag: String { String(id.uuidString.prefix(6)).lowercased() }
}

/// A question the agent asked the owner (app_ask_owner). The answer goes back as a chat message.
public struct OwnerQuestion: Hashable, Identifiable, Sendable {
    public let id: String
    public let question: String
    public let options: [String]
}

/// The owner's limits the agent reads with app_owner_limits. The owner desk keeps them on the server
/// (owner_limits.json), so the agent and the shim see a change without a restart; this app caches the last copy.
public struct OwnerLimits: Codable, Hashable, Sendable {
    /// Percent of the wallet the server uses for each money ceiling in auto mode (ops/owner_desk.py AUTO_PCT).
    public struct AutoPct: Codable, Hashable, Sendable {
        public var maxPayPerDay: Double = 13
        public var maxPayPerCall: Double = 10
        public var maxLossPerDay: Double = 0.6
        public init() {}
        public init(from d: Decoder) throws {
            let c = try d.container(keyedBy: CodingKeys.self), base = AutoPct()
            maxPayPerDay = try c.decodeIfPresent(Double.self, forKey: .maxPayPerDay) ?? base.maxPayPerDay
            maxPayPerCall = try c.decodeIfPresent(Double.self, forKey: .maxPayPerCall) ?? base.maxPayPerCall
            maxLossPerDay = try c.decodeIfPresent(Double.self, forKey: .maxLossPerDay) ?? base.maxLossPerDay
        }
    }

    public var maxLossPerDay: Int = 30_000        // below-floor sales (loss cut), credits per day
    public var maxPayPerCall: Int = 20_000        // restock, credits per transfer
    public var maxPayPerDay: Int = 200_000
    public var dailyTokens: Int = 15_000_000      // the shim stops model calls past this
    public var note: String = ""
    public var setAt: String = ""
    /// "auto": the server sets the three money ceilings from the wallet every 10 minutes; "fixed": they stay as saved.
    public var mode: String = "fixed"
    public var autoPct = AutoPct()
    public var autoFromCredits: Int?
    public var minBalance: Int = 1_000_000
    public var roundEndEstimate: String = ""

    enum CodingKeys: String, CodingKey {
        case maxLossPerDay, maxPayPerCall, maxPayPerDay, dailyTokens, note, setAt, mode, autoPct, autoFromCredits, minBalance, roundEndEstimate
    }

    public init() {}

    /// Missing keys keep their defaults (copies saved before the loss and token limits existed); unknown keys are ignored.
    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: CodingKeys.self)
        let base = OwnerLimits()
        maxLossPerDay = try c.decodeIfPresent(Int.self, forKey: .maxLossPerDay) ?? base.maxLossPerDay
        maxPayPerCall = try c.decodeIfPresent(Int.self, forKey: .maxPayPerCall) ?? base.maxPayPerCall
        maxPayPerDay = try c.decodeIfPresent(Int.self, forKey: .maxPayPerDay) ?? base.maxPayPerDay
        dailyTokens = try c.decodeIfPresent(Int.self, forKey: .dailyTokens) ?? base.dailyTokens
        note = try c.decodeIfPresent(String.self, forKey: .note) ?? ""
        setAt = try c.decodeIfPresent(String.self, forKey: .setAt) ?? ""
        mode = try c.decodeIfPresent(String.self, forKey: .mode) ?? base.mode
        autoPct = try c.decodeIfPresent(AutoPct.self, forKey: .autoPct) ?? base.autoPct
        autoFromCredits = try c.decodeIfPresent(Int.self, forKey: .autoFromCredits)
        minBalance = try c.decodeIfPresent(Int.self, forKey: .minBalance) ?? base.minBalance
        roundEndEstimate = try c.decodeIfPresent(String.self, forKey: .roundEndEstimate) ?? ""
    }

    public var isAuto: Bool { mode == "auto" }
    /// The owner's emergency stop: fixed mode with both restock limits at 0.
    public var isStopped: Bool { mode == "fixed" && maxPayPerCall == 0 && maxPayPerDay == 0 }

    /// The round's end from round_end_estimate ("YYYY-MM-DD HH:MM", KST), or nil.
    public var roundEnd: Date? {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX"); f.timeZone = TimeZone(identifier: "Asia/Seoul")
        for fmt in ["yyyy-MM-dd HH:mm", "yyyy-MM-dd'T'HH:mm", "yyyy-MM-dd"] {
            f.dateFormat = fmt
            if let d = f.date(from: String(roundEndEstimate.prefix(fmt.replacingOccurrences(of: "'", with: "").count))) { return d }
        }
        return nil
    }

    /// "종료까지 7일 3시간" (empty when unknown or past).
    public func untilEnd(now: Date = Date()) -> String {
        guard let end = roundEnd, end > now else { return "" }
        let m = Int(end.timeIntervalSince(now) / 60), d = m / 1440, h = (m % 1440) / 60
        return "종료까지 " + (d > 0 ? "\(d)일 \(h)시간" : h > 0 ? "\(h)시간 \(m % 60)분" : "\(m)분")
    }

    public var asJSON: JSONValue {
        .object(["max_loss_per_day": .number(Double(maxLossPerDay)), "max_pay_per_call": .number(Double(maxPayPerCall)),
                 "max_pay_per_day": .number(Double(maxPayPerDay)), "daily_tokens": .number(Double(dailyTokens)),
                 "note": .string(note), "set_at": .string(setAt),
                 "source": .string("owner, in the iOS app (server copy)")])
    }
}
