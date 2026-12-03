import Foundation
import Darwin

struct RobotRuntimeStatus: Equatable {
    var connected: Bool = false
    var pingMs: UInt64 = 0
    var robotState: String = "IDLE" // IDLE | INITIALIZED | RUNNING
    var robotProgram: String = ""
    var driver1: String = ""
    var driver2: String = ""
    var robotIp: String = "10.42.0.1"
    var robotPort: UInt16 = 65432
}

struct LogEntry {
    let timestamp: String
    let text: String
}

struct ProgramListResult {
    let auto: [String]
    let teleop: [String]
    let other: [String]
}

struct BluetoothDevice {
    let mac: String
    let name: String
}

final class RobotClient {
    static let shared = RobotClient()
    static let statusDidChangeNotification = Notification.Name("RobotClientStatusDidChange")
    static let logsDidAppendNotification = Notification.Name("RobotClientLogsDidAppend")
    static let logsDidClearNotification = Notification.Name("RobotClientLogsDidClear")

    private let stateLock = NSLock()
    private let logsLock = NSLock()
    private let commandQueue = DispatchQueue(label: "com.eternity.ds.commands", qos: .userInitiated)

    private var status: RobotRuntimeStatus
    private var logsBuffer: [LogEntry] = []
    private var robotLogOffset: UInt64 = 0
    private var forceReconnect: Bool = false
    private var loopsStarted: Bool = false

    private let timeFormatter: DateFormatter = {
        let df = DateFormatter()
        df.dateFormat = "HH:mm:ss"
        return df
    }()

    private init() {
        let cfg = ConfigStore.shared.snapshot()
        self.status = RobotRuntimeStatus(robotIp: cfg.robotIp, robotPort: cfg.robotPort)
    }

    func startBackgroundLoops() {
        stateLock.lock()
        if loopsStarted {
            stateLock.unlock()
            return
        }
        loopsStarted = true
        stateLock.unlock()

        pushLocalLog("[DS] Eternity Driver Station (iOS) запущена.")

        let hbThread = Thread { [weak self] in
            self?.heartbeatWatchdogLoop()
        }
        hbThread.name = "com.eternity.ds.heartbeat"
        hbThread.qualityOfService = .userInteractive
        hbThread.start()

        let logThread = Thread { [weak self] in
            self?.logsPollerLoop()
        }
        logThread.name = "com.eternity.ds.logs"
        logThread.qualityOfService = .utility
        logThread.start()
    }

    func reconnectNow() {
        stateLock.lock()
        forceReconnect = true
        stateLock.unlock()
    }

    func statusSnapshot() -> RobotRuntimeStatus {
        stateLock.lock()
        defer { stateLock.unlock() }
        return status
    }

    func allLogsSnapshot() -> [LogEntry] {
        logsLock.lock()
        defer { logsLock.unlock() }
        return logsBuffer
    }

    func clearLogs() {
        logsLock.lock()
        logsBuffer.removeAll(keepingCapacity: true)
        logsLock.unlock()
        DispatchQueue.main.async {
            NotificationCenter.default.post(name: RobotClient.logsDidClearNotification, object: nil)
        }
    }

    func resetRobotLogOffset() {
        logsLock.lock()
        robotLogOffset = 0
        logsLock.unlock()
    }

    func pushLocalLog(_ text: String) {
        let nowStr = timeFormatter.string(from: Date())
        var newEntries: [LogEntry] = []
        text.enumerateLines { line, _ in
            if !line.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                newEntries.append(LogEntry(timestamp: nowStr, text: line))
            }
        }
        guard !newEntries.isEmpty else { return }

        logsLock.lock()
        logsBuffer.append(contentsOf: newEntries)
        if logsBuffer.count > 1500 {
            logsBuffer.removeFirst(logsBuffer.count - 1500)
        }
        logsLock.unlock()

