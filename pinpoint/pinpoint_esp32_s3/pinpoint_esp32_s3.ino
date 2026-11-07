#include <Arduino.h>
#include <Wire.h>
#include "driver/gpio.h"
#include "esp_attr.h"

// ===================== НАСТРОЙКИ ОБОРУДОВАНИЯ =====================

// 1. Оптические одометрические энкодеры (E38S6G5-600B-G24N, квадратурный счетчик)
#define ENC1_PIN_A        4
#define ENC1_PIN_B        5
#define ENC2_PIN_A        6
#define ENC2_PIN_B        7

// 2. Шина Wire0: Аппаратный I2C Master к MPU-6050
#define MPU_SDA_PIN       1
#define MPU_SCL_PIN       2
#define MPU_I2C_ADDR      0x68   // Фиксированный адрес MPU-6050 (AD0 -> GND)
#define MPU_I2C_FREQ      400000 // 400 кГц (Fast Mode)
#define INVERT_GYRO_Z     false

// 3. Шина Wire1: Аппаратный I2C Slave для связи с Raspberry Pi 4B (Master)
#define I2C_SLAVE_SDA     8
#define I2C_SLAVE_SCL     9
#define PINPOINT_I2C_ADDR 0x31   // I2C адрес Pinpoint
#define I2C_SLAVE_FREQ    400000 // 400 кГц (Fast Mode)

// ===================== БИНАРНЫЙ ПРОТОКОЛ I2C =====================
// Пакет Little-Endian (19 байт):
// [0]:      0xAA (Header 1)
// [1]:      0x55 (Header 2)
// [2..5]:   int32_t ticks_forward (счетчик Forward)
// [6..9]:   int32_t ticks_strafe  (счетчик Strafe)
// [10..13]: float   heading_deg   (угол MPU-6050 [-180..+180]°)
// [14..15]: int16_t gyro_rate_z   (угловая скорость 0.1 град/с)
// [16]:     uint8_t status        (бит 0: MPU готов, бит 1: откалиброван)
// [17]:     uint8_t checksum      (XOR байтов со 2 по 15 включительно)
// [18]:     0xFE (Tail)

#pragma pack(push, 1)
typedef struct {
    uint8_t  header1;
    uint8_t  header2;
    int32_t  ticks_forward;
    int32_t  ticks_strafe;
    float    heading_deg;
    int16_t  gyro_rate_z;
    uint8_t  status;
    uint8_t  checksum;
    uint8_t  tail;
} PinpointPacket;
#pragma pack(pop)

static_assert(sizeof(PinpointPacket) == 19, "PinpointPacket size must be exactly 19 bytes!");

// Глобальные переменные одометрии (атомарный доступ)
volatile int32_t ticks_forward = 0;
volatile int32_t ticks_strafe  = 0;
volatile float   current_heading = 0.0f;
volatile int16_t current_gyro_rate_z = 0;

// Статистика обращений I2C
volatile uint32_t i2c_requests_count = 0;
volatile uint32_t i2c_commands_count = 0;

// Таблица квадратурного декодирования энкодеров
static const int8_t QUADRATURE_LOOKUP[16] = {
     0, -1,  1,  0,
     1,  0,  0, -1,
    -1,  0,  0,  1,
     0,  1, -1,  0
};

volatile uint8_t enc1_state = 0;
volatile uint8_t enc2_state = 0;

// Состояние гироскопа MPU-6050
bool mpu_available = false;
bool mpu_calibrated = false;
float gyro_z_bias = 0.0f;
float heading_accumulator = 0.0f;
unsigned long last_gyro_time_us = 0;
unsigned long last_mpu_retry_ms = 0;
unsigned long last_diag_ms = 0;

static char serial_rx_buf[64];
static uint8_t serial_rx_idx = 0;

// ===================== ВЫВОД В SERIAL =====================

void logPrint(const char* str) {
    Serial.print(str);
#if ARDUINO_USB_CDC_ON_BOOT
    Serial0.print(str);
#endif
}

void logPrintf(const char* fmt, ...) {
    char buf[192];
    va_list args;
    va_start(args, fmt);
    vsnprintf(buf, sizeof(buf), fmt, args);
    va_end(args);
    logPrint(buf);
}

// ===================== КОНТРОЛЬНАЯ СУММА =====================

static inline uint8_t calc_checksum(const PinpointPacket *pkt) {
    const uint8_t *data = (const uint8_t *)pkt;
    uint8_t cs = 0;
    for (size_t i = 2; i <= 15; i++) {
        cs ^= data[i];
    }
    return cs;
}

