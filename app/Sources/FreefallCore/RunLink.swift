import Foundation

/// `freefall://run?text=Open%20Safari`: a request from Shortcuts, Siri, a
/// script or a link. The app always shows it and asks before it runs.
public enum RunLink {
    public static let maxCharacters = 500

    /// The request in the link, or nil when it is not a run link or the
    /// request is empty, too long or not plain one-line text.
    public static func request(from url: URL) -> String? {
        guard url.scheme?.lowercased() == "freefall",
              (url.host ?? "").lowercased() == "run",
              let items = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems,
              let raw = items.first(where: { $0.name == "text" })?.value
        else { return nil }
        let text = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty, text.count <= maxCharacters,
              !text.unicodeScalars.contains(where: { CharacterSet.controlCharacters.contains($0) })
        else { return nil }
        return text
    }
}
