import Foundation
import Testing
@testable import FreefallCore

@Suite struct RunLinkTests {
    @Test func readsTheRequest() {
        #expect(RunLink.request(from: URL(string: "freefall://run?text=Open%20Safari")!) == "Open Safari")
        #expect(RunLink.request(from: URL(string: "FREEFALL://RUN?text=%20scroll%20down%20")!) == "scroll down")
    }

    @Test func refusesAnythingElse() {
        for s in ["freefall://stop?text=x", "https://run?text=x", "freefall://run", "freefall://run?text=",
                  "freefall://run?text=a%0Ab", "freefall://run?text=" + String(repeating: "x", count: 501)] {
            #expect(RunLink.request(from: URL(string: s)!) == nil, "\(s)")
        }
    }
}

@Suite struct SchedulesTests {
    @Test func parsesTheBrainsAnswer() {
        let out = Data("""
        warning: something
        {"ok": true, "error": null, "enabled": true, "schedules": [{"id": 2, "text": "check sales", "at": "08:30", "days": "mon,wed", "paused": false, "approved": false, "next": "Mon 21 Dec 08:30", "last": null}]}
        """.utf8)
        let a = Schedules.parse(out)
        #expect(a?.schedules.first?.id == 2 && a?.schedules.first?.approved == false)
    }

    @Test func argumentsEndOptionsBeforeTheTask() {
        #expect(Schedules.addArguments(at: "09:00", days: "weekdays", text: "-rm")
            == Schedules.module + ["add", "--at", "09:00", "--days", "weekdays", "--", "-rm"])
        #expect(Schedules.actionArguments("approve", id: 3) == Schedules.module + ["approve", "3"])
    }
}

@Suite struct AutomationArgumentsTests {
    @Test func onlyFixedValuesAndAPortPass() {
        #expect(BrainLaunch.automationArguments(planPreview: true, browserLanePort: 0) == ["--plan-preview", "long"])
        #expect(BrainLaunch.automationArguments(planPreview: false, browserLanePort: 9222)
            == ["--plan-preview", "off", "--browser-lane", "127.0.0.1:9222"])
        #expect(BrainLaunch.automationArguments(planPreview: true, browserLanePort: 80) == ["--plan-preview", "long"])
        #expect(BrainLaunch.automationArguments(planPreview: true, browserLanePort: 0, liveFiles: true)
            == ["--plan-preview", "long", "--live-files"])
    }
}