// ===================== ПРЕРЫВАНИЯ ЭНКОДЕРОВ =====================

void IRAM_ATTR isr_encoder1() {
    uint8_t a = digitalRead(ENC1_PIN_A);
    uint8_t b = digitalRead(ENC1_PIN_B);
    enc1_state = ((enc1_state << 2) | (a << 1) | b) & 0x0F;
    ticks_forward += QUADRATURE_LOOKUP[enc1_state];
}

void IRAM_ATTR isr_encoder2() {
    uint8_t a = digitalRead(ENC2_PIN_A);
    uint8_t b = digitalRead(ENC2_PIN_B);
    enc2_state = ((enc2_state << 2) | (a << 1) | b) & 0x0F;
    ticks_strafe += QUADRATURE_LOOKUP[enc2_state];
}

// ===================== WIRE0: MPU-6050 (MASTER) =====================

// Сброс зависшей шины I2C (9 тактов SCL + генерация условия STOP)
void recoverI2CBus() {
    pinMode(MPU_SDA_PIN, INPUT_PULLUP);
    pinMode(MPU_SCL_PIN, OUTPUT);
    digitalWrite(MPU_SCL_PIN, HIGH);
    delayMicroseconds(10);
    for (int i = 0; i < 9; i++) {
        digitalWrite(MPU_SCL_PIN, LOW);
        delayMicroseconds(5);
        digitalWrite(MPU_SCL_PIN, HIGH);
        delayMicroseconds(5);
    }
    // Генерация I2C STOP
    pinMode(MPU_SDA_PIN, OUTPUT);
    digitalWrite(MPU_SDA_PIN, LOW);
    delayMicroseconds(5);
    digitalWrite(MPU_SCL_PIN, HIGH);
    delayMicroseconds(5);
    digitalWrite(MPU_SDA_PIN, HIGH);
    delayMicroseconds(10);

    pinMode(MPU_SDA_PIN, INPUT_PULLUP);
    pinMode(MPU_SCL_PIN, INPUT_PULLUP);
}

// Прямая инициализация MPU-6050 по фиксированному адресу 0x68
bool initMPU() {
    bool detected = false;
    for (int attempt = 0; attempt < 5; attempt++) {
        Wire.beginTransmission(MPU_I2C_ADDR);
        if (Wire.endTransmission() == 0) {
            detected = true;
            break;
        }
        delay(20);
    }
    if (!detected) return false;

    // Вывод датчика из спящего режима (PWR_MGMT_1 = 0x01, тактирование от гироскопа X)
    Wire.beginTransmission(MPU_I2C_ADDR);
    Wire.write(0x6B);
    Wire.write(0x01);
    if (Wire.endTransmission() != 0) return false;
    delay(20);

    // DLPF Config: 42 Hz (0x1A = 0x03)
    Wire.beginTransmission(MPU_I2C_ADDR);
    Wire.write(0x1A);
    Wire.write(0x03);
    if (Wire.endTransmission() != 0) return false;

    // Шкала гироскопа: +/- 2000 deg/s (FS_SEL = 3, 0x1B = 0x18, 16.384 LSB/(deg/s))
    Wire.beginTransmission(MPU_I2C_ADDR);
    Wire.write(0x1B);
    Wire.write(0x18);
    if (Wire.endTransmission() != 0) return false;

    return true;
}

// Калибровка дрейфа нуля гироскопа по оси Z
void calibrateGyro() {
    float sum_z = 0.0f;
    const int SAMPLES = 300;
    int valid_count = 0;

    for (int i = 0; i < SAMPLES; i++) {
        Wire.beginTransmission(MPU_I2C_ADDR);
        Wire.write(0x47);
        if (Wire.endTransmission(false) == 0 && Wire.requestFrom((uint8_t)MPU_I2C_ADDR, (size_t)2) == 2) {
            int16_t raw_z = (int16_t)((Wire.read() << 8) | Wire.read());
            sum_z += (float)raw_z / 16.384f;
            valid_count++;
        }
        delay(3);
    }

    if (valid_count > 50) {
        gyro_z_bias = sum_z / (float)valid_count;
        mpu_calibrated = true;
    }

    last_gyro_time_us = micros();
}

