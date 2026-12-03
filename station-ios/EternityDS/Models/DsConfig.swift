import Foundation

struct DsConfig: Codable, Equatable {
    var wifiSsid: String
    var wifiPassword: String
    var autoConnectWifi: Bool
    var robotIp: String
    var robotPort: UInt16
    var cameraUrl: String
    var heartbeatIntervalMs: UInt64
    var screenDiagonalInch: Double
    var buttonSizeCm: Double
    var buttonScaleOverride: Double
    var fullscreen: Bool
    var autoInitTeleopAfterAuto: Bool

    enum CodingKeys: String, CodingKey {
        case wifiSsid = "wifi_ssid"
        case wifiPassword = "wifi_password"
        case autoConnectWifi = "auto_connect_wifi"
        case robotIp = "robot_ip"
        case robotPort = "robot_port"
        case cameraUrl = "camera_url"
        case heartbeatIntervalMs = "heartbeat_interval_ms"
        case screenDiagonalInch = "screen_diagonal_inch"
        case buttonSizeCm = "button_size_cm"
        case buttonScaleOverride = "button_scale_override"
        case fullscreen = "fullscreen"
        case autoInitTeleopAfterAuto = "auto_init_teleop_after_auto"
    }

    static var defaultConfig: DsConfig {
        DsConfig(
            wifiSsid: "",
            wifiPassword: "",
            autoConnectWifi: true,
            robotIp: "10.42.0.1",
            robotPort: 65432,
            cameraUrl: "",
            heartbeatIntervalMs: 250,
            screenDiagonalInch: 5.5,
            buttonSizeCm: 2.5,
            buttonScaleOverride: 1.0,
            fullscreen: true,
            autoInitTeleopAfterAuto: false
        )
    }

    init(
        wifiSsid: String,
        wifiPassword: String,
        autoConnectWifi: Bool,
        robotIp: String,
        robotPort: UInt16,
        cameraUrl: String,
        heartbeatIntervalMs: UInt64,
        screenDiagonalInch: Double,
        buttonSizeCm: Double,
        buttonScaleOverride: Double,
        fullscreen: Bool,
        autoInitTeleopAfterAuto: Bool
    ) {
        self.wifiSsid = wifiSsid
        self.wifiPassword = wifiPassword
        self.autoConnectWifi = autoConnectWifi
        self.robotIp = robotIp
        self.robotPort = robotPort
        self.cameraUrl = cameraUrl
        self.heartbeatIntervalMs = heartbeatIntervalMs
        self.screenDiagonalInch = screenDiagonalInch
        self.buttonSizeCm = buttonSizeCm
        self.buttonScaleOverride = buttonScaleOverride
        self.fullscreen = fullscreen
        self.autoInitTeleopAfterAuto = autoInitTeleopAfterAuto
    }

    init(from decoder: Decoder) throws {
        let def = DsConfig.defaultConfig
        let c = try decoder.container(keyedBy: CodingKeys.self)
        self.wifiSsid = try c.decodeIfPresent(String.self, forKey: .wifiSsid) ?? def.wifiSsid
        self.wifiPassword = try c.decodeIfPresent(String.self, forKey: .wifiPassword) ?? def.wifiPassword
        self.autoConnectWifi = try c.decodeIfPresent(Bool.self, forKey: .autoConnectWifi) ?? def.autoConnectWifi
        self.robotIp = try c.decodeIfPresent(String.self, forKey: .robotIp) ?? def.robotIp
        self.robotPort = try c.decodeIfPresent(UInt16.self, forKey: .robotPort) ?? def.robotPort
        self.cameraUrl = try c.decodeIfPresent(String.self, forKey: .cameraUrl) ?? def.cameraUrl
        self.heartbeatIntervalMs = try c.decodeIfPresent(UInt64.self, forKey: .heartbeatIntervalMs) ?? def.heartbeatIntervalMs
        self.screenDiagonalInch = try c.decodeIfPresent(Double.self, forKey: .screenDiagonalInch) ?? def.screenDiagonalInch
        self.buttonSizeCm = try c.decodeIfPresent(Double.self, forKey: .buttonSizeCm) ?? def.buttonSizeCm
        self.buttonScaleOverride = try c.decodeIfPresent(Double.self, forKey: .buttonScaleOverride) ?? def.buttonScaleOverride
        self.fullscreen = try c.decodeIfPresent(Bool.self, forKey: .fullscreen) ?? def.fullscreen
        self.autoInitTeleopAfterAuto = try c.decodeIfPresent(Bool.self, forKey: .autoInitTeleopAfterAuto) ?? def.autoInitTeleopAfterAuto
    }

