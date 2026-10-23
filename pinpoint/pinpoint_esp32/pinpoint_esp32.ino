/*
 * ============================================================================
 * Eternity Control Hub 2.0 — ESP32-S3 Pinpoint Odometry Firmware (SPI Slave)
 * ============================================================================
 * 
 * Контроллер: ESP32-S3 (S3-N16R8 / Dev Module)
 * Назначение: Высокоскоростной одометрический модуль Pinpoint (SPI Slave для Raspberry Pi).
 * 
 * ПИНЫ ЭНКОДЕРОВ:
 * ----------------------------------------------------------------------------
 *  Энкодер 1 (Вертикальный / Forward / Продольное перемещение):
 *    Фаза A  --> GPIO 4 (прерывание IRAM, CHANGE)
 *    Фаза B  --> GPIO 5 (прерывание IRAM, CHANGE)
 *    VCC     --> 5Vin (5V от клеммника)
 *    GND     --> GND
 * 
 *  Энкодер 2 (Горизонтальный / Strafe / Поперечное перемещение):
 *    Фаза A  --> GPIO 6 (прерывание IRAM, CHANGE)
 *    Фаза B  --> GPIO 7 (прерывание IRAM, CHANGE)
 *    VCC     --> 5Vin
 *    GND     --> GND
 * 
 *  4x квадратурное декодирование на прерываниях IRAM обеспечивает максимальную
 *  точность и надежность (например, 2400 тиков/об для энкодера 600 PPR).
 * 
 * ПИНЫ ШИНЫ SPI SLAVE (Подключение к Raspberry Pi):
 * ----------------------------------------------------------------------------
 *  ESP32-S3 Pin  | Назначение   | Подключение к Raspberry Pi 40-pin Header
 *  ------------- | ------------ | ----------------------------------------
 *  GPIO 11       | SPI MOSI     | Pin 19 (GPIO 10 / SPI0 MOSI)
 *  GPIO 13       | SPI MISO     | Pin 21 (GPIO 9  / SPI0 MISO)
 *  GPIO 12       | SPI SCK      | Pin 23 (GPIO 11 / SPI0 SCLK)
 *  GPIO 10       | SPI CS       | Pin 26 (GPIO 7  / SPI0 CE1)
 *  GND           | Ground       | Pin 25 или Pin 20 (Общая земля GND)
 * 
 * ФОРМАТ БИНАРНОГО ПАКЕТА (16 байт, Little-Endian):
 * ----------------------------------------------------------------------------
 *  Байт 0     : uint8_t header1      = 0xAA (170)
 *  Байт 1     : uint8_t header2      = 0x55 (85)
 *  Байты 2..5 : int32_t ticks_forward (сырые тики продольного энкодера)
 *  Байты 6..9 : int32_t ticks_strafe  (сырые тики поперечного энкодера)
 *  Байты 10..13: float   heading_deg   (угол гироскопа в градусах)
 *  Байт 14    : uint8_t checksum     (XOR по 12 байтам данных: ticks_fwd, ticks_str, heading)
 *  Байт 15    : uint8_t tail         = 0xFE (254)
 * 
 * Serial отладка: 115200 бод (USB-UART).
 * ============================================================================
 */

#include <Arduino.h>
#include "driver/spi_slave.h"
#include "driver/gpio.h"
#include "esp_attr.h"

// ===================== НАСТРОЙКИ ОБОРУДОВАНИЯ =====================

// Пины первого энкодера (Вертикальный / Forward / Ось X)
#define ENC1_PIN_A 4
#define ENC1_PIN_B 5

// Пины второго энкодера (Горизонтальный / Strafe / Ось Y)
#define ENC2_PIN_A 6
#define ENC2_PIN_B 7

// Пины SPI Slave на ESP32-S3
#define SPI_PIN_MOSI 11
#define SPI_PIN_MISO 13
#define SPI_PIN_SCK  12
#define SPI_PIN_CS   10

#ifndef SPI_SLAVE_HOST
  #define SPI_SLAVE_HOST SPI2_HOST
#endif

// Частота вывода отладки в Serial (Гц)
#define SERIAL_DEBUG_RATE_HZ 50

// Базовые коэффициенты для вывода миллиметров в Serial (калибруются под колеса)
#define DEFAULT_TICKS_PER_MM 13.26291192f

// =================================================================

// Структура бинарного пакета передачи (ровно 16 байт)
#pragma pack(push, 1)
typedef struct {
    uint8_t  header1;        // 0xAA
    uint8_t  header2;        // 0x55
    int32_t  ticks_forward;  // 4 байта, знаковый счетчик forward
    int32_t  ticks_strafe;   // 4 байта, знаковый счетчик strafe
    float    heading_deg;    // 4 байта, угол гироскопа IEEE 754
    uint8_t  checksum;       // XOR по всем байтам данных (байты 2..13)
    uint8_t  tail;           // 0xFE
} PinpointPacket;
#pragma pack(pop)