// Опрос угловой скорости и расчет текущего угла ориентации
void updateGyro() {
    if (!mpu_available) {
        if (millis() - last_mpu_retry_ms > 2000) {
            last_mpu_retry_ms = millis();
            if (initMPU()) {
                calibrateGyro();
                mpu_available = true;
                logPrintf("[ESP32] MPU-6050 подключен и откалиброван (0x%02X)\n", MPU_I2C_ADDR);
            }
        }
        return;
    }

    Wire.beginTransmission(MPU_I2C_ADDR);
    Wire.write(0x47);
    if (Wire.endTransmission(false) == 0 && Wire.requestFrom((uint8_t)MPU_I2C_ADDR, (size_t)2) == 2) {
        int16_t raw_z = (int16_t)((Wire.read() << 8) | Wire.read());
        float gz_dps = ((float)raw_z / 16.384f) - gyro_z_bias;

        if (fabs(gz_dps) < 0.05f) {
            gz_dps = 0.0f;
        }

        if (INVERT_GYRO_Z) {
            gz_dps = -gz_dps;
        }

        // Угловая скорость в единицах 0.1 град/с
        int16_t rate_fixed = (int16_t)roundf(gz_dps * 10.0f);

        unsigned long now_us = micros();
        float dt = (float)(now_us - last_gyro_time_us) * 1e-6f;
        last_gyro_time_us = now_us;

        if (dt > 0.0f && dt < 0.1f) {
            heading_accumulator += gz_dps * dt;

            while (heading_accumulator > 180.0f) heading_accumulator -= 360.0f;
            while (heading_accumulator <= -180.0f) heading_accumulator += 360.0f;

            noInterrupts();
            current_heading = heading_accumulator;
            current_gyro_rate_z = rate_fixed;
            interrupts();
        }
    }
}

// ===================== WIRE1: I2C SLAVE ОБРАБОТЧИКИ =====================

// Отправка 19-байтного пакета по запросу Raspberry Pi 4B (Master)
void onI2CRequest() {
    PinpointPacket pkt;
    pkt.header1 = 0xAA;
    pkt.header2 = 0x55;

    noInterrupts();
    pkt.ticks_forward = ticks_forward;
    pkt.ticks_strafe  = ticks_strafe;
    pkt.heading_deg   = current_heading;
    pkt.gyro_rate_z   = current_gyro_rate_z;
    uint8_t st = 0;
    if (mpu_available)  st |= 0x01; // бит 0: MPU готов
    if (mpu_calibrated) st |= 0x02; // бит 1: откалиброван
    pkt.status = st;
    interrupts();

    pkt.checksum = calc_checksum(&pkt);
    pkt.tail     = 0xFE;

    Wire1.write((const uint8_t *)&pkt, sizeof(PinpointPacket));
    i2c_requests_count++;
}

// Прием команд от Raspberry Pi 4B (Master Write)
void onI2CReceive(int numBytes) {
    while (Wire1.available() > 0) {
        uint8_t cmd = Wire1.read();
        i2c_commands_count++;

        // Сброс одометрии в ноль ('R', 0x52 или 0x01)
        if (cmd == 'R' || cmd == 0x52 || cmd == 0x01) {
            noInterrupts();
            ticks_forward = 0;
            ticks_strafe  = 0;
            heading_accumulator = 0.0f;
            current_heading = 0.0f;
            interrupts();
        }
        // Перекалибровка нуля гироскопа ('C' или 0x43)
        else if (cmd == 'C' || cmd == 0x43) {
            calibrateGyro();
        }
    }
}

// ===================== SERIAL КОМАНДЫ =====================

void parseCommand(const char* cmd) {
    if (strncmp(cmd, "RESET", 5) == 0 || strncmp(cmd, "reset", 5) == 0 || strcmp(cmd, "R") == 0 || strcmp(cmd, "r") == 0) {
        noInterrupts();
        ticks_forward = 0;
        ticks_strafe  = 0;
        heading_accumulator = 0.0f;
        current_heading = 0.0f;
        interrupts();
        logPrint("[ESP32] Сброс одометрии (X=0, Y=0, H=0) выполнен\n");
    }
    else if (strncmp(cmd, "CAL", 3) == 0 || strncmp(cmd, "cal", 3) == 0 || strcmp(cmd, "C") == 0 || strcmp(cmd, "c") == 0) {
        calibrateGyro();
        logPrint("[ESP32] Калибровка гироскопа выполнена\n");
    }
}

void processIncomingSerial() {
    while (Serial.available() > 0) {
        char c = (char)Serial.read();
        if (c == '\r' || c == '\n') {
            if (serial_rx_idx > 0) {
                serial_rx_buf[serial_rx_idx] = '\0';
                parseCommand(serial_rx_buf);
                serial_rx_idx = 0;
            }
        } else if (serial_rx_idx < sizeof(serial_rx_buf) - 1) {
            serial_rx_buf[serial_rx_idx++] = c;
        }
    }
}

// ===================== SETUP =====================

