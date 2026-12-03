import UIKit

final class MainViewController: UIViewController {
    private static let noneValue = "--- нет ---"

    // MARK: - State
    private var connected = false
    private var robotState = "IDLE" // IDLE | INITIALIZED | RUNNING
    private var robotProgram = ""
    private var lastRobotState = "IDLE"
    private var activePeriod = "auto" // "auto" | "teleop"
    private var programsLoaded = false
    private var busy = false
    private var autoscroll = true

    private var autoPrograms: [String] = []
    private var teleopPrograms: [String] = []
    private var otherPrograms: [String] = []
    private var selectedAuto = MainViewController.noneValue
    private var selectedTeleop = MainViewController.noneValue

    private var timerSeconds = 0
    private var countdownTimer: Timer?
    private var logLineCount = 0

    // MARK: - Top Bar Views
    private let topBarView = UIView()
    private let topBarBorder = UIView()
    private let brandIcon = UIImageView()
    private let brandLabel = UILabel()
    private let wifiChip = DSStatusChip(showMono: false)
    private let robotChip = DSStatusChip(showMono: true)

    private let timerPill = UIView()
    private let timerPeriodLabel = UILabel()
    private let timerValueLabel = UILabel()
    private let refreshButton = DSIconButton(systemName: "arrow.clockwise")
    private let bluetoothButton = DSIconButton(systemName: "dot.radiowaves.left.and.right")
    private let configButton = DSIconButton(systemName: "gearshape")

    // MARK: - Workspace Panels
    private let workspaceContainer = UIView()

    // Programs Panel
    private let programsPanel = DSPanelView()
    private let periodSegmented = UISegmentedControl(items: ["Автоном", "Ручной"])
    private let autoRowLabel = UILabel()
    private let autoSelectButton = UIButton(type: .system)
    private let teleopRowLabel = UILabel()
    private let teleopSelectButton = UIButton(type: .system)
    private let driversStrip = UIView()
    private let d1Badge = UILabel()
    private let d1Label = UILabel()
    private let d2Badge = UILabel()
    private let d2Label = UILabel()

    // Match Panel
    private let matchPanel = DSPanelView()
    private let phaseBadge = UILabel()
    private let cancelInitButton = UIButton(type: .system)
    private let buttonStage = UIView()
    private let masterButton = UIButton(type: .custom)
    private let masterIconView = UIImageView()
    private let masterTitleLabel = UILabel()
    private let masterSubLabel = UILabel()
    private let targetProgramLabel = UILabel()
    private let metricsLabel = UILabel()
    private var masterWidthConstraint: NSLayoutConstraint!
    private var masterHeightConstraint: NSLayoutConstraint!

    // Logs Panel (No Camera)
    private let logsPanel = DSPanelView()
    private let logsHeaderBorder = UIView()
    private let autoscrollButton = DSIconButton(systemName: "arrow.down.to.line", size: 28, pointSize: 13)
    private let clearLogsButton = DSIconButton(systemName: "trash", size: 28, pointSize: 13)
    private let logsTextView = UITextView()

    // Bottom Statusbar
    private let statusBarView = UIView()
    private let statusLeftLabel = UILabel()
    private let statusMetaLabel = UILabel()

    // Adaptive Constraint Sets
    private var portraitConstraints: [NSLayoutConstraint] = []
    private var landscapeConstraints: [NSLayoutConstraint] = []
    private var activeIsLandscape: Bool?

    override var preferredStatusBarStyle: UIStatusBarStyle { .lightContent }

    override var prefersStatusBarHidden: Bool {
        return ConfigStore.shared.snapshot().fullscreen && (view.bounds.width > view.bounds.height)
    }

    // MARK: - Lifecycle

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = DSTheme.bgVoid
        overrideUserInterfaceStyle = .dark

        buildTopBar()
        buildProgramsPanel()
        buildMatchPanel()
        buildLogsPanel()
        buildStatusBar()
        buildAdaptiveLayouts()

        registerObservers()
        bindActions()

        WifiManager.shared.start()
        RobotClient.shared.startBackgroundLoops()

