import Foundation
import Network
import NetworkExtension
import SystemConfiguration.CaptiveNetwork
import Darwin

struct WifiStatus: Equatable {
    enum State: String {
        case idle
        case connecting
        case connected
        case error
    }

    var state: State = .idle
    var targetSsid: String = ""
    var currentSsid: String = ""
    var localIp: String = ""
    var message: String = "Wi-Fi не активен"
}

final class WifiManager {
    static let shared = WifiManager()
    static let statusDidChangeNotification = Notification.Name("WifiManagerStatusDidChange")

    private let lock = NSLock()
    private let monitor = NWPathMonitor(requiredInterfaceType: .wifi)
    private let monitorQueue = DispatchQueue(label: "com.eternity.ds.wifi")
    private var status = WifiStatus()
    private var isWifiPathSatisfied = false
    private var started = false
    private var didAttemptAutoConnect = false

    private init() {}

    func start() {
        lock.lock()
        if started {
            lock.unlock()
            return
        }
        started = true
        lock.unlock()

        monitor.pathUpdateHandler = { [weak self] path in
            guard let self = self else { return }
            self.lock.lock()
            self.isWifiPathSatisfied = (path.status == .satisfied)
            self.lock.unlock()
            self.refreshStatus()
        }
        monitor.start(queue: monitorQueue)
        refreshStatus()

        let cfg = ConfigStore.shared.snapshot()
        if cfg.autoConnectWifi && !cfg.wifiSsid.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
            attemptConnectIfNeeded(force: false)
        }
    }

    func snapshot() -> WifiStatus {
        lock.lock()
        defer { lock.unlock() }
        return status
    }

    func triggerRefresh() {
        refreshStatus()
    }

    func triggerReconnect() {
        attemptConnectIfNeeded(force: true)
    }

    private func refreshStatus() {
        let cfg = ConfigStore.shared.snapshot()
        let target = cfg.wifiSsid.trimmingCharacters(in: .whitespacesAndNewlines)
        let ip = currentWifiIPAddress()
        let ssid = queryCurrentSSID()

        lock.lock()
        let wifiUp = isWifiPathSatisfied || !ip.isEmpty
        var next = status
        next.targetSsid = target
        next.localIp = ip
        next.currentSsid = ssid

        if wifiUp {
            next.state = .connected
            if !ssid.isEmpty {
                next.message = "Активная сеть: \(ssid)"
            } else if !ip.isEmpty {
                next.message = "Wi-Fi подключён (\(ip))"
            } else {
                next.message = "Wi-Fi подключён"
            }
        } else {
            next.state = .idle
            next.message = target.isEmpty ? "Wi-Fi не подключён" : "Ожидание сети \(target)"
        }

        let changed = (next != status)
        status = next
        lock.unlock()

        if changed {
            DispatchQueue.main.async {
                NotificationCenter.default.post(name: WifiManager.statusDidChangeNotification, object: nil)
            }
        }
    }

    private func attemptConnectIfNeeded(force: Bool) {
        let cfg = ConfigStore.shared.snapshot()
        let ssid = cfg.wifiSsid.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !ssid.isEmpty else {
            refreshStatus()
            return
        }

        lock.lock()
        if !force && didAttemptAutoConnect {
            lock.unlock()
            return
        }
        didAttemptAutoConnect = true
        let curSsid = status.currentSsid
        if !force && curSsid == ssid {
            lock.unlock()
            return
        }
        status.state = .connecting
        status.targetSsid = ssid
        status.message = "Подключение к \(ssid)..."
        lock.unlock()

        DispatchQueue.main.async {
            NotificationCenter.default.post(name: WifiManager.statusDidChangeNotification, object: nil)
        }

        let hotspotConfig: NEHotspotConfiguration
        if cfg.wifiPassword.isEmpty {
            hotspotConfig = NEHotspotConfiguration(ssid: ssid)
        } else {
            hotspotConfig = NEHotspotConfiguration(ssid: ssid, passphrase: cfg.wifiPassword, isWEP: false)
        }
        hotspotConfig.joinOnce = false

        NEHotspotConfigurationManager.shared.apply(hotspotConfig) { [weak self] error in
            guard let self = self else { return }
            if let error = error as NSError? {
                // Error code 13 = already associated
                if error.domain == NEHotspotConfigurationErrorDomain && error.code == NEHotspotConfigurationError.alreadyAssociated.rawValue {
                    self.refreshStatus()
                    return
                }
                self.lock.lock()
                self.status.state = .error
                self.status.message = "Wi-Fi: \(error.localizedDescription)"
                self.lock.unlock()
                DispatchQueue.main.async {
                    NotificationCenter.default.post(name: WifiManager.statusDidChangeNotification, object: nil)
                }
            } else {
                self.refreshStatus()
                RobotClient.shared.reconnectNow()
            }
        }
    }

    private func queryCurrentSSID() -> String {
        guard let interfaces = CNCopySupportedInterfaces() as? [String] else {
            return ""
        }
        for iface in interfaces {
            if let info = CNCopyCurrentNetworkInfo(iface as CFString) as? [String: Any],
               let ssid = info[kCNNetworkInfoKeySSID as String] as? String,
               !ssid.isEmpty {
                return ssid
            }
        }
        return ""
    }

    private func currentWifiIPAddress() -> String {
        var address = ""
        var ifaddr: UnsafeMutablePointer<ifaddrs>?
        guard getifaddrs(&ifaddr) == 0, let firstAddr = ifaddr else {
            return ""
        }
        defer { freeifaddrs(ifaddr) }

        var ptr: UnsafeMutablePointer<ifaddrs>? = firstAddr
        while let current = ptr {
            let iface = current.pointee
            guard let addrPtr = iface.ifa_addr else {
                ptr = current.pointee.ifa_next
                continue
            }
            let addrFamily = addrPtr.pointee.sa_family
            if addrFamily == UInt8(AF_INET) {
                let name = String(cString: iface.ifa_name)
                if name == "en0" {
                    var hostname = [CChar](repeating: 0, count: Int(NI_MAXHOST))
                    if getnameinfo(
                        addrPtr,
                        socklen_t(addrPtr.pointee.sa_len),
                        &hostname,
                        socklen_t(hostname.count),
                        nil,
                        0,
                        NI_NUMERICHOST
                    ) == 0 {
                        address = String(cString: hostname)
                        break
                    }
                }
            }
            ptr = current.pointee.ifa_next
        }
        return address
    }
}
