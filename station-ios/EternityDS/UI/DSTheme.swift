import UIKit

enum DSTheme {
    static let bgVoid = UIColor(red: 0x07 / 255.0, green: 0x08 / 255.0, blue: 0x0a / 255.0, alpha: 1)
    static let bgBase = UIColor(red: 0x0d / 255.0, green: 0x0f / 255.0, blue: 0x13 / 255.0, alpha: 1)
    static let bgSurface = UIColor(red: 41 / 255.0, green: 46 / 255.0, blue: 55 / 255.0, alpha: 1)
    static let bgRaised = UIColor(red: 0x33 / 255.0, green: 0x39 / 255.0, blue: 0x45 / 255.0, alpha: 1)
    static let bgInput = UIColor(red: 0x14 / 255.0, green: 0x17 / 255.0, blue: 0x1d / 255.0, alpha: 1)

    static let hairline = UIColor(red: 235 / 255.0, green: 240 / 255.0, blue: 248 / 255.0, alpha: 0.11)
    static let hairlineStrong = UIColor(red: 235 / 255.0, green: 240 / 255.0, blue: 248 / 255.0, alpha: 0.22)

    static let textPrimary = UIColor(red: 0xf1 / 255.0, green: 0xf4 / 255.0, blue: 0xf9 / 255.0, alpha: 1)
    static let textSecondary = UIColor(red: 0xa8 / 255.0, green: 0xb2 / 255.0, blue: 0xc2 / 255.0, alpha: 1)
    static let textMuted = UIColor(red: 0x7b / 255.0, green: 0x86 / 255.0, blue: 0x99 / 255.0, alpha: 1)

    static let accent = UIColor(red: 0x25 / 255.0, green: 0x63 / 255.0, blue: 0xeb / 255.0, alpha: 1)
    static let go = UIColor(red: 0x16 / 255.0, green: 0xa3 / 255.0, blue: 0x4a / 255.0, alpha: 1)
    static let stop = UIColor(red: 0xdc / 255.0, green: 0x26 / 255.0, blue: 0x26 / 255.0, alpha: 1)

    static let ok = UIColor(red: 0x4c / 255.0, green: 0xc3 / 255.0, blue: 0x8a / 255.0, alpha: 1)
    static let warn = UIColor(red: 0xea / 255.0, green: 0xb3 / 255.0, blue: 0x08 / 255.0, alpha: 1)
    static let err = UIColor(red: 0xe5 / 255.0, green: 0x48 / 255.0, blue: 0x4d / 255.0, alpha: 1)
    static let errBannerBg = UIColor(red: 229 / 255.0, green: 72 / 255.0, blue: 77 / 255.0, alpha: 0.16)
    static let errBannerText = UIColor(red: 0xfc / 255.0, green: 0xa5 / 255.0, blue: 0xa5 / 255.0, alpha: 1)

    static func monoFont(size: CGFloat, weight: UIFont.Weight = .regular) -> UIFont {
        return UIFont.monospacedSystemFont(ofSize: size, weight: weight)
    }

    static func monoDigitsFont(size: CGFloat, weight: UIFont.Weight = .medium) -> UIFont {
        return UIFont.monospacedDigitSystemFont(ofSize: size, weight: weight)
    }
}

final class DSPanelView: UIView {
    override init(frame: CGRect) {
        super.init(frame: frame)
        backgroundColor = DSTheme.bgSurface
        layer.cornerRadius = 10
        layer.borderWidth = 1
        layer.borderColor = DSTheme.hairline.cgColor
        clipsToBounds = true
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }
}

final class DSStatusChip: UIView {
    private let dotView = UIView()
    private let titleLabel = UILabel()
    private let monoLabel = UILabel()

