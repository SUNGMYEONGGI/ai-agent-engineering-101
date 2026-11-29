import Foundation
import SsadassaCore

// Drives the app's Core against a running mini app (ops/preview_app.py, or the kit with --app), the way the iOS app
// does: offer the owner tools, poll, answer page-tool calls, allow a MeshKit consent. Each agent-side call is made
// as a "/tool ..." chat message, which the preview's stub agent turns into the same tool call the real agent makes.
//   swift run CoreCheck "http://127.0.0.1:18800/?k=<code>"

var fails: [String] = []
func check(_ name: String, _ ok: Bool, _ detail: String = "") {
    print("\(ok ? "PASS" : "FAIL")  \(name)  \(detail.prefix(160))")
    if !ok { fails.append(name) }
}

guard CommandLine.arguments.count > 1, let link = AppLink(CommandLine.arguments[1]) else {
    print("usage: CoreCheck \"<[app] open link>\""); exit(2)
}
check("AppLink parses the kit's line", AppLink("[app] open https://a-b.trycloudflare.com/?k=XYZ")?.accessCode == "XYZ"
      && AppLink("[app] open https://a-b.trycloudflare.com/?k=XYZ")?.base.absoluteString == "https://a-b.trycloudflare.com")

let limJSON = #"{"max_pay_per_call":0,"max_pay_per_day":0,"max_loss_per_day":4000,"daily_tokens":50000000,"mode":"fixed","auto_pct":{"max_pay_per_day":13,"max_pay_per_call":10,"max_loss_per_day":0.6},"min_balance":1000000,"round_end_estimate":"2099-12-05 18:00","unknown":1}"#
let snake = JSONDecoder(); snake.keyDecodingStrategy = .convertFromSnakeCase
let lim = try snake.decode(OwnerLimits.self, from: Data(limJSON.utf8))
check("owner limits: auto fields, stop state, round end", lim.isStopped && lim.autoPct.maxLossPerDay == 0.6 && lim.minBalance == 1_000_000
      && lim.untilEnd().hasPrefix("종료까지 ") && OwnerLimits().autoPct.maxPayPerDay == 13, lim.untilEnd())
let dashJSON = #"{"funnel":null,"stages":[],"experiments":[],"winners":[],"tokens":{"today":1,"cap":2,"per_settle":null,"settles_today":0},"loss_today":0,"limits":\#(limJSON),"alerts":[],"agent_limits":{"reason":"r","set_at":"x","max_pay_per_day":72944,"age_min":5,"over_ceiling":[]},"checks":{"at":"a","problems":["5만 넘는 송금 2건"]},"market":{"rank":18,"of":44}}"#
let dz = try Dash.decode(Data(dashJSON.utf8))
check("dash: agent limits, checks, market", dz.agentLimits?.value("max_pay_per_day") == 72944 && dz.checks?.problems?.first == "5만 넘는 송금 2건" && dz.market?.rank == 18)

let custJSON = #"{"summary":{"customers":2,"returning":1,"multi_day":1,"bought":1,"repeats":1,"today":2},"list":[{"who":"이은주-2819","msgs":2,"convs":2,"days":2,"first":1,"last":2,"checkouts":0,"repeats":1,"last_text":"쌀","last_reply":"없음"}]}"#
let cust = try Customers.decode(Data(custJSON.utf8))
check("customers decode, name, regular", cust.summary.returning == 1 && cust.list[0].name == "이은주" && cust.list[0].isRegular)
check("quick replies from numbered choices", QuickReplies.from("어떻게 할까요?\n1. 20개 더 매입\n2. **지금** 재고만") == ["20개 더 매입", "지금 재고만"]
      && QuickReplies.from("가격을 올릴까요?").count == 2 && QuickReplies.from("재고 4개입니다.").isEmpty)

let demo = DemoData.state()
check("demo data", demo.chat.count == 4 && demo.moves.count == 6 && DemoData.consent().argPairs.count == 2
      && DemoData.question.options.count == 3)
check("3 characters in use, moves map to the agent or the consent character", AgentCharacter.allCases.count == 3
      && AgentCharacter.agents == [.hoga] && AgentCharacter.forMove("reply") == .hoga
      && AgentCharacter.forMove("pay_guard") == .hoga && AgentCharacter.forMove("mesh_shop_catalog") == .batchim)

