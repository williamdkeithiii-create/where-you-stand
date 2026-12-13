// Where You Stand: the app's main screen controller.
// When the full site (whereyoustand.app) is open inside the app, a "My reps" button floats at the bottom left
// and takes you back to the app's own first screen. Swipe back also works. No change to the website needed.
import UIKit
import WebKit
import Capacitor

class MainViewController: CAPBridgeViewController {
    private let homeButton = UIButton(type: .system)
    private var urlWatch: NSKeyValueObservation?

    override func capacitorDidLoad() {
        super.capacitorDidLoad()
        guard let web = webView else { return }
        web.allowsBackForwardNavigationGestures = true

        // Plain styling that works on iOS 14 (the app's lowest iOS version).
        homeButton.setTitle("\u{2039} My reps", for: .normal)
        homeButton.titleLabel?.font = UIFont.systemFont(ofSize: 16, weight: .semibold)
        homeButton.setTitleColor(UIColor(red: 0.02, green: 0.07, blue: 0.05, alpha: 1), for: .normal)
        homeButton.backgroundColor = UIColor(red: 0.18, green: 0.90, blue: 0.62, alpha: 1)
        homeButton.contentEdgeInsets = UIEdgeInsets(top: 10, left: 16, bottom: 10, right: 18)
        homeButton.layer.cornerRadius = 20
        homeButton.clipsToBounds = true
        homeButton.accessibilityLabel = "Back to my reps"
        homeButton.translatesAutoresizingMaskIntoConstraints = false
        homeButton.isHidden = true
        homeButton.addTarget(self, action: #selector(goHome), for: .touchUpInside)
        view.addSubview(homeButton)
        NSLayoutConstraint.activate([
            homeButton.leadingAnchor.constraint(equalTo: view.safeAreaLayoutGuide.leadingAnchor, constant: 12),
            homeButton.bottomAnchor.constraint(equalTo: view.safeAreaLayoutGuide.bottomAnchor, constant: -12)
        ])
        // Show the button only while a web page (https) is open, never on the app's own screen (capacitor://).
        urlWatch = web.observe(\.url, options: [.initial, .new]) { [weak self] w, _ in
            DispatchQueue.main.async { self?.homeButton.isHidden = (w.url?.scheme != "https") }
        }
    }

    @objc private func goHome() {
        if let u = URL(string: "capacitor://localhost/") { webView?.load(URLRequest(url: u)) }
    }
}