    mutating func validate() throws {
        robotIp = robotIp.trimmingCharacters(in: .whitespacesAndNewlines)
        if robotIp.isEmpty {
            throw ConfigError.validation("Поле robot_ip не может быть пустым")
        }
        if robotPort == 0 {
            throw ConfigError.validation("Поле robot_port должно быть в диапазоне 1..65535")
        }
        if !(50...450).contains(heartbeatIntervalMs) {
            throw ConfigError.validation("heartbeat_interval_ms должен быть от 50 до 450 мс (watchdog робота 500 мс)")
        }
        if !screenDiagonalInch.isFinite || screenDiagonalInch < 2.0 || screenDiagonalInch > 40.0 {
            throw ConfigError.validation("screen_diagonal_inch должен быть от 2.0 до 40.0 дюймов")
        }
        if !buttonSizeCm.isFinite || buttonSizeCm < 1.0 || buttonSizeCm > 8.0 {
            throw ConfigError.validation("button_size_cm должен быть от 1.0 до 8.0 см")
        }
        if !buttonScaleOverride.isFinite || buttonScaleOverride < 0.3 || buttonScaleOverride > 3.0 {
            throw ConfigError.validation("button_scale_override должен быть от 0.3 до 3.0")
        }
        if cameraUrl.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            cameraUrl = "http://\(robotIp):8080/?action=stream"
        }
    }

    func toPrettyJson() throws -> String {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
        let data = try encoder.encode(self)
        guard let str = String(data: data, encoding: .utf8) else {
            throw ConfigError.validation("Ошибка кодирования JSON")
        }
        return str
    }
}

enum ConfigError: LocalizedError {
    case validation(String)

    var errorDescription: String? {
        switch self {
        case .validation(let msg): return msg
        }
    }
}

final class ConfigStore {
    static let shared = ConfigStore()
    static let didChangeNotification = Notification.Name("ConfigStoreDidChange")

    private let lock = NSLock()
    private(set) var current: DsConfig
    private(set) var rawJson: String
    let fileURL: URL

    private init() {
        let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask).first!
        self.fileURL = docs.appendingPathComponent("config.json")
        self.current = DsConfig.defaultConfig
        self.rawJson = "{}"
        loadOrCreate()
    }

    var filePathDisplay: String {
        fileURL.path
    }

    func snapshot() -> DsConfig {
        lock.lock()
        defer { lock.unlock() }
        return current
    }

    func rawSnapshot() -> String {
        lock.lock()
        defer { lock.unlock() }
        return rawJson
    }

    private func loadOrCreate() {
        lock.lock()
        defer { lock.unlock() }

        let fm = FileManager.default
        if fm.fileExists(atPath: fileURL.path),
           let data = try? Data(contentsOf: fileURL),
           var parsed = try? JSONDecoder().decode(DsConfig.self, from: data) {
            do {
                try parsed.validate()
                let pretty = try parsed.toPrettyJson()
                current = parsed
                rawJson = pretty
                return
            } catch {
                // Fall back to default if saved config is invalid
            }
        }

        var def = DsConfig.defaultConfig
        try? def.validate()
        let pretty = (try? def.toPrettyJson()) ?? "{}"
        current = def
        rawJson = pretty
        try? (pretty + "\n").write(to: fileURL, atomically: true, encoding: .utf8)
    }

    func saveRawJson(_ raw: String) -> Result<(config: DsConfig, pretty: String, wifiChanged: Bool, netChanged: Bool), ConfigError> {
        guard let data = raw.data(using: .utf8) else {
            return .failure(.validation("Некорректная кодировка текста"))
        }

        var parsed: DsConfig
        do {
            parsed = try JSONDecoder().decode(DsConfig.self, from: data)
        } catch {
            return .failure(.validation("Синтаксическая ошибка JSON: \(error.localizedDescription)"))
        }

        do {
            try parsed.validate()
        } catch let err as ConfigError {
            return .failure(err)
        } catch {
            return .failure(.validation(error.localizedDescription))
        }

        let oldCfg = snapshot()
        let wifiChanged = oldCfg.wifiSsid != parsed.wifiSsid
            || oldCfg.wifiPassword != parsed.wifiPassword
            || oldCfg.autoConnectWifi != parsed.autoConnectWifi
        let netChanged = oldCfg.robotIp != parsed.robotIp || oldCfg.robotPort != parsed.robotPort

        let pretty: String
        do {
            pretty = try parsed.toPrettyJson()
        } catch let err as ConfigError {
            return .failure(err)
        } catch {
            return .failure(.validation(error.localizedDescription))
        }

        do {
            try (pretty + "\n").write(to: fileURL, atomically: true, encoding: .utf8)
        } catch {
            return .failure(.validation("Не удалось записать config.json: \(error.localizedDescription)"))
        }

        lock.lock()
        current = parsed
        rawJson = pretty
        lock.unlock()

        NotificationCenter.default.post(name: ConfigStore.didChangeNotification, object: nil)
        return .success((parsed, pretty, wifiChanged, netChanged))
    }
}