    init(showMono: Bool) {
        super.init(frame: .zero)
        backgroundColor = DSTheme.bgSurface
        layer.cornerRadius = 7
        layer.borderWidth = 1
        layer.borderColor = DSTheme.hairline.cgColor

        dotView.translatesAutoresizingMaskIntoConstraints = false
        dotView.layer.cornerRadius = 3.5
        dotView.backgroundColor = DSTheme.textMuted

        titleLabel.translatesAutoresizingMaskIntoConstraints = false
        titleLabel.font = UIFont.systemFont(ofSize: 12, weight: .regular)
        titleLabel.textColor = DSTheme.textSecondary
        titleLabel.lineBreakMode = .byTruncatingTail
        titleLabel.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)

        monoLabel.translatesAutoresizingMaskIntoConstraints = false
        monoLabel.font = DSTheme.monoDigitsFont(size: 11, weight: .regular)
        monoLabel.textColor = DSTheme.textMuted
        monoLabel.isHidden = !showMono
        monoLabel.setContentCompressionResistancePriority(.required, for: .horizontal)
        monoLabel.setContentHuggingPriority(.required, for: .horizontal)

        addSubview(dotView)
        addSubview(titleLabel)
        addSubview(monoLabel)

        var constraints = [
            heightAnchor.constraint(equalToConstant: 26),
            dotView.leadingAnchor.constraint(equalTo: leadingAnchor, constant: 8),
            dotView.centerYAnchor.constraint(equalTo: centerYAnchor),
            dotView.widthAnchor.constraint(equalToConstant: 7),
            dotView.heightAnchor.constraint(equalToConstant: 7),

            titleLabel.leadingAnchor.constraint(equalTo: dotView.trailingAnchor, constant: 6),
            titleLabel.centerYAnchor.constraint(equalTo: centerYAnchor),
        ]

        if showMono {
            constraints.append(contentsOf: [
                monoLabel.leadingAnchor.constraint(greaterThanOrEqualTo: titleLabel.trailingAnchor, constant: 6),
                monoLabel.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -8),
                monoLabel.centerYAnchor.constraint(equalTo: centerYAnchor),
            ])
        } else {
            constraints.append(
                titleLabel.trailingAnchor.constraint(equalTo: trailingAnchor, constant: -8)
            )
        }
        NSLayoutConstraint.activate(constraints)
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    func update(dotColor: UIColor, text: String, textColor: UIColor, monoText: String? = nil) {
        dotView.backgroundColor = dotColor
        titleLabel.text = text
        titleLabel.textColor = textColor
        if let mono = monoText {
            monoLabel.text = mono
        }
    }
}

final class DSIconButton: UIButton {
    var isActiveState: Bool = false {
        didSet { updateAppearance() }
    }

    init(systemName: String, size: CGFloat = 30, pointSize: CGFloat = 14) {
        super.init(frame: .zero)
        translatesAutoresizingMaskIntoConstraints = false
        let config = UIImage.SymbolConfiguration(pointSize: pointSize, weight: .medium)
        setImage(UIImage(systemName: systemName, withConfiguration: config), for: .normal)
        tintColor = DSTheme.textSecondary
        backgroundColor = DSTheme.bgSurface
        layer.cornerRadius = 7
        layer.borderWidth = 1
        layer.borderColor = DSTheme.hairline.cgColor
        NSLayoutConstraint.activate([
            widthAnchor.constraint(equalToConstant: size),
            heightAnchor.constraint(equalToConstant: size),
        ])
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    override var isHighlighted: Bool {
        didSet {
            backgroundColor = isHighlighted ? DSTheme.bgRaised : (isActiveState ? DSTheme.bgRaised : DSTheme.bgSurface)
        }
    }

    private func updateAppearance() {
        backgroundColor = isActiveState ? DSTheme.bgRaised : DSTheme.bgSurface
        layer.borderColor = (isActiveState ? DSTheme.hairlineStrong : DSTheme.hairline).cgColor
        tintColor = isActiveState ? DSTheme.textPrimary : DSTheme.textSecondary
    }
}
