import UIKit

final class BluetoothViewController: UIViewController, UITableViewDataSource, UITableViewDelegate {
    private let cardView = UIView()
    private let closeButton = UIButton(type: .system)
    private let macField = UITextField()
    private let pairButton = UIButton(type: .system)
    private let scanButton = UIButton(type: .system)
    private let tableView = UITableView(frame: .zero, style: .plain)
    private let statusLabel = UILabel()

    private var devices: [BluetoothDevice] = []
    private var emptyMessage = "Нажмите «Сканировать» для поиска устройств"

    override var preferredStatusBarStyle: UIStatusBarStyle { .lightContent }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = UIColor(white: 0.03, alpha: 0.8)
        setupUI()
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

        let titleLabel = UILabel()
        titleLabel.translatesAutoresizingMaskIntoConstraints = false
        titleLabel.text = "Bluetooth геймпады на роботе"
        titleLabel.font = UIFont.systemFont(ofSize: 14, weight: .semibold)
        titleLabel.textColor = DSTheme.textPrimary

        let subLabel = UILabel()
        subLabel.translatesAutoresizingMaskIntoConstraints = false
        subLabel.text = "Прямое подключение к контроллеру робота"
        subLabel.font = DSTheme.monoFont(size: 11)
        subLabel.textColor = DSTheme.textMuted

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
        headView.addSubview(subLabel)
        headView.addSubview(closeButton)

        // MAC Input & Buttons
        macField.translatesAutoresizingMaskIntoConstraints = false
        macField.backgroundColor = DSTheme.bgInput
        macField.textColor = DSTheme.textPrimary
        macField.font = DSTheme.monoFont(size: 12)
        macField.attributedPlaceholder = NSAttributedString(
            string: "MAC-адрес (AA:BB:CC:DD:EE:FF)",
            attributes: [.foregroundColor: DSTheme.textMuted]
        )
        macField.layer.cornerRadius = 8
        macField.layer.borderWidth = 1
        macField.layer.borderColor = DSTheme.hairline.cgColor
        macField.leftView = UIView(frame: CGRect(x: 0, y: 0, width: 10, height: 1))
        macField.leftViewMode = .always
        macField.autocapitalizationType = .allCharacters
        macField.autocorrectionType = .no
        macField.keyboardAppearance = .dark
        macField.returnKeyType = .done
        cardView.addSubview(macField)