void setup() {
    Serial.begin(115200);
    Serial.setTxTimeoutMs(0);

#if ARDUINO_USB_CDC_ON_BOOT
    Serial0.begin(115200);
#endif

    delay(300);

    logPrint("\n\n=========================================\n");
    logPrint(" [ESP32-S3] Pinpoint Odometry (I2C Slave)\n");
    logPrint("=========================================\n");

    // 1. Инициализация оптических энкодеров
    pinMode(ENC1_PIN_A, INPUT_PULLUP);
    pinMode(ENC1_PIN_B, INPUT_PULLUP);
    pinMode(ENC2_PIN_A, INPUT_PULLUP);
    pinMode(ENC2_PIN_B, INPUT_PULLUP);

    enc1_state = (digitalRead(ENC1_PIN_A) << 1) | digitalRead(ENC1_PIN_B);
    enc2_state = (digitalRead(ENC2_PIN_A) << 1) | digitalRead(ENC2_PIN_B);

    attachInterrupt(digitalPinToInterrupt(ENC1_PIN_A), isr_encoder1, CHANGE);
    attachInterrupt(digitalPinToInterrupt(ENC1_PIN_B), isr_encoder1, CHANGE);
    attachInterrupt(digitalPinToInterrupt(ENC2_PIN_A), isr_encoder2, CHANGE);
    attachInterrupt(digitalPinToInterrupt(ENC2_PIN_B), isr_encoder2, CHANGE);
    logPrintf("[ESP32] Энкодеры инициализированы (ENC1: %d/%d, ENC2: %d/%d)\n",
              ENC1_PIN_A, ENC1_PIN_B, ENC2_PIN_A, ENC2_PIN_B);

    // 2. Инициализация Wire0: MPU-6050 Master (SDA=1, SCL=2, Адрес 0x68)
    recoverI2CBus();
    Wire.begin(MPU_SDA_PIN, MPU_SCL_PIN, MPU_I2C_FREQ);
    Wire.setTimeOut(25);
    delay(50);

    if (initMPU()) {
        mpu_available = true;
        logPrintf("[ESP32] MPU-6050 инициализирован (SDA=%d, SCL=%d, Addr=0x%02X). Калибровка...\n",
                  MPU_SDA_PIN, MPU_SCL_PIN, MPU_I2C_ADDR);
        calibrateGyro();
        logPrint("[ESP32] MPU-6050 успешно настроен и откалиброван!\n");
    } else {
        mpu_available = false;
        logPrintf("[ESP32] [!] Ошибка связи с MPU-6050 (SDA=%d, SCL=%d, Addr=0x%02X)\n",
                  MPU_SDA_PIN, MPU_SCL_PIN, MPU_I2C_ADDR);
    }

    // 3. Инициализация Wire1: I2C Slave к Raspberry Pi 4B (SDA=8, SCL=9, Адрес 0x31)
    pinMode(I2C_SLAVE_SDA, INPUT_PULLUP);
    pinMode(I2C_SLAVE_SCL, INPUT_PULLUP);
    Wire1.onReceive(onI2CReceive);
    Wire1.onRequest(onI2CRequest);
    Wire1.begin((uint8_t)PINPOINT_I2C_ADDR, I2C_SLAVE_SDA, I2C_SLAVE_SCL, I2C_SLAVE_FREQ);

    logPrintf("[ESP32] Wire1 I2C Slave OK (Addr=0x%02X, SDA=%d, SCL=%d, 400kHz)\n",
              PINPOINT_I2C_ADDR, I2C_SLAVE_SDA, I2C_SLAVE_SCL);
    logPrint("[ESP32] Система готова! Модуль отвечает по запросу Мастера RPi.\n\n");
}

// ===================== LOOP =====================

void loop() {
    updateGyro();
    processIncomingSerial();

    unsigned long now = millis();
    if (now - last_diag_ms >= 200) {
        last_diag_ms = now;
        noInterrupts();
        int32_t tf = ticks_forward;
        int32_t ts = ticks_strafe;
        float hd = current_heading;
        int16_t gz = current_gyro_rate_z;
        uint32_t reqs = i2c_requests_count;
        interrupts();

        float gz_dps = (float)gz / 10.0f;
        logPrintf("[ESP32] H: %6.2f deg | Rate: %5.1f dps | Fwd: %7ld | Str: %7ld | I2C_reqs: %lu | MPU: %s\n",
                  hd, gz_dps, (long)tf, (long)ts, (unsigned long)reqs,
                  mpu_available ? (mpu_calibrated ? "OK" : "NO_CAL") : "FAIL");
    }
}
