#include <SPI.h>
#include <Servo.h>

#define NUM_MOTORS 8
#define NUM_SERVOS 12
#define PACKET_SIZE (1 + NUM_MOTORS + NUM_SERVOS + 1)

const byte START_BYTE = 255;
const byte STOP_BYTE  = 254;

const int MOTOR_PINS[NUM_MOTORS] = {2, 3, 4, 5, 6, 7, 8, 9};
const int SERVO_PINS[NUM_SERVOS] = {10, 11, 12, 30, 22, 23, 24, 25, 26, 27, 28, 29};

Servo esc[NUM_MOTORS];
Servo servo[NUM_SERVOS];

int lastPulse[NUM_MOTORS];
byte lastRawMotor[NUM_MOTORS];

byte lastRawServo[NUM_SERVOS];
bool servoAttached[NUM_SERVOS];

// Непрерывное микросекундное сглаживание для устранения дрожания и дискретных ступенек
int targetServoPulse[NUM_SERVOS];
float currentServoPulse[NUM_SERVOS];
int lastWrittenPulse[NUM_SERVOS];
unsigned long lastServoSmoothUs = 0;

// Двойная буферизация Zero-Copy: исключает задержки прерываний и дрожание сервоприводов
volatile byte rxBufferA[PACKET_SIZE];
volatile byte rxBufferB[PACKET_SIZE];
volatile byte* volatile pRxBuf = rxBufferA;
volatile byte* volatile pReadyBuf = NULL;
volatile byte rxIndex = 0;
volatile bool packetReady = false;

unsigned long lastPacketTime = 0;
const unsigned long SIGNAL_TIMEOUT_MS = 250;
bool failsafeTriggered = false;

void setup() {
  // Инициализация ESC нейтралью 1500 мкс ДО привязки к пину, чтобы не было рывка
  for (int i = 0; i < NUM_MOTORS; i++) {
    lastPulse[i] = 1500;
    lastRawMotor[i] = 127;
    esc[i].writeMicroseconds(1500);
    esc[i].attach(MOTOR_PINS[i], 1000, 2000);
  }

  // Сервоприводы изначально НЕ привязаны к выводам.
  // Они подключаются только по требованию (ленивая инициализация),
  // когда от программы приходит реальный угол (байт 1..253).
  // Байт 0 означает, что порт не используется программой.
  for (int i = 0; i < NUM_SERVOS; i++) {
    servoAttached[i] = false;
    lastRawServo[i] = 0;
    targetServoPulse[i] = 1500;
    currentServoPulse[i] = 1500.0f;
    lastWrittenPulse[i] = 1500;
  }

  // Настройка SPI Slave
  pinMode(SS, INPUT_PULLUP); // Пин 53 подтягиваем, чтобы не ловил наводки
  //pinMode(MISO, OUTPUT);
  SPCR |= _BV(SPE);
  SPI.attachInterrupt();

  lastPacketTime = millis();
}

// Прерывание SPI по приему каждого байта
ISR(SPI_STC_vect) {
  byte b = SPDR;

  // Разрешаем вложенные прерывания таймеров сервоприводов, чтобы сервы не дрожали от SPI
  sei();

  if (rxIndex == 0) {
    if (b == START_BYTE) {
      pRxBuf[0] = b;
      rxIndex = 1;
    }
  } else {
    // Автоматическая защита от рассинхронизации:
    // Если START_BYTE встретился внезапно в середине, мгновенно пересинхронизируемся
    if (b == START_BYTE) {
      pRxBuf[0] = b;
      rxIndex = 1;
      return;
    }

    pRxBuf[rxIndex++] = b;

    if (rxIndex >= PACKET_SIZE) {
      if (pRxBuf[PACKET_SIZE - 1] == STOP_BYTE) {
        // Мгновенный обмен указателями Zero-Copy (1 такт вместо копирования 22 байт)
        pReadyBuf = pRxBuf;
        pRxBuf = (pRxBuf == rxBufferA) ? rxBufferB : rxBufferA;
        packetReady = true;
      }
      rxIndex = 0;
    }
  }
}

void loop() {
  if (packetReady) {
    // Безопасный захват указателя готового пакета без копирования буфера
    byte* data;
    noInterrupts();
    data = (byte*)pReadyBuf;
    packetReady = false;
    interrupts();

    lastPacketTime = millis();
    failsafeTriggered = false;

    // Обновление моторов (проверка по сырому байту для экономии тактов процессора)
    for (int i = 0; i < NUM_MOTORS; i++) {
      byte rawVal = data[1 + i];
      if (rawVal != lastRawMotor[i]) {
        int pulse = map(rawVal, 1, 253, 1000, 2000);
        pulse = constrain(pulse, 1000, 2000);
        esc[i].writeMicroseconds(pulse);
        lastPulse[i] = pulse;
        lastRawMotor[i] = rawVal;
      }
    }

    // Обновление сервоприводов (поканальная динамическая инициализация)
    for (int i = 0; i < NUM_SERVOS; i++) {
      byte rawVal = data[1 + NUM_MOTORS + i];

      // Байт 0: сервопривод не используется программой -> мгновенный пропуск (1 такт)
      if (rawVal == 0) {
        continue;
      }

      // Переводим байт 1..253 напрямую в микросекунды (544..2400 мкс) вместо грубых целочисленных градусов 0..180
      int pulse = map(rawVal, 1, 253, 544, 2400);
      pulse = constrain(pulse, 544, 2400);
      targetServoPulse[i] = pulse;

      // Если серва еще не подключена к пину: выполняем attach только для этого порта
      if (!servoAttached[i]) {
        currentServoPulse[i] = (float)pulse;
        lastWrittenPulse[i] = pulse;
        servo[i].attach(SERVO_PINS[i], 544, 2400);
        servo[i].writeMicroseconds(pulse);
        servoAttached[i] = true;
        lastRawServo[i] = rawVal;
      }
    }
  }

  // Непрерывное высокочастотное микросекундное сглаживание сервоприводов (~500 Гц)
  // В покое (когда цель достигнута) writeMicroseconds ВООБЩЕ НЕ ВЫЗЫВАЕТСЯ, устраняя дрожание в idle!
  unsigned long nowUs = micros();
  if ((unsigned long)(nowUs - lastServoSmoothUs) >= 2000) { // каждые 2000 мкс (2 мс)
    lastServoSmoothUs = nowUs;
    for (int i = 0; i < NUM_SERVOS; i++) {
      if (servoAttached[i]) {
        float diff = (float)targetServoPulse[i] - currentServoPulse[i];
        if (diff > 0.4f || diff < -0.4f) {
          // Плавный экспоненциальный фильтр (подтягивание к цели за ~12-15 мс)
          currentServoPulse[i] += diff * 0.25f;
          int outPulse = constrain((int)round(currentServoPulse[i]), 544, 2400);
          if (outPulse != lastWrittenPulse[i]) {
            servo[i].writeMicroseconds(outPulse);
            lastWrittenPulse[i] = outPulse;
          }
        }
      }
    }
  }

  // Сторожевой таймер: остановка моторов при потере связи с SBC
  if (!failsafeTriggered && (millis() - lastPacketTime > SIGNAL_TIMEOUT_MS)) {
    for (int i = 0; i < NUM_MOTORS; i++) {
      esc[i].writeMicroseconds(1500);
      lastPulse[i] = 1500;
      lastRawMotor[i] = 127;
    }
    failsafeTriggered = true;
  }
}
