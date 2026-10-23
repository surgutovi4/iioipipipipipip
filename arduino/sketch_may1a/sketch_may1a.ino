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

volatile byte rxBuffer[PACKET_SIZE];
volatile byte activeBuffer[PACKET_SIZE];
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
  }

  // Настройка SPI Slave
  pinMode(SS, INPUT_PULLUP); // Пин 53 подтягиваем, чтобы не ловил наводки
  pinMode(MISO, OUTPUT);
  SPCR |= _BV(SPE);
  SPI.attachInterrupt();

  lastPacketTime = millis();
}

// Прерывание SPI по приему каждого байта
ISR(SPI_STC_vect) {
  byte b = SPDR;

  if (rxIndex == 0) {
    if (b == START_BYTE) {
      rxBuffer[0] = b;
      rxIndex = 1;
    }
  } else {
    // Автоматическая защита от рассинхронизации:
    // Если START_BYTE встретился внезапно в середине, мгновенно пересинхронизируемся
    if (b == START_BYTE) {
      rxBuffer[0] = b;
      rxIndex = 1;
      return;
    }

    rxBuffer[rxIndex++] = b;

    if (rxIndex >= PACKET_SIZE) {
      if (rxBuffer[PACKET_SIZE - 1] == STOP_BYTE) {
        for (byte i = 0; i < PACKET_SIZE; i++) {
          activeBuffer[i] = rxBuffer[i];
        }
        packetReady = true;
      }
      rxIndex = 0;
    }
  }
}

void loop() {
  if (packetReady) {
    noInterrupts();
    byte data[PACKET_SIZE];
    for (byte i = 0; i < PACKET_SIZE; i++) {
      data[i] = activeBuffer[i];
    }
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

      // Если серва еще не подключена к пину: выполняем attach только для этого порта
      if (!servoAttached[i]) {
        int angle = map(rawVal, 1, 253, 0, 180);
        angle = constrain(angle, 0, 180);
        servo[i].write(angle);
        servo[i].attach(SERVO_PINS[i], 544, 2400);
        servo[i].write(angle);
        servoAttached[i] = true;
        lastRawServo[i] = rawVal;
      } else if (rawVal != lastRawServo[i]) {
        // Серва уже подключена: обновляем только если байт реально изменился
        int angle = map(rawVal, 1, 253, 0, 180);
        angle = constrain(angle, 0, 180);
        servo[i].write(angle);
        lastRawServo[i] = rawVal;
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