// Проверка размера структуры на этапе компиляции
static_assert(sizeof(PinpointPacket) == 16, "PinpointPacket size must be exactly 16 bytes!");

// DMA буферы приема и передачи SPI Slave (выровнены по 4 байта)
WORD_ALIGNED_ATTR DMA_ATTR static uint8_t spi_tx_buf[32];
WORD_ALIGNED_ATTR DMA_ATTR static uint8_t spi_rx_buf[32];

// Глобальные переменные одометрии
volatile int32_t ticks_forward = 0;
volatile int32_t ticks_strafe  = 0;
volatile float   current_heading = 0.0f;

volatile uint32_t spi_packets_transferred = 0;
unsigned long last_serial_debug_time = 0;
const unsigned long serial_debug_interval_ms = 1000 / SERIAL_DEBUG_RATE_HZ;

// Таблица переходов квадратурного декодера 4x
static const int8_t QUADRATURE_LOOKUP[16] = {
     0, -1,  1,  0,
     1,  0,  0, -1,
    -1,  0,  0,  1,
     0,  1, -1,  0
};

volatile uint8_t enc1_state = 0;
volatile uint8_t enc2_state = 0;

// Вычисление контрольной суммы XOR по байтам данных (12 байт: ticks_fwd, ticks_str, heading)
static inline uint8_t calc_checksum(const PinpointPacket *pkt) {
    const uint8_t *data = (const uint8_t *)pkt;
    uint8_t cs = 0;
    for (size_t i = 2; i < 14; i++) {
        cs ^= data[i];
    }
    return cs;
}

// Быстрые прерывания декодирования энкодеров в IRAM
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

// Фоновая задача обслуживания SPI Slave (Core 0)
void spiSlaveTask(void *pvParameters) {
    spi_slave_transaction_t t;
    
    while (true) {
        // 1. Формируем актуальный пакет
        PinpointPacket pkt;
        pkt.header1 = 0xAA;
        pkt.header2 = 0x55;
        
        noInterrupts();
        pkt.ticks_forward = ticks_forward;
        pkt.ticks_strafe  = ticks_strafe;
        pkt.heading_deg   = current_heading;
        interrupts();
        
        pkt.checksum = calc_checksum(&pkt);
        pkt.tail     = 0xFE;
        
        memcpy(spi_tx_buf, &pkt, sizeof(PinpointPacket));
        
        // 2. Настраиваем транзакцию
        memset(&t, 0, sizeof(t));
        t.length = sizeof(PinpointPacket) * 8; // 128 бит (16 байт)
        t.tx_buffer = spi_tx_buf;
        t.rx_buffer = spi_rx_buf;
        
        // 3. Ожидаем передачу от мастера Raspberry Pi (блокирует задачу до окончания транзакции)
        esp_err_t res = spi_slave_transmit(SPI_SLAVE_HOST, &t, portMAX_DELAY);
        if (res == ESP_OK) {
            spi_packets_transferred++;
            
            // Обработка команд от Master
            // Команда 0x52 ('R') — сброс тиков и угла
            if (spi_rx_buf[0] == 0x52 || spi_rx_buf[0] == 'R') {
                noInterrupts();
                ticks_forward = 0;
                ticks_strafe  = 0;
                current_heading = 0.0f;
                interrupts();
            }
        }
    }
}

// Обработка входящих команд Serial (115200) для отладки и тестирования с ПК
void processIncomingSerial() {
    while (Serial.available() > 0) {
        String line = Serial.readStringUntil('\n');
        line.trim();
        if (line.length() == 0) continue;
        
        if (line.startsWith("RESET:") || line.startsWith("reset:")) {
            String params = line.substring(6);
            int firstComma = params.indexOf(',');
            int secondComma = params.indexOf(',', firstComma + 1);
            
            float new_h = 0.0f;
            if (firstComma != -1 && secondComma != -1) {
                new_h = params.substring(secondComma + 1).toFloat();
            }
            
            noInterrupts();
            ticks_forward = 0;
            ticks_strafe  = 0;
            current_heading = new_h;
            interrupts();
            
            Serial.printf("[ACK] Reset: Fwd=0 Str=0 H=%.2f\n", new_h);
        }
        else if (line.equalsIgnoreCase("RESET") || line.equalsIgnoreCase("R")) {
            noInterrupts();
            ticks_forward = 0;
            ticks_strafe  = 0;
            current_heading = 0.0f;
            interrupts();
            Serial.println("[ACK] Reset to 0, 0, 0.0 deg");
        }
        else if (line.startsWith("HEADING:") || line.startsWith("H:")) {
            int idx = line.indexOf(':');
            float h = line.substring(idx + 1).toFloat();
            noInterrupts();
            current_heading = h;
            interrupts();
            Serial.printf("[ACK] Heading set to %.2f deg\n", h);
        }
        else if (line.equalsIgnoreCase("STATUS") || line.equalsIgnoreCase("S")) {
            noInterrupts();
            int32_t tf = ticks_forward;
            int32_t ts = ticks_strafe;
            float hd = current_heading;
            interrupts();
            Serial.printf("[Status] Fwd: %ld, Str: %ld, H: %.2f deg | SPI Packets: %lu\n",
                          (long)tf, (long)ts, hd, spi_packets_transferred);
        }
    }
}