        DispatchQueue.main.async {
            NotificationCenter.default.post(
                name: RobotClient.logsDidAppendNotification,
                object: nil,
                userInfo: ["entries": newEntries]
            )
        }
    }

    // MARK: - High-level Async Commands

    func fetchPrograms(completion: @escaping (Result<ProgramListResult, Error>) -> Void) {
        commandQueue.async { [weak self] in
            guard let self = self else { return }
            let result = self.sendCommand("GET_LIST", timeoutMs: 1500)
            DispatchQueue.main.async {
                switch result {
                case .success(let raw):
                    if raw.hasPrefix("Error:") {
                        let msg = raw.dropFirst("Error:".count).trimmingCharacters(in: .whitespacesAndNewlines)
                        completion(.failure(SocketError.command(msg)))
                    } else {
                        let files = raw
                            .split(separator: ",")
                            .map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
                            .filter { !$0.isEmpty }
                        var autoList: [String] = []
                        var teleopList: [String] = []
                        var otherList: [String] = []
                        for f in files {
                            let lower = f.lowercased()
                            if lower.contains("auto") {
                                autoList.append(f)
                            } else if lower.contains("teleop") {
                                teleopList.append(f)
                            } else {
                                otherList.append(f)
                            }
                        }
                        completion(.success(ProgramListResult(auto: autoList, teleop: teleopList, other: otherList)))
                    }
                case .failure(let err):
                    completion(.failure(err))
                }
            }
        }
    }

    func initProgram(_ program: String, completion: @escaping (Bool, String) -> Void) {
        commandQueue.async { [weak self] in
            guard let self = self else { return }
            self.resetRobotLogOffset()
            self.pushLocalLog("[DS] [INIT] \(program)")
            let result = self.sendCommand("INIT:\(program)", timeoutMs: 2500)
            switch result {
            case .success(let res):
                let ok = res.hasPrefix("Initialized")
                self.pushLocalLog("[Робот] \(res)")
                self.pollLogsOnce()
                DispatchQueue.main.async { completion(ok, res) }
            case .failure(let err):
                let msg = err.localizedDescription
                self.pushLocalLog("[Ошибка] \(msg)")
                DispatchQueue.main.async { completion(false, msg) }
            }
        }
    }

    func startGo(completion: @escaping (Bool, String) -> Void) {
        commandQueue.async { [weak self] in
            guard let self = self else { return }
            self.pushLocalLog("[DS] [GO] Запуск go()")
            let result = self.sendCommand("GO", timeoutMs: 2500)
            switch result {
            case .success(let res):
                let ok = (res == "Started" || res == "OK")
                self.pushLocalLog("[Робот] \(res)")
                self.pollLogsOnce()
                DispatchQueue.main.async { completion(ok, res) }
            case .failure(let err):
                let msg = err.localizedDescription
                self.pushLocalLog("[Ошибка] \(msg)")
                DispatchQueue.main.async { completion(false, msg) }
            }
        }
    }

    func sendStop(completion: @escaping (Bool, String) -> Void) {
        commandQueue.async { [weak self] in
            guard let self = self else { return }
            self.pushLocalLog("[DS] [STOP] Остановка программы")
            let result = self.sendCommand("STOP", timeoutMs: 3000)
            switch result {
            case .success(let res):
                self.pollLogsOnce()
                self.pushLocalLog("[Робот] \(res)")
                DispatchQueue.main.async { completion(true, res) }
            case .failure(let err):
                let msg = err.localizedDescription
                self.pushLocalLog("[Ошибка] \(msg)")
                DispatchQueue.main.async { completion(false, msg) }
            }
        }
    }

    func scanBluetooth(completion: @escaping (Result<[BluetoothDevice], Error>) -> Void) {
        commandQueue.async { [weak self] in
            guard let self = self else { return }
            let result = self.sendCommand("BT_SCAN", timeoutMs: 8500)
            DispatchQueue.main.async {
                switch result {
                case .success(let res):
                    if res.hasPrefix("Error:") {
                        completion(.failure(SocketError.command(res)))
                        return
                    }
                    var devices: [BluetoothDevice] = []
                    if res != "EMPTY" {
                        res.enumerateLines { line, _ in
                            let parts = line.split(separator: "|", maxSplits: 1, omittingEmptySubsequences: false)
                            if parts.count == 2 {
                                let mac = String(parts[0]).trimmingCharacters(in: .whitespacesAndNewlines)
                                let name = String(parts[1]).trimmingCharacters(in: .whitespacesAndNewlines)
                                if !mac.isEmpty {
                                    devices.append(BluetoothDevice(mac: mac, name: name))
                                }
                            }
                        }
                    }
                    completion(.success(devices))
                case .failure(let err):
                    completion(.failure(err))
                }
            }
        }
    }

    func pairBluetooth(mac: String, completion: @escaping (Bool, String) -> Void) {
        let trimmed = mac.trimmingCharacters(in: .whitespacesAndNewlines)
        commandQueue.async { [weak self] in
            guard let self = self else { return }
            self.pushLocalLog("[DS] Сопряжение Bluetooth \(trimmed)...")
            let result = self.sendCommand("BT_PAIR:\(trimmed)", timeoutMs: 30000)
            switch result {
            case .success(let res):
                let ok = res.hasPrefix("OK")
                self.pushLocalLog("[Bluetooth] \(res)")
                DispatchQueue.main.async { completion(ok, res) }
            case .failure(let err):
                let msg = err.localizedDescription
                DispatchQueue.main.async { completion(false, msg) }
            }
        }
    }

    // MARK: - Background Loops

    private func heartbeatWatchdogLoop() {
        var fd: Int32 = -1
        var activeTarget = ""
        var lastOkAt = DispatchTime.now().uptimeNanoseconds
        var readCarry = Data()

        while true {
            let tickStart = DispatchTime.now().uptimeNanoseconds
            let cfg = ConfigStore.shared.snapshot()
            let target = "\(cfg.robotIp):\(cfg.robotPort)"
            let intervalNs = UInt64(max(50, cfg.heartbeatIntervalMs)) * 1_000_000

            stateLock.lock()
            let wasForce = forceReconnect
            forceReconnect = false
            stateLock.unlock()

            if wasForce || target != activeTarget {
                if fd >= 0 {
                    Darwin.close(fd)
                    fd = -1
                }
                readCarry.removeAll(keepingCapacity: true)
                activeTarget = target
                updateStatus { st in
                    st.robotIp = cfg.robotIp
                    st.robotPort = cfg.robotPort
                }
            }

            if fd < 0 {
                fd = connectTCP(host: cfg.robotIp, port: cfg.robotPort, timeoutMs: 350)
                readCarry.removeAll(keepingCapacity: true)
            }

            var pingOk = false
            if fd >= 0 {
                let t0 = DispatchTime.now().uptimeNanoseconds
                if writeAll(fd: fd, text: "HEARTBEAT\n"),
                   let line = readLine(fd: fd, carry: &readCarry, timeoutMs: 350) {
                    let trimmed = line.trimmingCharacters(in: .whitespacesAndNewlines)
                    if trimmed == "OK" || trimmed.hasPrefix("OK|") {
                        let elapsedMs = max(1, (DispatchTime.now().uptimeNanoseconds - t0) / 1_000_000)
                        lastOkAt = DispatchTime.now().uptimeNanoseconds
                        pingOk = true

                        updateStatus { st in
                            st.connected = true
                            st.pingMs = elapsedMs
                            st.robotIp = cfg.robotIp
                            st.robotPort = cfg.robotPort
                            if trimmed.hasPrefix("OK|") {
                                let rest = String(trimmed.dropFirst(3))
                                let parts = rest.split(separator: "|", omittingEmptySubsequences: false).map(String.init)
                                if let s = parts.first, !s.isEmpty {
                                    st.robotState = s
                                }
                                st.robotProgram = parts.count > 1 ? parts[1] : ""
                                st.driver1 = parts.count > 2 ? parts[2] : ""
                                st.driver2 = parts.count > 3 ? parts[3] : ""
                            }
                        }
                    }
                }

                if !pingOk {
                    Darwin.close(fd)
                    fd = -1
                    readCarry.removeAll(keepingCapacity: true)
                }
            }

            if !pingOk {
                let offlineMs = (DispatchTime.now().uptimeNanoseconds - lastOkAt) / 1_000_000
                updateStatus { st in
                    st.connected = false
                    st.pingMs = 0
                    st.robotIp = cfg.robotIp
                    st.robotPort = cfg.robotPort
                    if offlineMs > 550 {
                        st.robotState = "IDLE"
                        st.robotProgram = ""
                        st.driver1 = ""
                        st.driver2 = ""
                    }
                }
            }

            let elapsedNs = DispatchTime.now().uptimeNanoseconds - tickStart
            if elapsedNs < intervalNs {
                usleep(useconds_t((intervalNs - elapsedNs) / 1000))
            }
        }
    }

    private func logsPollerLoop() {
        var wasActive = false
        while true {
            let snap = statusSnapshot()
            let isActive = (snap.robotState != "IDLE")
            if snap.connected && (isActive || wasActive) {
                pollLogsOnce()
                wasActive = isActive
            }
            usleep(250_000)
        }
    }

    private func pollLogsOnce() {
        logsLock.lock()
        let offset = robotLogOffset
        logsLock.unlock()

        if case .success(let resp) = sendCommand("LOGS:\(offset)", timeoutMs: 600),
           let pipeIdx = resp.firstIndex(of: "|") {
            let offStr = String(resp[..<pipeIdx]).trimmingCharacters(in: .whitespacesAndNewlines)
            let chunk = String(resp[resp.index(after: pipeIdx)...])
            if let newOff = UInt64(offStr) {
                logsLock.lock()
                robotLogOffset = newOff
                logsLock.unlock()
            }
            if !chunk.isEmpty {
                pushLocalLog(chunk)
            }
        }
    }

    private func updateStatus(_ mutate: (inout RobotRuntimeStatus) -> Void) {
        stateLock.lock()
        let prev = status
        mutate(&status)
        let updated = status
        stateLock.unlock()

        if prev != updated {
            DispatchQueue.main.async {
                NotificationCenter.default.post(name: RobotClient.statusDidChangeNotification, object: nil)
            }
        }
    }

    // MARK: - POSIX BSD TCP Primitives

    enum SocketError: LocalizedError {
        case command(String)

        var errorDescription: String? {
            switch self {
            case .command(let msg): return msg
            }
        }
    }

    private func sendCommand(_ cmd: String, timeoutMs: Int32) -> Result<String, Error> {
        let cfg = ConfigStore.shared.snapshot()
        let fd = connectTCP(host: cfg.robotIp, port: cfg.robotPort, timeoutMs: timeoutMs)
        guard fd >= 0 else {
            return .failure(SocketError.command("Нет соединения с \(cfg.robotIp):\(cfg.robotPort)"))
        }
        defer { Darwin.close(fd) }

        let payload = cmd.trimmingCharacters(in: .whitespacesAndNewlines) + "\n"
        guard writeAll(fd: fd, text: payload) else {
            return .failure(SocketError.command("Ошибка отправки команды"))
        }

        let respData = readToEOF(fd: fd, timeoutMs: timeoutMs)
        let str = String(data: respData, encoding: .utf8) ?? String(decoding: respData, as: UTF8.self)
        let trimmed = str.replacingOccurrences(of: "[\r\n]+$", with: "", options: .regularExpression)
        return .success(trimmed)
    }

    private func connectTCP(host: String, port: UInt16, timeoutMs: Int32) -> Int32 {
        var hints = addrinfo()
        hints.ai_family = AF_UNSPEC
        hints.ai_socktype = SOCK_STREAM

        var res: UnsafeMutablePointer<addrinfo>?
        let portStr = String(port)
        guard getaddrinfo(host, portStr, &hints, &res) == 0, let firstAddr = res else {
            return -1
        }
        defer { freeaddrinfo(res) }

        var ptr: UnsafeMutablePointer<addrinfo>? = firstAddr
        while let info = ptr {
            guard let aiAddr = info.pointee.ai_addr else {
                ptr = info.pointee.ai_next
                continue
            }
            let fd = Darwin.socket(info.pointee.ai_family, info.pointee.ai_socktype, info.pointee.ai_protocol)
            if fd < 0 {
                ptr = info.pointee.ai_next
                continue
            }

            // Avoid SIGPIPE crashes on broken sockets
            var noSigPipe: Int32 = 1
            setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &noSigPipe, socklen_t(MemoryLayout<Int32>.size))

            var noDelay: Int32 = 1
            setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &noDelay, socklen_t(MemoryLayout<Int32>.size))

            // Non-blocking connect with poll timeout
            let origFlags = fcntl(fd, F_GETFL, 0)
            _ = fcntl(fd, F_SETFL, origFlags | O_NONBLOCK)

            let connRes = Darwin.connect(fd, aiAddr, info.pointee.ai_addrlen)
            var connected = (connRes == 0)
            if connRes < 0 && errno == EINPROGRESS {
                var pfd = pollfd(fd: fd, events: Int16(POLLOUT), revents: 0)
                let pRes = Darwin.poll(&pfd, 1, timeoutMs)
                if pRes > 0 && (pfd.revents & Int16(POLLOUT)) != 0 {
                    var soErr: Int32 = 0
                    var len = socklen_t(MemoryLayout<Int32>.size)
                    if getsockopt(fd, SOL_SOCKET, SO_ERROR, &soErr, &len) == 0 && soErr == 0 {
                        connected = true
                    }
                }
            }

            if connected {
                // Restore blocking mode and set send/recv timeouts
                _ = fcntl(fd, F_SETFL, origFlags)
                setSocketTimeout(fd: fd, timeoutMs: timeoutMs)
                return fd
            }

            Darwin.close(fd)
            ptr = info.pointee.ai_next
        }

        return -1
    }

    private func setSocketTimeout(fd: Int32, timeoutMs: Int32) {
        var tv = timeval(
            tv_sec: Int(timeoutMs / 1000),
            tv_usec: __darwin_suseconds_t((timeoutMs % 1000) * 1000)
        )
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, socklen_t(MemoryLayout<timeval>.size))
    }

    private func writeAll(fd: Int32, text: String) -> Bool {
        guard let data = text.data(using: .utf8) else { return false }
        return data.withUnsafeBytes { rawBuf -> Bool in
            guard let base = rawBuf.baseAddress else { return false }
            var sent = 0
            while sent < data.count {
                let n = Darwin.send(fd, base.advanced(by: sent), data.count - sent, 0)
                if n <= 0 {
                    return false
                }
                sent += n
            }
            return true
        }
    }

    private func readLine(fd: Int32, carry: inout Data, timeoutMs: Int32) -> String? {
        setSocketTimeout(fd: fd, timeoutMs: timeoutMs)
        var buffer = [UInt8](repeating: 0, count: 1024)
        while true {
            if let nlIndex = carry.firstIndex(of: 0x0A) {
                let lineData = carry.subdata(in: 0..<nlIndex)
                carry.removeSubrange(0...nlIndex)
                return String(data: lineData, encoding: .utf8)
            }
            let n = Darwin.recv(fd, &buffer, buffer.count, 0)
            if n <= 0 {
                return nil
            }
            carry.append(buffer, count: n)
            if carry.count > 65536 {
                return nil
            }
        }
    }

    private func readToEOF(fd: Int32, timeoutMs: Int32) -> Data {
        setSocketTimeout(fd: fd, timeoutMs: timeoutMs)
        var result = Data()
        var buffer = [UInt8](repeating: 0, count: 4096)
        while true {
            let n = Darwin.recv(fd, &buffer, buffer.count, 0)
            if n <= 0 {
                break
            }
            result.append(buffer, count: n)
            if result.count > 2_097_152 {
                break
            }
        }
        return result
    }
}
