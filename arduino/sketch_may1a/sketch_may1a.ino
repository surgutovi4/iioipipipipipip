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
int lastAngle[NUM_SERVOS];
bool servosAttached = false;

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
    esc[i].writeMicroseconds(1500);
    esc[i].attach(MOTOR_PINS[i], 1000, 2000);
  }

  for (int i = 0; i < NUM_SERVOS; i++) {
    lastAngle[i] = -1;
  }
  servosAttached = false;

  // Настройка SPI Slave
  pinMode(SS, INPUT_PULLUP); // Пин 53 подтягиваем, чтобы не ловил наводки
  pinMode(MISO, OUTPUT);
  SPCR |= _BV(SPE);
  SPI.attachInterrupt();

  // Даем ESC 1 секунду на калибровку нейтрали
  delay(1000);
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

    // Обновление моторов (только при реальном изменении - защита от микродрожания)
    for (int i = 0; i < NUM_MOTORS; i++) {
      byte rawVal = data[1 + i];
      int pulse = map(rawVal, 1, 253, 1000, 2000);
      pulse = constrain(pulse, 1000, 2000);
      if (pulse != lastPulse[i]) {
        esc[i].writeMicroseconds(pulse);
        lastPulse[i] = pulse;
      }
    }

    // Обновление сервоприводов
    if (!servosAttached) {
      // Первый принятый SPI-пакет: активируем сервоприводы строго в углы из запущенной программы
      for (int i = 0; i < NUM_SERVOS; i++) {
        byte rawVal = data[1 + NUM_MOTORS + i];
        int angle = map(rawVal, 1, 253, 0, 180);
        angle = constrain(angle, 0, 180);
        servo[i].write(angle);
        servo[i].attach(SERVO_PINS[i], 544, 2400);
        servo[i].write(angle);
        lastAngle[i] = angle;
      }
      servosAttached = true;
    } else {
      // Последующие пакеты: обновляем только при реальном изменении угла
      for (int i = 0; i < NUM_SERVOS; i++) {
        byte rawVal = data[1 + NUM_MOTORS + i];
        int angle = map(rawVal, 1, 253, 0, 180);
        angle = constrain(angle, 0, 180);
        if (angle != lastAngle[i]) {
          servo[i].write(angle);
          lastAngle[i] = angle;
        }
      }
    }
  }

  // Сторожевой таймер: остановка моторов при потере связи с SBC
  if (!failsafeTriggered && (millis() - lastPacketTime > SIGNAL_TIMEOUT_MS)) {
    for (int i = 0; i < NUM_MOTORS; i++) {
      esc[i].writeMicroseconds(1500);
      lastPulse[i] = 1500;
    }
    failsafeTriggered = true;
  }
}