final class Box: @unchecked Sendable { var questions: [OwnerQuestion] = []; var cards: [OwnerCard] = []; var state: MiniAppState?; var error: String? }
let box = Box()
let client = MiniAppClient(link: link)
let tools = OwnerTools()
tools.onQuestion = { box.questions.append($0) }
tools.onCard = { box.cards.append($0) }
let session = MiniAppSession(client: client, tools: tools, interval: 0.5)
session.onState = { box.state = $0 }
session.onError = { box.error = $0 }

let bad = MiniAppClient(link: AppLink(link.base.absoluteString + "/?k=wrong")!)
do { _ = try await bad.state(); check("wrong access code is refused", link.accessCode == nil) }
catch { check("wrong access code is refused", "\(error)".contains("접근 코드")) }

session.start()
try await Task.sleep(nanoseconds: 2_000_000_000)
check("poll works", box.state != nil, box.error ?? "")
let toolNames = Set(box.state?.appTools.keys.map { $0 } ?? [])
check("owner tools offered", ["app_show_card", "app_owner_limits", "app_ask_owner"].allSatisfy(toolNames.contains),
      toolNames.sorted().joined(separator: ","))

let r1 = try await client.chat("/tool app_owner_limits {}", user: "corecheck")
check("agent reads owner_limits", r1.reply?.contains("max_pay_per_call") == true, r1.reply ?? "nil")

let r2 = try await client.chat(#"/tool app_show_card {"title":"요약","body":"거래 3건"}"#, user: "corecheck")
check("agent shows a card", r2.reply?.contains("shown") == true && box.cards.last?.title == "요약", r2.reply ?? "nil")
if let c = box.cards.last {
    let msg = OwnerTools.threadReply(c, "이 거래는 취소해")
    let (quote, body) = OwnerTools.splitThread(msg)
    check("thread reply names the card", r2.reply?.contains(c.tag) == true && quote?.hasPrefix("요약 — 거래 3건") == true
          && body == "이 거래는 취소해", msg)
    check("plain message is not a thread", OwnerTools.splitThread("안녕").quote == nil)
    _ = try await client.chat(msg, user: "owner")
    let sent = try await client.state().chat.last { $0.who == "owner" }?.text ?? ""
    check("thread reply reaches the agent's chat intact", sent == msg && sent.contains("카드 \(c.tag)")
          && OwnerTools.splitThread(sent).body == "이 거래는 취소해", sent)
}

let r3 = try await client.chat(#"/tool app_ask_owner {"question":"소파 더 살까요?","options":["사도 돼","하지 마"]}"#, user: "corecheck")
check("agent asks the owner", r3.reply?.contains("asked") == true && box.questions.last?.options == ["사도 돼", "하지 마"],
      r3.reply ?? "nil")
if let q = box.questions.last {
    let msg = OwnerTools.answerMessage(q, "하지 마")
    _ = try await client.chat(msg, user: "owner")
    let s = try await client.state()
    check("owner answer reaches the agent's chat", s.chat.contains { $0.text == msg })
}

if box.state?.appTools["mesh_shop_catalog"] != nil {
    async let reply = client.chat(#"/tool mesh_shop_catalog {"query":"의자"}"#, user: "corecheck")
    var consented = false
    for _ in 0..<40 {
        try await Task.sleep(nanoseconds: 500_000_000)
        if let c = box.state?.consents.first {
            check("consent sheet data", c.name == "shop.catalog" && c.argPairs.first?.0 == "query", "\(c.argPairs)")
            try await session.consent(c, approved: true); consented = true; break
        }
    }
    let r4 = try await reply
    check("MeshKit allow returns a verified receipt", consented && r4.reply?.contains("\"receipt\"") == true, r4.reply ?? "nil")
} else {
    print("SKIP  MeshKit consent (no mesh_shop_catalog tool on this app)")
}
session.stop()
print(fails.isEmpty ? "\nALL PASS" : "\nFAILED: \(fails.joined(separator: ", "))")
exit(fails.isEmpty ? 0 : 1)
