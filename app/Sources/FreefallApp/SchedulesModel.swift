import AppKit
import FreefallClient
import FreefallCore

/// Settings > General's scheduled tasks: runs the brain's `schedule --json`
/// with its own Python, off the main thread, and keeps what it answered.
final class SchedulesModel: ObservableObject {
    @Published private(set) var answer = Schedules.Answer()
    @Published private(set) var error: String?
    @Published private(set) var working = false
    private let work = DispatchQueue(label: "ai.freefall.schedules")
    private let appPath: String

    init(appPath: String = Bundle.main.bundleURL.path) {
        self.appPath = appPath
    }

    func refresh() { run(Schedules.listArguments) }
    func add(at: String, days: String, text: String, done: @escaping (Bool) -> Void = { _ in }) {
        run(Schedules.addArguments(at: at, days: days, text: text), done: done)
    }
    func act(_ action: String, id: Int) { run(Schedules.actionArguments(action, id: id)) }

    private func run(_ arguments: [String], done: @escaping (Bool) -> Void = { _ in }) {
        guard !working else { return }
        guard let cmd = try? BrainLaunch.pythonCommand(
            arguments, install: BrainProcess.readInstall(), bundlePath: appPath,
            uvCandidates: BrainProcess.uvCandidates, exists: { FileManager.default.fileExists(atPath: $0) })
        else {
            error = BrainLaunch.notInstalledMessage
            done(false)
            return
        }
        working = true
        let runner = UpdateCheck.Runner(command: cmd)
        work.async { [weak self] in
            let got = runner.run(arguments, timeout: 30).flatMap(Schedules.parse)
            DispatchQueue.main.async {
                guard let self else { return }
                self.working = false
                if let got {
                    self.answer = got
                    self.error = got.ok ? nil : got.error
                } else {
                    self.error = "The brain did not answer. Try again in a moment."
                }
                done(got?.ok == true)
            }
        }
    }
}
