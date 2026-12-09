// Where You Stand — home-screen Tally widget (iOS, WidgetKit).
// Shows the newest House and Senate roll call: bill, result and Yes / No counts.
// Reads data/tally.json from the live site, refreshed hourly by the site's GitHub update.
// Add to Xcode as a Widget Extension target named "TallyWidget" (see app/README.md).

import WidgetKit
import SwiftUI

private let tallyURL = URL(string: "https://williamdkeithiii-create.github.io/where-you-stand/data/tally.json")!
private let openURL = URL(string: "https://williamdkeithiii-create.github.io/where-you-stand/#congress")!

struct Roll: Decodable, Hashable {
    let ch: String
    let bill: String?
    let title: String?
    let res: String?
    let date: String?
    let y: Int
    let n: Int
}
struct Tally: Decodable { let updated: String; let rolls: [Roll] }

struct TallyEntry: TimelineEntry {
    let date: Date
    let rolls: [Roll]
}

struct Provider: TimelineProvider {
    func placeholder(in context: Context) -> TallyEntry {
        TallyEntry(date: Date(), rolls: [Roll(ch: "H", bill: "H.R. 1", title: "Latest House vote", res: "Passed", date: nil, y: 218, n: 214)])
    }
    func getSnapshot(in context: Context, completion: @escaping (TallyEntry) -> Void) {
        load { completion($0 ?? placeholder(in: context)) }
    }
    func getTimeline(in context: Context, completion: @escaping (Timeline<TallyEntry>) -> Void) {
        load { entry in
            let e = entry ?? placeholder(in: context)
            completion(Timeline(entries: [e], policy: .after(Date().addingTimeInterval(60 * 60))))
        }
    }
    private func load(_ done: @escaping (TallyEntry?) -> Void) {
        URLSession.shared.dataTask(with: tallyURL) { data, _, _ in
            guard let data = data, let t = try? JSONDecoder().decode(Tally.self, from: data) else { return done(nil) }
            done(TallyEntry(date: Date(), rolls: t.rolls))
        }.resume()
    }
}

struct RollRow: View {
    let roll: Roll
    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(roll.ch == "S" ? "SENATE" : "HOUSE").font(.caption2).bold().foregroundColor(.secondary)
            Text(roll.bill ?? roll.title ?? "Latest vote").font(.subheadline).bold().lineLimit(1)
            Text(roll.res ?? "").font(.caption).lineLimit(1)
            HStack(spacing: 8) {
                Text("Yes \(roll.y)").font(.caption).bold().foregroundColor(Color(red: 0.23, green: 0.42, blue: 0.91))
                Text("No \(roll.n)").font(.caption).bold().foregroundColor(Color(red: 0.82, green: 0.24, blue: 0.24))
            }
        }
    }
}

struct TallyWidgetView: View {
    let entry: TallyEntry
    @Environment(\.widgetFamily) var family
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack { Circle().fill(Color.red).frame(width: 6, height: 6); Text("Tally · Live").font(.caption2).bold() }
            ForEach(entry.rolls.prefix(family == .systemSmall ? 1 : 2), id: \.self) { RollRow(roll: $0) }
            Spacer(minLength: 0)
        }
        .widgetURL(openURL)
        .containerBackground(for: .widget) { Color(red: 0.055, green: 0.067, blue: 0.09) }
        .foregroundColor(.white)
    }
}

@main
struct TallyWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "TallyWidget", provider: Provider()) { TallyWidgetView(entry: $0) }
            .configurationDisplayName("Tally")
            .description("The newest House and Senate votes.")
            .supportedFamilies([.systemSmall, .systemMedium])
    }
}