        configureButton(pairButton, title: "Подключить", bg: DSTheme.accent)
        pairButton.addTarget(self, action: #selector(pairTapped), for: .touchUpInside)

        configureButton(scanButton, title: "Сканировать", bg: DSTheme.bgRaised)
        scanButton.addTarget(self, action: #selector(scanTapped), for: .touchUpInside)

        let btnRow = UIStackView(arrangedSubviews: [pairButton, scanButton])
        btnRow.translatesAutoresizingMaskIntoConstraints = false
        btnRow.axis = .horizontal
        btnRow.spacing = 8
        btnRow.distribution = .fillEqually
        cardView.addSubview(btnRow)

        // Device Table
        tableView.translatesAutoresizingMaskIntoConstraints = false
        tableView.backgroundColor = DSTheme.bgVoid
        tableView.separatorColor = DSTheme.hairline
        tableView.layer.cornerRadius = 8
        tableView.layer.borderWidth = 1
        tableView.layer.borderColor = DSTheme.hairline.cgColor
        tableView.dataSource = self
        tableView.delegate = self
        tableView.register(BtDeviceCell.self, forCellReuseIdentifier: BtDeviceCell.reuseId)
        cardView.addSubview(tableView)

        statusLabel.translatesAutoresizingMaskIntoConstraints = false
        statusLabel.text = "Ожидание действия"
        statusLabel.font = UIFont.systemFont(ofSize: 12)
        statusLabel.textColor = DSTheme.textSecondary
        statusLabel.numberOfLines = 2
        cardView.addSubview(statusLabel)

        let tableHeight = tableView.heightAnchor.constraint(equalToConstant: 180)
        tableHeight.priority = .defaultHigh

        let safe = view.safeAreaLayoutGuide
        NSLayoutConstraint.activate([
            cardView.leadingAnchor.constraint(equalTo: safe.leadingAnchor, constant: 10),
            cardView.trailingAnchor.constraint(equalTo: safe.trailingAnchor, constant: -10),
            cardView.centerYAnchor.constraint(equalTo: safe.centerYAnchor),
            cardView.heightAnchor.constraint(lessThanOrEqualTo: safe.heightAnchor, constant: -20),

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

            subLabel.topAnchor.constraint(equalTo: titleLabel.bottomAnchor, constant: 2),
            subLabel.leadingAnchor.constraint(equalTo: titleLabel.leadingAnchor),
            subLabel.trailingAnchor.constraint(lessThanOrEqualTo: closeButton.leadingAnchor, constant: -8),
            subLabel.bottomAnchor.constraint(equalTo: headView.bottomAnchor, constant: -10),

            closeButton.trailingAnchor.constraint(equalTo: headView.trailingAnchor, constant: -10),
            closeButton.centerYAnchor.constraint(equalTo: headView.centerYAnchor),
            closeButton.widthAnchor.constraint(equalToConstant: 32),
            closeButton.heightAnchor.constraint(equalToConstant: 32),

            macField.topAnchor.constraint(equalTo: headView.bottomAnchor, constant: 10),
            macField.leadingAnchor.constraint(equalTo: cardView.leadingAnchor, constant: 10),
            macField.trailingAnchor.constraint(equalTo: cardView.trailingAnchor, constant: -10),
            macField.heightAnchor.constraint(equalToConstant: 36),

            btnRow.topAnchor.constraint(equalTo: macField.bottomAnchor, constant: 8),
            btnRow.leadingAnchor.constraint(equalTo: cardView.leadingAnchor, constant: 10),
            btnRow.trailingAnchor.constraint(equalTo: cardView.trailingAnchor, constant: -10),
            btnRow.heightAnchor.constraint(equalToConstant: 36),

            tableView.topAnchor.constraint(equalTo: btnRow.bottomAnchor, constant: 10),
            tableView.leadingAnchor.constraint(equalTo: cardView.leadingAnchor, constant: 10),
            tableView.trailingAnchor.constraint(equalTo: cardView.trailingAnchor, constant: -10),
            tableHeight,
            tableView.heightAnchor.constraint(greaterThanOrEqualToConstant: 90),

            statusLabel.topAnchor.constraint(equalTo: tableView.bottomAnchor, constant: 8),
            statusLabel.leadingAnchor.constraint(equalTo: cardView.leadingAnchor, constant: 10),
            statusLabel.trailingAnchor.constraint(equalTo: cardView.trailingAnchor, constant: -10),
            statusLabel.bottomAnchor.constraint(equalTo: cardView.bottomAnchor, constant: -12),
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

    @objc private func closeTapped() {
        dismiss(animated: true)
    }

    @objc private func scanTapped() {
        view.endEditing(true)
        statusLabel.text = "Сканирование Bluetooth устройств на роботе (4 сек)..."
        devices = []
        emptyMessage = "Поиск устройств..."
        tableView.reloadData()
        scanButton.isEnabled = false

        RobotClient.shared.scanBluetooth { [weak self] result in
            guard let self = self else { return }
            self.scanButton.isEnabled = true
            switch result {
            case .success(let list):
                self.devices = list
                if list.isEmpty {
                    self.emptyMessage = "Список пуст"
                    self.statusLabel.text = "Устройства не обнаружены"
                } else {
                    self.statusLabel.text = "Найдено устройств: \(list.count)"
                }
                self.tableView.reloadData()
            case .failure(let err):
                self.devices = []
                self.emptyMessage = "Устройства не найдены"
                self.statusLabel.text = err.localizedDescription
                self.tableView.reloadData()
            }
        }
    }

    @objc private func pairTapped() {
        pair(mac: macField.text ?? "")
    }

    private func pair(mac: String) {
        view.endEditing(true)
        let trimmed = mac.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else {
            statusLabel.text = "Укажите MAC-адрес геймпада"
            return
        }
        statusLabel.text = "Сопряжение с \(trimmed)..."
        pairButton.isEnabled = false
        RobotClient.shared.pairBluetooth(mac: trimmed) { [weak self] _, msg in
            self?.pairButton.isEnabled = true
            self?.statusLabel.text = msg.isEmpty ? "Готово" : msg
        }
    }

    // MARK: - UITableViewDataSource / Delegate

    func tableView(_ tableView: UITableView, numberOfRowsInSection section: Int) -> Int {
        return max(1, devices.count)
    }

    func tableView(_ tableView: UITableView, cellForRowAt indexPath: IndexPath) -> UITableViewCell {
        if devices.isEmpty {
            let cell = UITableViewCell(style: .default, reuseIdentifier: nil)
            cell.backgroundColor = .clear
            cell.selectionStyle = .none
            cell.textLabel?.text = emptyMessage
            cell.textLabel?.textColor = DSTheme.textMuted
            cell.textLabel?.font = UIFont.systemFont(ofSize: 12)
            cell.textLabel?.textAlignment = .center
            return cell
        }

        let dev = devices[indexPath.row]
        let cell = tableView.dequeueReusableCell(withIdentifier: BtDeviceCell.reuseId, for: indexPath) as! BtDeviceCell
        cell.configure(device: dev) { [weak self] in
            self?.macField.text = dev.mac
            self?.pair(mac: dev.mac)
        }
        return cell
    }
}

private final class BtDeviceCell: UITableViewCell {
    static let reuseId = "BtDeviceCell"

    private let macLabel = UILabel()
    private let nameLabel = UILabel()
    private let connectBtn = UIButton(type: .system)
    private var onTap: (() -> Void)?

    override init(style: UITableViewCell.CellStyle, reuseIdentifier: String?) {
        super.init(style: style, reuseIdentifier: reuseIdentifier)
        backgroundColor = .clear
        selectionStyle = .none

        macLabel.translatesAutoresizingMaskIntoConstraints = false
        macLabel.font = DSTheme.monoFont(size: 11)
        macLabel.textColor = DSTheme.textPrimary

        nameLabel.translatesAutoresizingMaskIntoConstraints = false
        nameLabel.font = UIFont.systemFont(ofSize: 12)
        nameLabel.textColor = DSTheme.textSecondary
        nameLabel.lineBreakMode = .byTruncatingTail

        connectBtn.translatesAutoresizingMaskIntoConstraints = false
        connectBtn.setTitle("Подкл.", for: .normal)
        connectBtn.setTitleColor(DSTheme.textPrimary, for: .normal)
        connectBtn.titleLabel?.font = UIFont.systemFont(ofSize: 11, weight: .semibold)
        connectBtn.backgroundColor = DSTheme.bgRaised
        connectBtn.layer.cornerRadius = 6
        connectBtn.layer.borderWidth = 1
        connectBtn.layer.borderColor = DSTheme.hairline.cgColor
        connectBtn.addTarget(self, action: #selector(btnTapped), for: .touchUpInside)

        contentView.addSubview(macLabel)
        contentView.addSubview(nameLabel)
        contentView.addSubview(connectBtn)

        NSLayoutConstraint.activate([
            macLabel.topAnchor.constraint(equalTo: contentView.topAnchor, constant: 6),
            macLabel.leadingAnchor.constraint(equalTo: contentView.leadingAnchor, constant: 10),
            macLabel.trailingAnchor.constraint(lessThanOrEqualTo: connectBtn.leadingAnchor, constant: -8),

            nameLabel.topAnchor.constraint(equalTo: macLabel.bottomAnchor, constant: 2),
            nameLabel.leadingAnchor.constraint(equalTo: macLabel.leadingAnchor),
            nameLabel.trailingAnchor.constraint(lessThanOrEqualTo: connectBtn.leadingAnchor, constant: -8),
            nameLabel.bottomAnchor.constraint(equalTo: contentView.bottomAnchor, constant: -6),

            connectBtn.trailingAnchor.constraint(equalTo: contentView.trailingAnchor, constant: -10),
            connectBtn.centerYAnchor.constraint(equalTo: contentView.centerYAnchor),
            connectBtn.widthAnchor.constraint(equalToConstant: 64),
            connectBtn.heightAnchor.constraint(equalToConstant: 28),
        ])
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    func configure(device: BluetoothDevice, onTap: @escaping () -> Void) {
        macLabel.text = device.mac
        nameLabel.text = device.name
        self.onTap = onTap
    }

    @objc private func btnTapped() {
        onTap?()
    }
}
