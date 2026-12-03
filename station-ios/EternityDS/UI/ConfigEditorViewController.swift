import UIKit

final class ConfigEditorViewController: UIViewController {
    var onSaved: ((DsConfig) -> Void)?
    var onStatusMessage: ((String) -> Void)?

    private let cardView = UIView()
    private let titleLabel = UILabel()
    private let pathLabel = UILabel()
    private let closeButton = UIButton(type: .system)
    private let textView = UITextView()
    private let errorBanner = UILabel()
    private let wifiButton = UIButton(type: .system)
    private let formatButton = UIButton(type: .system)
    private let saveButton = UIButton(type: .system)

    private var cardBottomConstraint: NSLayoutConstraint!

    override var preferredStatusBarStyle: UIStatusBarStyle { .lightContent }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = UIColor(white: 0.03, alpha: 0.8)
        setupUI()
        loadCurrentConfig()
        registerKeyboardObservers()
    }

    deinit {
        NotificationCenter.default.removeObserver(self)
    }

    private func setupUI() {
        cardView.translatesAutoresizingMaskIntoConstraints = false
        cardView.backgroundColor = DSTheme.bgSurface
        cardView.layer.cornerRadius = 12
        cardView.layer.borderWidth = 1
        cardView.layer.borderColor = DSTheme.hairlineStrong.cgColor
        cardView.clipsToBounds = true
        view.addSubview(cardView)

        let headView = UIView()
        headView.translatesAutoresizingMaskIntoConstraints = false
        headView.backgroundColor = DSTheme.bgBase
        cardView.addSubview(headView)

        let headBorder = UIView()
        headBorder.translatesAutoresizingMaskIntoConstraints = false
        headBorder.backgroundColor = DSTheme.hairline
        headView.addSubview(headBorder)

        titleLabel.translatesAutoresizingMaskIntoConstraints = false
        titleLabel.text = "Конфигурация (config.json)"
        titleLabel.font = UIFont.systemFont(ofSize: 14, weight: .semibold)
        titleLabel.textColor = DSTheme.textPrimary

        pathLabel.translatesAutoresizingMaskIntoConstraints = false
        pathLabel.font = DSTheme.monoFont(size: 10)
        pathLabel.textColor = DSTheme.textMuted
        pathLabel.lineBreakMode = .byTruncatingMiddle

        closeButton.translatesAutoresizingMaskIntoConstraints = false
        closeButton.setTitle("×", for: .normal)
        closeButton.titleLabel?.font = UIFont.systemFont(ofSize: 22, weight: .regular)
        closeButton.setTitleColor(DSTheme.textSecondary, for: .normal)
        closeButton.backgroundColor = DSTheme.bgSurface
        closeButton.layer.cornerRadius = 7
        closeButton.layer.borderWidth = 1
        closeButton.layer.borderColor = DSTheme.hairline.cgColor
        closeButton.addTarget(self, action: #selector(closeTapped), for: .touchUpInside)

        headView.addSubview(titleLabel)
        headView.addSubview(pathLabel)
        headView.addSubview(closeButton)

        // Editor
        textView.translatesAutoresizingMaskIntoConstraints = false
        textView.backgroundColor = DSTheme.bgVoid
        textView.textColor = DSTheme.textPrimary
        textView.font = DSTheme.monoFont(size: 12)
        textView.layer.cornerRadius = 8
        textView.layer.borderWidth = 1
        textView.layer.borderColor = DSTheme.hairline.cgColor
        textView.textContainerInset = UIEdgeInsets(top: 10, left: 8, bottom: 10, right: 8)
        textView.autocorrectionType = .no
        textView.autocapitalizationType = .none
        textView.smartQuotesType = .no
        textView.smartDashesType = .no
        textView.smartInsertDeleteType = .no
        textView.spellCheckingType = .no
        textView.keyboardAppearance = .dark
        textView.inputAccessoryView = makeKeyboardToolbar()
        cardView.addSubview(textView)

        errorBanner.translatesAutoresizingMaskIntoConstraints = false
        errorBanner.backgroundColor = DSTheme.errBannerBg
        errorBanner.textColor = DSTheme.errBannerText
        errorBanner.font = UIFont.systemFont(ofSize: 12, weight: .medium)
        errorBanner.numberOfLines = 0
        errorBanner.layer.cornerRadius = 6
        errorBanner.layer.borderWidth = 1
        errorBanner.layer.borderColor = DSTheme.err.withAlphaComponent(0.4).cgColor
        errorBanner.clipsToBounds = true
        errorBanner.isHidden = true
        cardView.addSubview(errorBanner)

        // Footer
        let footView = UIView()
        footView.translatesAutoresizingMaskIntoConstraints = false
        footView.backgroundColor = DSTheme.bgBase
        cardView.addSubview(footView)

        let footBorder = UIView()
        footBorder.translatesAutoresizingMaskIntoConstraints = false
        footBorder.backgroundColor = DSTheme.hairline
        footView.addSubview(footBorder)

        configureButton(wifiButton, title: "Wi-Fi", bg: DSTheme.bgRaised)
        wifiButton.addTarget(self, action: #selector(wifiReconnectTapped), for: .touchUpInside)

        configureButton(formatButton, title: "Формат", bg: DSTheme.bgRaised)
        formatButton.addTarget(self, action: #selector(formatTapped), for: .touchUpInside)

        configureButton(saveButton, title: "Сохранить", bg: DSTheme.accent)
        saveButton.addTarget(self, action: #selector(saveTapped), for: .touchUpInside)

        let btnStack = UIStackView(arrangedSubviews: [wifiButton, formatButton, saveButton])
        btnStack.translatesAutoresizingMaskIntoConstraints = false
        btnStack.axis = .horizontal
        btnStack.spacing = 8
        btnStack.distribution = .fillEqually
        footView.addSubview(btnStack)

        let safe = view.safeAreaLayoutGuide
        cardBottomConstraint = cardView.bottomAnchor.constraint(lessThanOrEqualTo: safe.bottomAnchor, constant: -10)

        NSLayoutConstraint.activate([
            cardView.leadingAnchor.constraint(equalTo: safe.leadingAnchor, constant: 10),
            cardView.trailingAnchor.constraint(equalTo: safe.trailingAnchor, constant: -10),
            cardView.topAnchor.constraint(greaterThanOrEqualTo: safe.topAnchor, constant: 10),
            cardBottomConstraint,
            cardView.centerYAnchor.constraint(equalTo: safe.centerYAnchor).withPriority(.defaultLow),
            cardView.heightAnchor.constraint(lessThanOrEqualTo: safe.heightAnchor, constant: -20),
            cardView.heightAnchor.constraint(greaterThanOrEqualToConstant: 260).withPriority(.defaultHigh),

            headView.topAnchor.constraint(equalTo: cardView.topAnchor),
            headView.leadingAnchor.constraint(equalTo: cardView.leadingAnchor),
            headView.trailingAnchor.constraint(equalTo: cardView.trailingAnchor),

            headBorder.leadingAnchor.constraint(equalTo: headView.leadingAnchor),
            headBorder.trailingAnchor.constraint(equalTo: headView.trailingAnchor),
            headBorder.bottomAnchor.constraint(equalTo: headView.bottomAnchor),
            headBorder.heightAnchor.constraint(equalToConstant: 1),

            titleLabel.topAnchor.constraint(equalTo: headView.topAnchor, constant: 10),
            titleLabel.leadingAnchor.constraint(equalTo: headView.leadingAnchor, constant: 12),
            titleLabel.trailingAnchor.constraint(lessThanOrEqualTo: closeButton.leadingAnchor, constant: -8),

            pathLabel.topAnchor.constraint(equalTo: titleLabel.bottomAnchor, constant: 2),
            pathLabel.leadingAnchor.constraint(equalTo: titleLabel.leadingAnchor),
            pathLabel.trailingAnchor.constraint(lessThanOrEqualTo: closeButton.leadingAnchor, constant: -8),
            pathLabel.bottomAnchor.constraint(equalTo: headView.bottomAnchor, constant: -10),

            closeButton.trailingAnchor.constraint(equalTo: headView.trailingAnchor, constant: -10),
            closeButton.centerYAnchor.constraint(equalTo: headView.centerYAnchor),
            closeButton.widthAnchor.constraint(equalToConstant: 32),
            closeButton.heightAnchor.constraint(equalToConstant: 32),

            textView.topAnchor.constraint(equalTo: headView.bottomAnchor, constant: 10),
            textView.leadingAnchor.constraint(equalTo: cardView.leadingAnchor, constant: 10),
            textView.trailingAnchor.constraint(equalTo: cardView.trailingAnchor, constant: -10),
            textView.heightAnchor.constraint(greaterThanOrEqualToConstant: 140),

            errorBanner.topAnchor.constraint(equalTo: textView.bottomAnchor, constant: 8),
            errorBanner.leadingAnchor.constraint(equalTo: cardView.leadingAnchor, constant: 10),
            errorBanner.trailingAnchor.constraint(equalTo: cardView.trailingAnchor, constant: -10),

            footView.topAnchor.constraint(equalTo: errorBanner.bottomAnchor, constant: 8),
            footView.leadingAnchor.constraint(equalTo: cardView.leadingAnchor),
            footView.trailingAnchor.constraint(equalTo: cardView.trailingAnchor),
            footView.bottomAnchor.constraint(equalTo: cardView.bottomAnchor),

            footBorder.topAnchor.constraint(equalTo: footView.topAnchor),
            footBorder.leadingAnchor.constraint(equalTo: footView.leadingAnchor),
            footBorder.trailingAnchor.constraint(equalTo: footView.trailingAnchor),
            footBorder.heightAnchor.constraint(equalToConstant: 1),

            btnStack.topAnchor.constraint(equalTo: footView.topAnchor, constant: 10),
            btnStack.leadingAnchor.constraint(equalTo: footView.leadingAnchor, constant: 10),
            btnStack.trailingAnchor.constraint(equalTo: footView.trailingAnchor, constant: -10),
            btnStack.bottomAnchor.constraint(equalTo: footView.bottomAnchor, constant: -10),
            btnStack.heightAnchor.constraint(equalToConstant: 36),
        ])
    }

    private func configureButton(_ btn: UIButton, title: String, bg: UIColor) {
        btn.translatesAutoresizingMaskIntoConstraints = false
        btn.setTitle(title, for: .normal)
        btn.setTitleColor(.white, for: .normal)
        btn.titleLabel?.font = UIFont.systemFont(ofSize: 13, weight: .semibold)
        btn.backgroundColor = bg
        btn.layer.cornerRadius = 8
        btn.layer.borderWidth = 1
        btn.layer.borderColor = DSTheme.hairline.cgColor
    }

    private func makeKeyboardToolbar() -> UIToolbar {
        let tb = UIToolbar()
        tb.barStyle = .black
        tb.sizeToFit()
        let flex = UIBarButtonItem(barButtonSystemItem: .flexibleSpace, target: nil, action: nil)
        let done = UIBarButtonItem(title: "Скрыть", style: .done, target: self, action: #selector(dismissKeyboard))
        tb.items = [flex, done]
        return tb
    }

    private func loadCurrentConfig() {
        pathLabel.text = ConfigStore.shared.filePathDisplay
        textView.text = ConfigStore.shared.rawSnapshot()
    }

    private func showError(_ message: String?) {
        if let msg = message, !msg.isEmpty {
            errorBanner.text = "  \(msg)"
            errorBanner.isHidden = false
        } else {
            errorBanner.text = nil
            errorBanner.isHidden = true
        }
    }

    @objc private func dismissKeyboard() {
        view.endEditing(true)
    }

    @objc private func closeTapped() {
        dismiss(animated: true)
    }

    @objc private func wifiReconnectTapped() {
        WifiManager.shared.triggerReconnect()
        onStatusMessage?("Запущено переподключение к Wi-Fi")
        showError(nil)
    }

    @objc private func formatTapped() {
        showError(nil)
        guard let data = textView.text.data(using: .utf8) else {
            showError("Некорректный текст")
            return
        }
        do {
            let obj = try JSONSerialization.jsonObject(with: data, options: [])
            let formatted = try JSONSerialization.data(withJSONObject: obj, options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes])
            if let str = String(data: formatted, encoding: .utf8) {
                textView.text = str
            }
        } catch {
            showError("Синтаксическая ошибка JSON: \(error.localizedDescription)")
        }
    }

    @objc private func saveTapped() {
        showError(nil)
        let result = ConfigStore.shared.saveRawJson(textView.text)
        switch result {
        case .success(let info):
            textView.text = info.pretty
            if info.wifiChanged {
                WifiManager.shared.triggerReconnect()
            }
            if info.netChanged {
                RobotClient.shared.reconnectNow()
            }
            RobotClient.shared.pushLocalLog("[DS] Конфигурация сохранена (\(info.config.robotIp):\(info.config.robotPort)).")
            onSaved?(info.config)
            dismiss(animated: true)
        case .failure(let err):
            showError(err.localizedDescription)
        }
    }

    private func registerKeyboardObservers() {
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(keyboardWillChange(_:)),
            name: UIResponder.keyboardWillChangeFrameNotification,
            object: nil
        )
    }

    @objc private func keyboardWillChange(_ note: Notification) {
        guard let userInfo = note.userInfo,
              let endFrame = userInfo[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect else { return }
        let duration = (userInfo[UIResponder.keyboardAnimationDurationUserInfoKey] as? Double) ?? 0.25
        let overlap = max(0, view.bounds.maxY - view.convert(endFrame, from: nil).minY - view.safeAreaInsets.bottom)
        cardBottomConstraint.constant = -(10 + overlap)
        UIView.animate(withDuration: duration) {
            self.view.layoutIfNeeded()
        }
    }
}

private extension NSLayoutConstraint {
    func withPriority(_ p: UILayoutPriority) -> NSLayoutConstraint {
        priority = p
        return self
    }
}