void setup() {
    Serial.begin(115200);
    delay(200);
    Serial.println();
    Serial.println("==================================================");
    Serial.println("   ESP32-S3 Pinpoint Odometry (SPI Slave v2.0)   ");
    Serial.println("==================================================");

    // Настройка пинов энкодеров
    // Внутренняя подтяжка INPUT_PULLUP безопасна для NPN G24N при питании 5V
    pinMode(ENC1_PIN_A, INPUT_PULLUP);
    pinMode(ENC1_PIN_B, INPUT_PULLUP);
    pinMode(ENC2_PIN_A, INPUT_PULLUP);
    pinMode(ENC2_PIN_B, INPUT_PULLUP);

    // Считываем начальные состояния
    enc1_state = (digitalRead(ENC1_PIN_A) << 1) | digitalRead(ENC1_PIN_B);
    enc2_state = (digitalRead(ENC2_PIN_A) << 1) | digitalRead(ENC2_PIN_B);

    // Подключаем квадратурные прерывания на оба канала
    attachInterrupt(digitalPinToInterrupt(ENC1_PIN_A), isr_encoder1, CHANGE);
    attachInterrupt(digitalPinToInterrupt(ENC1_PIN_B), isr_encoder1, CHANGE);
    attachInterrupt(digitalPinToInterrupt(ENC2_PIN_A), isr_encoder2, CHANGE);
    attachInterrupt(digitalPinToInterrupt(ENC2_PIN_B), isr_encoder2, CHANGE);
    Serial.println("[Pinpoint] [OK] Энкодеры инициализированы (ENC1: 4/5, ENC2: 6/7)");

    // Настройка конфигурации SPI Slave
    spi_bus_config_t buscfg = {
        .mosi_io_num = SPI_PIN_MOSI,
        .miso_io_num = SPI_PIN_MISO,
        .sclk_io_num = SPI_PIN_SCK,
        .quadwp_io_num = -1,
        .quadhd_io_num = -1,
        .max_transfer_sz = 32,
        .flags = 0,
        .intr_flags = 0
    };

    spi_slave_interface_config_t slvcfg = {
        .spics_io_num = SPI_PIN_CS,
        .flags = 0,
        .queue_size = 2,
        .mode = 0, // SPI Mode 0 (CPOL=0, CPHA=0)
        .post_setup_cb = NULL,
        .post_trans_cb = NULL
    };

    // Инициализация драйвера SPI Slave ESP-IDF
    esp_err_t ret = spi_slave_initialize(SPI_SLAVE_HOST, &buscfg, &slvcfg, SPI_DMA_CH_AUTO);
    if (ret == ESP_OK) {
        Serial.printf("[Pinpoint] [OK] SPI Slave готов (MOSI=%d, MISO=%d, SCK=%d, CS=%d)\n",
                      SPI_PIN_MOSI, SPI_PIN_MISO, SPI_PIN_SCK, SPI_PIN_CS);

        // Создаем выделенную задачу обслуживания SPI на ядре 0 с наивысшим приоритетом
        xTaskCreatePinnedToCore(
            spiSlaveTask,
            "spi_slave_task",
            4096,
            NULL,
            configMAX_PRIORITIES - 1,
            NULL,
            0
        );
        Serial.println("[Pinpoint] [OK] Задача SPI Slave запущена на ядре Core 0");
    } else {
        Serial.printf("[Pinpoint] [!] Ошибка spi_slave_initialize: 0x%X\n", ret);
    }

    Serial.println("[Pinpoint] [OK] Система Pinpoint полностью готова к работе.");
}

void loop() {
    // Чтение команд от ПК/монитора порта
    processIncomingSerial();

    // Периодический вывод отладки в Serial (совместим с test_pinpoint.py)
    unsigned long now = millis();
    if (now - last_serial_debug_time >= serial_debug_interval_ms) {
        last_serial_debug_time = now;

        noInterrupts();
        int32_t tf = ticks_forward;
        int32_t ts = ticks_strafe;
        float hd = current_heading;
        interrupts();

        float x_mm = (float)tf / DEFAULT_TICKS_PER_MM;
        float y_mm = (float)ts / DEFAULT_TICKS_PER_MM;

        // Формат "X: ... Y: ... H: ..." идеально парсится утилитой test_pinpoint.py
        Serial.printf("X: %.2f Y: %.2f H: %.2f | Ticks Fwd: %ld Str: %ld | SPI pkts: %lu\n",
                      x_mm, y_mm, hd, (long)tf, (long)ts, spi_packets_transferred);
    }
}