        loadExistingLogs()
        renderWifiStatus()
        renderRobotStatus()
        renderControlState()
    }

    deinit {
        NotificationCenter.default.removeObserver(self)
        countdownTimer?.invalidate()
    }

    override func viewDidLayoutSubviews() {
        super.viewDidLayoutSubviews()
        let isLandscape = view.bounds.width > view.bounds.height
        if activeIsLandscape != isLandscape {
            applyOrientationLayout(isLandscape: isLandscape)
            view.layoutIfNeeded()
        }
        recalcButtonGeometry()
    }

    // MARK: - UI Construction

    private func buildTopBar() {
        topBarView.translatesAutoresizingMaskIntoConstraints = false
        topBarView.backgroundColor = DSTheme.bgBase
        view.addSubview(topBarView)

        topBarBorder.translatesAutoresizingMaskIntoConstraints = false
        topBarBorder.backgroundColor = DSTheme.hairline
        topBarView.addSubview(topBarBorder)

        brandIcon.translatesAutoresizingMaskIntoConstraints = false
        let hexCfg = UIImage.SymbolConfiguration(pointSize: 15, weight: .semibold)
        brandIcon.image = UIImage(systemName: "hexagon", withConfiguration: hexCfg)
        brandIcon.tintColor = DSTheme.textPrimary
        brandIcon.setContentHuggingPriority(.required, for: .horizontal)

        brandLabel.translatesAutoresizingMaskIntoConstraints = false
        brandLabel.text = "Eternity DS"
        brandLabel.font = UIFont.systemFont(ofSize: 14, weight: .semibold)
        brandLabel.textColor = DSTheme.textPrimary
        brandLabel.setContentCompressionResistancePriority(.required, for: .horizontal)

        timerPill.translatesAutoresizingMaskIntoConstraints = false
        timerPill.backgroundColor = DSTheme.bgSurface
        timerPill.layer.cornerRadius = 7
        timerPill.layer.borderWidth = 1
        timerPill.layer.borderColor = DSTheme.hairline.cgColor

        timerPeriodLabel.translatesAutoresizingMaskIntoConstraints = false
        timerPeriodLabel.text = "Ожидание"
        timerPeriodLabel.font = UIFont.systemFont(ofSize: 10, weight: .medium)
        timerPeriodLabel.textColor = DSTheme.textSecondary

        timerValueLabel.translatesAutoresizingMaskIntoConstraints = false
        timerValueLabel.text = "00:00"
        timerValueLabel.font = DSTheme.monoDigitsFont(size: 13, weight: .semibold)
        timerValueLabel.textColor = DSTheme.textPrimary

        timerPill.addSubview(timerPeriodLabel)
        timerPill.addSubview(timerValueLabel)
        NSLayoutConstraint.activate([
            timerPill.heightAnchor.constraint(equalToConstant: 30),
            timerPeriodLabel.leadingAnchor.constraint(equalTo: timerPill.leadingAnchor, constant: 8),
            timerPeriodLabel.centerYAnchor.constraint(equalTo: timerPill.centerYAnchor),
            timerValueLabel.leadingAnchor.constraint(equalTo: timerPeriodLabel.trailingAnchor, constant: 6),
            timerValueLabel.trailingAnchor.constraint(equalTo: timerPill.trailingAnchor, constant: -8),
            timerValueLabel.centerYAnchor.constraint(equalTo: timerPill.centerYAnchor),
        ])
        timerPill.setContentCompressionResistancePriority(.required, for: .horizontal)

        wifiChip.translatesAutoresizingMaskIntoConstraints = false
        robotChip.translatesAutoresizingMaskIntoConstraints = false

        [brandIcon, brandLabel, wifiChip, robotChip, timerPill, refreshButton, bluetoothButton, configButton].forEach {
            topBarView.addSubview($0)
        }
    }

    private func buildProgramsPanel() {
        workspaceContainer.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(workspaceContainer)

        programsPanel.translatesAutoresizingMaskIntoConstraints = false
        workspaceContainer.addSubview(programsPanel)

        let headLabel = UILabel()
        headLabel.translatesAutoresizingMaskIntoConstraints = false
        headLabel.text = "Программы"
        headLabel.font = UIFont.systemFont(ofSize: 13, weight: .semibold)
        headLabel.textColor = DSTheme.textPrimary

        periodSegmented.translatesAutoresizingMaskIntoConstraints = false
        periodSegmented.selectedSegmentIndex = 0
        periodSegmented.backgroundColor = DSTheme.bgInput
        periodSegmented.selectedSegmentTintColor = DSTheme.bgRaised
        periodSegmented.setTitleTextAttributes([.foregroundColor: DSTheme.textMuted, .font: UIFont.systemFont(ofSize: 12, weight: .medium)], for: .normal)
        periodSegmented.setTitleTextAttributes([.foregroundColor: DSTheme.textPrimary, .font: UIFont.systemFont(ofSize: 12, weight: .semibold)], for: .selected)

        configureSelectorRow(label: autoRowLabel, title: "Автоном", button: autoSelectButton)
        configureSelectorRow(label: teleopRowLabel, title: "Ручной", button: teleopSelectButton)

        // Controllers strip
        driversStrip.translatesAutoresizingMaskIntoConstraints = false
        driversStrip.backgroundColor = DSTheme.bgInput
        driversStrip.layer.cornerRadius = 8
        driversStrip.layer.borderWidth = 1
        driversStrip.layer.borderColor = DSTheme.hairline.cgColor

        configureDriverTag(d1Badge, text: "D1")
        configureDriverName(d1Label)
        configureDriverTag(d2Badge, text: "D2")
        configureDriverName(d2Label)

        let sep = UIView()
        sep.translatesAutoresizingMaskIntoConstraints = false
        sep.backgroundColor = DSTheme.hairline

        driversStrip.addSubview(d1Badge)
        driversStrip.addSubview(d1Label)
        driversStrip.addSubview(sep)
        driversStrip.addSubview(d2Badge)
        driversStrip.addSubview(d2Label)

        [headLabel, periodSegmented, autoRowLabel, autoSelectButton, teleopRowLabel, teleopSelectButton, driversStrip].forEach {
            programsPanel.addSubview($0)
        }

        NSLayoutConstraint.activate([
            headLabel.topAnchor.constraint(equalTo: programsPanel.topAnchor, constant: 10),
            headLabel.leadingAnchor.constraint(equalTo: programsPanel.leadingAnchor, constant: 10),

            periodSegmented.centerYAnchor.constraint(equalTo: headLabel.centerYAnchor),
            periodSegmented.trailingAnchor.constraint(equalTo: programsPanel.trailingAnchor, constant: -10),
            periodSegmented.heightAnchor.constraint(equalToConstant: 26),
            periodSegmented.widthAnchor.constraint(equalToConstant: 156),

            autoRowLabel.topAnchor.constraint(equalTo: headLabel.bottomAnchor, constant: 10),
            autoRowLabel.leadingAnchor.constraint(equalTo: programsPanel.leadingAnchor, constant: 10),
            autoRowLabel.widthAnchor.constraint(equalToConstant: 64),

            autoSelectButton.centerYAnchor.constraint(equalTo: autoRowLabel.centerYAnchor),
            autoSelectButton.leadingAnchor.constraint(equalTo: autoRowLabel.trailingAnchor, constant: 6),
            autoSelectButton.trailingAnchor.constraint(equalTo: programsPanel.trailingAnchor, constant: -10),
            autoSelectButton.heightAnchor.constraint(equalToConstant: 32),

            teleopRowLabel.topAnchor.constraint(equalTo: autoSelectButton.bottomAnchor, constant: 6),
            teleopRowLabel.leadingAnchor.constraint(equalTo: programsPanel.leadingAnchor, constant: 10),
            teleopRowLabel.widthAnchor.constraint(equalToConstant: 64),

            teleopSelectButton.centerYAnchor.constraint(equalTo: teleopRowLabel.centerYAnchor),
            teleopSelectButton.leadingAnchor.constraint(equalTo: teleopRowLabel.trailingAnchor, constant: 6),
            teleopSelectButton.trailingAnchor.constraint(equalTo: programsPanel.trailingAnchor, constant: -10),
            teleopSelectButton.heightAnchor.constraint(equalToConstant: 32),

            driversStrip.topAnchor.constraint(equalTo: teleopSelectButton.bottomAnchor, constant: 8),
            driversStrip.leadingAnchor.constraint(equalTo: programsPanel.leadingAnchor, constant: 10),
            driversStrip.trailingAnchor.constraint(equalTo: programsPanel.trailingAnchor, constant: -10),
            driversStrip.heightAnchor.constraint(equalToConstant: 26),
            driversStrip.bottomAnchor.constraint(equalTo: programsPanel.bottomAnchor, constant: -10),

            sep.centerXAnchor.constraint(equalTo: driversStrip.centerXAnchor),
            sep.centerYAnchor.constraint(equalTo: driversStrip.centerYAnchor),
            sep.widthAnchor.constraint(equalToConstant: 1),
            sep.heightAnchor.constraint(equalToConstant: 14),

            d1Badge.leadingAnchor.constraint(equalTo: driversStrip.leadingAnchor, constant: 6),
            d1Badge.centerYAnchor.constraint(equalTo: driversStrip.centerYAnchor),
            d1Label.leadingAnchor.constraint(equalTo: d1Badge.trailingAnchor, constant: 5),
            d1Label.trailingAnchor.constraint(equalTo: sep.leadingAnchor, constant: -6),
            d1Label.centerYAnchor.constraint(equalTo: driversStrip.centerYAnchor),

            d2Badge.leadingAnchor.constraint(equalTo: sep.trailingAnchor, constant: 6),
            d2Badge.centerYAnchor.constraint(equalTo: driversStrip.centerYAnchor),
            d2Label.leadingAnchor.constraint(equalTo: d2Badge.trailingAnchor, constant: 5),
            d2Label.trailingAnchor.constraint(equalTo: driversStrip.trailingAnchor, constant: -6),
            d2Label.centerYAnchor.constraint(equalTo: driversStrip.centerYAnchor),
        ])
    }

    private func configureSelectorRow(label: UILabel, title: String, button: UIButton) {
        label.translatesAutoresizingMaskIntoConstraints = false
        label.text = title
        label.font = UIFont.systemFont(ofSize: 12, weight: .regular)
        label.textColor = DSTheme.textSecondary

        button.translatesAutoresizingMaskIntoConstraints = false
        button.setTitle(MainViewController.noneValue, for: .normal)
        button.setTitleColor(DSTheme.textPrimary, for: .normal)
        button.setTitleColor(DSTheme.textMuted, for: .disabled)
        button.titleLabel?.font = UIFont.systemFont(ofSize: 13, weight: .regular)
        button.titleLabel?.lineBreakMode = .byTruncatingMiddle
        button.contentHorizontalAlignment = .leading
        button.contentEdgeInsets = UIEdgeInsets(top: 0, left: 10, bottom: 0, right: 26)
        button.backgroundColor = DSTheme.bgInput
        button.layer.cornerRadius = 8
        button.layer.borderWidth = 1
        button.layer.borderColor = DSTheme.hairline.cgColor

        let chevron = UIImageView(image: UIImage(systemName: "chevron.down", withConfiguration: UIImage.SymbolConfiguration(pointSize: 11, weight: .semibold)))
        chevron.translatesAutoresizingMaskIntoConstraints = false
        chevron.tintColor = DSTheme.textSecondary
        chevron.isUserInteractionEnabled = false
        button.addSubview(chevron)
        NSLayoutConstraint.activate([
            chevron.trailingAnchor.constraint(equalTo: button.trailingAnchor, constant: -8),
            chevron.centerYAnchor.constraint(equalTo: button.centerYAnchor),
        ])
    }

    private func configureDriverTag(_ label: UILabel, text: String) {
        label.translatesAutoresizingMaskIntoConstraints = false
        label.text = " \(text) "
        label.font = DSTheme.monoFont(size: 10, weight: .semibold)
        label.textColor = DSTheme.textSecondary
        label.backgroundColor = DSTheme.bgSurface
        label.layer.cornerRadius = 4
        label.clipsToBounds = true
        label.setContentHuggingPriority(.required, for: .horizontal)
        label.setContentCompressionResistancePriority(.required, for: .horizontal)
    }

    private func configureDriverName(_ label: UILabel) {
        label.translatesAutoresizingMaskIntoConstraints = false
        label.text = "Не подключен"
        label.font = UIFont.systemFont(ofSize: 11, weight: .regular)
        label.textColor = DSTheme.textMuted
        label.lineBreakMode = .byTruncatingTail
        label.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
    }

    private func buildMatchPanel() {
        matchPanel.translatesAutoresizingMaskIntoConstraints = false
        workspaceContainer.addSubview(matchPanel)

        let headLabel = UILabel()
        headLabel.translatesAutoresizingMaskIntoConstraints = false
        headLabel.text = "Управление"
        headLabel.font = UIFont.systemFont(ofSize: 13, weight: .semibold)
        headLabel.textColor = DSTheme.textPrimary

        phaseBadge.translatesAutoresizingMaskIntoConstraints = false
        phaseBadge.text = " idle "
        phaseBadge.font = DSTheme.monoFont(size: 11, weight: .medium)
        phaseBadge.textColor = DSTheme.textSecondary
        phaseBadge.backgroundColor = DSTheme.bgInput
        phaseBadge.layer.cornerRadius = 4
        phaseBadge.layer.borderWidth = 1
        phaseBadge.layer.borderColor = DSTheme.hairline.cgColor
        phaseBadge.clipsToBounds = true

        cancelInitButton.translatesAutoresizingMaskIntoConstraints = false
        cancelInitButton.setTitle("Stop", for: .normal)
        cancelInitButton.setTitleColor(.white, for: .normal)
        cancelInitButton.titleLabel?.font = UIFont.systemFont(ofSize: 11, weight: .semibold)
        cancelInitButton.backgroundColor = DSTheme.stop
        cancelInitButton.layer.cornerRadius = 5
        cancelInitButton.contentEdgeInsets = UIEdgeInsets(top: 3, left: 10, bottom: 3, right: 10)
        cancelInitButton.isHidden = true

        buttonStage.translatesAutoresizingMaskIntoConstraints = false
        buttonStage.clipsToBounds = false

        masterButton.translatesAutoresizingMaskIntoConstraints = false
        masterButton.layer.borderWidth = 2
        masterButton.layer.borderColor = DSTheme.hairlineStrong.cgColor

        masterIconView.translatesAutoresizingMaskIntoConstraints = false
        masterIconView.contentMode = .scaleAspectFit
        masterIconView.tintColor = .white
        masterIconView.isUserInteractionEnabled = false

        masterTitleLabel.translatesAutoresizingMaskIntoConstraints = false
        masterTitleLabel.text = "INIT"
        masterTitleLabel.font = UIFont.systemFont(ofSize: 19, weight: .bold)
        masterTitleLabel.textColor = .white
        masterTitleLabel.textAlignment = .center
        masterTitleLabel.adjustsFontSizeToFitWidth = true
        masterTitleLabel.minimumScaleFactor = 0.7
        masterTitleLabel.isUserInteractionEnabled = false

        masterSubLabel.translatesAutoresizingMaskIntoConstraints = false
        masterSubLabel.text = "Выберите программу"
        masterSubLabel.font = UIFont.systemFont(ofSize: 11, weight: .regular)
        masterSubLabel.textColor = UIColor.white.withAlphaComponent(0.9)
        masterSubLabel.textAlignment = .center
        masterSubLabel.lineBreakMode = .byTruncatingMiddle
        masterSubLabel.isUserInteractionEnabled = false

        let btnStack = UIStackView(arrangedSubviews: [masterIconView, masterTitleLabel, masterSubLabel])
        btnStack.translatesAutoresizingMaskIntoConstraints = false
        btnStack.axis = .vertical
        btnStack.alignment = .center
        btnStack.spacing = 3
        btnStack.isUserInteractionEnabled = false
        masterButton.addSubview(btnStack)
        buttonStage.addSubview(masterButton)

        let footBorder = UIView()
        footBorder.translatesAutoresizingMaskIntoConstraints = false
        footBorder.backgroundColor = DSTheme.hairline

        targetProgramLabel.translatesAutoresizingMaskIntoConstraints = false
        targetProgramLabel.text = "Программа не выбрана"
        targetProgramLabel.font = UIFont.systemFont(ofSize: 11, weight: .regular)
        targetProgramLabel.textColor = DSTheme.textSecondary
        targetProgramLabel.lineBreakMode = .byTruncatingMiddle
        targetProgramLabel.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)

        metricsLabel.translatesAutoresizingMaskIntoConstraints = false
        metricsLabel.text = "2.5 см"
        metricsLabel.font = DSTheme.monoDigitsFont(size: 11, weight: .regular)
        metricsLabel.textColor = DSTheme.textMuted
        metricsLabel.setContentCompressionResistancePriority(.required, for: .horizontal)
        metricsLabel.setContentHuggingPriority(.required, for: .horizontal)

        [headLabel, phaseBadge, cancelInitButton, buttonStage, footBorder, targetProgramLabel, metricsLabel].forEach {
            matchPanel.addSubview($0)
        }

        masterWidthConstraint = masterButton.widthAnchor.constraint(equalToConstant: 140)
        masterHeightConstraint = masterButton.heightAnchor.constraint(equalToConstant: 140)

        NSLayoutConstraint.activate([
            headLabel.topAnchor.constraint(equalTo: matchPanel.topAnchor, constant: 10),
            headLabel.leadingAnchor.constraint(equalTo: matchPanel.leadingAnchor, constant: 10),

            cancelInitButton.centerYAnchor.constraint(equalTo: headLabel.centerYAnchor),
            cancelInitButton.trailingAnchor.constraint(equalTo: matchPanel.trailingAnchor, constant: -10),
            cancelInitButton.heightAnchor.constraint(equalToConstant: 22),

            phaseBadge.centerYAnchor.constraint(equalTo: headLabel.centerYAnchor),
            phaseBadge.trailingAnchor.constraint(equalTo: cancelInitButton.leadingAnchor, constant: -6),
            phaseBadge.heightAnchor.constraint(equalToConstant: 20),

            buttonStage.topAnchor.constraint(equalTo: headLabel.bottomAnchor, constant: 6),
            buttonStage.leadingAnchor.constraint(equalTo: matchPanel.leadingAnchor, constant: 10),
            buttonStage.trailingAnchor.constraint(equalTo: matchPanel.trailingAnchor, constant: -10),

            masterButton.centerXAnchor.constraint(equalTo: buttonStage.centerXAnchor),
            masterButton.centerYAnchor.constraint(equalTo: buttonStage.centerYAnchor),
            masterWidthConstraint,
            masterHeightConstraint,

            masterIconView.widthAnchor.constraint(equalToConstant: 22),
            masterIconView.heightAnchor.constraint(equalToConstant: 22),

            btnStack.centerYAnchor.constraint(equalTo: masterButton.centerYAnchor),
            btnStack.leadingAnchor.constraint(equalTo: masterButton.leadingAnchor, constant: 10),
            btnStack.trailingAnchor.constraint(equalTo: masterButton.trailingAnchor, constant: -10),

            footBorder.topAnchor.constraint(equalTo: buttonStage.bottomAnchor, constant: 6),
            footBorder.leadingAnchor.constraint(equalTo: matchPanel.leadingAnchor, constant: 10),
            footBorder.trailingAnchor.constraint(equalTo: matchPanel.trailingAnchor, constant: -10),
            footBorder.heightAnchor.constraint(equalToConstant: 1),

            targetProgramLabel.topAnchor.constraint(equalTo: footBorder.bottomAnchor, constant: 6),
            targetProgramLabel.leadingAnchor.constraint(equalTo: matchPanel.leadingAnchor, constant: 10),
            targetProgramLabel.bottomAnchor.constraint(equalTo: matchPanel.bottomAnchor, constant: -8),

            metricsLabel.centerYAnchor.constraint(equalTo: targetProgramLabel.centerYAnchor),
            metricsLabel.leadingAnchor.constraint(greaterThanOrEqualTo: targetProgramLabel.trailingAnchor, constant: 8),
            metricsLabel.trailingAnchor.constraint(equalTo: matchPanel.trailingAnchor, constant: -10),
        ])
    }

    private func buildLogsPanel() {
        logsPanel.translatesAutoresizingMaskIntoConstraints = false
        workspaceContainer.addSubview(logsPanel)

        let headTitle = UILabel()
        headTitle.translatesAutoresizingMaskIntoConstraints = false
        headTitle.text = "Логи"
        headTitle.font = UIFont.systemFont(ofSize: 13, weight: .semibold)
        headTitle.textColor = DSTheme.textPrimary

        autoscrollButton.isActiveState = true

        logsHeaderBorder.translatesAutoresizingMaskIntoConstraints = false
        logsHeaderBorder.backgroundColor = DSTheme.hairline

        logsTextView.translatesAutoresizingMaskIntoConstraints = false
        logsTextView.backgroundColor = DSTheme.bgVoid
        logsTextView.isEditable = false
        logsTextView.isSelectable = true
        logsTextView.indicatorStyle = .white
        logsTextView.textContainerInset = UIEdgeInsets(top: 8, left: 8, bottom: 8, right: 8)
        logsTextView.textContainer.lineFragmentPadding = 0
        logsTextView.layoutManager.allowsNonContiguousLayout = true

        [headTitle, autoscrollButton, clearLogsButton, logsHeaderBorder, logsTextView].forEach {
            logsPanel.addSubview($0)
        }

        NSLayoutConstraint.activate([
            headTitle.topAnchor.constraint(equalTo: logsPanel.topAnchor, constant: 10),
            headTitle.leadingAnchor.constraint(equalTo: logsPanel.leadingAnchor, constant: 12),

            clearLogsButton.centerYAnchor.constraint(equalTo: headTitle.centerYAnchor),
            clearLogsButton.trailingAnchor.constraint(equalTo: logsPanel.trailingAnchor, constant: -10),

            autoscrollButton.centerYAnchor.constraint(equalTo: headTitle.centerYAnchor),
            autoscrollButton.trailingAnchor.constraint(equalTo: clearLogsButton.leadingAnchor, constant: -6),

            logsHeaderBorder.topAnchor.constraint(equalTo: headTitle.bottomAnchor, constant: 9),
            logsHeaderBorder.leadingAnchor.constraint(equalTo: logsPanel.leadingAnchor),
            logsHeaderBorder.trailingAnchor.constraint(equalTo: logsPanel.trailingAnchor),
            logsHeaderBorder.heightAnchor.constraint(equalToConstant: 1),

            logsTextView.topAnchor.constraint(equalTo: logsHeaderBorder.bottomAnchor),
            logsTextView.leadingAnchor.constraint(equalTo: logsPanel.leadingAnchor),
            logsTextView.trailingAnchor.constraint(equalTo: logsPanel.trailingAnchor),
            logsTextView.bottomAnchor.constraint(equalTo: logsPanel.bottomAnchor),
        ])
    }

    private func buildStatusBar() {
        statusBarView.translatesAutoresizingMaskIntoConstraints = false
        statusBarView.backgroundColor = DSTheme.bgBase
        view.addSubview(statusBarView)

        let topBorder = UIView()
        topBorder.translatesAutoresizingMaskIntoConstraints = false
        topBorder.backgroundColor = DSTheme.hairline
        statusBarView.addSubview(topBorder)

        statusLeftLabel.translatesAutoresizingMaskIntoConstraints = false
        statusLeftLabel.text = "Готов к работе"
        statusLeftLabel.font = UIFont.systemFont(ofSize: 11)
        statusLeftLabel.textColor = DSTheme.textMuted
        statusLeftLabel.lineBreakMode = .byTruncatingTail
        statusLeftLabel.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)

        statusMetaLabel.translatesAutoresizingMaskIntoConstraints = false
        statusMetaLabel.text = "250 мс · WD 500 мс"
        statusMetaLabel.font = DSTheme.monoDigitsFont(size: 10, weight: .regular)
        statusMetaLabel.textColor = DSTheme.textMuted
        statusMetaLabel.setContentCompressionResistancePriority(.required, for: .horizontal)
        statusMetaLabel.setContentHuggingPriority(.required, for: .horizontal)

        statusBarView.addSubview(statusLeftLabel)
        statusBarView.addSubview(statusMetaLabel)

        NSLayoutConstraint.activate([
            topBorder.topAnchor.constraint(equalTo: statusBarView.topAnchor),
            topBorder.leadingAnchor.constraint(equalTo: statusBarView.leadingAnchor),
            topBorder.trailingAnchor.constraint(equalTo: statusBarView.trailingAnchor),
            topBorder.heightAnchor.constraint(equalToConstant: 1),

            statusLeftLabel.leadingAnchor.constraint(equalTo: statusBarView.leadingAnchor, constant: 10),
            statusLeftLabel.centerYAnchor.constraint(equalTo: statusBarView.centerYAnchor),

            statusMetaLabel.leadingAnchor.constraint(greaterThanOrEqualTo: statusLeftLabel.trailingAnchor, constant: 8),
            statusMetaLabel.trailingAnchor.constraint(equalTo: statusBarView.trailingAnchor, constant: -10),
            statusMetaLabel.centerYAnchor.constraint(equalTo: statusBarView.centerYAnchor),
        ])
    }

    private func buildAdaptiveLayouts() {
        let safe = view.safeAreaLayoutGuide

        // Common outer shell constraints
        NSLayoutConstraint.activate([
            topBarView.topAnchor.constraint(equalTo: safe.topAnchor),
            topBarView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            topBarView.trailingAnchor.constraint(equalTo: view.trailingAnchor),

            topBarBorder.leadingAnchor.constraint(equalTo: topBarView.leadingAnchor),
            topBarBorder.trailingAnchor.constraint(equalTo: topBarView.trailingAnchor),
            topBarBorder.bottomAnchor.constraint(equalTo: topBarView.bottomAnchor),
            topBarBorder.heightAnchor.constraint(equalToConstant: 1),

            workspaceContainer.topAnchor.constraint(equalTo: topBarView.bottomAnchor, constant: 8),
            workspaceContainer.leadingAnchor.constraint(equalTo: safe.leadingAnchor, constant: 8),
            workspaceContainer.trailingAnchor.constraint(equalTo: safe.trailingAnchor, constant: -8),
            workspaceContainer.bottomAnchor.constraint(equalTo: statusBarView.topAnchor, constant: -8),

            statusBarView.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            statusBarView.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            statusBarView.bottomAnchor.constraint(equalTo: safe.bottomAnchor),
            statusBarView.heightAnchor.constraint(equalToConstant: 24),
        ])

        // Portrait Constraints (414 x 736)
        portraitConstraints = [
            // Top bar row 1
            brandIcon.topAnchor.constraint(equalTo: topBarView.topAnchor, constant: 8),
            brandIcon.leadingAnchor.constraint(equalTo: safe.leadingAnchor, constant: 10),
            brandIcon.widthAnchor.constraint(equalToConstant: 18),
            brandIcon.heightAnchor.constraint(equalToConstant: 18),

            brandLabel.centerYAnchor.constraint(equalTo: brandIcon.centerYAnchor),
            brandLabel.leadingAnchor.constraint(equalTo: brandIcon.trailingAnchor, constant: 6),

            configButton.centerYAnchor.constraint(equalTo: brandIcon.centerYAnchor),
            configButton.trailingAnchor.constraint(equalTo: safe.trailingAnchor, constant: -10),

            bluetoothButton.centerYAnchor.constraint(equalTo: brandIcon.centerYAnchor),
            bluetoothButton.trailingAnchor.constraint(equalTo: configButton.leadingAnchor, constant: -6),

            refreshButton.centerYAnchor.constraint(equalTo: brandIcon.centerYAnchor),
            refreshButton.trailingAnchor.constraint(equalTo: bluetoothButton.leadingAnchor, constant: -6),

            timerPill.centerYAnchor.constraint(equalTo: brandIcon.centerYAnchor),
            timerPill.trailingAnchor.constraint(equalTo: refreshButton.leadingAnchor, constant: -6),
            timerPill.leadingAnchor.constraint(greaterThanOrEqualTo: brandLabel.trailingAnchor, constant: 6),

            // Top bar row 2 (chips)
            wifiChip.topAnchor.constraint(equalTo: timerPill.bottomAnchor, constant: 6),
            wifiChip.leadingAnchor.constraint(equalTo: safe.leadingAnchor, constant: 10),
            wifiChip.bottomAnchor.constraint(equalTo: topBarView.bottomAnchor, constant: -8),

            robotChip.topAnchor.constraint(equalTo: wifiChip.topAnchor),
            robotChip.leadingAnchor.constraint(equalTo: wifiChip.trailingAnchor, constant: 6),
            robotChip.trailingAnchor.constraint(equalTo: safe.trailingAnchor, constant: -10),
            robotChip.widthAnchor.constraint(equalTo: wifiChip.widthAnchor, multiplier: 1.2),

            // Vertical stack inside workspace
            programsPanel.topAnchor.constraint(equalTo: workspaceContainer.topAnchor),
            programsPanel.leadingAnchor.constraint(equalTo: workspaceContainer.leadingAnchor),
            programsPanel.trailingAnchor.constraint(equalTo: workspaceContainer.trailingAnchor),

            matchPanel.topAnchor.constraint(equalTo: programsPanel.bottomAnchor, constant: 8),
            matchPanel.leadingAnchor.constraint(equalTo: workspaceContainer.leadingAnchor),
            matchPanel.trailingAnchor.constraint(equalTo: workspaceContainer.trailingAnchor),
            matchPanel.heightAnchor.constraint(equalToConstant: 214),

            logsPanel.topAnchor.constraint(equalTo: matchPanel.bottomAnchor, constant: 8),
            logsPanel.leadingAnchor.constraint(equalTo: workspaceContainer.leadingAnchor),
            logsPanel.trailingAnchor.constraint(equalTo: workspaceContainer.trailingAnchor),
            logsPanel.bottomAnchor.constraint(equalTo: workspaceContainer.bottomAnchor),
        ]

        // Landscape Constraints (736 x 414)
        landscapeConstraints = [
            // Single-row compact top bar
            brandIcon.leadingAnchor.constraint(equalTo: safe.leadingAnchor, constant: 10),
            brandIcon.centerYAnchor.constraint(equalTo: topBarView.centerYAnchor),
            brandIcon.widthAnchor.constraint(equalToConstant: 18),
            brandIcon.heightAnchor.constraint(equalToConstant: 18),

            wifiChip.leadingAnchor.constraint(equalTo: brandIcon.trailingAnchor, constant: 8),
            wifiChip.centerYAnchor.constraint(equalTo: topBarView.centerYAnchor),
            wifiChip.topAnchor.constraint(equalTo: topBarView.topAnchor, constant: 7),
            wifiChip.bottomAnchor.constraint(equalTo: topBarView.bottomAnchor, constant: -7),

            robotChip.leadingAnchor.constraint(equalTo: wifiChip.trailingAnchor, constant: 6),
            robotChip.centerYAnchor.constraint(equalTo: topBarView.centerYAnchor),
            robotChip.widthAnchor.constraint(equalTo: wifiChip.widthAnchor, multiplier: 1.35),

            configButton.trailingAnchor.constraint(equalTo: safe.trailingAnchor, constant: -10),
            configButton.centerYAnchor.constraint(equalTo: topBarView.centerYAnchor),

            bluetoothButton.trailingAnchor.constraint(equalTo: configButton.leadingAnchor, constant: -6),
            bluetoothButton.centerYAnchor.constraint(equalTo: topBarView.centerYAnchor),

            refreshButton.trailingAnchor.constraint(equalTo: bluetoothButton.leadingAnchor, constant: -6),
            refreshButton.centerYAnchor.constraint(equalTo: topBarView.centerYAnchor),

            timerPill.trailingAnchor.constraint(equalTo: refreshButton.leadingAnchor, constant: -6),
            timerPill.centerYAnchor.constraint(equalTo: topBarView.centerYAnchor),
            timerPill.leadingAnchor.constraint(greaterThanOrEqualTo: robotChip.trailingAnchor, constant: 8),

            // 2-column workspace
            programsPanel.topAnchor.constraint(equalTo: workspaceContainer.topAnchor),
            programsPanel.leadingAnchor.constraint(equalTo: workspaceContainer.leadingAnchor),
            programsPanel.widthAnchor.constraint(equalToConstant: 304),

            matchPanel.topAnchor.constraint(equalTo: programsPanel.bottomAnchor, constant: 8),
            matchPanel.leadingAnchor.constraint(equalTo: workspaceContainer.leadingAnchor),
            matchPanel.widthAnchor.constraint(equalToConstant: 304),
            matchPanel.bottomAnchor.constraint(equalTo: workspaceContainer.bottomAnchor),

            logsPanel.topAnchor.constraint(equalTo: workspaceContainer.topAnchor),
            logsPanel.leadingAnchor.constraint(equalTo: programsPanel.trailingAnchor, constant: 8),
            logsPanel.trailingAnchor.constraint(equalTo: workspaceContainer.trailingAnchor),
            logsPanel.bottomAnchor.constraint(equalTo: workspaceContainer.bottomAnchor),
        ]
    }

    private func applyOrientationLayout(isLandscape: Bool) {
        activeIsLandscape = isLandscape
        brandLabel.isHidden = isLandscape
        if isLandscape {
            NSLayoutConstraint.deactivate(portraitConstraints)
            NSLayoutConstraint.activate(landscapeConstraints)
        } else {
            NSLayoutConstraint.deactivate(landscapeConstraints)
            NSLayoutConstraint.activate(portraitConstraints)
        }
        setNeedsStatusBarAppearanceUpdate()
    }

    // MARK: - Physical 2.5 cm Button Geometry

    private func recalcButtonGeometry() {
        let cfg = ConfigStore.shared.snapshot()
        let diagIn = cfg.screenDiagonalInch > 0 ? cfg.screenDiagonalInch : 5.5
        let sizeCm = cfg.buttonSizeCm > 0 ? cfg.buttonSizeCm : 2.5
        let scaleOverride = cfg.buttonScaleOverride > 0 ? cfg.buttonScaleOverride : 1.0

        let refW = max(view.bounds.width, 320)
        let refH = max(view.bounds.height, 320)
        let diagPt = hypot(refW, refH)
        let diagCm = diagIn * 2.54
        let ptPerCm = diagPt / diagCm
        let rawPt = round(ptPerCm * sizeCm * scaleOverride)

        let stageW = buttonStage.bounds.width > 20 ? buttonStage.bounds.width : 180
        let stageH = buttonStage.bounds.height > 20 ? buttonStage.bounds.height : 140
        let maxFit = max(76, floor(min(stageW, stageH) - 4))
        let appliedPt = max(72, min(rawPt, maxFit))

        if abs(masterWidthConstraint.constant - appliedPt) > 0.5 {
            masterWidthConstraint.constant = appliedPt
            masterHeightConstraint.constant = appliedPt
            masterButton.layer.cornerRadius = appliedPt / 2.0
        }
        metricsLabel.text = "\(sizeCm) см (\(Int(appliedPt)) pt)"
    }

    // MARK: - Actions & Observers

    private func registerObservers() {
        NotificationCenter.default.addObserver(self, selector: #selector(onRobotStatusChanged), name: RobotClient.statusDidChangeNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(onWifiStatusChanged), name: WifiManager.statusDidChangeNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(onLogsAppended(_:)), name: RobotClient.logsDidAppendNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(onLogsCleared), name: RobotClient.logsDidClearNotification, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(onConfigChanged), name: ConfigStore.didChangeNotification, object: nil)
    }

    private func bindActions() {
        masterButton.addTarget(self, action: #selector(masterButtonTapped), for: .touchUpInside)
        cancelInitButton.addTarget(self, action: #selector(cancelInitTapped), for: .touchUpInside)
        periodSegmented.addTarget(self, action: #selector(periodChanged), for: .valueChanged)
        autoSelectButton.addTarget(self, action: #selector(selectAutoTapped), for: .touchUpInside)
        teleopSelectButton.addTarget(self, action: #selector(selectTeleopTapped), for: .touchUpInside)

        refreshButton.addTarget(self, action: #selector(refreshProgramsTapped), for: .touchUpInside)
        bluetoothButton.addTarget(self, action: #selector(openBluetoothTapped), for: .touchUpInside)
        configButton.addTarget(self, action: #selector(openConfigTapped), for: .touchUpInside)

        autoscrollButton.addTarget(self, action: #selector(toggleAutoscrollTapped), for: .touchUpInside)
        clearLogsButton.addTarget(self, action: #selector(clearLogsTapped), for: .touchUpInside)
    }

    @objc private func onRobotStatusChanged() { renderRobotStatus() }
    @objc private func onWifiStatusChanged() { renderWifiStatus() }
    @objc private func onConfigChanged() {
        recalcButtonGeometry()
        setNeedsStatusBarAppearanceUpdate()
    }

    @objc private func onLogsAppended(_ note: Notification) {
        guard let entries = note.userInfo?["entries"] as? [LogEntry] else { return }
        appendLogEntries(entries)
    }

    @objc private func onLogsCleared() {
        logsTextView.textStorage.setAttributedString(NSAttributedString())
        logLineCount = 0
    }

    @objc private func periodChanged() {
        guard robotState == "IDLE" else {
            periodSegmented.selectedSegmentIndex = (activePeriod == "auto") ? 0 : 1
            return
        }
        activePeriod = (periodSegmented.selectedSegmentIndex == 0) ? "auto" : "teleop"
        renderControlState()
    }

    @objc private func selectAutoTapped() {
        guard robotState == "IDLE" else { return }
        presentProgramPicker(title: "Выберите Автоном", primary: autoPrograms, extra: [], current: selectedAuto) { [weak self] chosen in
            guard let self = self else { return }
            self.selectedAuto = chosen
            self.autoSelectButton.setTitle(chosen, for: .normal)
            if chosen != MainViewController.noneValue {
                self.activePeriod = "auto"
            }
            self.syncActivePeriodFallback()
            self.renderControlState()
        }
    }

    @objc private func selectTeleopTapped() {
        guard robotState == "IDLE" else { return }
        presentProgramPicker(title: "Выберите Ручной", primary: teleopPrograms, extra: otherPrograms, current: selectedTeleop) { [weak self] chosen in
            guard let self = self else { return }
            self.selectedTeleop = chosen
            self.teleopSelectButton.setTitle(chosen, for: .normal)
            if self.selectedAuto == MainViewController.noneValue && chosen != MainViewController.noneValue {
                self.activePeriod = "teleop"
            }
            self.syncActivePeriodFallback()
            self.renderControlState()
        }
    }

    private func presentProgramPicker(
        title: String,
        primary: [String],
        extra: [String],
        current: String,
        onSelect: @escaping (String) -> Void
    ) {
        let sheet = UIAlertController(title: title, message: nil, preferredStyle: .actionSheet)
        let noneTitle = (current == MainViewController.noneValue) ? "✓ \(MainViewController.noneValue)" : MainViewController.noneValue
        sheet.addAction(UIAlertAction(title: noneTitle, style: .default) { _ in
            onSelect(MainViewController.noneValue)
        })

        for item in primary {
            let label = (item == current) ? "✓ \(item)" : item
            sheet.addAction(UIAlertAction(title: label, style: .default) { _ in
                onSelect(item)
            })
        }
        for item in extra {
            let label = (item == current) ? "✓ \(item) (прочее)" : "\(item) (прочее)"
            sheet.addAction(UIAlertAction(title: label, style: .default) { _ in
                onSelect(item)
            })
        }
        sheet.addAction(UIAlertAction(title: "Отмена", style: .cancel))

        if let pop = sheet.popoverPresentationController {
            pop.sourceView = view
            pop.sourceRect = CGRect(x: view.bounds.midX, y: view.bounds.midY, width: 1, height: 1)
        }
        present(sheet, animated: true)
    }

    @objc private func refreshProgramsTapped() {
        loadPrograms()
    }

    @objc private func openBluetoothTapped() {
        let vc = BluetoothViewController()
        vc.modalPresentationStyle = .overFullScreen
        vc.modalTransitionStyle = .crossDissolve
        present(vc, animated: true)
    }

    @objc private func openConfigTapped() {
        let vc = ConfigEditorViewController()
        vc.modalPresentationStyle = .overFullScreen
        vc.modalTransitionStyle = .crossDissolve
        vc.onSaved = { [weak self] _ in
            self?.programsLoaded = false
            self?.statusLeftLabel.text = "Конфигурация сохранена и применена"
            self?.recalcButtonGeometry()
        }
        vc.onStatusMessage = { [weak self] msg in
            self?.statusLeftLabel.text = msg
        }
        present(vc, animated: true)
    }

    @objc private func toggleAutoscrollTapped() {
        autoscroll.toggle()
        autoscrollButton.isActiveState = autoscroll
        if autoscroll {
            scrollLogsToBottom()
        }
    }

    @objc private func clearLogsTapped() {
        RobotClient.shared.clearLogs()
    }

    @objc private func cancelInitTapped() {
        performStop()
    }

    @objc private func masterButtonTapped() {
        guard !busy, connected else { return }
        busy = true
        renderControlState()

        if robotState == "IDLE" {
            let prog = getSelectedProgram()
            guard !prog.isEmpty else {
                busy = false
                renderControlState()
                return
            }
            RobotClient.shared.initProgram(prog) { [weak self] ok, resp in
                guard let self = self else { return }
                self.busy = false
                if ok {
                    self.robotState = "INITIALIZED"
                    self.robotProgram = prog
                    self.lastRobotState = "INITIALIZED"
                    self.statusLeftLabel.text = "Инициализация выполнена: \(prog)"
                } else {
                    self.statusLeftLabel.text = resp.isEmpty ? "Ошибка INIT" : resp
                }
                self.renderControlState()
            }
        } else if robotState == "INITIALIZED" {
            RobotClient.shared.startGo { [weak self] ok, resp in
                guard let self = self else { return }
                self.busy = false
                if ok {
                    self.robotState = "RUNNING"
                    self.lastRobotState = "RUNNING"
                    let dur = (self.activePeriod == "auto") ? 30 : 120
                    let lbl = (self.activePeriod == "auto") ? "Автоном" : "Ручной"
                    self.startTimer(seconds: dur, label: lbl)
                    self.statusLeftLabel.text = "Выполняется go(): \(self.robotProgram)"
                } else {
                    self.statusLeftLabel.text = resp.isEmpty ? "Ошибка GO" : resp
                }
                self.renderControlState()
            }
        } else {
            performStop()
        }
    }

    private func performStop() {
        let finishedAuto = (activePeriod == "auto")
        busy = true
        renderControlState()

        RobotClient.shared.sendStop { [weak self] _, resp in
            guard let self = self else { return }
            self.stopTimer(resetText: true)
            self.robotState = "IDLE"
            self.robotProgram = ""
            self.lastRobotState = "IDLE"
            self.statusLeftLabel.text = resp.isEmpty ? "Остановлено" : resp

            if finishedAuto && self.selectedTeleop != MainViewController.noneValue {
                self.activePeriod = "teleop"
                self.periodSegmented.selectedSegmentIndex = 1
                if ConfigStore.shared.snapshot().autoInitTeleopAfterAuto {
                    let teleop = self.selectedTeleop
                    RobotClient.shared.initProgram(teleop) { [weak self] ok, _ in
                        guard let self = self else { return }
                        if ok {
                            self.robotState = "INITIALIZED"
                            self.robotProgram = teleop
                            self.lastRobotState = "INITIALIZED"
                        }
                        self.busy = false
                        self.renderControlState()
                    }
                    return
                }
            }
            self.busy = false
            self.renderControlState()
        }
    }

    // MARK: - State Rendering

    private func getSelectedProgram() -> String {
        let val = (activePeriod == "auto") ? selectedAuto : selectedTeleop
        return (val != MainViewController.noneValue) ? val : ""
    }

    private func syncActivePeriodFallback() {
        let hasAuto = (selectedAuto != MainViewController.noneValue)
        let hasTeleop = (selectedTeleop != MainViewController.noneValue)

        if activePeriod == "auto" && !hasAuto && hasTeleop {
            activePeriod = "teleop"
        } else if activePeriod == "teleop" && !hasTeleop && hasAuto {
            activePeriod = "auto"
        }
        periodSegmented.selectedSegmentIndex = (activePeriod == "auto") ? 0 : 1
    }

    private func loadPrograms() {
        RobotClient.shared.fetchPrograms { [weak self] result in
            guard let self = self else { return }
            switch result {
            case .success(let list):
                self.autoPrograms = list.auto
                self.teleopPrograms = list.teleop
                self.otherPrograms = list.other

                if !list.auto.contains(self.selectedAuto) {
                    self.selectedAuto = MainViewController.noneValue
                }
                let allTeleop = list.teleop + list.other
                if !allTeleop.contains(self.selectedTeleop) {
                    self.selectedTeleop = MainViewController.noneValue
                }
                self.autoSelectButton.setTitle(self.selectedAuto, for: .normal)
                self.teleopSelectButton.setTitle(self.selectedTeleop, for: .normal)

                self.programsLoaded = true
                self.syncActivePeriodFallback()
                self.renderControlState()
                self.statusLeftLabel.text = "Список программ обновлён с робота"
            case .failure(let err):
                self.statusLeftLabel.text = err.localizedDescription
            }
        }
    }

    private func renderWifiStatus() {
        let wf = WifiManager.shared.snapshot()
        switch wf.state {
        case .connected:
            let label = !wf.currentSsid.isEmpty ? wf.currentSsid : (!wf.localIp.isEmpty ? "Wi-Fi \(wf.localIp)" : "Wi-Fi")
            wifiChip.update(dotColor: DSTheme.ok, text: label, textColor: DSTheme.textPrimary)
        case .connecting:
            let label = !wf.targetSsid.isEmpty ? "Wi-Fi: \(wf.targetSsid)..." : "Wi-Fi..."
            wifiChip.update(dotColor: DSTheme.warn, text: label, textColor: DSTheme.textSecondary)
        case .error:
            wifiChip.update(dotColor: DSTheme.err, text: "Wi-Fi ошибка", textColor: DSTheme.textSecondary)
        case .idle:
            wifiChip.update(dotColor: DSTheme.textMuted, text: "Wi-Fi не задан", textColor: DSTheme.textSecondary)
        }
    }

    private func renderRobotStatus() {
        let rb = RobotClient.shared.statusSnapshot()
        let wasConnected = connected
        connected = rb.connected

        if connected {
            robotChip.update(dotColor: DSTheme.ok, text: rb.robotIp, textColor: DSTheme.textPrimary, monoText: "\(rb.pingMs) мс")
            if !wasConnected && !programsLoaded {
                loadPrograms()
            }
        } else {
            robotChip.update(dotColor: DSTheme.err, text: "Нет (\(rb.robotIp))", textColor: DSTheme.textSecondary, monoText: "-- мс")
        }

        if !busy {
            let prevSt = lastRobotState
            robotState = rb.robotState
            robotProgram = rb.robotProgram
            if prevSt == "RUNNING" && robotState == "IDLE" {
                stopTimer(resetText: true)
                if activePeriod == "auto" && selectedTeleop != MainViewController.noneValue {
                    activePeriod = "teleop"
                    periodSegmented.selectedSegmentIndex = 1
                }
            }
            lastRobotState = robotState
        }

        d1Label.text = rb.driver1.isEmpty ? "Не подключен" : rb.driver1
        d1Label.textColor = rb.driver1.isEmpty ? DSTheme.textMuted : DSTheme.ok
        d2Label.text = rb.driver2.isEmpty ? "Не подключен" : rb.driver2
        d2Label.textColor = rb.driver2.isEmpty ? DSTheme.textMuted : DSTheme.ok

        renderControlState()
    }

    private func renderControlState() {
        let selectedProg = getSelectedProgram()
        let activeProg = robotProgram.isEmpty ? selectedProg : robotProgram
        let locked = (robotState != "IDLE")

        autoSelectButton.isEnabled = !locked
        teleopSelectButton.isEnabled = !locked
        periodSegmented.isEnabled = !locked

        phaseBadge.text = " \(robotState.lowercased()) "
        cancelInitButton.isHidden = (robotState != "INITIALIZED")

        let iconCfg = UIImage.SymbolConfiguration(pointSize: 20, weight: .semibold)
        if robotState == "IDLE" {
            masterTitleLabel.text = "INIT"
            masterIconView.image = UIImage(systemName: "gearshape.fill", withConfiguration: iconCfg)
            if !connected {
                masterButton.isEnabled = false
                masterButton.backgroundColor = DSTheme.bgRaised
                masterButton.layer.borderColor = DSTheme.hairline.cgColor
                masterTitleLabel.textColor = DSTheme.textMuted
                masterSubLabel.textColor = DSTheme.textMuted
                masterIconView.tintColor = DSTheme.textMuted
                masterSubLabel.text = "Нет связи с роботом"
            } else if selectedProg.isEmpty {
                masterButton.isEnabled = false
                masterButton.backgroundColor = DSTheme.bgRaised
                masterButton.layer.borderColor = DSTheme.hairline.cgColor
                masterTitleLabel.textColor = DSTheme.textMuted
                masterSubLabel.textColor = DSTheme.textMuted
                masterIconView.tintColor = DSTheme.textMuted
                masterSubLabel.text = "Выберите программу"
            } else {
                masterButton.isEnabled = !busy
                masterButton.backgroundColor = DSTheme.accent
                masterButton.layer.borderColor = UIColor.white.withAlphaComponent(0.25).cgColor
                masterTitleLabel.textColor = .white
                masterSubLabel.textColor = UIColor.white.withAlphaComponent(0.9)
                masterIconView.tintColor = .white
                masterSubLabel.text = selectedProg
            }
            targetProgramLabel.text = selectedProg.isEmpty ? "Программа не выбрана" : selectedProg
        } else if robotState == "INITIALIZED" {
            masterButton.isEnabled = connected && !busy
            masterButton.backgroundColor = masterButton.isEnabled ? DSTheme.go : DSTheme.bgRaised
            masterButton.layer.borderColor = UIColor.white.withAlphaComponent(0.28).cgColor
            masterTitleLabel.textColor = .white
            masterSubLabel.textColor = UIColor.white.withAlphaComponent(0.9)
            masterIconView.tintColor = .white
            masterIconView.image = UIImage(systemName: "play.fill", withConfiguration: iconCfg)
            masterTitleLabel.text = "GO"
            masterSubLabel.text = activeProg.isEmpty ? "Запустить go()" : "Запуск \(activeProg)"
            targetProgramLabel.text = activeProg.isEmpty ? "Инициализировано" : activeProg
        } else {
            masterButton.isEnabled = connected && !busy
            masterButton.backgroundColor = masterButton.isEnabled ? DSTheme.stop : DSTheme.bgRaised
            masterButton.layer.borderColor = UIColor.white.withAlphaComponent(0.28).cgColor
            masterTitleLabel.textColor = .white
            masterSubLabel.textColor = UIColor.white.withAlphaComponent(0.9)
            masterIconView.tintColor = .white
            masterIconView.image = UIImage(systemName: "stop.fill", withConfiguration: iconCfg)
            masterTitleLabel.text = "STOP"
            masterSubLabel.text = activeProg.isEmpty ? "Остановить программу" : activeProg
            targetProgramLabel.text = activeProg.isEmpty ? "Выполняется" : activeProg
        }
    }

    // MARK: - Timer

    private func formatTime(_ sec: Int) -> String {
        let m = sec / 60
        let s = sec % 60
        return String(format: "%02d:%02d", m, s)
    }

    private func startTimer(seconds: Int, label: String) {
        stopTimer(resetText: false)
        timerSeconds = seconds
        timerPeriodLabel.text = label
        timerValueLabel.text = formatTime(timerSeconds)

        countdownTimer = Timer.scheduledTimer(withTimeInterval: 1.0, repeats: true) { [weak self] _ in
            guard let self = self else { return }
            if self.timerSeconds > 0 {
                self.timerSeconds -= 1
                self.timerValueLabel.text = self.formatTime(self.timerSeconds)
            } else {
                self.stopTimer(resetText: false)
                self.timerPeriodLabel.text = "Время вышло"
            }
        }
    }

    private func stopTimer(resetText: Bool) {
        countdownTimer?.invalidate()
        countdownTimer = nil
        if resetText {
            timerPeriodLabel.text = "Ожидание"
            timerValueLabel.text = "00:00"
        }
    }

    // MARK: - Logs Rendering

    private func loadExistingLogs() {
        let existing = RobotClient.shared.allLogsSnapshot()
        if !existing.isEmpty {
            appendLogEntries(existing)
        }
    }

    private func appendLogEntries(_ entries: [LogEntry]) {
        let attrBatch = NSMutableAttributedString()
        let font = DSTheme.monoFont(size: 11)
        let para = NSMutableParagraphStyle()
        para.lineSpacing = 2

        for entry in entries {
            let lineColor: UIColor
            if entry.text.contains("[WATCHDOG]") || entry.text.contains("[Ошибка]") || entry.text.contains("Error") || entry.text.contains("Traceback") {
                lineColor = DSTheme.err
            } else if entry.text.contains("[OK]") || entry.text.contains("Started") || entry.text.contains("Initialized") {
                lineColor = DSTheme.ok
            } else if entry.text.hasPrefix("[DS]") || entry.text.hasPrefix("[Hub]") || entry.text.hasPrefix("===") {
                lineColor = DSTheme.textPrimary
            } else {
                lineColor = DSTheme.textSecondary
            }

            let timePart = NSAttributedString(
                string: "[\(entry.timestamp)] ",
                attributes: [.font: font, .foregroundColor: DSTheme.textMuted, .paragraphStyle: para]
            )
            let bodyPart = NSAttributedString(
                string: "\(entry.text)\n",
                attributes: [.font: font, .foregroundColor: lineColor, .paragraphStyle: para]
            )
            attrBatch.append(timePart)
            attrBatch.append(bodyPart)
            logLineCount += 1
        }

        let storage = logsTextView.textStorage
        storage.beginEditing()
        storage.append(attrBatch)
        if logLineCount > 1500 {
            let str = storage.string as NSString
            var linesToDrop = logLineCount - 1500
            var cutIdx = 0
            while linesToDrop > 0 && cutIdx < str.length {
                let r = str.range(of: "\n", range: NSRange(location: cutIdx, length: str.length - cutIdx))
                if r.location == NSNotFound { break }
                cutIdx = r.location + 1
                linesToDrop -= 1
            }
            if cutIdx > 0 {
                storage.deleteCharacters(in: NSRange(location: 0, length: cutIdx))
                logLineCount = 1500
            }
        }
        storage.endEditing()

        if autoscroll {
            scrollLogsToBottom()
        }
    }

    private func scrollLogsToBottom() {
        let len = logsTextView.textStorage.length
        if len > 0 {
            logsTextView.scrollRangeToVisible(NSRange(location: len - 1, length: 1))
        }
    }
}
